"""Copy a single structured test result to an owner-configured email report."""

import asyncio
import getpass
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate

# No free-form text, credentials, browser content, raw account IDs or inbox data.
REPORT_FIELDS = {
    "Status": ("Active",),
    "Plan": ("Pro", "Studio"),
    "Renewal": ("Monthly",),
    "Notifications": ("1 unread", "2 unread"),
    "Alert": ("None",),
    "Region": ("Europe", "Americas", "Asia Pacific"),
}


def configure(db):
    host = input("SMTP hostname (e.g. smtp.gmail.com): ").strip()
    port = input("SMTP port (465 for TLS or 587 for STARTTLS) [465]: ").strip() or "465"
    sender = input("Your SMTP login email: ").strip()
    recipient = input("Your notification email [same as login]: ").strip() or sender
    if port not in ("465", "587") or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        raise SystemExit("Invalid server or port.")
    for address in (sender, recipient):
        if not valid_recipient(address):
            raise SystemExit("Enter one email address per prompt.")
    password = getpass.getpass("SMTP app password: ")
    if not password:
        raise SystemExit("An app password is required.")
    db.data["smtp"] = dict(
        host=host, port=int(port), sender=sender, recipient=recipient, password=password
    )
    db.save()
    print("Saved to the private vault. No email was sent.")


def valid_recipient(address):
    return isinstance(address, str) and len(address) <= 254 and bool(
        re.fullmatch(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", address, re.ASCII)
    )


def copied_result(field, value):
    return f"{field}: {value}"


def deliver(config, body, message_id, *, signup=False, recorder=False):
    message = EmailMessage()
    message["From"] = config["sender"]
    message["To"] = config["recipient"]
    message["Subject"] = "Relay · signup report" if signup else "Relay · synthetic account check"
    if recorder:
        message.replace_header("Subject", "Relay · copied result")
    message["Message-ID"] = "<" + message_id + "@relay.invalid>"
    message["Date"] = formatdate(localtime=False)
    message.set_content("Your reviewed text is attached." if recorder else body)
    filename = "relay-signup.txt" if signup else "relay-result.txt"
    message.add_attachment(body, subtype="plain", filename=filename)
    tls = ssl.create_default_context()
    addr = config["host"], config["port"]
    with (
        smtplib.SMTP_SSL(*addr, timeout=15, context=tls)
        if config["port"] == 465
        else smtplib.SMTP(*addr, timeout=15)
    ) as client:
        if config["port"] == 587:
            client.starttls(context=tls)
        client.login(config["sender"], config["password"])
        client.send_message(message)


async def report(store, run, field, demo):
    if run.get("report"):
        # Delivery may have succeeded just before interruption. Never silently resend.
        if run["report"]["state"] == "Sending":
            run["report"]["state"] = "Delivery unconfirmed"
        return
    value = run["result"].get(field)
    if field not in REPORT_FIELDS or value not in REPORT_FIELDS[field]:
        raise ValueError("Select an available test result in Collect on completion.")
    body = (
        f"{run['flow']['site'].title()} test signup · run {run['number']} of {run['total']}\n"
        + copied_result(field, value)
    )
    status = run["report"] = {
        "body": body,
        "state": "Preview only" if demo else "Sending",
    }
    store.save()
    if demo:
        return
    try:
        await asyncio.to_thread(deliver, store.data["smtp"], body, run["id"])
    except asyncio.CancelledError:
        # The server might have already accepted a message in the worker thread.
        status["state"] = "Delivery unconfirmed"
        store.save()
        raise
    except Exception:
        status["state"] = "Delivery unconfirmed"
    else:
        status["state"] = "Accepted by SMTP server"
    store.save()
