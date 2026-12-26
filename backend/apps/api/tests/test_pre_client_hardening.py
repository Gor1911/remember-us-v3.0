"""Pre-launch fixes: email case, session revocation, date rules, duplicate payments."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
import stripe
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.api.auth import REFRESH_COOKIE
from apps.pages.models import MemorialPage, PageState
from apps.payments.models import Payment, PaymentStatus
from apps.payments.services import handle_event
from apps.users.models import User, UserRole

from .conftest import auth

PASSWORD = "Str0ng-pass!"
BIO = "He loved the sea, his family and long walks along the shore."


@pytest.fixture(autouse=True)
def _fresh_throttle():
    cache.clear()


def register(email: str):
    return APIClient().post(
        "/api/v1/auth/register/",
        {"email": email, "password": PASSWORD, "display_name": "A", "accept_terms": True},
        format="json",
    )


def obtain(email: str, password: str = PASSWORD):
    return APIClient().post(
        "/api/v1/auth/token/", {"email": email, "password": password}, format="json"
    )


def refresh(token: str):
    return APIClient().post("/api/v1/auth/token/refresh/", {"refresh": token}, format="json")


def session(response) -> dict[str, str]:
    """Both tokens of a sign-in or refresh: the refresh token travels in the cookie."""
    return {"access": response.json()["access"], "refresh": response.cookies[REFRESH_COOKIE].value}


def bearer(access: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


# --- Email case -------------------------------------------------------------


@pytest.mark.django_db
class TestEmailCase:
    def test_stored_lowercase(self):
        assert register("  Anna.Smith@Mail.COM ").status_code == 201
        assert User.objects.get().email == "anna.smith@mail.com"

    def test_same_mailbox_other_case_rejected(self):
        register("anna@mail.com")
        resp = register("ANNA@mail.com")
        assert resp.status_code == 400
        assert User.objects.count() == 1

    def test_login_any_case(self):
        register("anna@mail.com")
        assert obtain("Anna@Mail.com").status_code == 200

    def test_legacy_mixed_case_account_logs_in_lowercase(self):
        user = User.objects.create_user(email="x@y.com", password=PASSWORD, role=UserRole.OWNER)
        User.objects.filter(pk=user.pk).update(email="Legacy@Mail.com")  # pre-fix row
        assert obtain("legacy@mail.com").status_code == 200

    def test_ambiguous_legacy_pair_prefers_exact_match(self):
        a = User.objects.create_user(email="a@y.com", password=PASSWORD, role=UserRole.OWNER)
        b = User.objects.create_user(email="b@y.com", password="0ther-pass!", role=UserRole.OWNER)
        User.objects.filter(pk=a.pk).update(email="Dup@Mail.com")
        User.objects.filter(pk=b.pk).update(email="dup@mail.com")
        assert obtain("Dup@Mail.com").status_code == 200
        assert obtain("dup@mail.com", "0ther-pass!").status_code == 200
        assert obtain("DUP@MAIL.COM", "0ther-pass!").status_code == 200  # lowercase row


# --- Session revocation -----------------------------------------------------


@pytest.mark.django_db
class TestSessions:
    @pytest.fixture(autouse=True)
    def replace_on_every_refresh(self, settings):
        settings.REFRESH_TOKEN_ROTATE_AFTER = timedelta(0)

    @pytest.fixture
    def tokens(self):
        register("owner@mail.com")
        return session(obtain("owner@mail.com"))

    def test_refresh_token_is_single_use(self, tokens):
        assert refresh(tokens["refresh"]).status_code == 200
        assert refresh(tokens["refresh"]).status_code == 401

    def test_rotated_refresh_keeps_working(self, tokens):
        second = session(refresh(tokens["refresh"]))["refresh"]
        assert refresh(second).status_code == 200

    def test_logout_blacklists_refresh(self, tokens):
        resp = APIClient().post("/api/v1/auth/logout/", {"refresh": tokens["refresh"]}, format="json")
        assert resp.status_code == 200
        assert refresh(tokens["refresh"]).status_code == 401

    def test_logout_with_garbage_is_ok(self):
        resp = APIClient().post("/api/v1/auth/logout/", {"refresh": "nope"}, format="json")
        assert resp.status_code == 200

    def test_password_reset_ends_all_sessions(self, tokens):
        rotated = session(refresh(tokens["refresh"]))  # a rotated token the blacklist never saw
        user = User.objects.get(email="owner@mail.com")
        resp = APIClient().post(
            "/api/v1/auth/password-reset/confirm/",
            {
                "uid": urlsafe_base64_encode(force_bytes(user.pk)),
                "token": default_token_generator.make_token(user),
                "password": "N3w-strong-pass!",
            },
            format="json",
        )
        assert resp.status_code == 200
        assert refresh(rotated["refresh"]).status_code == 401
        assert bearer(rotated["access"]).get("/api/v1/auth/me/").status_code == 401
        assert obtain("owner@mail.com", "N3w-strong-pass!").status_code == 200

    def test_deleted_account_cannot_refresh(self, tokens):
        resp = bearer(tokens["access"]).post(
            "/api/v1/auth/me/delete/", {"password": PASSWORD}, format="json"
        )
        assert resp.status_code == 200
        assert refresh(tokens["refresh"]).status_code == 401

    def test_token_without_version_claim_still_valid(self, tokens):
        """Tokens issued before the deploy carry no `tv` claim: they count as version 0."""
        user = User.objects.get(email="owner@mail.com")
        old = RefreshToken.for_user(user)  # plain simplejwt token, no `tv`
        assert "tv" not in old.payload
        assert bearer(str(old.access_token)).get("/api/v1/auth/me/").status_code == 200
        assert refresh(str(old)).status_code == 200


# --- Date rules -------------------------------------------------------------


CIVIL = {
    "page_type": "civilian", "first_name": "John", "last_name": "Doe",
    "birth_date": "1940-03-01", "death_date": "2020-05-02", "biography": BIO,
}
MILITARY = {
    **CIVIL, "page_type": "military", "military_rank": "Sergeant",
    "service_start": "1960-01-01", "service_end": "1964-01-01",
}


@pytest.mark.django_db
class TestDates:
    @pytest.fixture
    def client(self, owner):
        return auth(APIClient(), owner)

    def create(self, client, **overrides):
        return client.post("/api/v1/pages/", {**MILITARY, **overrides}, format="json")

    @pytest.mark.parametrize("field", ["birth_date", "death_date", "service_start", "service_end"])
    def test_future_date_rejected(self, client, field):
        future = (date.today() + timedelta(days=2)).isoformat()
        resp = self.create(client, **{"death_date": None, "service_end": None, field: future})
        assert resp.status_code == 400
        assert field in resp.json()["error"]

    @pytest.mark.parametrize("field", ["birth_date", "death_date"])
    def test_year_before_1800_rejected(self, client, field):
        resp = self.create(client, **{"birth_date": None, field: "1799-12-31"})
        assert resp.status_code == 400

    def test_service_before_birth_rejected(self, client):
        resp = self.create(client, service_start="1930-01-01")
        assert resp.status_code == 400
        assert "service_start" in resp.json()["error"]

    def test_service_after_death_rejected(self, client):
        resp = self.create(client, service_end="2021-01-01")
        assert resp.status_code == 400
        assert "service_end" in resp.json()["error"]

    def test_service_ending_on_day_of_death_ok(self, client):
        resp = self.create(client, birth_date="1920-01-01", death_date="1944-06-06",
                           service_start="1942-01-01", service_end="1944-06-06")
        assert resp.status_code == 201

    def test_award_before_birth_rejected(self, client):
        resp = self.create(client, military_awards=[{"name": "Medal", "awarded_date": "1930-01-01"}])
        assert resp.status_code == 400
        assert "military_awards" in resp.json()["error"]

    def test_posthumous_award_ok(self, client):
        resp = self.create(client, military_awards=[{"name": "Medal", "awarded_date": "2021-01-01"}])
        assert resp.status_code == 201

    def test_update_checks_against_stored_dates(self, client):
        slug = self.create(client).json()["data"]["slug"]
        resp = client.patch(f"/api/v1/pages/{slug}/", {"service_start": "1930-01-01"}, format="json")
        assert resp.status_code == 400

    def test_legacy_odd_dates_do_not_block_unrelated_edit(self, client):
        slug = self.create(client).json()["data"]["slug"]
        MemorialPage.objects.filter(slug=slug).update(service_start=date(1930, 1, 1))
        resp = client.patch(f"/api/v1/pages/{slug}/", {"biography": BIO + " More."}, format="json")
        assert resp.status_code == 200


# --- Duplicate payments -----------------------------------------------------


@pytest.fixture
def stripe_on(settings):
    settings.STRIPE_SECRET_KEY = "sk_test_dummy"
    settings.STRIPE_PRICE_STANDARD = "price_std"
    settings.STRIPE_PRICE_PREMIUM = "price_prem"


@pytest.fixture
def fake_stripe(monkeypatch, stripe_on):
    state: dict = {"created": 0, "sessions": {}, "expired": [], "refunds": []}

    def create(**kwargs):
        state["created"] += 1
        sid = f"cs_{state['created']}"
        state["sessions"][sid] = "open"
        return {"id": sid, "url": f"https://checkout.test/{sid}"}

    def retrieve(sid, **kwargs):
        return {"id": sid, "status": state["sessions"].get(sid, "expired")}

    def expire(sid, **kwargs):
        state["expired"].append(sid)
        state["sessions"][sid] = "expired"
        return {"id": sid, "status": "expired"}

    def refund(**kwargs):
        state["refunds"].append(kwargs)
        return {"id": "re_1"}

    monkeypatch.setattr(stripe.checkout.Session, "create", create)
    monkeypatch.setattr(stripe.checkout.Session, "retrieve", retrieve)
    monkeypatch.setattr(stripe.checkout.Session, "expire", expire)
    monkeypatch.setattr(stripe.Refund, "create", refund)
    return state


def checkout(client, page):
    return client.post(f"/api/v1/pages/{page.slug}/checkout/", {"package": "standard"}, format="json")


def completed(sid: str, intent: str) -> dict:
    return {
        "type": "checkout.session.completed",
        "data": {"object": {"id": sid, "payment_status": "paid", "payment_intent": intent,
                            "amount_total": 9900}},
    }


@pytest.mark.django_db
class TestDuplicatePayments:
    def test_new_checkout_closes_the_previous_one(self, fake_stripe, owner, draft_page):
        client = auth(APIClient(), owner)
        assert checkout(client, draft_page).status_code == 200
        assert checkout(client, draft_page).status_code == 200
        assert fake_stripe["expired"] == ["cs_1"]
        statuses = dict(Payment.objects.values_list("stripe_session_id", "status"))
        assert statuses == {"cs_1": PaymentStatus.EXPIRED, "cs_2": PaymentStatus.PENDING}

    def test_completed_session_blocks_new_checkout(self, fake_stripe, owner, draft_page):
        client = auth(APIClient(), owner)
        checkout(client, draft_page)
        fake_stripe["sessions"]["cs_1"] = "complete"  # paid, webhook not here yet
        resp = checkout(client, draft_page)
        assert resp.status_code == 409
        assert resp.json()["code"] == "PAYMENT_IN_PROGRESS"
        assert fake_stripe["created"] == 1

    def test_stripe_down_while_closing_refuses_checkout(self, fake_stripe, monkeypatch, owner,
                                                        draft_page):
        client = auth(APIClient(), owner)
        checkout(client, draft_page)

        def down(*args, **kwargs):
            raise stripe.APIConnectionError("down")

        monkeypatch.setattr(stripe.checkout.Session, "retrieve", down)
        assert checkout(client, draft_page).status_code == 503
        assert fake_stripe["created"] == 1

    def test_second_paid_session_is_refunded_and_page_untouched(self, fake_stripe, owner,
                                                                draft_page):
        for sid, package in (("cs_a", "standard"), ("cs_b", "premium")):
            Payment.objects.create(page=draft_page, user=owner, package=package,
                                   amount_cents=9900, currency="usd", stripe_session_id=sid)
        handle_event(completed("cs_a", "pi_a"))
        handle_event(completed("cs_b", "pi_b"))

        page = MemorialPage.objects.get(pk=draft_page.pk)
        assert page.is_paid and page.package_type == "standard"
        assert page.state == PageState.MODERATION
        assert [r["payment_intent"] for r in fake_stripe["refunds"]] == ["pi_b"]
        assert Payment.objects.get(stripe_session_id="cs_b").status == PaymentStatus.REFUNDED
        assert Payment.objects.get(stripe_session_id="cs_a").status == PaymentStatus.PAID

    def test_refund_failure_is_logged_not_raised(self, fake_stripe, monkeypatch, owner,
                                                 draft_page, caplog):
        def broken(**kwargs):
            raise stripe.APIConnectionError("down")

        monkeypatch.setattr(stripe.Refund, "create", broken)
        for sid in ("cs_a", "cs_b"):
            Payment.objects.create(page=draft_page, user=owner, package="standard",
                                   amount_cents=9900, currency="usd", stripe_session_id=sid)
        handle_event(completed("cs_a", "pi_a"))
        handle_event(completed("cs_b", "pi_b"))
        assert Payment.objects.get(stripe_session_id="cs_b").status == PaymentStatus.PAID
        assert "refund it by hand" in caplog.text


@pytest.mark.django_db
def test_password_changed_in_admin_ends_sessions():
    register("owner@mail.com")
    tokens = session(obtain("owner@mail.com"))
    user = User.objects.get(email="owner@mail.com")
    user.set_password("Admin-set-pass1!")
    user.save()
    assert refresh(tokens["refresh"]).status_code == 401
    assert bearer(tokens["access"]).get("/api/v1/auth/me/").status_code == 401
