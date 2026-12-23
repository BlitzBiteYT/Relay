import asyncio
import os
import secrets
import smtplib
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import httpx

from registration import automatic_site, dashboard_site, find_code, validate_signup
from server import create_app
from store import Store

SIGNUP = dict(email="#email", password="#pass", submit="#signup", verify="#verify",
              success="#verified", sender="qa@example.test")


class Registration(unittest.IsolatedAsyncioTestCase):
    def test_config(self):
        validate_signup(SIGNUP)
        with self.assertRaises(ValueError):
            validate_signup({"submit": "#signup"})

    async def test_mail_filter(self):
        address = "run@relay.test"
        items = [
            {"From": {"Address": sender}, "To": [{"Address": to}], "ID": str(i)}
            for i, (sender, to) in enumerate([
                ("wrong@example.test", address),
                (SIGNUP["sender"], "other@relay.test"),
                (SIGNUP["sender"], address),
            ])
        ]

        def respond(request):
            if request.url.path == "/api/v1/search":
                return httpx.Response(200, json={"messages": items})
            self.assertEqual(request.url.path, "/api/v1/message/2")
            return httpx.Response(200, json={"Text": "123456 or 987654"})

        async with httpx.AsyncClient(base_url="http://test", transport=httpx.MockTransport(respond)) as client:
            with self.assertRaisesRegex(ValueError, "unambiguous"):
                await find_code(client, address, SIGNUP)

    async def test_reject_unsafe_urls(self):
        for url in ["http://example.org", "https://localhost", "https://127.0.0.1",
                    "https://user@private.test", "https://example.org/?token=secret"]:
            with self.assertRaises(ValueError):
                await dashboard_site(url, {})

    async def private_signup(self, site, quick=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "private"
            phrase = secrets.token_urlsafe()
            db = Store(root)
            db.unlock(phrase, True)
            db.data["smtp"] = dict(sender="qa@example.test", recipient="default@example.test",
                                   host="smtp.example.test", port=465, password="test-only")
            db.save()
            db.db.close()
            # Use the local HTTP fixture in place of the HTTPS-only operator config.
            with patch("server.load_sites", return_value={"QA": site}):
                app = create_app(root)
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="https://test",
                    headers={"X-Relay": "1"},
                ) as client,
            ):
                login = await client.post("/api/login", json={"password": phrase})
                self.assertEqual(login.json()["signupSites"], ["QA"])
                read_only = await client.post("/api/sitecheck", json={"name": "QA"})
                self.assertEqual(read_only.status_code, 400)
                if quick:
                    data = dict(url="https://example.test/signup", recipient="owner@example.test", field="Region")
                    with patch("server.dashboard_site", return_value=automatic_site(site["url"], "example.test")), patch("reports.smtplib.SMTP_SSL") as smtp:
                        bad = await client.post("/api/quickSignup", json=dict(data, recipient="a@b.test\nCc: bad"))
                        self.assertEqual(bad.status_code, 400)
                        result = await client.post("/api/quickSignup", json=data)
                        self.assertEqual(result.status_code, 200)
                        latest = result.json()["latestSignup"]
                        self.assertEqual(latest["delivery"], "Accepted by SMTP server")
                        msg = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
                        self.assertEqual(msg["To"], data["recipient"])
                        attachment, = msg.iter_attachments()
                        self.assertEqual(attachment.get_filename(), "relay-signup.txt")
                        body = attachment.get_content()
                        for line in ("Signup: Verified", "Copied result: Region: Europe", "Plan: Pro", "Region: Europe", "Renewal: Unavailable"):
                            self.assertIn(line, body)
                        self.assertNotIn("@relay.test", body)
                        self.assertNotIn("private text", body)
                        return latest["result"]
                result = await client.post("/api/register", json={"name": "QA"})
                self.assertEqual(result.status_code, 200)
                return result.json()["sites"]["QA"]["result"]

    @unittest.skipUnless(os.getenv("RELAY_TEST_MAILPIT"), "Requires a Mailpit binary")
    async def test_browser_smtp_and_verification(self):
        mp = await asyncio.create_subprocess_exec(
            os.environ["RELAY_TEST_MAILPIT"], "-q", "-l", "127.0.0.1:18025",
            "-s", "127.0.0.1:11025",
        )
        code = "0" + str(secrets.randbelow(100000)).zfill(5)
        accounts = {}

        def deliver(address):
            msg = EmailMessage()
            msg["To"] = address
            msg["From"] = SIGNUP["sender"]
            msg["Subject"] = "Verify"
            msg.set_content(f"Your code is {code}.")
            with smtplib.SMTP("127.0.0.1", 11025, timeout=3) as smtp:
                smtp.send_message(msg)

        async def respond(reader, writer):
            try:
                headers = (await reader.readuntil(b"\r\n\r\n")).decode().splitlines()
            except asyncio.IncompleteReadError:
                writer.close()
                return
            path = headers[0].split()[1]
            size = next((int(h.split(":")[1]) for h in headers if h.lower().startswith("content-length:")), 0)
            fields = parse_qs((await reader.readexactly(size)).decode())
            body = ""
            if path == "/":
                body = '<form action="/signup" method="post"><input name="email" id="email"><input id="pass" name="pass" type="password" required><button id="signup">Join</button></form>'
            if path == "/signup":
                address = fields["email"][0]
                accounts[address] = False
                await asyncio.to_thread(deliver, address)
                body = '<form action="/verify" method="post"><input name="code"><button id="verify">Verify</button></form>'
            if path == "/verify" and fields["code"] == [code]:
                accounts[next(iter(accounts))] = True
                body = '<h1 id="verified">Account active</h1><p>Plan: Pro</p><p>Region: Europe</p><p>Renewal: private text</p>'
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n" + body.encode())
            await writer.drain()
            writer.close()

        try:
            await asyncio.sleep(0.4)
            self.assertIsNone(mp.returncode)
            async with await asyncio.start_server(respond, "127.0.0.1", 0) as server:
                url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
                with patch("registration.MAILPIT", "http://127.0.0.1:18025"):
                    result = await self.private_signup({"url": url, "signup": SIGNUP})
                self.assertTrue(result.startswith("Verified"), result)
                self.assertEqual(list(accounts.values()), [True])
                self.assertIn(next(iter(accounts)), result)
                self.assertNotIn(code, result.split(" · ")[0])
                accounts.clear()
                with patch("registration.MAILPIT", "http://127.0.0.1:18025"):
                    await self.private_signup({"url": url, "signup": SIGNUP}, quick=True)
                self.assertEqual(list(accounts.values()), [True])
        finally:
            if mp.returncode is None:
                mp.terminate()
            await mp.wait()
