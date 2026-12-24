"""Single-session gesture recorder for the unlocked private dashboard."""

import asyncio
import ipaddress
import math
import os
import re
import shutil
import socket
import time
from contextlib import AsyncExitStack, suppress
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, Error

from controls import CHALLENGE, Controls, InboxError, control_event, reviewable
from reports import valid_recipient, deliver
from engine import check
from store import uid
from services import wait_duckmail_code

WIDTH, HEIGHT = 390, 844
DOMAIN = re.compile(r"[a-z0-9.-]+[.][a-z]{2,}")
LIMIT = 20000


def start_url(value):
    value = value.strip()
    if "://" not in value:
        value = "https://" + value
    url = urlsplit(value)
    check(len(value) <= 2048 and not re.search(r"[\s\x00-\x1f\\]", value)
          and url.scheme == "https" and DOMAIN.fullmatch(url.netloc.lower())
          and "?" not in value and "#" not in value,
          "Use an HTTPS domain and path without credentials, port, query or fragment.")
    return value


async def public_address(host):
    records = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM, family=socket.AF_INET)
    addresses = [ipaddress.ip_address(r[4][0]) for r in records]
    check(addresses and all(ip.is_global and not ip.is_multicast for ip in addresses),
          "Use a public HTTPS site.")
    return str(addresses[0])


async def pipe(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


async def tunnel(reader, client):
    """Check every CONNECT, including redirects, then dial the validated IP."""
    upstream = None
    pumps = []
    try:
        async with asyncio.timeout(12):
            header = await reader.readuntil(b"\r\n\r\n")
            method, target, _ = header.split(b"\r\n", 1)[0].decode("ascii").split()
            host, port = target.split(":")
            if method != "CONNECT" or port != "443" or not DOMAIN.fullmatch(host):
                return
            address = await public_address(host)
            # Managed VMs may require the operator's outbound HTTP proxy.
            proxy = urlsplit(os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY", ""))
            if proxy.hostname:
                check(proxy.scheme == "http" and not proxy.username)
                remote, upstream = await asyncio.open_connection(proxy.hostname, proxy.port or 80)
                upstream.write(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
                await upstream.drain()
                reply = await remote.readuntil(b"\r\n\r\n")
                if b" 200 " not in reply.splitlines()[0]:
                    return
            else:
                remote, upstream = await asyncio.open_connection(address, 443)
            client.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            await client.drain()
        pumps = [asyncio.create_task(pipe(reader, upstream)),
                 asyncio.create_task(pipe(remote, client))]
        await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
    except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        for task in pumps:
            task.cancel()
        client.close()
        if upstream:
            upstream.close()
        await asyncio.gather(*pumps, return_exceptions=True)


async def open_page(stack, url):
    proxy = await asyncio.start_server(tunnel, "127.0.0.1", 0)
    stack.callback(proxy.close)
    port = proxy.sockets[0].getsockname()[1]
    pw = await stack.enter_async_context(async_playwright())
    browser = await pw.chromium.launch(
        executable_path=shutil.which("chromium"), chromium_sandbox=True,
        proxy={"server": f"http://127.0.0.1:{port}", "bypass": "<-loopback>"},
        args=["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
    stack.push_async_callback(browser.close)
    page = await browser.new_page(viewport=dict(width=WIDTH, height=HEIGHT),
                                  has_touch=True, accept_downloads=False, service_workers="block")
    page.on("popup", lambda child: child.close())
    await page.goto(url, wait_until="domcontentloaded", timeout=20000)
    return page


def number(n, lo, hi):
    check(type(n) in (int, float) and lo <= n <= hi and math.isfinite(n))
    return round(n, 2)


def gesture(raw):
    kind = raw["type"]
    check(kind in ("touchStart", "touchMove", "touchEnd", "touchCancel", "wheel"))
    event = dict(type=kind, ms=number(raw["ms"], 0, 3600000))
    if kind in ("touchStart", "touchMove", "wheel"):
        event.update(x=number(raw["x"], 0, WIDTH), y=number(raw["y"], 0, HEIGHT))
    if kind == "wheel":
        event.update(dx=number(raw["dx"], -5000, 5000), dy=number(raw["dy"], -5000, 5000))
    return event


class Touchloop:
    def __init__(self):
        self.stack = AsyncExitStack()
        self.owner = self.task = None
        self.controls = None
        self.code_lookup = None
        self.run_code_seen = False
        self.inbox_error = ""
        self.last = 0

    async def close(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        await self.stop_lookup()
        try:
            await self.stack.aclose()
        finally:
            self.__init__()

    async def start(self, owner, url, tape=None, speed=1, *, guided=False, data=None):
        check(not self.owner, "Stop the active recorder first.")
        check(speed in (0.5, 1, 2))
        self.url = start_url(url)
        self.owner = owner
        self.mode = "playing" if tape else "recording"
        self.code_target = None
        self.resume = asyncio.Event()
        self.review = None
        self.events = []
        self.frame = ""
        self.serial = 0
        self.touching = False
        self.scroll_pending = False
        try:
            self.page = await open_page(self.stack, self.url)
            self.guided = tape.get("guided", False) if tape else guided
            self.controls = Controls(self.page, data) if self.guided else None
            self.cdp = await self.page.context.new_cdp_session(self.page)
            self.cdp.on("Page.screencastFrame", self.capture)
            await self.cdp.send("Page.startScreencast", dict(format="jpeg", quality=72))
            self.last = time.monotonic()
            if tape:
                self.task = asyncio.create_task(self.play(tape, speed))
        except BaseException as exc:
            await self.close()
            if isinstance(exc, Error):
                raise ValueError("Could not open this site. Check public HTTPS access.") from None
            raise

    async def capture(self, frame):
        self.frame = frame["data"]
        self.serial += 1
        with suppress(Error):
            await self.cdp.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

    async def apply(self, event):
        kind = event["type"]
        if kind == "control":
            draft = await self.controls.apply(event)
            if event["action"] == "copyReport":
                self.resume.clear()
                self.review = dict(id=uid(), text=draft, recipient=event.get("recipient", ""))
                self.mode = "review"
            return
        check(self.mode == "manual" or not self.guided or kind == "wheel", "Choose an outlined control.")
        if kind == "wheel":
            await self.page.mouse.move(event["x"], event["y"])
            await self.page.mouse.wheel(event["dx"], event["dy"])
        else:
            down = kind in ("touchStart", "touchMove")
            points = [dict(x=event["x"], y=event["y"], id=1)] if down else []
            await self.cdp.send("Input.dispatchTouchEvent", dict(type=kind, touchPoints=points))
            self.touching = down

    async def stop_lookup(self):
        if self.code_lookup:
            self.code_lookup.cancel()
            with suppress(asyncio.CancelledError):
                await self.code_lookup
            self.code_lookup = None

    def pause_for_code(self, event):
        self.code_target = event
        self.mode = "code"
        mail = self.controls.run_mail
        if (event["action"] == "duckCode" and mail and mail is self.controls.current_mail
                and not self.run_code_seen):
            # A second challenge must never reuse an earlier message.
            self.code_lookup = asyncio.create_task(
                wait_duckmail_code(mail, urlsplit(event["url"]).hostname))
        if mail and mail is self.controls.current_mail:
            self.run_code_seen = True

    async def play(self, tape, speed):
        start = time.monotonic()
        try:
            for event in tape["events"]:
                await asyncio.sleep(max(0, start + event["ms"] / 1000 / speed - time.monotonic()))
                if self.page.url != event["url"]:
                    await self.page.wait_for_url(lambda u: u == event["url"], timeout=6000,
                                                 wait_until="domcontentloaded")
                if event["type"] == "manual" or event.get("action") in ("promptCode", "duckCode"):
                    paused = time.monotonic()
                    self.resume.clear()
                    if event["type"] == "manual":
                        self.mode = "manual"
                    else:
                        self.pause_for_code(event)
                    await self.resume.wait()
                    start += time.monotonic() - paused
                elif event["type"] == "scroll":
                    await self.page.evaluate(
                        "([x,y]) => window.scrollTo({left:x, top:y, behavior:'instant'})",
                        [event["x"], event["y"]])
                else:
                    await self.apply(event)
                    if self.mode == "review":
                        paused = time.monotonic()
                        await self.resume.wait()
                        start += time.monotonic() - paused
            await asyncio.sleep(0.45)
            self.mode = "finished"
        except InboxError as exc:
            self.inbox_error = str(exc)
            self.mode = "interrupted"
        except Exception:
            self.mode = "interrupted"

    async def scroll_checkpoint(self):
        # Native kinetic scrolling can land differently at other playback speeds.
        if not self.scroll_pending or self.touching:
            return
        try:
            x, y = await self.page.evaluate("[scrollX, scrollY]")
        except Error:  # Navigation replaced the document.
            return
        self.events.append(dict(type="scroll", x=x, y=y, url=self.page.url,
                                ms=self.events[-1]["ms"] + min(600, round(
                                    1000 * (time.monotonic() - self.motion)))))
        self.scroll_pending = False

    async def tick(self, batch, seen, manual=False):
        self.last = time.monotonic()
        check(isinstance(batch, list) and len(batch) <= 80)
        notice = ""
        check(not manual or self.mode == "manual")
        if self.mode == "review" and batch:
            response = batch[0]
            batch = []
            if response.get("type") == "review" and response.get("id") == self.review["id"]:
                send = response.get("send") is True
                address, body = response.get("recipient"), response.get("text")
                if send and not (valid_recipient(address) and reviewable(body)):
                    notice = "Check the email address and remove secrets or unsupported text."
                else:
                    self.review = None
                    if send:
                        if not self.task:
                            self.events[-1]["recipient"] = address
                        try:
                            config = dict(self.controls.data["smtp"], recipient=address)
                            await asyncio.to_thread(deliver, config, body, uid(), recorder=True)
                            notice = "Report accepted by SMTP."
                        except Exception:
                            notice = "Delivery unconfirmed. Check the inbox before retrying."
                    self.mode = "playing" if self.task else "recording"
                    self.resume.set()
        if self.mode == "code" and not batch and self.code_lookup and self.code_lookup.done():
            code = self.code_lookup.result()
            self.code_lookup = None
            if code:
                batch = [dict(type="enterCode", value=code)]
            else:
                notice = "No unique DuckMail code found. Check the inbox and enter it manually."
        if self.mode == "code" and batch:
            if len(batch) == 1 and batch[0]["type"] == "enterCode":
                value = batch[0].get("value")
                if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9-]{4,16}", value):
                    notice = "Enter 4–16 letters, digits or hyphens."
                else:
                    try:
                        await self.stop_lookup()
                        await self.controls.apply(dict(self.code_target, action="promptCode", value=value))
                    except (ValueError, Error):
                        notice = "Cannot fill the selected field. Check the page before retrying."
                    else:
                        self.code_target = None
                        self.mode = "playing" if self.task else "recording"
                        self.resume.set()
            batch = []
        if self.mode == "manual":
            # Never persist or replay human verification gestures.
            if manual:
                for raw in batch:
                    if raw["type"] == "resume":
                        check(not self.touching and raw is batch[-1])
                        self.mode = "playing" if self.task else "recording"
                        self.resume.set()
                        break
                    event = gesture(raw)
                    check(event["type"] == "wheel" or (event["type"] == "touchStart") != self.touching)
                    await self.apply(event)
            batch = []
        if batch:
            check(self.mode == "recording")
            check(len(self.events) + len(batch) <= LIMIT, "Recording full. Save now.")
            for raw in batch:
                if raw["type"] == "manual" or (
                    not self.guided and raw["type"] == "touchStart" and
                    await self.page.evaluate("p => (" + CHALLENGE + ")(document.elementFromPoint(p.x,p.y))",
                                             gesture(raw))
                ):
                    check(not self.touching)
                    ms = number(raw["ms"], 0, 3600000)
                    self.events.append(dict(type="manual", ms=max(ms, self.events[-1]["ms"] if self.events else 0),
                                            url=self.page.url))
                    self.scroll_pending = False
                    self.mode = "manual"
                    break
                if self.guided and raw["type"] == "control":
                    event = control_event(raw)
                    event["ms"] = number(raw["ms"], 0, 3600000)
                else:
                    event = gesture(raw)
                if self.events and self.events[-1]["type"] == "scroll":
                    self.events[-1]["ms"] = min(self.events[-1]["ms"], event["ms"])
                check(not self.events or event["ms"] >= self.events[-1]["ms"])
                check(event["type"] in ("control", "wheel") or (event["type"] == "touchStart") != self.touching)
                event["url"] = self.page.url
                if event.get("action") in ("promptCode", "duckCode"):
                    self.pause_for_code(event)
                    self.events.append(event)
                    self.scroll_pending = False
                    break
                try:
                    await self.apply(event)
                except InboxError as exc:
                    notice = str(exc)
                    break
                except (ValueError, Error):
                    if not self.guided:
                        raise
                    notice = "Control unavailable or changed. Select it again."
                    break
                self.events.append(event)
                if self.mode == "review":
                    self.scroll_pending = False
                    break
                if event["type"] in ("wheel", "touchMove"):
                    self.scroll_pending = True
                self.motion = time.monotonic()
        elif self.scroll_pending and self.last - self.motion > 0.55:
            await self.scroll_checkpoint()
        boxes = await self.controls.boxes() if self.guided and self.mode == "recording" else []
        mail = self.controls.current_mail if self.mode == "code" else None
        return dict(mode=self.mode, lookingForCode=self.code_lookup is not None, inboxAddress=mail["address"] if mail else None,
                    review=self.review, boxes=boxes, notice=notice or self.inbox_error, serial=self.serial, count=len(self.events),
                    image=self.frame if seen is not None and seen != self.serial else "",
                    host=urlsplit(self.page.url).hostname)

    def save(self, db):
        check(self.mode == "recording" and self.events and not self.touching,
              "Finish at least one gesture before saving.")
        tapes = db.data.setdefault("touchloop", {})
        check(len(tapes) < 40, "Delete a recording to make space.")
        key = uid()
        tapes[key] = dict(url=self.url, guided=self.guided, events=self.events, explicitEmail=True, created=time.time())
        try:
            db.save()
        except Exception:
            del tapes[key]
            raise
        return key
