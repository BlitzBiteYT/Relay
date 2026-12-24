import json
import unittest
from unittest.mock import Mock, patch

import httpx

from services import Providers


class MailboxTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = Mock(data={"mail": None})
        self.provider = Providers(self.store)
        self.provider.listen = Mock()
        self.responses = {}
        self.paths = []

        def respond(req):
            self.assertEqual(str(req.url.copy_with(path="/", query=None)), getattr(self, "expected", "https://api.mail.tm") + "/")
            if req.url.host == "dns.google":
                self.assertEqual(dict(req.url.params), {"name":"_relay-recorder.stage.example", "type":"TXT"})
            self.paths.append(req.url.path)
            status, data = self.responses[req.url.path]
            if callable(data):
                data = data(json.loads(req.content))
            return httpx.Response(status, json=data)

        client = httpx.AsyncClient
        self.enterContext(patch("services.httpx.AsyncClient", side_effect=lambda **kw:
                                client(transport=httpx.MockTransport(respond), **kw)))

    async def test_no_domains(self):
        self.responses["/domains"] = 200, {"hydra:member": []}
        with self.assertRaisesRegex(ValueError, "no public domains"):
            await self.provider.mailbox("fixture-only-password")
        self.assertEqual(self.paths, ["/domains"])
        self.store.save.assert_not_called()

    async def test_existing(self):
        address = "fixture@example.test"
        self.responses["/token"] = 200, {"token":"test"}
        self.responses["/me"] = 200, {"address":address, "used":10}
        await self.provider.connect_mailbox(address, "fixture")
        self.assertEqual(self.paths, ["/token", "/me"])
        self.assertEqual(self.store.data["mail"]["used"], 10)
        self.provider.listen.assert_called_once()

    async def test_rejected(self):
        self.responses["/token"] = 401, {}
        with self.assertRaisesRegex(ValueError, "Check the Mail.tm"):
            await self.provider.connect_mailbox("fixture@example.test", "fixture")
        self.assertIsNone(self.store.data["mail"])
        self.store.save.assert_not_called()

    async def test_provider_routing(self):
        from services import MAIL_APIS, read_inbox
        for provider in ("DuckMail", "Mail.gw"):
            self.store.data["mail"] = None
            self.paths.clear()
            domain = {"domain": "mail.example.test"}
            domain["isVerified" if provider == "DuckMail" else "isActive"] = True
            self.responses = {
                "/domains": (200, {"hydra:member": [dict(domain, isPrivate=True, domain="private.test"), domain]}),
                "/accounts": (201, lambda body: {"address": body["address"]}),
                "/token": (200, {"token":"test"}),
                "/me": (200, {"address":"hello@mail.example.test"}),
                "/messages": (200, {"hydra:member":[]}),
            }
            self.expected = MAIL_APIS[provider]
            await self.provider.mailbox("fixture-only-password", provider)
            mail = self.store.data["mail"]
            self.assertEqual(mail["provider"], provider)
            self.assertTrue(mail["address"].endswith("@mail.example.test"))
            self.assertEqual(await read_inbox(mail), {"messages":[]})
            self.store.data["mail"] = None
            await self.provider.connect_mailbox("hello@mail.example.test", "fixture", provider)
            self.assertEqual(self.paths, ["/domains","/accounts","/token","/messages","/token","/me"])

    async def test_duckmail_per_run(self):
        from unittest.mock import AsyncMock
        from controls import Controls

        self.expected = "https://api.duckmail.sbs"
        self.responses = {
            "/domains": (200, {"hydra:member": [
                {"domain": "inactive.test", "isActive": False},
                {"domain": "unverified.test", "isActive": True, "isVerified": False},
                {"domain": "private.test", "isPrivate": True},
                {"domain": "first.test"}, {"domain": "second.test", "isVerified": True},
            ]}),
            "/accounts": (201, lambda body: {"address": body["address"]}),
        }
        page = Mock(url="https://fixture.example/signup")
        handle = Mock(dispose=AsyncMock())
        fill = handle.as_element.return_value.fill = AsyncMock()
        page.evaluate_handle = AsyncMock(return_value=handle)
        runs = []
        with patch("controls.duckmail_permission", return_value=True), \
                patch("services.secrets.choice", side_effect=lambda domains: domains[-1]) as choose:
            for _ in range(2):
                controls = Controls(page, {})
                controls.scan = AsyncMock(return_value={key: (key, {"email": True}) for key in ("a", "b")})
                for key in ("a", "b"):
                    await controls.apply(dict(id=key, action="freshDuck", url=page.url))
                choose.assert_called_with(["first.test", "second.test"])
                runs.append(controls.run_mail)
                address = controls.run_mail["address"]
                self.assertTrue(address.endswith("@second.test"))
                self.assertEqual([c.args[0] for c in fill.await_args_list], [address, address])
                fill.reset_mock()
        self.assertEqual(self.paths, ["/domains", "/accounts"] * 2)
        self.assertNotEqual(runs[0]["address"], runs[1]["address"])
        self.assertNotEqual(runs[0]["password"], runs[1]["password"])

    async def test_duckmail_rejects_unconfirmed_accounts(self):
        self.expected = "https://api.duckmail.sbs"
        self.responses["/domains"] = 200, [{"domain": "mail.test"}]
        for status, body, message in [(201, {}, "confirm"), (201, {"address": "other@mail.test"}, "confirm"),
                                      (429, {}, "rate limit")]:
            self.responses["/accounts"] = status, body
            with self.assertRaisesRegex(ValueError, message):
                await self.provider.mailbox("fixture-only-password", "DuckMail")
            self.assertIsNone(self.store.data["mail"])
        self.store.save.assert_not_called()

    async def test_unknown_provider(self):
        with self.assertRaisesRegex(ValueError, "Unknown inbox provider"):
            await self.provider.mailbox("fixture-only-password", "https://example.test")
        self.assertEqual(self.paths, [])

    async def test_fresh_inbox_requires_opt_in(self):
        from unittest.mock import AsyncMock
        from controls import Controls, InboxError
        page = Mock(url="https://fixture.example/signup")
        element = Mock(dispose=AsyncMock())
        page.evaluate_handle = AsyncMock(return_value=element)
        controls = Controls(page, {})
        controls.scan = AsyncMock(return_value={"x": ("key", {"email": True})})
        with patch("controls.duckmail_permission", return_value=False), patch("controls.create_mailbox") as create:
            with self.assertRaises(InboxError):
                await controls.apply(dict(id="x", action="freshDuck", url=page.url))
            create.assert_not_called()

    @patch("controls.site_permission", return_value=False)
    async def test_duckmail_dns(self, marker):
        from controls import duckmail_permission
        record = dict(name="_relay-recorder.stage.example.", type=16, data='"relay-duckmail=allow"')
        url = "https://stage.example/signup"
        self.expected = "https://dns.google"
        for status, row, expected in [
            (0, record, True), (3, record, False),
            (0, dict(record, name="_relay-recorder.example."), False),
            (0, dict(record, type=5), False),
            (0, dict(record, data="relay-duckmail=allow-extra"), False),
        ]:
            self.responses["/resolve"] = 200, dict(Status=status, Answer=[row])
            self.assertEqual(await duckmail_permission(url), expected)
        self.responses["/resolve"] = 503, {}
        self.assertFalse(await duckmail_permission(url))
        self.assertFalse(await duckmail_permission("http://stage.example/"))


class DuckCodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_delayed_message(self):
        from services import wait_duckmail_code
        mail = {"address": "run@example.test"}
        row = dict(id="1", sender="verify@site.test", subject="012345 is your verification code")
        unrelated = dict(row, sender="verify@other.site.test")
        with patch("services.read_inbox", side_effect=[
                {"messages": [unrelated]}, {"messages": [unrelated, row]},
                {"text": "Your verification code is 012345. Expires in 10 minutes."}]) as read, \
                patch("services.asyncio.sleep") as sleep:
            self.assertEqual(await wait_duckmail_code(mail, "site.test"), "012345")
            sleep.assert_awaited_once()
            read.assert_awaited_with(mail, "1")

    async def test_ambiguous_or_unavailable(self):
        from services import wait_duckmail_code
        row = dict(id="1", sender="verify@site.test", subject="Verification code")
        for replies in ([{"messages": [row, row]}], [ValueError("offline")],
                        [{"messages": [row]}, {"text": "Code: 123456 or code: 876543"}],
                        [{"messages": [row]}, {"text": "Invoice 123456"}]):
            with patch("services.read_inbox", side_effect=replies):
                self.assertIsNone(await wait_duckmail_code({}, "site.test"))

    async def test_inbox_scope_and_stop(self):
        from touchloop import Touchloop
        recorder = Touchloop()
        mail = {"address": "run@example.test"}
        recorder.controls = Mock(run_mail=mail, current_mail={"address": "connected@example.test"})
        event = dict(action="duckCode", url="https://site.test/")
        with patch("touchloop.wait_duckmail_code") as lookup:
            recorder.pause_for_code(event)
            lookup.assert_not_called()
            recorder.controls.current_mail = mail
            recorder.pause_for_code(event)
            task = recorder.code_lookup
            await recorder.close()
            self.assertTrue(task.cancelled())
            lookup.assert_called_once_with(mail, "site.test")

    async def test_manual_challenge_prevents_stale_code_reuse(self):
        from touchloop import Touchloop
        recorder = Touchloop()
        mail = {"address": "run@example.test"}
        recorder.controls = Mock(run_mail=mail, current_mail=mail)
        with patch("touchloop.wait_duckmail_code") as lookup:
            recorder.pause_for_code(dict(action="promptCode", url="https://site.test/"))
            recorder.pause_for_code(dict(action="duckCode", url="https://site.test/"))
            lookup.assert_not_called()
            self.assertEqual(recorder.mode, "code")
