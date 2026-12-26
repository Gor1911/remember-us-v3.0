"""Which action sends which email, to whom, and what must never be in it."""
from __future__ import annotations

import re

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.api.tests.conftest import auth
from apps.notifications import services
from apps.notifications.services import queue_email
from apps.notifications.tasks import send_email
from apps.pages.models import MemorialPage


def act(user, page, action, **data):
    if action == "approve":
        data["version"] = MemorialPage.objects.get(pk=page.pk).content_version
    return auth(APIClient(), user).post(f"/api/v1/pages/{page.slug}/{action}/", data, format="json")


def html_of(message) -> str:
    return message.alternatives[0][0]


def test_first_approval_then_edit_approval(owner, admin_user, draft_page):
    draft_page.submit_for_moderation()
    assert act(admin_user, draft_page, "approve").status_code == 200
    draft_page.refresh_from_db()
    draft_page.register_edit(by_admin=False)
    assert act(admin_user, draft_page, "approve").status_code == 200
    assert [m.subject for m in mail.outbox] == [
        "Your memorial is approved", "Your changes are live",
    ]
    assert all(m.to == ["owner@test.com"] for m in mail.outbox)


def test_reject_does_not_leak_note_or_link(admin_user, draft_page):
    draft_page.submit_for_moderation()
    act(admin_user, draft_page, "reject", note="Private remark about the family")
    (message,) = mail.outbox
    assert message.subject == "Your memorial needs a few changes"
    for body in (message.body, html_of(message)):
        assert "note in your dashboard" in body and "/dashboard" in body
        assert "Private remark" not in body and draft_page.slug not in body
        assert "nothing more to pay" not in body  # unpaid page


def test_failed_action_and_owner_send_nothing(owner, admin_user, draft_page):
    assert act(admin_user, draft_page, "approve").status_code == 400  # still a draft
    assert act(owner, draft_page, "approve").status_code == 403
    assert mail.outbox == []


def test_portrait_ready_once(admin_user, active_page):
    for _ in range(2):  # the second upload replaces the video
        video = SimpleUploadedFile(
            "p.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64, content_type="video/mp4"
        )
        resp = auth(APIClient(), admin_user).post(
            f"/api/v1/pages/{active_page.slug}/living-portrait/", {"file": video}
        )
        assert resp.status_code == 200, resp.content
    assert [m.subject for m in mail.outbox] == ["Your Living Portrait is ready"]


def test_stale_email_is_skipped(owner, draft_page, active_page):
    queue_email("page_approved", draft_page.pk)  # not active (any more)
    active_page.hide("complaint")
    queue_email("page_approved", active_page.pk)
    assert mail.outbox == []


def test_html_is_escaped(active_page):
    active_page.first_name = "<b>Jane</b>"
    active_page.save()
    queue_email("page_approved", active_page.pk)
    assert "<b>Jane" not in html_of(mail.outbox[0]) and "&lt;b&gt;Jane" in html_of(mail.outbox[0])


def test_reset_token_is_not_sent_to_the_broker(owner, monkeypatch):
    calls = []
    monkeypatch.setattr(send_email, "delay", lambda *args: calls.append(args))
    APIClient().post("/api/v1/auth/password-reset/", {"email": owner.email})
    assert calls == [("password_reset", str(owner.pk))]


def test_broker_down_does_not_break_the_request(admin_user, draft_page, monkeypatch, caplog):
    def boom(*args):
        raise ConnectionError("redis down")

    monkeypatch.setattr(services.send_email, "delay", boom)
    draft_page.submit_for_moderation()
    assert act(admin_user, draft_page, "approve").status_code == 200
    assert "could not be queued" in caplog.text


def test_mail_server_error_is_retried(active_page, monkeypatch):
    from django.core.mail.backends.locmem import EmailBackend

    original, attempts = EmailBackend.send_messages, []

    def flaky(self, messages):
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionRefusedError("SMTP down")
        return original(self, messages)

    monkeypatch.setattr(EmailBackend, "send_messages", flaky)
    queue_email("page_approved", active_page.pk)
    assert len(attempts) == 3 and len(mail.outbox) == 1


def test_reset_link_is_the_same_in_text_and_html(owner):
    queue_email("password_reset", owner.pk)
    link = re.search(r"https?://\S+", mail.outbox[0].body).group(0)
    assert link.replace("&", "&amp;") in html_of(mail.outbox[0])


@pytest.mark.parametrize("closed", [{"is_active": False}, {"is_deleted": True}])
def test_closed_account_gets_no_email(owner, active_page, closed):
    type(owner).objects.filter(pk=owner.pk).update(**closed)
    queue_email("page_approved", active_page.pk)
    assert mail.outbox == []


def test_html_shows_the_logo_next_to_the_name(owner, settings):
    settings.FRONTEND_URL = "https://app.example.com/"
    queue_email("password_reset", owner.pk)
    html = html_of(mail.outbox[0])
    assert 'src="https://app.example.com/images/brand/emblem-email.png"' in html
    assert ">Empire of Legacy</td>" in html  # still there when the client blocks images
