"""
Pluggable bill dispatch backends.

Select one with the BILL_DISPATCH_BACKEND environment variable:

* ``console``        – logs the message only (default; safe for development).
* ``webhook``        – POSTs JSON to BILL_WEBHOOK_URL. Point this at any
                       WhatsApp/SMS gateway you run (e.g. a self-hosted
                       WhatsApp Web gateway that can post into groups).
* ``whatsapp_cloud`` – Meta WhatsApp Cloud API (individual phone numbers only;
                       the Cloud API cannot post into ordinary WhatsApp groups).
"""
import logging
import re

from django.conf import settings

logger = logging.getLogger("billing")


class DispatchOutcome:
    SENT = "sent"
    LOGGED = "logged"
    FAILED = "failed"
    SKIPPED = "skipped"

    def __init__(self, status, detail=""):
        self.status = status
        self.detail = detail

    @property
    def ok(self):
        return self.status in (self.SENT, self.LOGGED)


def normalize_phone(phone):
    digits = re.sub(r"\D", "", phone or "")
    country = settings.BAKERY["DEFAULT_COUNTRY_CODE"]
    if len(digits) == 10:
        digits = country + digits
    elif len(digits) == 11 and digits.startswith("0"):
        digits = country + digits[1:]
    return digits


class BaseBackend:
    name = "base"

    def send(self, *, channel, recipient, message, bill):  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleBackend(BaseBackend):
    name = "console"

    def send(self, *, channel, recipient, message, bill):
        logger.info("[BILL %s] → %s (%s)\n%s", bill.bill_no, recipient, channel, message)
        return DispatchOutcome(DispatchOutcome.LOGGED, "No gateway configured – message written to the server log.")


class WebhookBackend(BaseBackend):
    name = "webhook"

    def send(self, *, channel, recipient, message, bill):
        import requests

        url = settings.BAKERY["BILL_WEBHOOK_URL"]
        if not url:
            return DispatchOutcome(DispatchOutcome.FAILED, "BILL_WEBHOOK_URL is not set.")
        headers = {"Content-Type": "application/json"}
        token = settings.BAKERY["BILL_WEBHOOK_TOKEN"]
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = {
            "type": "group" if channel == "whatsapp_group" else "phone",
            "to": recipient if channel == "whatsapp_group" else normalize_phone(recipient),
            "message": message,
            "bill_no": bill.bill_no,
            "shop": bill.shop.name,
            "date": bill.bill_date.isoformat(),
            "amount": str(bill.total_amount),
        }
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=20)
        except requests.RequestException as exc:
            return DispatchOutcome(DispatchOutcome.FAILED, f"Network error: {exc}")
        if 200 <= response.status_code < 300:
            return DispatchOutcome(DispatchOutcome.SENT, f"HTTP {response.status_code}")
        return DispatchOutcome(DispatchOutcome.FAILED, f"HTTP {response.status_code}: {response.text[:300]}")


class WhatsAppCloudBackend(BaseBackend):
    name = "whatsapp_cloud"

    def send(self, *, channel, recipient, message, bill):
        import requests

        if channel == "whatsapp_group":
            return DispatchOutcome(
                DispatchOutcome.SKIPPED,
                "WhatsApp Cloud API cannot post to groups – use the webhook backend or share manually.",
            )
        cfg = settings.BAKERY
        if not (cfg["WHATSAPP_CLOUD_TOKEN"] and cfg["WHATSAPP_CLOUD_PHONE_NUMBER_ID"]):
            return DispatchOutcome(DispatchOutcome.FAILED, "WhatsApp Cloud API credentials are not set.")
        url = (
            f"https://graph.facebook.com/{cfg['WHATSAPP_CLOUD_API_VERSION']}/"
            f"{cfg['WHATSAPP_CLOUD_PHONE_NUMBER_ID']}/messages"
        )
        payload = {
            "messaging_product": "whatsapp",
            "to": normalize_phone(recipient),
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }
        try:
            response = requests.post(
                url, json=payload, timeout=20, headers={"Authorization": f"Bearer {cfg['WHATSAPP_CLOUD_TOKEN']}"}
            )
        except requests.RequestException as exc:
            return DispatchOutcome(DispatchOutcome.FAILED, f"Network error: {exc}")
        if 200 <= response.status_code < 300:
            return DispatchOutcome(DispatchOutcome.SENT, response.text[:300])
        return DispatchOutcome(DispatchOutcome.FAILED, f"HTTP {response.status_code}: {response.text[:300]}")


BACKENDS = {cls.name: cls for cls in (ConsoleBackend, WebhookBackend, WhatsAppCloudBackend)}


def get_backend():
    name = settings.BAKERY.get("BILL_DISPATCH_BACKEND", "console")
    return BACKENDS.get(name, ConsoleBackend)()
