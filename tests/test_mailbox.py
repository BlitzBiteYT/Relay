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
            self.paths.append(req.url.path)
            status, data = self.responses[req.url.path]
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
