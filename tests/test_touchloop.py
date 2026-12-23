import asyncio
import shutil
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx
import uvicorn
from playwright.async_api import async_playwright

from server import create_app
from store import Store
from touchloop import start_url, public_address

PHRASE = "disposable test unlock only"


class RecorderTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_only(self):
        for url in ("http://test.example", "127.0.0.1", "example.org:444",
                    "user:secret@example.org", "example.org/?token=secret"):
            with self.assertRaises(ValueError):
                start_url(url)
        with self.assertRaises(ValueError):
            await public_address("127.0.0.1")
        with tempfile.TemporaryDirectory() as temp:
            app = create_app(temp, demo=True)
            async with app.router.lifespan_context(app), httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="https://test",
                headers={"X-Relay": "1"}
            ) as client:
                self.assertEqual((await client.post("/api/touch", json={})).status_code, 401)
                await client.post("/api/login", json={})
                res = await client.post("/api/touch", json={"op": "record", "url": "example.com"})
                self.assertEqual(res.status_code, 400)

    async def test_private_mobile_record_and_replay(self):
        with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
            db = Store(temp)
            db.unlock(PHRASE, True)
            db.db.close()
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/#studio"
            app = create_app(temp)
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
            task = asyncio.create_task(server.serve(sockets=[sock]))
            while not server.started:
                await asyncio.sleep(.05)
            try:
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch(
                        executable_path=shutil.which("chromium"), chromium_sandbox=True)
                    pages = []

                    async def fixture(stack, target):
                        site = await browser.new_page(viewport=dict(width=390, height=844), has_touch=True)
                        pages.append(site)
                        await site.route("**/*", lambda r: r.fulfill(content_type="text/html", body="""
                            <style>body{margin:0;height:3600px}button{width:100%;height:200px}</style>
                            <button onclick="this.textContent='Tapped'">Tap</button>"""))
                        await site.goto(target)
                        return site

                    page = await browser.new_page(viewport=dict(width=390, height=844), has_touch=True)
                    page.set_default_timeout(8000)
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("dialog", lambda d: d.accept())
                    await page.goto(url)
                    await page.fill("input[name=password]", PHRASE)
                    await page.click("#login button")
                    await page.wait_for_selector("#touchloop")
                    for width in (360, 390, 768, 1440, 390):
                        await page.set_viewport_size(dict(width=width, height=844))
                        self.assertEqual(await page.evaluate("document.documentElement.scrollWidth"), width)
                    with patch("touchloop.open_page", fixture):
                        await page.fill("#touchloop input", "test.example")
                        await page.click("#tl-record")
                        await page.wait_for_selector("canvas:visible")
                        rect = await page.locator("canvas").bounding_box()
                        x, y = rect["x"] + rect["width"]/2, rect["y"]
                        await page.touchscreen.tap(x, y + 40)
                        await pages[0].get_by_text("Tapped").wait_for(timeout=4000)
                        await page.mouse.move(x, y + rect["height"]*.85)
                        await page.mouse.down()
                        await page.mouse.move(x, y + rect["height"]*.4, steps=12)
                        await page.mouse.up()
                        await pages[0].wait_for_function("scrollY > 50", timeout=4000)
                        await page.click("#tl-save")
                        await page.wait_for_selector("#tl-play:enabled")
                        await page.reload()
                        await page.wait_for_selector("#tl-play:enabled")
                        await page.click("#tl-play")
                        await page.get_by_text("Replay finished").wait_for()
                        self.assertEqual(await pages[1].inner_text("button"), "Tapped")
                        self.assertGreater(await pages[1].evaluate("scrollY"), 50)
                        await page.click("#tl-delete")
                        await page.wait_for_selector("#tl-play:disabled")
                    self.assertFalse(errors)
                    await browser.close()
            finally:
                server.should_exit = True
                await task
