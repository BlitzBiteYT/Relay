"""Private site recorder. Browser state and generated values are session-only."""
import asyncio
import base64
import os
import secrets
import shutil
from urllib.parse import urlsplit

import httpx
import registration

from playwright.async_api import Error, async_playwright

from engine import check, get
from registration import dashboard_site, restrict_page
from site_preview import ASSETS, anonymous_get, preview
from store import uid

# Never read field values or accept arbitrary selectors from the dashboard.
CONTROLS = r"""() => {
  function path(node) {
    const parts = [];
    while (node) {
      const tag = CSS.escape(node.localName);
      if (node.id && document.querySelectorAll('#' + CSS.escape(node.id)).length === 1) {
        parts.unshift(tag + '#' + CSS.escape(node.id));
        break;
      }
      if (node.name) {
        const sel = tag + '[name=' + CSS.escape(node.name) + ']';
        if (document.querySelectorAll(sel).length === 1) {
          parts.unshift(sel);
          break;
        }
      }
      let n = 1;
      for (let p = node.previousElementSibling; p; p = p.previousElementSibling)
        if (p.localName === node.localName) n++;
      parts.unshift(tag + ':nth-of-type(' + n + ')');
      node = node.parentElement;
    }
    return parts.join(' > ');
  }
  const controls = [];
  for (const el of document.querySelectorAll('a[href],button,input,textarea,select,summary,[role=button],[role=link],[role=tab],[role=checkbox],[onclick]')) {
    if (el.disabled || el.readOnly || el.matches('input[type=hidden],input[type=file]')) continue;
    const rect = el.getBoundingClientRect();
    const x = Math.max(0, rect.left), y = Math.max(0, rect.top);
    const w = Math.min(innerWidth, rect.right)-x, h = Math.min(innerHeight, rect.bottom)-y;
    if (w < 2 || h < 2 || !el.contains(document.elementFromPoint(x+w/2,y+h/2))) continue;
    let kind = 'click';
    if (el.matches('select')) kind = 'select';
    if (el.matches('textarea,input:not([type=submit],[type=button],[type=reset],[type=checkbox],[type=radio],[type=image])')) {
      const hint = [el.type, el.autocomplete, el.name, el.id, el.placeholder, el.getAttribute('aria-label'), el.labels?.[0]?.innerText].join(' ');
      kind = /password|passwd/i.test(hint) ? 'password' :
             /one-time-code|otp|verification|^(?:.*\s)?code(?:\s|$)|verificationCode|\bpin\b/i.test(hint) ? 'code' :
             /email/i.test(hint) ? 'email' : 'fill';
    }
    const selector = path(el);
    if (selector.length > 500 || selector.includes('>>')) continue;
    const label = (el.getAttribute('aria-label') || el.labels?.[0]?.innerText ||
      (el.matches('input,textarea,select') ? '' : el.innerText) || el.placeholder || el.name || el.localName).trim().slice(0,60);
    const choices = kind === 'select' ? Array.from(el.options).slice(0,100).map(o=>o.label.slice(0,100)) : [];
    controls.push({kind,selector,label,choices,x,y,w,h});
    if (controls.length === 150) break;
  }
  return controls;
}"""


async def site_permission(url):
    """Check the exact HTTPS origin for a small, explicit site-wide opt-in."""
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        return False
    marker = f"https://{parsed.netloc}/.well-known/relay-recorder.txt"
    try:
        async with asyncio.timeout(3), httpx.AsyncClient(follow_redirects=False) as client:
            async with client.stream("GET", marker, headers={"Cache-Control": "no-cache"}) as response:
                if response.status_code != 200:
                    return False
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(content) + len(chunk) > 128:
                        return False
                    content.extend(chunk)
                return content.strip() == b"relay-recorder: allow"
    except (httpx.HTTPError, TimeoutError, OSError):
        return False


class Recorder:
    def __init__(self):
        self.pw = self.browser = self.page = None
        self.session = None
        self.interactive = False
        self.site_enabled = False
        self.asset_client = None
        self.public_hosts = set()
        self.status = "Recording"
        self.email = self.password = None
        self.targets = {}
        self.steps = []

    async def close(self):
        try:
            if self.browser:
                await self.browser.close()
        finally:
            if self.asset_client:
                await self.asset_client.aclose()
                self.asset_client = None
            self.interactive = self.site_enabled = False
            self.public_hosts.clear()
            if self.pw:
                await self.pw.stop()
            self.pw = self.browser = self.page = None
            self.email = self.password = self.session = None
            self.steps = []
            self.targets = {}
            self.status = "Recording"

    async def asset(self, route):
        if route.request.resource_type not in ASSETS:
            return await route.abort()
        try:
            await anonymous_get(route, self.asset_client, urlsplit(self.url).netloc, self.public_hosts)
        except (ValueError, OSError, httpx.HTTPError):
            await route.abort()

    async def start(self, url, require_preview=False):
        await dashboard_site(url, {})
        try:
            self.site_enabled = await site_permission(url)
            self.interactive = self.site_enabled
            self.pw = await async_playwright().start()
            self.browser = await self.pw.chromium.launch(
                executable_path=shutil.which("chromium"), chromium_sandbox=True
            )
            self.page = await self.browser.new_page(
                viewport={"width": 560, "height": 540}, service_workers="block",
                accept_downloads=False,
                proxy={"server": os.environ["HTTPS_PROXY"]} if os.getenv("HTTPS_PROXY") and url.startswith("https:") else None,
            )
            self.url = url
            self.asset_client = httpx.AsyncClient(timeout=9)
            await restrict_page(self.page, url, recorder=self)
            response = await self.page.goto(url, wait_until="domcontentloaded", timeout=18000)
            check(response and response.ok, "Could not load the page. Check the URL.")
            check(not require_preview or self.interactive, "The site no longer enables interactive preview.")
            if self.interactive:
                await self.page.set_viewport_size({"width": 390, "height": 844})
            self.session = uid()
            self.email = f"relay-{uid()}@relay.test"
            self.password = secrets.token_urlsafe(24) + "aA1!"
        except BaseException:
            await self.close()
            raise

    def summary(self):
        if self.session:
            return dict(id=self.session, url=self.url, interactive=self.interactive, steps=[
                dict(kind=s.get("role", s["kind"]), label=s["label"]) for s in self.steps
            ], status=self.status)

    async def frame(self):
        controls = await self.page.evaluate(CONTROLS)
        self.targets = {uid(): control for control in controls}
        image = await self.page.screenshot(
            type="jpeg", quality=78, timeout=5000,
            mask=[self.page.locator("input:not([type=checkbox],[type=radio],[type=submit],[type=button]),textarea").filter(visible=True)],
            mask_color="#dddaf6",
        )
        return dict(image=base64.b64encode(image).decode(), viewport=self.page.viewport_size, boxes=[
            dict(id=key, **{k: v for k, v in box.items() if k != "selector"})
            for key, box in self.targets.items()
        ])

    async def perform(self, step):
        kind = step["kind"]
        if kind == "scroll":
            await self.page.mouse.wheel(0, step["value"])
        else:
            target = self.page.locator("css=" + step["selector"])
            await target.wait_for(state="visible", timeout=5000)
            await target.scroll_into_view_if_needed()
            current = await self.page.evaluate(CONTROLS)
            box = next((b for b in current if b["selector"] == step["selector"]), None)
            check(box and box["kind"] == kind and box["label"] == step["label"],
                  "The control changed. Refresh the view and try again.")
            kind = step.get("role", kind)
            if kind == "click":
                await target.click()
            elif kind == "select":
                await target.select_option(label=step["value"])
            elif kind == "email":
                await target.fill(self.email)
            elif kind == "code":
                check(any(s.get("role", s["kind"]) == "email" for s in self.steps),
                      "Use the generated Mailpit email in this recording first.")
                config = {"sender_domain": urlsplit(self.url).hostname}
                try:
                    async with httpx.AsyncClient(base_url=registration.MAILPIT, trust_env=False, timeout=4) as mail:
                        async with asyncio.timeout(30):
                            while not (code := await registration.find_code(mail, self.email, config)):
                                await asyncio.sleep(1)
                    await target.fill(code)
                except (httpx.HTTPError, TimeoutError):
                    raise ValueError("No matching test code received. Check Mailpit.") from None
            elif kind == "password":
                await target.fill(self.password)
            else:
                check(kind == "fill", "Unsupported field.")
                await target.fill(step["value"])
        self.steps.append(step)
        self.targets = {}
        await asyncio.sleep(0.25)

    async def command(self, op, data, recordings):
        if op in ("start", "replay"):
            check(not self.session, "Finish the open recording first.")
            if op == "start":
                await self.start(data["url"].strip())
                return
            saved = get(recordings, data["key"])
            await self.start(saved["url"], require_preview=saved.get("interactive", False))
            for step in saved["steps"]:
                try:
                    await self.perform(step)
                except (Error, ValueError):
                    self.status = f"Replay stopped at step {len(self.steps)+1}. Check the page."
                    return
            self.status = "Replay finished"
            return
        if op == "delete":
            recordings.remove(get(recordings, data["key"]))
            return
        check(self.session and self.session == data.get("session"), "Recording expired.")
        if op == "preview":
            if self.interactive:
                return await self.frame()
            return await preview(self.browser, self.url)
        if op == "frame":
            return await self.frame()
        if op in ("stop", "save"):
            if op == "save":
                name = data["name"].strip()
                check(self.steps and 0 < len(name) <= 60, "Add a step and a recording name.")
                check(len(recordings) < 50, "Remove an old recording first.")
                recordings.append(dict(id=uid(), name=name, url=self.url, interactive=self.interactive, steps=self.steps))
            await self.close()
            return
        check(len(self.steps) < 100, "Save or discard this recording first.")
        if op == "scroll":
            check(data["value"] in (-380, 380))
            step = dict(kind="scroll", label="Down" if data["value"] > 0 else "Up", value=data["value"])
        else:
            check(op == "tap" and data["key"] in self.targets, "Refresh the browser view.")
            box = self.targets[data["key"]]
            step = {k: box[k] for k in ("selector", "kind", "label")}
            if box["kind"] in ("fill", "select"):
                value = data["value"]
                check(isinstance(value, str) and len(value) <= 200)
                if box["kind"] == "select":
                    check(value in box["choices"])
                step["value"] = value
        if op == "tap" and step["kind"] == "fill" and data.get("role") in ("email", "password", "code"):
            step["role"] = data["role"]
            step.pop("value", None)
        await self.perform(step)
        self.status = "Recording"
