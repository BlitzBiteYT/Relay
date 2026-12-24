"""One private staging signup with mail delivered to the VM's Mailpit."""
import asyncio
import ipaddress
import re
import socket
import secrets
from urllib.parse import urljoin, urlsplit

import httpx
from playwright.async_api import Error

MAILPIT = "http://127.0.0.1:8025"


async def dashboard_site(url, sites):
    if not isinstance(url, str) or len(url) > 2048 or re.search(r"[\s\x00-\x1f\\]", url):
        raise ValueError("Enter a valid HTTPS signup URL.")
    parsed = urlsplit(url)
    host = parsed.hostname
    if (parsed.scheme != "https" or not host or parsed.netloc.lower() != host
            or not re.fullmatch(r"[a-z0-9.-]+[.][a-z]{2,}", host)
            or parsed.query or parsed.fragment):
        raise ValueError("Use an HTTPS signup URL without credentials, port, query or fragment.")
    for site in sites.values():
        if site["url"] == url and "signup" in site:
            return site
    try:
        records = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        raise ValueError("Cannot resolve the signup hostname.") from None
    if not records or any(not ipaddress.ip_address(r[4][0]).is_global for r in records):
        raise ValueError("Use a public staging hostname or configure the site on the VM.")
    return automatic_site(url, host)


def automatic_site(url, host):
    return dict(url=url, signup=dict(
        sender_domain=host,
        email='input[type=email], input[name=email], input[autocomplete=email], #email',
        success='[data-test="verified-account"], [data-testid="verified-account"], #verified, #account-verified',
    ))


async def submit_form(field):
    form = field.locator("xpath=ancestor::form[1]")
    await form.locator('button:not([type]), button[type=submit], input[type=submit]').filter(visible=True).click()


def validate_signup(config):
    required = ("email", "submit", "verify", "success", "sender")
    if not isinstance(config, dict) or any(
        not isinstance(config.get(key), str) or not config[key].strip() for key in required
    ):
        raise ValueError("Signup needs email, submit, verify, success and sender.")
    if config.get("digits", 6) not in range(4, 9):
        raise ValueError("Expected 4–8 code digits.")
    for key in ("password", "confirm"):
        if key in config and not isinstance(config[key], str):
            raise ValueError("Password fields must be CSS selectors.")


async def find_code(client, address, config):
    response = await client.get("/api/v1/search", params={"query": "to:" + address})
    response.raise_for_status()
    for item in response.json()["messages"]:
        sender = item["From"]["Address"].lower()
        if "sender_domain" in config:
            if sender.rpartition("@")[2] != config["sender_domain"]:
                continue
        elif sender != config["sender"].lower():
            continue
        if [to["Address"].lower() for to in item["To"]] != [address]:
            continue
        message = await client.get("/api/v1/message/" + item["ID"])
        message.raise_for_status()
        data = message.json()
        digits = "4,8" if "sender_domain" in config else config.get("digits", 6)
        text = data.get("Text") or re.sub(r"<[^>]*>", " ", data.get("HTML") or "")
        codes = set(re.findall(rf"(?<!\d)[0-9]{{{digits}}}(?!\d)", text))
        if len(codes) != 1:
            raise ValueError("Expected one unambiguous code in the Mailpit message.")
        return codes.pop()


ACCOUNT_VALUES = {
    "Plan": ("Free", "Basic", "Starter", "Standard", "Plus", "Pro", "Studio",
             "Premium", "Business", "Team", "Enterprise", "Trial"),
    "Region": ("Europe", "Americas", "North America", "South America", "Asia Pacific",
               "Africa", "Asia", "Australia", "Middle East", "US", "EU", "APAC", "EMEA"),
    "Renewal": ("Monthly", "Annual", "Yearly", "None"),
    "Notifications": ("1 unread", "None"),
    "Alert": ("None",),
}


async def account_details(page):
    # Extract only recognized labels and values. Never export page text verbatim.
    lines = (await page.locator("body").inner_text(timeout=2000)).splitlines()
    result = {}
    for label, values in ACCOUNT_VALUES.items():
        candidates = set()
        for i, line in enumerate(lines):
            match = re.fullmatch(rf"{label}\s*(?:[:–-]|\s)\s*(.*)", line.strip(), re.I)
            if match and match[1]:
                candidates.add(match[1].strip().lower())
            elif line.strip().rstrip(":").lower() == label.lower() and i + 1 < len(lines):
                candidates.add(lines[i + 1].strip().lower())
        for value in values:
            if candidates == {value.lower()}:
                result[label] = value
    return result


async def restrict_page(page, url, *, recorder=None):
    origin = urlsplit(url)[:2]

    async def restrict(route):
        req = route.request
        if urlsplit(req.url)[:2] != origin:
            if recorder and recorder.interactive:
                return await recorder.asset(route)
            return await route.abort()
        if req.method not in ("GET", "POST"):
            return await route.abort()
        # Inspect redirects before the browser can forward form data off site.
        try:
            response = await route.fetch(max_redirects=0, timeout=10000)
        except Error:
            return await route.abort()
        location = response.headers.get("location")
        if location and urlsplit(urljoin(req.url, location))[:2] != origin:
            return await route.abort()
        if (recorder and req.resource_type == "document" and req.frame == page.main_frame
                and response.ok):
            enabled = recorder.site_enabled or response.headers.get("x-relay-recorder", "").strip().lower() == "allow"
            if recorder.interactive and not enabled:
                return await route.abort()
            if not recorder.session and enabled and (urlsplit(req.url).path or "/") == (urlsplit(url).path or "/"):
                recorder.interactive = True
        await route.fulfill(response=response)

    await page.context.route("**/*", restrict)
    await page.context.route_web_socket("**/*", lambda ws: ws.close())
    page.set_default_timeout(10000)


async def register(page, site, selector, details=None):
    config = site["signup"]
    address = f"relay-{secrets.token_hex(12)}@relay.test"
    await restrict_page(page, site["url"])
    step = "connecting to Mailpit"
    try:
        async with httpx.AsyncClient(base_url=MAILPIT, trust_env=False, timeout=4) as mail:
            (await mail.get("/api/v1/info")).raise_for_status()
            step = "opening signup"
            response = await page.goto(site["url"], wait_until="domcontentloaded")
            if not response or not response.ok:
                return "Signup page unavailable."
            step = "filling signup fields"
            auto = "sender_domain" in config
            email = page.locator(config["email"]).filter(visible=True)
            await email.fill(address)
            password = secrets.token_urlsafe(24) + "aA1!"
            if auto:
                fields = email.locator("xpath=ancestor::form[1]").locator('input[type=password]:visible')
                if await fields.count() > 2:
                    return "Multiple password fields. Configure signup selectors on the VM."
                for entry in await fields.all():
                    await entry.fill(password)
            else:
                for key in ("password", "confirm"):
                    if key in config:
                        await page.locator(config[key]).fill(password)
            step = "submitting signup"
            if auto:
                await submit_form(email)
            else:
                await page.locator(config["submit"]).click()
            step = "waiting for a single code field"
            field = page.locator(selector).filter(visible=True)
            await field.wait_for()
            success = page.locator(config["success"])
            if auto:
                success = success.or_(page.get_by_text(re.compile(
                    r"^(?:your )?(?:account|email)(?: has been| is)? (?:successfully )?verified[.!]?$", re.I
                ))).filter(visible=True).first
            if await success.is_visible():
                return "Success marker already visible before verification."
            step = "waiting for test mail"
            async with asyncio.timeout(45):
                while not (code := await find_code(mail, address, config)):
                    await asyncio.sleep(1)
            step = "entering the code"
            await field.fill(code)
            step = "submitting verification"
            if auto:
                await submit_form(field)
            else:
                await page.locator(config["verify"]).click()
            step = "confirming verification"
            await success.wait_for(state="visible")
            if details is not None:
                try:
                    details.update(await account_details(page))
                except Error:
                    pass  # A redirect can remove the summary after verification.
            return f"Verified test account · {address}"
    except (httpx.HTTPError, KeyError, TypeError, ValueError, Error, TimeoutError):
        return f"Failed while {step} · {address}. Check the site and Mailpit before retrying."
