"""Set up an authenticator app for an administrator (run on the server)."""
from __future__ import annotations

from typing import Any

import qrcode
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.users.models import User


class Command(BaseCommand):
    help = "Show a QR code for an authenticator app and turn on codes for this administrator."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email")
        parser.add_argument("--replace", action="store_true", help="Replace the current device")

    def handle(self, *args: Any, **options: Any) -> None:
        """Create a device, and keep it only once a code from the app has been accepted."""
        try:
            user = User.objects.get_by_natural_key(options["email"])
        except User.DoesNotExist:
            raise CommandError("No account with this email.") from None
        if not (user.is_admin or user.is_staff):
            raise CommandError("This account is not an administrator.")
        current = TOTPDevice.objects.filter(user=user, confirmed=True)
        if current.exists() and not options["replace"]:
            raise CommandError("This account already has a device. Add --replace to change it.")

        TOTPDevice.objects.filter(user=user, confirmed=False).delete()
        device = TOTPDevice.objects.create(user=user, name="Authenticator", confirmed=False)
        code = qrcode.QRCode(border=2)
        code.add_data(device.config_url)
        code.print_ascii(out=self.stdout, invert=True)
        self.stdout.write(f"Or enter this address by hand: {device.config_url}\n")
        if not device.verify_token(input("Code from the app: ").strip()):
            device.delete()
            raise CommandError("Wrong code, nothing was changed. Run the command again.")
        current.exclude(pk=device.pk).delete()
        device.confirmed = True
        device.save(update_fields=["confirmed"])
        user.revoke_tokens()  # sessions opened without a code end now
        self.stdout.write(self.style.SUCCESS("Done. This account now signs in with a code."))
