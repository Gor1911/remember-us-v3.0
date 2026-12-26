"""Sign-in: refresh cookie, second factor, lockout, password rules, admin rights."""
from __future__ import annotations

import io
import time
from datetime import timedelta

import pytest
from axes.models import AccessFailureLog, AccessLog
from django.core.management import CommandError, call_command
from django.test import Client
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.api.auth import REFRESH_COOKIE
from apps.audit.models import AuditLog
from apps.users.models import User, UserRole

from .conftest import auth, make_user

TOKEN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"


def sign_in(client, user, password="secret123", **extra):
    return client.post(TOKEN, {"email": user.email, "password": password, **extra}, format="json")


def code_for(device: TOTPDevice, steps: int = 0) -> str:
    totp = TOTP(device.bin_key)
    totp.time = time.time() + steps * 30
    return f"{totp.token():06d}"


@pytest.fixture
def device(admin_user) -> TOTPDevice:
    return TOTPDevice.objects.create(user=admin_user, name="phone", confirmed=True)


@pytest.fixture
def otp_required(settings):
    settings.ADMIN_OTP_REQUIRED = True


class TestRefreshCookie:
    def test_login_hides_the_refresh_token(self, api_client, owner, settings):
        settings.SESSION_COOKIE_SECURE = True
        response = sign_in(api_client, owner)
        assert set(response.json()) == {"access"}
        cookie = response.cookies[REFRESH_COOKIE]
        assert cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "Strict" and cookie["path"] == "/api/v1/auth/"

    def test_refresh_uses_the_cookie(self, api_client, owner):
        sign_in(api_client, owner)
        response = api_client.post(REFRESH)
        assert response.status_code == 200 and set(response.json()) == {"access"}
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        assert api_client.get(ME).status_code == 200

    def test_token_stored_by_the_old_site_moves_to_the_cookie(self, api_client, owner):
        old = sign_in(APIClient(), owner).cookies[REFRESH_COOKIE].value
        assert api_client.post(REFRESH, {"refresh": old}, format="json").status_code == 200
        assert api_client.post(REFRESH).status_code == 200

    def test_young_token_is_kept_and_old_one_replaced(self, api_client, owner, settings):
        first = sign_in(api_client, owner).cookies[REFRESH_COOKIE].value
        assert api_client.post(REFRESH).cookies[REFRESH_COOKIE].value == first
        settings.REFRESH_TOKEN_ROTATE_AFTER = timedelta(0)
        assert api_client.post(REFRESH).cookies[REFRESH_COOKIE].value != first
        assert APIClient().post(REFRESH, {"refresh": first}, format="json").status_code == 401

    def test_other_origin_is_refused(self, api_client, owner, settings):
        settings.CORS_ALLOW_ALL_ORIGINS = False
        settings.CORS_ALLOWED_ORIGINS = ["https://site.test"]
        sign_in(api_client, owner)
        assert api_client.post(REFRESH, HTTP_ORIGIN="https://evil.test").status_code == 403
        assert api_client.post(LOGOUT, HTTP_ORIGIN="https://evil.test").status_code == 403
        assert api_client.post(REFRESH, HTTP_ORIGIN="https://site.test").status_code == 200

    def test_logout_ends_the_session(self, api_client, owner):
        token = sign_in(api_client, owner).cookies[REFRESH_COOKIE].value
        assert api_client.post(LOGOUT).cookies[REFRESH_COOKIE].value == ""
        assert APIClient().post(REFRESH, {"refresh": token}, format="json").status_code == 401

    def test_no_token_and_dead_token(self, api_client, owner):
        assert api_client.post(REFRESH).status_code == 401
        sign_in(api_client, owner)
        owner.refresh_from_db()
        owner.revoke_tokens()
        response = api_client.post(REFRESH)
        assert response.status_code == 401 and response.cookies[REFRESH_COOKIE].value == ""


@pytest.mark.usefixtures("otp_required")
class TestSecondFactor:
    def test_owner_needs_no_code(self, api_client, owner):
        assert sign_in(api_client, owner).status_code == 200

    def test_admin_without_a_device_cannot_sign_in(self, api_client, admin_user):
        response = sign_in(api_client, admin_user)
        assert response.status_code == 403 and response.json()["code"] == "OTP_NOT_SET_UP"
        assert REFRESH_COOKIE not in response.cookies

    def test_admin_code(self, api_client, admin_user, device):
        assert sign_in(api_client, admin_user).json()["code"] == "OTP_REQUIRED"
        assert sign_in(api_client, admin_user, otp="000000").json()["code"] == "OTP_INVALID"
        TOTPDevice.objects.update(throttling_failure_count=0, throttling_failure_timestamp=None)
        code = code_for(device)
        response = sign_in(api_client, admin_user, otp=f"{code[:3]} {code[3:]}")
        assert response.status_code == 200
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        assert api_client.get("/api/v1/pages/moderation/").status_code == 200
        assert api_client.post(REFRESH).status_code == 200
        # The same code does not work twice.
        assert sign_in(APIClient(), admin_user, otp=code).json()["code"] == "OTP_INVALID"

    def test_wrong_password_does_not_reveal_the_code_step(self, api_client, admin_user, device):
        assert sign_in(api_client, admin_user, "nope").json()["code"] == "AUTHENTICATION_FAILED"

    def test_session_opened_without_a_code_stops_working(self, api_client, admin_user, settings):
        settings.ADMIN_OTP_REQUIRED = False
        access = sign_in(api_client, admin_user).json()["access"]
        settings.ADMIN_OTP_REQUIRED = True
        assert api_client.post(REFRESH).status_code == 401
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        assert api_client.get(ME).status_code == 401

    def test_django_admin(self, admin_user, device):
        client = Client()
        form = {"username": admin_user.email, "password": "secret123", "next": "/admin/"}
        assert b"otp_token" in client.post("/admin/login/", form).content  # password alone
        assert client.get("/admin/").status_code == 302
        client.post("/admin/login/", {**form, "otp_device": device.persistent_id, "otp_token": code_for(device)})
        assert client.get("/admin/").status_code == 200


class TestEnrollment:
    def run(self, monkeypatch, email, answer=None, **options):
        def reply(_prompt):
            return answer or code_for(TOTPDevice.objects.get(confirmed=False))

        monkeypatch.setattr("builtins.input", reply)
        out = io.StringIO()
        call_command("enroll_admin_totp", email, stdout=out, **options)
        return out.getvalue()

    def test_enroll_and_replace(self, monkeypatch, admin_user):
        assert "otpauth://totp/" in self.run(monkeypatch, admin_user.email)
        first = TOTPDevice.objects.get(user=admin_user, confirmed=True)
        with pytest.raises(CommandError, match="--replace"):
            self.run(monkeypatch, admin_user.email)
        self.run(monkeypatch, admin_user.email, replace=True)
        assert TOTPDevice.objects.get(user=admin_user).pk != first.pk

    def test_wrong_code_changes_nothing(self, monkeypatch, admin_user):
        with pytest.raises(CommandError, match="Wrong code"):
            self.run(monkeypatch, admin_user.email, answer="000000")
        assert not TOTPDevice.objects.exists()

    def test_only_for_administrators(self, monkeypatch, owner):
        with pytest.raises(CommandError):
            self.run(monkeypatch, owner.email)


class TestLockout:
    def test_pair_of_address_and_account(self, api_client, owner, other_owner, settings):
        settings.AXES_FAILURE_LIMIT = 3
        for email in (owner.email, owner.email.upper(), owner.email):
            api_client.post(TOKEN, {"email": email, "password": "bad"}, format="json")
        locked = sign_in(api_client, owner)
        assert locked.status_code == 429 and locked.json()["code"] == "RATE_LIMITED"
        assert sign_in(APIClient(REMOTE_ADDR="10.9.9.9"), owner).status_code == 200
        assert sign_in(api_client, other_owner).status_code == 200
        assert AccessFailureLog.objects.filter(username=owner.email).count() >= 3

    def test_admin_form_is_locked_too(self, admin_user, settings):
        settings.AXES_FAILURE_LIMIT = 3
        client = Client()
        form = {"username": admin_user.email, "password": "bad"}
        assert [client.post("/admin/login/", form).status_code for _ in range(3)][-1] == 429

    def test_success_resets_the_counter_and_is_logged(self, api_client, owner, settings):
        settings.AXES_FAILURE_LIMIT = 3
        for _ in range(2):
            sign_in(api_client, owner, "bad")
            sign_in(api_client, owner, "bad")
            assert sign_in(api_client, owner).status_code == 200
        assert AccessLog.objects.filter(username=owner.email).count() == 2


class TestPasswordRules:
    @pytest.mark.django_db
    @pytest.mark.parametrize("password", ["password123", "1234567890", "jane.smith1"])
    def test_weak_passwords_are_refused(self, api_client, password):
        body = {"email": "jane.smith1@test.com", "password": password, "accept_terms": True}
        response = api_client.post("/api/v1/auth/register/", body, format="json")
        assert response.status_code == 400 and "password" in response.json()["error"]


class TestAuditTrail:
    def test_edit_and_delete_are_recorded(self, api_client, owner, draft_page):
        client = auth(api_client, owner)
        url = f"/api/v1/pages/{draft_page.slug}/"
        client.patch(url, {"first_name": "New"}, format="json")
        client.delete(url)
        actions = AuditLog.objects.filter(target_id=str(draft_page.pk))
        assert set(actions.values_list("action", flat=True)) == {"page.update", "page.delete"}
        assert actions.get(action="page.update").metadata == {"fields": ["first_name"]}


class TestUserAdminRights:
    @pytest.fixture
    def staff_client(self, db):
        from django.contrib.auth.models import Permission

        staff = make_user("staff@test.com", UserRole.CURATOR, is_staff=True)
        staff.user_permissions.set(Permission.objects.filter(content_type__app_label="users"))
        client = Client()
        client.force_login(staff, backend="django.contrib.auth.backends.ModelBackend")
        client.staff = staff
        return client

    def test_staff_cannot_promote(self, staff_client, owner):
        page = staff_client.get(f"/admin/users/user/{owner.pk}/change/")
        assert page.status_code == 200
        for field in (b'name="role"', b'name="is_superuser"', b'name="is_staff"'):
            assert field not in page.content

    def test_staff_cannot_touch_admin_accounts(self, staff_client, admin_user):
        url = f"/admin/users/user/{admin_user.pk}"
        assert staff_client.post(f"{url}/password/", {"password1": "x", "password2": "x"}).status_code == 403
        assert staff_client.post(f"{url}/delete/", {"post": "yes"}).status_code == 403
        staff_client.post(f"{url}/change/", {"email": "taken@test.com"})
        assert User.objects.get(pk=admin_user.pk).email == admin_user.email


class TestEmailLog:
    def test_reset_link_is_not_logged(self, api_client, owner, settings, caplog):
        settings.EMAIL_BACKEND = "apps.notifications.backends.LogSubjectBackend"
        api_client.post("/api/v1/auth/password-reset/", {"email": owner.email})
        assert "Reset your" in caplog.text and "token=" not in caplog.text
