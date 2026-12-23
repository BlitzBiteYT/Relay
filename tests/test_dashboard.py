"""Run a real HTTP server on a disposable loopback port and exercise the mobile UI."""

import asyncio
import shutil
import socket
import tempfile
import unittest

import uvicorn
from playwright.async_api import async_playwright

from server import create_app


class Dashboard(unittest.IsolatedAsyncioTestCase):
    async def test_record_and_replay(self):
        with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            url = "http://127.0.0.1:" + str(sock.getsockname()[1])
            app = create_app(temp, demo=True)
            server = uvicorn.Server(
                uvicorn.Config(app, log_level="error", access_log=False)
            )
            task = asyncio.create_task(server.serve(sockets=[sock]))
            while not server.started:
                await asyncio.sleep(0.05)
            try:
                async with async_playwright() as p:
                    b = await p.chromium.launch(
                        executable_path=shutil.which("chromium"), chromium_sandbox=True
                    )
                    page = await b.new_page(viewport=dict(width=390, height=844))
                    page.set_default_timeout(9500)
                    errors = []
                    page.on("pageerror", lambda err: errors.append(err.message))
                    await page.goto(url)
                    await page.wait_for_selector("h1")

                    async def click(a):
                        await page.locator('[data-a="' + a + '"]').first.click()

                    async def hit(label):
                        await page.locator('.hit[title="' + label + '"]').first.click()

                    async def widths():
                        for w in [360, 390, 768, 1440]:
                            await page.set_viewport_size({"width": w, "height": 844})
                            self.assertEqual(
                                await page.evaluate(
                                    "document.documentElement.scrollWidth"
                                ),
                                w,
                            )

                    await widths()
                    await click("new")
                    await click("template")
                    await page.locator("#fname").fill("Demo capture")
                    await page.locator("#delay").fill("0")
                    await click("save")
                    await page.wait_for_selector(".workflow:nth-child(3)")
                    await page.locator("[data-a=record]").last.click()
                    await click("confirm")
                    await hit("Sign up")
                    await hit("Email address")
                    await click("assign")
                    await hit("Password")
                    await click("assign")
                    await hit("Workspace")
                    await page.locator("#value").fill("Sample")
                    await click("assign")
                    await hit("Region")
                    await page.locator("#value").select_option("Americas")
                    await click("assign")
                    await page.locator('button[title="Scroll down"]').click()
                    await page.locator(
                        ".steps", has_text="Scroll page"
                    ).first.wait_for()
                    await hit("Create account")
                    await click("submit")
                    await hit("Code")
                    await click("assign")
                    await page.locator(
                        ".steps", has_text="Wait for verification"
                    ).first.wait_for()
                    await hit("Verify email")
                    await hit("Status")
                    await page.locator(
                        ".steps", has_text="Collect account"
                    ).first.wait_for()
                    await widths()
                    await page.locator("[data-id=finish]").click()
                    await page.wait_for_selector(".tr[data-a]")
                    await page.goto(url + "/#flows")
                    await page.locator("[data-a=edit]").last.click()
                    await page.locator("#repeat").fill("2")
                    await click("add")
                    await page.locator("#op").select_option("report")
                    await page.locator("#value").select_option("Notifications")
                    await click("apply")
                    await click("save")
                    await page.locator("[data-a=run]").last.click()
                    await page.wait_for_selector('h1:text("Live browser")')
                    await page.wait_for_function(
                        "()=>document.body.innerText.includes('Select a test workflow')",
                        timeout=50000,
                    )
                    self.assertEqual(
                        app.state.engine.data["runs"][0]["state"], "completed"
                    )
                    self.assertEqual(len(app.state.engine.data["accounts"]), 3)
                    await click("detail")
                    await (
                        page.locator("#modal")
                        .get_by_text("Email · Preview only", exact=True)
                        .wait_for()
                    )
                    self.assertIn(
                        "Notifications: 1 unread",
                        await page.locator("#modal").inner_text(),
                    )
                    self.assertIn("2 of 2", await page.locator("#modal").inner_text())
                    self.assertEqual(errors, [])
                    await b.close()
            finally:
                server.should_exit = True
                await task
