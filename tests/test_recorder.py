import asyncio
import secrets
import shutil
import socket
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import httpx
import uvicorn
from playwright.async_api import async_playwright

from recorder import Recorder, site_permission
from server import create_app
from store import Store


class PrivateRecorder(unittest.IsolatedAsyncioTestCase):
    async def test_site_file(self):
        marker = (Path(__file__).resolve().parents[1] / "static/relay-recorder.txt").read_bytes()
        cases = [(200, marker, True), (302, marker, False), (404, marker, False),
                 (200, b"<html>relay-recorder: allow</html>", False),
                 (200, marker + b" " * 128, False)]
        for status, body, expected in cases:
            def fetch(request):
                self.assertEqual(str(request.url), "https://stage.example/.well-known/relay-recorder.txt")
                return httpx.Response(status, content=body, headers={"location": "https://other.example"})
            client = httpx.AsyncClient(transport=httpx.MockTransport(fetch))
            with patch("recorder.httpx.AsyncClient", return_value=client):
                self.assertEqual(await site_permission("https://stage.example/start"), expected)

    async def test_generated_values_are_session_only(self):
        recorder = Recorder()
        recordings = []
        html = '<input id="identifier"><input autocomplete="one-time-code">'
        with patch("recorder.site_permission", return_value=False), patch("recorder.dashboard_site"), patch("registration.find_code", return_value="012345"):
            # No external requests. Intercept the test page in Chromium.
            async def fixture(page, url, **kwargs):
                await page.route("**/*", lambda route: route.fulfill(
                    content_type="text/html", body=html
                ))

            with patch("recorder.restrict_page", fixture):
                try:
                    await recorder.start("https://example.test/signup")
                    first = recorder.email
                    for kind in ("fill", "code"):
                        frame = await recorder.frame()
                        key = next(x["id"] for x in frame["boxes"] if x["kind"] == kind)
                        await recorder.command("tap", dict(
                            session=recorder.session, key=key, role="email", value=""
                        ), recordings)
                    self.assertEqual(await recorder.page.locator("#identifier").input_value(), first)
                    await recorder.command("save", dict(session=recorder.session, name="QA"), recordings)
                    self.assertNotIn(first, str(recordings))
                    self.assertNotIn("012345", str(recordings))
                    await recorder.command("replay", {"key": recordings[0]["id"]}, recordings)
                    self.assertNotEqual(first, recorder.email)
                    self.assertEqual(recorder.status, "Replay finished")
                    self.assertEqual(await recorder.page.locator("[autocomplete]").input_value(), "012345")
                finally:
                    await recorder.close()

    async def test_mobile_save_replay(self):
        await self.mobile_save_replay(False)

    async def test_opted_in_preview(self):
        async def asset(request, **kwargs):
            self.assertEqual(request.url.host, "cdn.example")
            self.assertNotIn("cookie", request.headers)
            return httpx.Response(200, headers={"content-type": "application/javascript"},
                                  text="document.body.hidden = false;")

        with patch("site_preview.dashboard_site"), patch("httpx.AsyncClient.send", side_effect=asset) as fetch:
            await self.mobile_save_replay(True)
            self.assertGreaterEqual(fetch.await_count, 2)

    async def test_no_header_recording(self):
        async def asset(request, **kwargs):
            return httpx.Response(200, headers={"content-type": "application/javascript"},
                                  text="document.body.hidden = false;")

        with patch("site_preview.dashboard_site"), patch("httpx.AsyncClient.send", side_effect=asset), patch("recorder.site_permission", return_value=True) as enabled:
            await self.mobile_save_replay(True, header_enabled=False)
            self.assertEqual(enabled.await_count, 2)

    async def mobile_save_replay(self, interactive, header_enabled=True):
        async def site(reader, writer):
            try:
                request = await reader.readuntil(b"\r\n\r\n")
                if request.startswith(b"GET /next"):
                    body = b'<button>Done</button>'
                else:
                    body = (b'<label>Team<input name="team"></label>'
                            b'<input type="password" placeholder="Password">'
                            b'<a href="/next">Continue</a>')
                header = b""
                if interactive:
                    if header_enabled:
                        header = b"X-Relay-Recorder: allow\r\n"
                    body = b'<body hidden><script src="https://cdn.example/app.js"></script>' + body
                writer.write(b"HTTP/1.1 200 OK\r\n" + header + b"Content-Type: text/html\r\nConnection: close\r\n\r\n" + body)
                await writer.drain()
            except asyncio.IncompleteReadError:
                pass
            finally:
                writer.close()

        async with await asyncio.start_server(site, "127.0.0.1", 0) as fixture:
            target = f"http://127.0.0.1:{fixture.sockets[0].getsockname()[1]}/"
            with tempfile.TemporaryDirectory() as root, socket.socket() as sock:
                phrase = secrets.token_hex(20)
                db = Store(root)
                db.unlock(phrase, True)
                db.db.close()
                sock.bind(("127.0.0.1", 0))
                address = f"http://127.0.0.1:{sock.getsockname()[1]}/#studio"
                app = create_app(root)
                server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
                task = asyncio.create_task(server.serve(sockets=[sock]))
                try:
                    while not server.started:
                        await asyncio.sleep(0.05)
                    async with async_playwright() as pw:
                        browser = await pw.chromium.launch(
                            executable_path=shutil.which("chromium"), chromium_sandbox=True
                        )
                        page = await browser.new_page(viewport={"width": 390, "height": 844})
                        page.set_default_timeout(10000)
                        errors = []
                        page.on("pageerror", lambda e: errors.append(e.message))
                        page.on("dialog", lambda dialog: dialog.accept())
                        await page.goto(address)
                        await page.fill("[name=password]", phrase)
                        await page.click("#login button")

                        async def click(action):
                            await page.click(f'[data-a="{action}"]')

                        await click("recOpen")
                        await page.fill("#recURL", target)
                        await click("recStart")
                        await page.locator("#err").get_by_text("HTTPS", exact=False).wait_for()
                        # Only the local fixture bypasses public HTTPS validation.
                        with patch("recorder.dashboard_site"):
                            await page.press("#recURL", "Enter")
                            if interactive:
                                await page.wait_for_selector('.livePreview [title="Team"]')
                                await click("recPreview")
                                await page.wait_for_selector('.livePreview [title="Team"]')
                                await click("recLiveZoom")
                                await page.wait_for_selector(".livePreview.magnified")
                            await page.click('[title="Team"]')
                            await page.fill("#recValue", "QA")
                            if interactive:
                                await page.press("#recValue", "Enter")
                            else:
                                await click("recFill")
                            await page.get_by_text("1. fill", exact=False).wait_for()
                            await page.click('[title="Password"]')
                            await click("recFill")
                            await page.get_by_text("2. password", exact=False).wait_for()
                            await page.click('[title="Continue"]')
                            await page.wait_for_selector('[title="Done"]')
                            if not interactive:
                                rendered = await page.locator("#siteView img").get_attribute("src")
                                image = rendered.split(",", 1)[1]
                                black = await page.evaluate("""() => {
                                  const c = document.createElement('canvas');
                                  c.getContext('2d').fillRect(0, 0, c.width, c.height);
                                  return c.toDataURL('image/jpeg').split(',')[1]
                                }""")
                                with (
                                    patch.object(Recorder, "frame", return_value=dict(image=black, boxes=[])) as frame,
                                    patch("recorder.preview", return_value=dict(image=image)) as preview,
                                ):
                                    await click("recRefresh")
                                    await page.get_by_text("Read-only preview", exact=True).wait_for()
                                    preview.assert_awaited_once()
                                    self.assertEqual(await page.locator("#siteView .hit").count(), 0)
                                    await click("recZoom")
                                    await page.wait_for_selector(".previewScroll.zoomed")
                                    await click("recZoom")
                                    self.assertEqual(frame.await_count, 4)
                                    link = page.get_by_text("Open original page in browser")
                                    self.assertEqual(await link.get_attribute("href"), target)
                                await click("recRefresh")
                                await page.wait_for_selector('[title="Done"]')
                            await click("recSave")
                            await page.fill("#recName", "Test flow")
                            await click("recFinish")
                            await page.wait_for_selector('[data-a="recReplay"]')
                            steps = app.state.engine.data["recordings"][0]["steps"]
                            self.assertNotIn("value", steps[1])
                            await page.reload()
                            await click("recReplay")
                            await page.get_by_text("Replay finished").wait_for()
                            await page.wait_for_selector('[title="Done"]')
                            await click("recStop")
                            await click("recDelete")
                            await page.wait_for_selector('[data-a="recReplay"]', state="detached")
                        self.assertEqual(errors, [])
                        await browser.close()
                finally:
                    server.should_exit = True
                    await task
