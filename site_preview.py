"""Read-only, disposable public page preview. No recording session state."""
import asyncio
import base64
from urllib.parse import urlsplit

import httpx
from playwright.async_api import Error

from registration import dashboard_site


ASSETS = {"script", "stylesheet", "image", "font"}


async def anonymous_get(route, client, origin, public_hosts):
    req = route.request
    parsed = urlsplit(req.url)
    if req.method != "GET" or parsed.scheme != "https":
        return await route.abort()
    if parsed.netloc not in public_hosts:
        await dashboard_site("https://" + parsed.netloc, {})
        public_hosts.add(parsed.netloc)
    # Fetch anonymously. Never forward cookies, auth, or redirects.
    headers = {"accept": req.headers.get("accept", "*/*")}
    if "origin" in req.headers:
        headers["origin"] = "https://" + origin
    request = httpx.Request("GET", req.url, headers=headers)
    res = await client.send(request, follow_redirects=False)
    if not res.is_success:
        return await route.abort()
    allowed = {"content-type", "access-control-allow-origin", "content-security-policy",
               "cross-origin-resource-policy", "x-content-type-options"}
    await route.fulfill(
        status=res.status_code, body=res.content,
        headers={k: v for k, v in res.headers.items() if k in allowed},
    )


async def preview(browser, url):
    await dashboard_site(url, {})
    root = urlsplit(url)
    public_hosts = {root.netloc}
    context = await browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2,
        is_mobile=True, has_touch=True, service_workers="block",
        accept_downloads=False, reduced_motion="reduce",
    )
    try:
        async with asyncio.timeout(25), httpx.AsyncClient(timeout=9) as client:
            page = await context.new_page()
            page.set_default_timeout(12000)

            async def load(route):
                req = route.request
                try:
                    parsed = urlsplit(req.url)
                    if req.method != "GET" or parsed.scheme != "https":
                        return await route.abort()
                    if req.resource_type == "document":
                        if req.frame != page.main_frame or parsed.netloc != root.netloc:
                            return await route.abort()
                    elif req.resource_type not in ASSETS:
                        if parsed.netloc != root.netloc or req.resource_type not in {"fetch", "xhr"}:
                            return await route.abort()
                    await anonymous_get(route, client, root.netloc, public_hosts)
                except (ValueError, OSError, httpx.HTTPError, Error):
                    if not page.is_closed():
                        await route.abort()

            await context.route("**/*", load)
            await context.route_web_socket("**/*", lambda ws: ws.close())
            await page.goto(url, wait_until="domcontentloaded")
            try:
                await page.wait_for_function(
                    "() => document.body.innerText.trim().length > 10 || document.querySelector('main img')",
                    timeout=5500,
                )
            except Error:
                pass
            await asyncio.sleep(0.5)
            height = await page.evaluate("Math.min(2800, Math.max(844, document.documentElement.scrollHeight))")
            image = await page.screenshot(
                type="jpeg", quality=87, animations="disabled",
                clip={"x": 0, "y": 0, "width": 390, "height": height},
                full_page=True, timeout=5000,
            )
            return {"image": base64.b64encode(image).decode()}
    except (Error, TimeoutError):
        raise ValueError("Preview unavailable. Open the original page in your browser.") from None
    finally:
        await context.close()
