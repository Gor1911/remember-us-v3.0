"""Cookie-consent log: public anonymous endpoint, validation, throttling, admin is read-only."""
from __future__ import annotations

import uuid

import pytest
from django.contrib.admin.sites import site
from django.test import RequestFactory
from rest_framework.test import APIClient

from apps.consent.models import ConsentRecord
from apps.users.models import User, UserRole

URL = "/api/v1/consent/"


def body(**overrides: object) -> dict:
    """A valid request body."""
    data: dict = {
        "consent_id": str(uuid.uuid4()),
        "policy_version": "2026-12-20",
        "action": "custom",
        "categories": {"necessary": True, "functional": True, "analytics": False, "marketing": False},
    }
    data.update(overrides)
    return data


@pytest.fixture
def client() -> APIClient:
    # enforce_csrf_checks: proves the anonymous POST works without a CSRF token
    return APIClient(enforce_csrf_checks=True)


@pytest.mark.django_db
class TestConsentCreate:
    def test_anonymous_post_creates_record(self, client):
        data = body()
        response = client.post(URL, data, format="json", HTTP_USER_AGENT="Mozilla/5.0 test")
        assert response.status_code == 201
        assert response.data == {"success": True, "data": None}
        record = ConsentRecord.objects.get()
        assert str(record.consent_id) == data["consent_id"]
        assert record.policy_version == "2026-12-20"
        assert record.action == "custom"
        assert record.categories == data["categories"]
        assert record.user_agent == "Mozilla/5.0 test"

    def test_record_is_anonymous(self, client):
        client.post(URL, body(), format="json", REMOTE_ADDR="203.0.113.7")
        record = ConsentRecord.objects.get()
        field_names = {f.name for f in ConsentRecord._meta.fields}
        assert not {"user", "ip", "ip_address"} & field_names
        assert "203.0.113.7" not in str(record.__dict__)

    def test_ignores_an_authenticated_user(self, client):
        user = User.objects.create_user(email="o@test.com", password="secret123", role=UserRole.OWNER)
        client.force_authenticate(user)
        assert client.post(URL, body(), format="json").status_code == 201
        assert ConsentRecord.objects.count() == 1

    def test_necessary_is_forced_on_and_missing_categories_off(self, client):
        client.post(URL, body(categories={"necessary": False, "analytics": True}), format="json")
        assert ConsentRecord.objects.get().categories == {
            "necessary": True, "functional": False, "analytics": True, "marketing": False,
        }

    @pytest.mark.parametrize("overrides", [
        {"categories": {"necessary": True, "tracking": True}},
        {"categories": {}},
        {"consent_id": "not-a-uuid"},
        {"action": "maybe"},
        {"policy_version": "x" * 40},
        {"categories": {"functional": "yes please"}},
    ])
    def test_invalid_body_stores_nothing(self, client, overrides):
        response = client.post(URL, body(**overrides), format="json")
        assert response.status_code == 400
        assert response.data["success"] is False
        assert ConsentRecord.objects.count() == 0

    def test_withdraw_action_is_accepted(self, client):
        response = client.post(URL, body(action="withdraw", categories={"necessary": True}), format="json")
        assert response.status_code == 201
        assert ConsentRecord.objects.get().action == "withdraw"

    def test_only_post(self, client):
        assert client.get(URL).status_code == 405

    def test_throttled(self, client):
        for _ in range(30):
            assert client.post(URL, body(), format="json").status_code == 201
        response = client.post(URL, body(), format="json")
        assert response.status_code == 429
        assert response.data["code"] == "RATE_LIMITED"


@pytest.mark.django_db
def test_admin_is_read_only():
    admin = site._registry[ConsentRecord]
    request = RequestFactory().get("/admin/")
    request.user = User.objects.create_superuser(email="a@test.com", password="secret123")
    assert not admin.has_add_permission(request)
    assert not admin.has_change_permission(request)
    assert not admin.has_delete_permission(request)
