import asyncio
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from server import create_app
from site_checks import check_site, load_sites


class SiteChecks(unittest.IsolatedAsyncioTestCase):
    def test_configuration(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "sites.json"
            self.assertEqual(load_sites(path), {})
            sites = {"A": {"url": "https://a.test"}, "B": {"url": "https://b.test"}}
            path.write_text(json.dumps(sites))
            self.assertEqual(load_sites(path), sites)
            path.write_text('{"A":{"url":"file:///etc/hosts"}}')
            with self.assertRaises(ValueError):
                load_sites(path)

    async def test_demo_excludes_live_sites(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / "sites.json").write_text('{"Test":{"url":"https://example.test"}}')
            app = create_app(path / "demo", demo=True)
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="https://test",
                    headers={"X-Relay": "1"},
                ) as client,
            ):
                login = await client.post("/api/login", json={})
                self.assertEqual(login.json()["sites"], {})
                check = await client.post("/api/sitecheck", json={"name": "Test"})
                self.assertEqual(check.status_code, 400)
                signup = await client.post("/api/register", json={"name": "Test"})
                self.assertEqual(signup.status_code, 400)
                live = await client.post("/api/recorder", json={"op": "start", "url": "https://example.org"})
                self.assertEqual(live.status_code, 400)

    async def test_single_field(self):
        async def respond(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n"
                         b'<input autocomplete="one-time-code"><input id="other" readonly>')
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(respond, "127.0.0.1", 0) as server:
            url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
            self.assertIn("Passed", await check_site({"url": url}))
            self.assertIn("found 2", await check_site({"url": url, "selector": "input"}))
            self.assertIn("read-only", await check_site({"url": url, "selector": "#other"}))
