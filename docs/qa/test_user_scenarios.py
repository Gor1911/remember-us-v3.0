"""End-to-end API user scenarios for the two memorial types (civilian, military).

Each test asserts the DESIRED behaviour. A failing test = a weak point.
Run from backend/:  venv/Scripts/python -m pytest <this file> -c pytest.ini --no-cov -p no:cacheprovider
"""
from __future__ import annotations

import io
from datetime import date, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.pages.models import MemorialPage, PageState
from apps.payments.models import Payment
from apps.payments.services import _mark_paid
from apps.users.models import User, UserRole

BIO = "He loved the sea, his family and long walks along the shore."


@pytest.fixture(autouse=True)
def _media(tmp_path, settings):
    from django.core.cache import cache
    cache.clear()
    settings.MEDIA_ROOT = tmp_path


def png(name="p.png"):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def mp4(name="v.mp4"):
    return SimpleUploadedFile(name, b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64, content_type="video/mp4")


def register(client, email, password="Str0ng-pass!", **extra):
    payload = {"email": email, "password": password, "display_name": "Anna", "accept_terms": True}
    payload.update(extra)
    return client.post("/api/v1/auth/register/", payload, format="json")


def login(email, password="Str0ng-pass!"):
    c = APIClient()
    r = c.post("/api/v1/auth/token/", {"email": email, "password": password}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")
    c.refresh = r.json()["refresh"]
    return c


@pytest.fixture
def owner_client(db):
    assert register(APIClient(), "owner@x.com").status_code == 201
    return login("owner@x.com")


@pytest.fixture
def admin_client(db):
    User.objects.create_user(email="admin@x.com", password="Str0ng-pass!", role=UserRole.ADMIN, is_staff=True)
    return login("admin@x.com")


def pay(page_slug):
    page = MemorialPage.objects.get(slug=page_slug)
    p = Payment.objects.create(page=page, user=page.owner, package="standard", amount_cents=9900,
                               currency="usd", stripe_session_id=f"cs_{page_slug}")
    _mark_paid(p, {"payment_intent": "pi_1", "amount_total": 9900})


CIVIL = {"page_type": "civilian", "first_name": "John", "last_name": "Doe",
         "birth_date": "1940-03-01", "death_date": "2020-05-02", "biography": BIO,
         "timeline_entries": [{"year": 1965, "title": "Married Mary"}]}

MILITARY = {"page_type": "military", "first_name": "James", "last_name": "Miller",
            "birth_date": "1920-01-10", "death_date": "2001-07-04", "biography": BIO,
            "military_rank": "Sergeant", "military_branch": "U.S. Army",
            "service_start": "1942-01-01", "service_end": "1945-09-02",
            "military_awards": [{"name": "Bronze Star", "awarded_date": "1944-06-06"}],
            "timeline_entries": [{"year": 1944, "title": "Normandy"}]}


# ---------------------------------------------------------------- happy paths

@pytest.mark.parametrize("payload", [CIVIL, MILITARY], ids=["civilian", "military"])
def test_happy_path_full_lifecycle(payload, owner_client, admin_client):
    guest = APIClient()
    r = owner_client.post("/api/v1/pages/", payload, format="json")
    assert r.status_code == 201, r.content
    slug = r.json()["data"]["slug"]
    assert r.json()["data"]["state"] == "draft"

    # main photo + gallery
    assert owner_client.post(f"/api/v1/pages/{slug}/media/", {"file": png(), "is_primary_portrait": True}).status_code == 201
    assert owner_client.post(f"/api/v1/pages/{slug}/media/", {"file": png("g.png")}).status_code == 201

    # guest cannot see a draft
    assert guest.get(f"/api/v1/pages/{slug}/").status_code == 404
    # cannot submit without paying
    assert owner_client.post(f"/api/v1/pages/{slug}/submit/").status_code == 402
    pay(slug)
    assert MemorialPage.objects.get(slug=slug).state == PageState.MODERATION
    assert guest.get(f"/api/v1/pages/{slug}/").status_code == 404

    assert admin_client.post(f"/api/v1/pages/{slug}/approve/").status_code == 200
    g = guest.get(f"/api/v1/pages/{slug}/")
    assert g.status_code == 200
    assert g["X-Robots-Tag"].startswith("noindex")
    body = g.json()["data"]
    for private in ("is_paid", "qr_code", "hidden_reason", "package_type"):
        assert private not in body
    if payload["page_type"] == "military":
        assert body["military_awards"][0]["name"] == "Bronze Star"
        assert body["military_rank"] == "Sergeant"

    # owner edit -> moderation, guest keeps old approved version
    owner_client.patch(f"/api/v1/pages/{slug}/", {"first_name": "Johnny"}, format="json")
    assert MemorialPage.objects.get(slug=slug).state == PageState.MODERATION
    assert guest.get(f"/api/v1/pages/{slug}/").json()["data"]["first_name"] == payload["first_name"]

    # reject -> draft with note, guest still sees approved version, resubmit is free
    r = admin_client.post(f"/api/v1/pages/{slug}/reject/", {"note": "Typo"}, format="json")
    assert r.json()["data"]["state"] == "draft"
    assert guest.get(f"/api/v1/pages/{slug}/").status_code == 200
    assert owner_client.post(f"/api/v1/pages/{slug}/submit/").status_code == 200

    # QR
    r = owner_client.post(f"/api/v1/pages/{slug}/qr/generate/")
    assert r.status_code == 201
    token = r.json()["data"]["qr"]["qr_target_url"].rstrip("/").split("/")[-1]
    assert guest.get(f"/api/v1/qr/{token}/").json()["data"]["slug"] == slug
    owner_client.post(f"/api/v1/pages/{slug}/qr/disable/")
    assert guest.get(f"/api/v1/qr/{token}/").status_code == 404

    # delete
    assert owner_client.delete(f"/api/v1/pages/{slug}/").status_code == 204
    assert guest.get(f"/api/v1/pages/{slug}/").status_code == 404


# ---------------------------------------------------------------- registration / auth

def test_register_rejects_weak_password(db):
    r = register(APIClient(), "weak@x.com", password="12345678")
    assert r.status_code == 400, "weak/common/numeric password accepted at registration"


def test_register_requires_terms(db):
    r = APIClient().post("/api/v1/auth/register/", {"email": "a@x.com", "password": "Str0ng-pass!"}, format="json")
    assert r.status_code == 400


def test_register_duplicate_email_case_insensitive(db):
    register(APIClient(), "case@x.com")
    r = register(APIClient(), "CASE@x.com")
    assert r.status_code == 400, "same e-mail in other letter case creates a second account"


def test_refresh_token_revoked_after_password_reset(owner_client):
    """After password change an old refresh token must stop working."""
    user = User.objects.get(email="owner@x.com")
    user.set_password("An0ther-pass!")
    user.save()
    r = APIClient().post("/api/v1/auth/token/refresh/", {"refresh": owner_client.refresh}, format="json")
    assert r.status_code == 401, "old refresh token still valid after password change (30 days)"


def test_refresh_token_single_use(owner_client):
    c = APIClient()
    r1 = c.post("/api/v1/auth/token/refresh/", {"refresh": owner_client.refresh}, format="json")
    assert r1.status_code == 200
    r2 = c.post("/api/v1/auth/token/refresh/", {"refresh": owner_client.refresh}, format="json")
    assert r2.status_code == 401, "rotated refresh token reusable (blacklist app not installed)"


# ---------------------------------------------------------------- form validation (both types)

@pytest.mark.parametrize("payload", [CIVIL, MILITARY], ids=["civilian", "military"])
def test_death_before_birth_rejected(payload, owner_client):
    r = owner_client.post("/api/v1/pages/", {**payload, "death_date": "1900-01-01"}, format="json")
    assert r.status_code == 400


@pytest.mark.parametrize("payload", [CIVIL, MILITARY], ids=["civilian", "military"])
def test_future_dates_rejected(payload, owner_client):
    future = (date.today() + timedelta(days=400)).isoformat()
    r = owner_client.post("/api/v1/pages/", {**payload, "death_date": future}, format="json")
    assert r.status_code == 400, "death date in the future accepted"


@pytest.mark.parametrize("payload", [CIVIL, MILITARY], ids=["civilian", "military"])
def test_absurd_birth_year_rejected(payload, owner_client):
    r = owner_client.post("/api/v1/pages/", {**payload, "birth_date": "0005-01-01"}, format="json")
    assert r.status_code == 400, "birth year 5 AD accepted"


@pytest.mark.parametrize("payload", [CIVIL, MILITARY], ids=["civilian", "military"])
def test_short_biography_rejected(payload, owner_client):
    r = owner_client.post("/api/v1/pages/", {**payload, "biography": "   too short    "}, format="json")
    assert r.status_code == 400


def test_blank_name_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**CIVIL, "first_name": "   "}, format="json")
    assert r.status_code == 400


def test_military_service_before_birth_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**MILITARY, "service_start": "1910-01-01"}, format="json")
    assert r.status_code == 400, "service starts 10 years before birth"


def test_military_service_after_death_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**MILITARY, "service_end": "2010-01-01"}, format="json")
    assert r.status_code == 400, "service ends after death"


def test_military_service_end_before_start_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**MILITARY, "service_end": "1941-01-01"}, format="json")
    assert r.status_code == 400


def test_military_award_before_birth_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**MILITARY, "military_awards": [{"name": "X", "awarded_date": "1900-01-01"}]}, format="json")
    assert r.status_code == 400, "award dated before birth accepted"


def test_military_award_future_rejected(owner_client):
    future = (date.today() + timedelta(days=30)).isoformat()
    r = owner_client.post("/api/v1/pages/", {**MILITARY, "military_awards": [{"name": "X", "awarded_date": future}]}, format="json")
    assert r.status_code == 400


def test_military_too_many_awards_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**MILITARY, "military_awards": [{"name": f"A{i}"} for i in range(31)]}, format="json")
    assert r.status_code == 400


def test_civilian_page_does_not_store_military_data(owner_client):
    r = owner_client.post("/api/v1/pages/", {**CIVIL, "military_rank": "General", "military_awards": [{"name": "Medal"}]}, format="json")
    data = r.json()["data"]
    assert data["military_rank"] == "" and data["military_awards"] == [], "civilian page keeps military fields/awards"


def test_page_type_cannot_be_silently_ignored_on_update(owner_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    r = owner_client.patch(f"/api/v1/pages/{slug}/", {"page_type": "military"}, format="json")
    assert r.status_code == 400 or r.json()["data"]["page_type"] == "military", \
        "page_type change silently ignored (200 OK, type unchanged)"


def test_timeline_year_outside_life_rejected(owner_client):
    r = owner_client.post("/api/v1/pages/", {**CIVIL, "timeline_entries": [{"year": 2025, "title": "After death"}]}, format="json")
    assert r.status_code == 400, "timeline event 5 years after death accepted"


def test_name_xss_payload_stored_as_text(owner_client):
    r = owner_client.post("/api/v1/pages/", {**CIVIL, "first_name": "<img src=x onerror=alert(1)>"}, format="json")
    assert r.status_code in (201, 400)  # stored as text; React escapes on render


# ---------------------------------------------------------------- abuse / limits

def test_unpaid_user_cannot_create_unlimited_drafts(owner_client):
    codes = [owner_client.post("/api/v1/pages/", CIVIL, format="json").status_code for _ in range(25)]
    assert codes.count(201) < 25, "25 unpaid drafts created, no limit"


def test_gallery_photo_limit(owner_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    codes = [owner_client.post(f"/api/v1/pages/{slug}/media/", {"file": png(f"{i}.png")}).status_code for i in range(11)]
    assert codes[:10] == [201] * 10 and codes[10] == 400


def test_video_count_limited(owner_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    codes = [owner_client.post(f"/api/v1/pages/{slug}/media/", {"file": mp4(f"{i}.mp4")}).status_code for i in range(15)]
    assert codes.count(201) < 15, "15 videos (up to 200 MB each) accepted on an unpaid draft"


def test_unpaid_draft_cannot_upload_media(owner_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    r = owner_client.post(f"/api/v1/pages/{slug}/media/", {"file": mp4()})
    assert r.status_code != 201, "unpaid draft accepts 200 MB videos"


def test_fake_mp4_rejected(owner_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    bad = SimpleUploadedFile("evil.mp4", b"\x00\x00\x00\x18ftyp<html><script>alert(1)</script>" + b"A" * 50)
    r = owner_client.post(f"/api/v1/pages/{slug}/media/", {"file": bad})
    assert r.status_code == 400, "any bytes with 'ftyp' at offset 4 accepted as video"


# ---------------------------------------------------------------- access control

def test_other_owner_cannot_touch_page(owner_client, db):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    register(APIClient(), "intruder@x.com")
    intr = login("intruder@x.com")
    assert intr.get(f"/api/v1/pages/{slug}/").status_code == 404
    assert intr.patch(f"/api/v1/pages/{slug}/", {"first_name": "X"}, format="json").status_code in (403, 404)
    assert intr.post(f"/api/v1/pages/{slug}/media/", {"file": png()}).status_code in (403, 404)
    assert intr.delete(f"/api/v1/pages/{slug}/").status_code in (403, 404)
    assert intr.post(f"/api/v1/pages/{slug}/checkout/", {"package": "standard"}, format="json").status_code == 404
    assert intr.get(f"/api/v1/pages/{slug}/export/").status_code == 404


def test_owner_cannot_approve_own_page(owner_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    pay(slug)
    assert owner_client.post(f"/api/v1/pages/{slug}/approve/").status_code == 403


def test_deleted_paid_page_is_restorable_or_warned(owner_client, admin_client):
    """Paid + active page deleted by owner: no undo; QR on a headstone dies forever."""
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    pay(slug)
    admin_client.post(f"/api/v1/pages/{slug}/approve/")
    r = owner_client.delete(f"/api/v1/pages/{slug}/")
    assert r.status_code != 204, "a paid, live memorial is deleted with one DELETE, no confirmation/grace period"


def test_refund_unpublishes_page(owner_client, admin_client):
    from apps.payments.services import handle_event
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    pay(slug)
    admin_client.post(f"/api/v1/pages/{slug}/approve/")
    handle_event({"type": "charge.refunded", "data": {"object": {"payment_intent": "pi_1", "refunded": True}}})
    page = MemorialPage.objects.get(slug=slug)
    assert not page.is_paid, "refunded payment: page stays paid and live"


def test_owner_edit_during_review_is_visible_to_admin(owner_client, admin_client):
    """Owner may change content while admin reviews; admin approves something they never saw."""
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    pay(slug)
    r = owner_client.patch(f"/api/v1/pages/{slug}/", {"biography": "Totally different text written after payment."}, format="json")
    assert r.status_code in (400, 409), "content editable while page is in moderation"


def test_reject_note_type_checked(owner_client, admin_client):
    slug = owner_client.post("/api/v1/pages/", CIVIL, format="json").json()["data"]["slug"]
    pay(slug)
    r = admin_client.post(f"/api/v1/pages/{slug}/reject/", {"note": {"a": [1, 2]}}, format="json")
    assert r.status_code == 400, f"non-string note stored: {r.json()}"
