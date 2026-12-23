"""Two closed .test origins. Chromium requests are served in memory, never forwarded."""

import asyncio
import html
import secrets
import shutil
import time
from urllib.parse import parse_qs, urlparse

from store import SITES, uid


def markup(site, stage, fixture):
    grove = site == "grove"
    brand = SITES[site]
    accent, bg = ("#126952", "#eff6ec") if grove else ("#5144d9", "#f0efff")

    def button(key, text):
        return f'<button data-key="{key}">{text}</button>'

    if stage == "home":
        body = f"""<h1>Welcome to {brand}</h1><p>Create your sample workspace to get started.</p>
        <form action="/join">{button("join", "Get started" if grove else "Sign up")}</form>"""
    elif stage == "join":
        details = """<label>Workspace<input name="name" data-key="name" maxlength="45" placeholder="Studio"></label>
        <label>Region<select name="region" data-key="region"><option>Europe</option><option>Americas</option><option>Asia Pacific</option></select></label>"""
        fields = """<label>Email address<input name="email" data-key="email" autocomplete="off" type="email" required></label>
        <label>Password<input name="password" type="password" data-key="password" required autocomplete="new-password"></label>"""
        body = f"""<h1>Join {brand}</h1><form action="/submit" method="post">
        {details + fields if grove else fields + details}{button("submit", "Create account")}</form>
        <p>Local test environment · No real account will be created.</p>"""
    elif stage == "challenge":
        body = '<section data-captcha="manual"><h1>Human check</h1><p>Select the circle to continue.</p>'
        body += '<form action="/solve" method="post" class="digits">'
        body += (
            "".join(
                f'<button name="shape" value="{v}" data-key="human">{v}</button>'
                for v in fixture["shapes"]
            )
            + "</form><p>Simulated CAPTCHA</p></section>"
        )
    elif stage == "verify":
        boxes = (
            '<div class="digits">'
            + '<input type="password" data-key="code" name="part" required maxlength="1" aria-label="Digit">'
            * 6
            + "</div>"
            if grove
            else '<input type="password" data-key="code" name="part" aria-label="Code" required maxlength="6">'
        )
        body = f'<h1>Verify your email</h1><p>Enter the six digits sent to your test inbox.</p><form method="post" action="/verify">{boxes}{button("verify", "Verify email")}</form>'
    else:
        rows = "".join(
            f'<div class="row" data-key="read" data-field="{k}">{k}<b>{html.escape(str(v))}</b></div>'
            for k, v in fixture["result"].items()
        )
        body = f"<h1>Your account</h1>{rows}"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{brand}</title><style>
    *{{box-sizing:border-box}}body{{margin:0;padding:32px 30px 80px;background:{bg};color:#172436;font:16px Arial,sans-serif}}
    article{{max-width:450px;margin:0 auto;padding:32px;background:white;border-radius:{8 if grove else 24}px}}
    strong{{font-size:24px;color:{accent}}}h1{{font-size:27px;letter-spacing:-1px;margin:26px 0 15px}}
    p{{color:#5b6578;line-height:1.6}} label{{display:block;font-weight:600;font-size:15px;margin-top:18px}}
    input,select,button{{font:16px Arial;background:white;border:1px solid #c6cad9;display:block;width:100%;height:46px;border-radius:9px;padding:8px 12px;margin:7px 0 0}}
    button{{margin-top:24px;background:{accent};color:white;font-weight:bold;border:0}}
    .digits{{display:flex;gap:8px}}.digits input{{min-width:0;text-align:center}}.digits button{{font-size:25px}}
    .row{{display:flex;gap:10px;justify-content:space-between;border-bottom:1px solid #ddd;padding:15px 0}}b{{overflow-wrap:anywhere}}
    </style><article><strong>{"✳" if grove else "◉"} {brand}</strong>{body}</article></html>"""


class Lab:
    def __init__(self, store):
        self.store = store
        self.pw = self.browser = self.context = self.page = None

    async def close_page(self):
        if self.context:
            await self.context.close()
        self.context = self.page = None
        self.run = self.pin = self.pin_id = None

    async def close(self):
        await self.close_page()
        if self.browser:
            await self.browser.close()
        if self.pw:
            await self.pw.stop()
        self.pw = self.browser = None

    async def open(self, run):
        await self.close_page()
        if not self.pw:
            from playwright.async_api import async_playwright

            self.pw = await async_playwright().start()
        if not self.browser or not self.browser.is_connected():
            self.browser = await self.pw.chromium.launch(
                executable_path=shutil.which("chromium"), chromium_sandbox=True
            )
        self.run = run
        self.origin = "https://" + run["flow"]["site"] + ".test"
        self.context = await self.browser.new_context(
            viewport={"width": 560, "height": 540},
            storage_state=run.get("storage"),
            service_workers="block",
        )
        await self.context.route("**/*", self.route)
        self.page = await self.context.new_page()
        self.page.set_default_timeout(2500)
        f = self.fixture
        # Resolve interrupted submissions against the fixture's durable receipt.
        if f.get("accepted"):
            run["stage"] = (
                "account"
                if f.get("verified")
                else ("challenge" if f.get("challenge") else "verify")
            )
            # Recover a receipt that committed before the initial session was saved.
            if not run.get("storage", {}).get("cookies") and run["mode"] != "check":
                await self.context.add_cookies(
                    [
                        dict(
                            name="mock",
                            value=f["cookie"],
                            url=self.origin,
                            secure=True,
                            httpOnly=True,
                        )
                    ]
                )
        await self.page.goto(self.origin + "/" + run["stage"])
        if run["stage"] == "join":
            for step in run.get("inputs", {}).values():
                await self.assign(step)
        if run.get("scroll"):
            await self.scroll(run["scroll"])

    @property
    def fixture(self):
        return self.store.data["fixtures"][self.run["fixture"]]

    def accept(self, values):
        f = self.fixture
        flow = self.run["flow"]
        if not f.get("accepted"):
            grove = flow["site"] == "grove"
            f.update(
                accepted=True,
                cookie=uid(),
                submissions=1,
                shapes=secrets.SystemRandom().sample(["●", "▲", "■"], 3),
                challenge=flow["scenario"] == "challenge",
                result={
                    "Status": "Active",
                    "Plan": "Studio" if grove else "Pro",
                    "Renewal": "Monthly",
                    "Notifications": "2 unread" if grove else "1 unread",
                    "Alert": "None",
                    "Workspace": values.get("name", ["Studio"])[0][:45],
                    "Region": values.get("region", ["Europe"])[0],
                },
            )
            self.issue()
            self.store.save()

    def alive(self):
        return self.page and not self.page.is_closed()

    async def checkpoint(self):
        return await self.context.storage_state()

    async def challenge(self):
        return await self.page.locator("[data-captcha]").count()

    async def contains(self, op):
        return await self.target(op).count()

    async def code_entered(self):
        return await self.target("code").first.input_value()

    async def collect(self, fields):
        return {
            k: await self.page.locator(f'[data-field="{k}"] b').inner_text()
            for k in fields
        }

    async def route(self, route):
        req = route.request
        url = urlparse(req.url)
        stage = url.path.strip("/")
        if (
            url.scheme != "https"
            or url.netloc != self.origin[8:]
            or req.resource_type != "document"
        ):
            return await route.abort()
        f = self.fixture
        values = parse_qs(req.post_data or "")
        if stage == "submit" and req.method == "POST":
            if values.get("email") != [self.run["address"]] or not values.get(
                "password"
            ):
                return await route.fulfill(status=400, body="Invalid test inputs")
            self.accept(values)
            dest = (
                "account"
                if f.get("verified")
                else ("challenge" if f["challenge"] else "verify")
            )
            await self.context.add_cookies(
                [
                    dict(
                        name="mock",
                        value=f["cookie"],
                        url=self.origin,
                        secure=True,
                        httpOnly=True,
                    )
                ]
            )
            return await self.respond(route, dest)
        if stage in ("challenge", "verify", "solve", "account"):
            if not f.get("cookie") or "mock=" + f["cookie"] not in (
                await req.header_value("cookie") or ""
            ):
                return await route.fulfill(status=403, body="Test session required")
            if stage == "solve" and req.method == "POST":
                if values.get("shape") == ["●"]:
                    f["challenge"] = False
                    self.issue()
                    self.store.save()
                dest = "challenge" if f["challenge"] else "verify"
                return await self.respond(route, dest)
            if stage == "verify" and req.method == "POST" and not f["challenge"]:
                supplied = "".join(values.get("part", []))
                try:
                    current = self.delivery()
                except ValueError:
                    current = None
                if supplied and current and secrets.compare_digest(supplied, current):
                    f["verified"] = True
                    self.store.save()
                    return await self.respond(route, "account")
            if f["challenge"]:
                stage = "challenge"
            elif stage == "account" and not f.get("verified"):
                return await route.fulfill(status=403, body="Verification required")
        if stage not in ("home", "join", "challenge", "verify", "account"):
            return await route.abort()
        await self.respond(route, stage)

    async def respond(self, route, stage):
        # Fulfill locally without HTTP redirects (Chromium may follow those outside route hooks).
        body = markup(self.run["flow"]["site"], stage, self.fixture)
        await route.fulfill(
            content_type="text/html; charset=utf-8",
            body=body + f'<script>history.replaceState(null,"","/{stage}")</script>',
        )

    def issue(self):
        f = self.fixture
        f["due"] = time.time() + (
            0 if self.run.get("retry_delivery") else self.run["flow"]["delay"]
        )
        f["expires"] = f["due"] + 90
        self.pin_id = self.run["fixture"]
        self.pin = f"{secrets.randbelow(1000000):06d}"

    def delivery(self):
        f = self.fixture
        scenario = (
            "normal" if self.run.get("retry_delivery") else self.run["flow"]["scenario"]
        )
        if scenario == "missing" or time.time() < f["due"] or f["challenge"]:
            return None
        if scenario == "expired" or time.time() >= f["expires"]:
            raise ValueError("Test code expired. Request a new test delivery.")
        return self.pin

    def target(self, key):
        return self.page.locator(f'[data-key="{key}"]')

    async def assign(self, step):
        key = step["op"]
        target = self.target(key)
        value = step["value"]
        if key == "region":
            await target.select_option(label=value)
        elif key in ("name", "email", "password"):
            if key == "email":
                value = self.run["address"]
            if key == "password":
                value = self.store.data["vault"][value]["secret"]
            await target.fill(value)

    async def scroll(self, position):
        await self.page.evaluate("(y)=>window.scrollTo(0,Number(y))", position)

    async def click(self, key, index=0):
        el = self.target(key).nth(index)
        async with self.page.expect_navigation(wait_until="domcontentloaded"):
            await el.click()
        await self.page.wait_for_load_state()
        self.run["stage"] = urlparse(self.page.url).path.strip("/")
        self.run["scroll"] = 0

    async def wait_for_delivery(self):
        if (
            not getattr(self, "pin", None)
            or getattr(self, "pin_id", None) != self.run["fixture"]
        ):
            self.issue()
            self.pin_id = self.run["fixture"]
        deadline = time.monotonic() + self.run["flow"]["timeout"]
        while True:
            pin = self.delivery()
            if pin:
                return pin
            if time.monotonic() >= deadline:
                raise ValueError(
                    "No test email arrived before timeout. Retry delivery or stop."
                )
            await asyncio.sleep(min(1, max(0, deadline - time.monotonic())))

    async def fill_code(self):
        pin = await self.wait_for_delivery()
        fields = self.target("code")
        if await fields.count() == 1:
            await fields.fill(pin)
        else:
            for i, ch in enumerate(pin):
                await fields.nth(i).fill(ch)
        return

    async def recognize(self):
        """OCR a single known static button, never inputs or challenge graphics."""
        key = {"home": "join", "join": "submit", "verify": "verify"}.get(
            self.run["stage"]
        )
        check_binary = shutil.which("tesseract")
        if not key or not check_binary:
            return None
        crop = await self.target(key).screenshot()
        proc = await asyncio.create_subprocess_exec(
            check_binary,
            "stdin",
            "stdout",
            "--psm",
            "7",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(crop), 5)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return None
        text = out.decode(errors="ignore").strip()
        return {"key": key, "label": text[:40]} if text else None

    async def view(self):
        # Only render controlled pages. Credential and code fields remain opaque.
        boxes = await self.page.locator("[data-key]").evaluate_all("""els=>els.map(e=>{
          const r=e.getBoundingClientRect();
          return {x:r.x,y:r.y,w:r.width,h:r.height,key:e.dataset.key,field:e.dataset.field,
            label:e.closest('label')?.firstChild.textContent||e.getAttribute('aria-label')||e.textContent}
        })""")
        image = await self.page.screenshot(
            mask=[self.page.locator("input[type=password],input[type=email]")],
            mask_color="#e2e5f4",
        )
        position = await self.page.evaluate("()=>window.scrollY")
        return image, boxes, position
