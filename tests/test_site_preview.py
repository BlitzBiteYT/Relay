import shutil
import unittest
from unittest.mock import patch

import httpx
from playwright.async_api import async_playwright

from site_preview import preview


class PreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_isolated_assets_and_get_only(self):
        requests = []

        async def fetch(request, **kwargs):
            requests.append((request.method, request.url.host, request.headers.get("cookie")))
            if request.url.host == "site.example":
                return httpx.Response(200, text="""
                    <body><script src="https://assets.example/app.js"></script></body>
                """, headers={"content-type": "text/html", "set-cookie": "session=private"})
            return httpx.Response(200, text="""
                document.body.innerText = 'Preview content loaded';
                fetch('/blocked', {method:'POST'}).catch(() => {});
            """, headers={"content-type": "application/javascript"})

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=shutil.which("chromium"), chromium_sandbox=True
            )
            try:
                with patch("site_preview.dashboard_site"), patch("httpx.AsyncClient.send", side_effect=fetch):
                    image = await preview(browser, "https://site.example/")
                self.assertTrue(image["image"])
                self.assertEqual(requests, [
                    ("GET", "site.example", None), ("GET", "assets.example", None)
                ])
                self.assertFalse(browser.contexts)
            finally:
                await browser.close()
