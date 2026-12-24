import asyncio
import shutil
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx
import uvicorn
from playwright.async_api import async_playwright

from services import read_inbox
from server import create_app, replay_tape
from store import Store
from touchloop import Touchloop, start_url, public_address

PHRASE = "disposable test unlock only"


class RecorderTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_skip(self):
        session = Touchloop()
        session.mode = "review"
        session.review = dict(id="fresh", text="draft")
        session.guided = session.scroll_pending = False
        session.resume = asyncio.Event()
        session.events = []
        session.serial = 0
        session.page = type("Page", (), {"url": "https://test.example"})()
        with patch("touchloop.deliver") as send:
            for reply in [[], [dict(type="review", id="old", send=True)],
                          [dict(type="review", id="fresh", send=True,
                                recipient="fixture@example.test", text="API key: sensitive")]]:
                self.assertEqual((await session.tick(reply, 0))["mode"], "review")
            await session.tick([dict(type="review", id="fresh", send=False)], 0)
            self.assertEqual(session.mode, "recording")
            self.assertIsNone(session.review)
            send.assert_not_called()

    async def test_mail_reader(self):
        mail = dict(address="fixture@example.test", password="disposable")
        def respond(req):
            if req.url.path == "/token":
                return httpx.Response(200, json={"token":"test"})
            self.assertEqual(req.headers["Authorization"], "Bearer test")
            if req.url.path == "/messages":
                return httpx.Response(200, json={"hydra:member":[
                    {"id":"m1", "from":{"address":"test"}, "subject":"hello", "intro":"private"}]})
            self.assertEqual(req.url.path, "/messages/m1")
            return httpx.Response(200, json={"text":"body", "html":["untrusted"]})
        client = httpx.AsyncClient
        with patch("services.httpx.AsyncClient",
                   side_effect=lambda **k: client(transport=httpx.MockTransport(respond), **k)):
            listing = await read_inbox(mail)
            self.assertNotIn("private", str(listing))
            self.assertEqual(await read_inbox(mail, "m1"), {"text":"body"})
            with self.assertRaises(ValueError):
                await read_inbox(mail, "../me")

    async def test_free_touch_challenge(self):
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=shutil.which("chromium"), chromium_sandbox=True)
            async def fixture(stack, target):
                page = await browser.new_page(has_touch=True)
                await page.set_content('<iframe title="reCAPTCHA"></iframe>')
                return page
            recorder = Touchloop()
            with patch("touchloop.open_page", fixture):
                await recorder.start("tab", "https://test.example")
                try:
                    result = await recorder.tick([
                        dict(type="touchStart", ms=25, x=50, y=50),
                        dict(type="touchEnd", ms=40)], 0)
                    self.assertEqual(result["mode"], "manual")
                    self.assertEqual(recorder.events, [dict(type="manual", ms=25, url="about:blank")])
                    await recorder.tick([dict(type="resume")], 0, manual=True)
                    self.assertEqual(recorder.mode, "recording")
                finally:
                    await recorder.close()
                    await browser.close()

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
        await self.exercise(False)

    def test_connected_replay_override(self):
        tape = dict(explicitEmail=True, events=[dict(type="control", action=k)
                    for k in ("email", "freshDuck", "password")])
        replay = replay_tape(tape, False, {"address":"mock@example.test"}, connected_only=True)
        self.assertEqual([e["action"] for e in replay["events"]], ["mail","mail","password"])
        self.assertEqual(tape["events"][1]["action"], "freshDuck")

    def test_legacy_email_replay(self):
        tape = dict(events=[dict(type="control", action="email")])
        mail = dict(address="fixture@example.test")
        self.assertEqual(replay_tape(tape, True, mail)["events"][0]["action"], "mail")
        self.assertEqual(tape["events"][0]["action"], "email")
        self.assertEqual(replay_tape(dict(tape, explicitEmail=True), True, mail)["events"], tape["events"])
        with self.assertRaises(ValueError):
            replay_tape(tape, True, None)

    @patch("server.Providers.listen", lambda self: None)
    async def test_connected_mail_default(self):
        with patch("server.read_inbox") as inbox, patch("touchloop.deliver") as send:
            inbox.side_effect = [
                {"messages":[dict(id="msg", sender="test", subject="Verification", date="Today")]},
                {"text": "<b>Check mail</b>"}
            ] * 3
            await self.exercise(True, "fixture@example.test")
            self.assertEqual(send.call_count, 2)
            for call in send.call_args_list:
                self.assertEqual(call.args[1], "Project North · ready")
                self.assertEqual(call.args[0]["recipient"], "report@example.test")

    async def test_outlined_controls(self):
        await self.exercise(True)

    async def test_fresh_duckmail(self):
        accounts = [dict(address=f"run{i}@example.test", provider="DuckMail", password="not-recorded")
                    for i in range(2)]
        with patch("controls.site_permission", return_value=True), \
                patch("controls.create_mailbox", side_effect=accounts) as create, \
                patch("server.read_inbox", return_value={"messages":[]}) as inbox:
            await self.exercise(True, fresh=True)
            self.assertEqual(create.await_count, 2)
            self.assertEqual([call.args[0] for call in inbox.await_args_list], accounts)

    async def test_duckmail_code_replay(self):
        codes = {"run0@example.test": "012345", "run1@example.test": "654321",
                 "run2@example.test": "004242", "run3@example.test": "123456"}
        accounts = [dict(address=address, provider="DuckMail") for address in codes]
        accounts.append(ValueError("Test inbox unavailable"))

        async def inbox(mail, message_id=None):
            if message_id:
                return {"text": "Your verification code is " + codes[mail["address"]]}
            return {"messages": [dict(id="m1", sender="verify@test.example", subject="Welcome")]}

        with patch("controls.site_permission", return_value=True), \
                patch("controls.create_mailbox", side_effect=accounts), \
                patch("services.read_inbox", side_effect=inbox), \
                patch("server.read_inbox", side_effect=inbox):
            await self.exercise(True, fresh=True, auto=True)

    async def exercise(self, guided, mailbox=None, fresh=False, auto=False):
        with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
            db = Store(temp)
            db.unlock(PHRASE, True)
            if mailbox:
                db.data["smtp"] = {"sender":"test@example.test"}
                db.data["mail"] = dict(address=mailbox, status="fixture", paused=True)
                db.save()
            secret = db.data["vault"]["default"]["secret"]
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
                        form = """
                            <style>body{margin:0}input,button{box-sizing:border-box;width:100%;height:100px;display:block}</style>
                            <input id="email" type="email"><input id="pw" type="password">
                            <button id="go" onclick="window.done=true">Continue</button>
                            <div role="menuitem" style="height:70px" onclick="window.menu=true">Menu</div>
                            <button aria-label="CAPTCHA" onclick="window.verified=true">Human check</button>
                            <input id="otp" type="text" autocomplete="one-time-code">
                            <button data-clipboard-text="Project North · ready">Copy plan</button>
                            <div style="height:200px" onclick="window.missed=true">Background</div>"""
                        await site.route("**/*", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body=form if guided else """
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
                    if mailbox:
                        await page.click("#tl-toggle-mail")
                        await page.click("#tl-messages button")
                        await page.wait_for_selector("#tl-messages pre")
                        self.assertEqual(await page.text_content("#tl-messages pre"), "<b>Check mail</b>")
                        await page.check("#tl-reuse")
                        await page.click("#tl-toggle-mail")
                        self.assertEqual(await page.text_content("#tl-messages"), "")
                    if not guided:
                        await page.evaluate("location.hash='inbox'")
                        with patch("server.availability", return_value={"DuckMail":"Domains available"}):
                            await page.click('[data-a="mailAvailability"]')
                            await page.get_by_text("Domains available", exact=True).wait_for()
                        await page.click('[data-a="newmail"][data-id="DuckMail"]')
                        await page.get_by_text("Create DuckMail inbox", exact=True).wait_for()
                        await page.fill("#secret", "fixture-only-password")
                        with patch("server.Providers.mailbox") as create:
                            await page.click('[data-a="mail"]')
                            await page.wait_for_selector("#modal", state="hidden")
                            create.assert_awaited_once_with("fixture-only-password", "DuckMail")
                        await page.evaluate("location.hash='studio'")
                        await page.wait_for_selector("#touchloop")
                    for width in (360, 390, 768, 1440, 390):
                        await page.set_viewport_size(dict(width=width, height=844))
                        self.assertEqual(await page.evaluate("document.documentElement.scrollWidth"), width)
                    with patch("touchloop.open_page", fixture):
                        await page.fill("#touchloop input", "test.example")
                        if guided:
                            await page.check("#tl-guided")
                        await page.click("#tl-record")
                        await page.wait_for_selector("canvas:visible")
                        rect = await page.locator("canvas").bounding_box()
                        x, y = rect["x"] + rect["width"]/2, rect["y"]
                        if guided:
                            async def tap(at):
                                rect = await page.locator("canvas").bounding_box()
                                x, y = rect["x"] + rect["width"]/2, rect["y"]
                                await page.touchscreen.tap(x, y+at*rect["height"]/844)

                            async def assign(at, value):
                                await tap(at)
                                await page.wait_for_selector("#tl-choice:visible")
                                await page.select_option("#tl-action", value)
                                await page.click("#tl-apply")

                            await tap(750)
                            await page.wait_for_timeout(200)
                            self.assertFalse(await page.is_visible("#tl-choice"))
                            self.assertFalse(await pages[0].evaluate("!!window.missed"))
                            await tap(250)
                            await page.click("#tl-cancel")
                            self.assertFalse(await pages[0].evaluate("!!window.done"))
                            # A control that changes while the prompt is open cannot receive the password.
                            await tap(150)
                            await page.wait_for_selector("#tl-choice:visible")
                            await pages[0].eval_on_selector("#pw", "el => el.type = 'text'")
                            await page.click("#tl-apply")
                            await page.get_by_text("Control unavailable or changed.", exact=False).wait_for()
                            self.assertEqual(await pages[0].input_value("#pw"), "")
                            await pages[0].eval_on_selector("#pw", "el => el.type = 'password'")
                            await tap(50)
                            await page.wait_for_selector("#tl-choice:visible")
                            self.assertEqual(await page.input_value("#tl-action"), "mail" if mailbox else "email")
                            if fresh:
                                await page.select_option("#tl-action", "freshDuck")
                            await page.click("#tl-apply")
                            await pages[0].wait_for_function("document.querySelector('#email').value.length>0",timeout=3000)
                            email = await pages[0].input_value("#email")
                            if fresh:
                                self.assertEqual(email, "run0@example.test")
                            elif mailbox:
                                self.assertEqual(email, mailbox)
                            else:
                                self.assertTrue(email.endswith("@relay.test"))
                            await assign(150, "password")
                            await pages[0].wait_for_function("document.querySelector('#pw').value.length>0",timeout=3000)
                            self.assertEqual(await pages[0].input_value("#pw"), secret)
                            self.assertNotIn(secret, await page.content())
                            await assign(335, "click")
                            await pages[0].wait_for_function("window.menu")
                            await tap(420)

                            async def verify(site):
                                await page.get_by_text("CAPTCHA · Paused").wait_for(timeout=15000)
                                self.assertFalse(await site.evaluate("!!window.verified || !!window.done"))
                                await tap(420)
                                await site.wait_for_function("window.verified", timeout=3000)
                                await page.click("#tl-manual")
                                await page.get_by_text("CAPTCHA · Paused").wait_for(state="hidden")

                            await verify(pages[0])
                            async def enter_code(site, value):
                                if auto:
                                    await site.wait_for_function("code => document.querySelector('#otp').value === code",
                                                                 arg=value, timeout=8000)
                                    await page.wait_for_selector("#tl-code", state="hidden")
                                    return
                                if mailbox:
                                    await page.click("#tl-messages button")
                                    await page.wait_for_selector("#tl-messages pre")
                                    self.assertEqual(await page.text_content("#tl-messages pre"), "<b>Check mail</b>")
                                if fresh:
                                    await page.get_by_text("No messages yet.", exact=False).wait_for()
                                    self.assertEqual(await page.text_content("#tl-mailbox"), await site.input_value("#email"))
                                await page.fill("#tl-code", value)
                                await page.click("#tl-enter")
                                await page.wait_for_selector("#tl-code", state="hidden")
                                self.assertEqual(await site.input_value("#otp"), value)

                            await assign(520, "duckCode" if auto else "promptCode")
                            await enter_code(pages[0], "012345")
                            if mailbox:
                                await tap(620)
                                await page.click("#tl-apply")
                                await page.wait_for_selector("#tl-review:visible")
                                self.assertEqual(await page.input_value("#tl-draft"), "Project North · ready")
                                await page.fill("#tl-recipient", "report@example.test")
                                await page.click("#tl-confirm")
                                await page.get_by_text("Report accepted by SMTP.").wait_for()
                            await assign(250, "next")
                            await pages[0].wait_for_function("window.done",timeout=3000)
                            await page.click("#tl-save")
                            await page.wait_for_selector("#tl-play:enabled")
                            self.assertEqual(await page.input_value("#tl-runs"), "1")
                            if auto:
                                await page.select_option("#tl-runs", "2")
                            else:
                                self.assertTrue(await page.is_disabled("#tl-runs"))
                            await page.click("#tl-play")
                            await page.get_by_text("CAPTCHA · Paused").wait_for(timeout=15000)
                            await verify(pages[1])
                            await enter_code(pages[1], "654321")
                            if mailbox:
                                await page.wait_for_selector("#tl-review:visible", timeout=15000)
                                self.assertEqual(await page.input_value("#tl-recipient"), "report@example.test")
                                await page.click("#tl-confirm")
                            self.assertTrue(await pages[1].evaluate("window.menu"))
                            if auto:
                                await page.get_by_text("CAPTCHA · Paused").wait_for(timeout=20000)
                                self.assertTrue(await page.is_disabled("#tl-runs"))
                                await verify(pages[2])
                                await enter_code(pages[2], "004242")
                                await page.get_by_text("Replay finished · 2 of 2 completed").wait_for(timeout=15000)
                                self.assertEqual(len(pages), 3)
                                self.assertTrue(await pages[2].evaluate("window.done"))
                                self.assertEqual(await pages[2].input_value("#email"), "run2@example.test")
                                self.assertEqual(await page.input_value("#tl-runs"), "1")
                                await page.select_option("#tl-runs", "3")
                                await page.click("#tl-play")
                                await page.get_by_text("CAPTCHA · Paused").wait_for(timeout=15000)
                                await page.click("#tl-stop")
                                await page.get_by_text("Stopped · 0 of 3 completed").wait_for()
                                self.assertEqual(len(pages), 4)
                                await page.select_option("#tl-runs", "2")
                                await page.click("#tl-play")
                                await page.get_by_text("Replay interrupted · 0 of 2 completed").wait_for(timeout=15000)
                                self.assertEqual(len(pages), 5)
                            else:
                                await page.get_by_text("Replay finished").wait_for(timeout=15000)
                            self.assertTrue(await pages[1].evaluate("window.done"))
                            self.assertEqual(await pages[1].input_value("#pw"), secret)
                            replayed = await pages[1].input_value("#email")
                            if fresh:
                                self.assertEqual(replayed, "run1@example.test")
                            elif mailbox:
                                self.assertEqual(replayed, mailbox)
                            else:
                                self.assertNotEqual(replayed, email)
                            tape = next(iter(app.state.engine.data["touchloop"].values()))
                            self.assertEqual([e["type"] for e in tape["events"]],
                                             ["control","control","control","manual","control","control"] + (["control"] if mailbox else []))
                            records = str(app.state.engine.data["touchloop"])
                            self.assertNotIn("not-recorded", records)
                            self.assertNotIn(secret, records)
                            self.assertNotIn("Project North", records)
                            self.assertNotIn(email, records)
                            self.assertNotIn("012345", records)
                            self.assertNotIn("654321", records)
                            self.assertNotIn("004242", records)
                            self.assertFalse(errors)
                            await browser.close()
                            return
                        # Video must keep updating even when the input request stalls.
                        await page.evaluate("""() => {
                            const original = window.fetch;
                            const wait = new Promise(resolve => window.releaseTick = resolve);
                            window.fetch = async (...args) => {
                                if (args[0] === '/api/touch' && JSON.parse(args[1].body).op === 'tick') {
                                    window.waiting = true;
                                    await wait;
                                }
                                return original(...args);
                            };
                        }""")
                        async def wait_until(expression):
                            async with asyncio.timeout(5):
                                while not await page.evaluate(expression):
                                    await asyncio.sleep(.05)

                        await wait_until("window.waiting")
                        await pages[0].evaluate("document.body.style.background = 'blue'")
                        await wait_until("""() => {
                            const pixel = document.querySelector('#tl-stage canvas')
                                .getContext('2d').getImageData(100,400,1,1).data;
                            return pixel[2] > 220 && pixel[0] < 30;
                        }""")
                        await page.evaluate("window.releaseTick()")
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
