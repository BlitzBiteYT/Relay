"""Optional private-mode providers. No message content or third-party form access."""

import asyncio
import re
import secrets
import time

import httpx

from engine import check

MAIL = "https://api.mail.tm"
GH = "https://api.github.com"
OAUTH = "https://github.com/login/"
HEAD = {"Accept": "application/json"}


class Providers:
    def __init__(self, store):
        self.store = store
        self.watch = self.oauth = None
        self.device = None
        self.alert = ""

    async def stop(self):
        for task in (self.watch, self.oauth):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self.device = None
        self.alert = ""

    async def mailbox(self, password):
        check(not self.store.data["mail"], "One mailbox is already connected.")
        check(
            isinstance(password, str) and 16 <= len(password) <= 128,
            "Choose a separate inbox password of 16+ characters.",
        )
        async with httpx.AsyncClient(timeout=12) as client:
            reply = await client.get(MAIL + "/domains")
            reply.raise_for_status()
            domain = next(
                (
                    d["domain"]
                    for d in reply.json()["hydra:member"]
                    if d["isActive"] and not d.get("isPrivate")
                ),
                None,
            )
            check(
                domain and re.fullmatch(r"[a-zA-Z0-9.-]+", domain),
                "No available mail domain.",
            )
            credentials = {
                "address": secrets.token_hex(10) + "@" + domain,
                "password": password,
            }
            response = await client.post(MAIL + "/accounts", json=credentials)
            response.raise_for_status()
            self.store.data["mail"] = dict(
                **credentials, status="Waiting for mail", used=0, paused=True
            )
            self.store.save()
        self.listen()

    def listen(self):
        if not self.watch or self.watch.done():
            self.watch = asyncio.create_task(self.poll())

    async def poll(self):
        m = self.store.data["mail"]
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                resp = await client.post(
                    MAIL + "/token", json={k: m[k] for k in ("address", "password")}
                )
                resp.raise_for_status()
                token = resp.json()["token"]
                while True:
                    resp = await client.get(
                        MAIL + "/me", headers={"Authorization": "Bearer " + token}
                    )
                    if resp.status_code == 429:
                        await asyncio.sleep(
                            max(60, int(resp.headers.get("Retry-After", "60")))
                        )
                        continue
                    resp.raise_for_status()
                    used = resp.json()["used"]
                    if used != m["used"]:
                        if used > m["used"]:
                            m.update(
                                status="New inbox activity · check Mail.tm", paused=True
                            )
                        m["used"] = used
                        self.store.save()
                    await asyncio.sleep(15)
        except Exception:
            m.update(status="Inbox disconnected · reconnect to retry", paused=True)
            self.store.save()

    async def github(self, client_id):
        check(
            re.fullmatch(r"[A-Za-z0-9_-]{5,90}", client_id),
            "Enter your GitHub OAuth client ID.",
        )
        check(
            not self.oauth or self.oauth.done(), "A device request is already pending."
        )
        async with httpx.AsyncClient() as c:
            res = await c.post(
                OAUTH + "device/code",
                headers=HEAD,
                data={"client_id": client_id, "scope": "read:user"},
            )
            res.raise_for_status()
            info = res.json()
            check(
                "user_code" in info, "Enable the device flow for your GitHub OAuth app."
            )
            self.device = info["user_code"]
            self.oauth = asyncio.create_task(self.await_authorization(client_id, info))

    async def await_authorization(self, client_id, info):
        try:
            interval = max(5, info["interval"])
            expires = time.monotonic() + info["expires_in"]
            async with httpx.AsyncClient() as c:
                while time.monotonic() < expires:
                    await asyncio.sleep(interval)
                    reply = await c.post(
                        OAUTH + "oauth/access_token",
                        headers=HEAD,
                        data={
                            "client_id": client_id,
                            "device_code": info["device_code"],
                            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                        },
                    )
                    reply.raise_for_status()
                    payload = reply.json()
                    if "access_token" in payload:
                        check(payload.get("scope", "") in ("read:user", ""))
                        await self.refresh(payload["access_token"])
                        return
                    if payload.get("error") == "slow_down":
                        interval += 5
                    elif payload.get("error") != "authorization_pending":
                        break
            self.alert = "Authorization expired or denied."
        except Exception:
            self.alert = "Could not authorize a read-only account."
        finally:
            self.device = None

    async def refresh(self, token=None):
        old = self.store.data["github"]
        check(token or old, "Connect GitHub first.")
        token = token or old["token"]
        async with httpx.AsyncClient(headers={"Authorization": "Bearer " + token}) as c:
            res = await c.get(GH + "/user")
            res.raise_for_status()
            obj = res.json()
            if old:
                check(
                    old["id"] == obj["id"],
                    "Account changed. Disconnect before replacing it.",
                )
            self.store.data["github"] = dict(
                token=token,
                id=obj["id"],
                login=obj["login"],
                checked=time.time(),
                result={
                    "Status": "Connected",
                    "Plan": (obj.get("plan") or {}).get("name", "Unavailable"),
                    "Notifications": "Unavailable with read-only grant",
                    "Public repos": obj["public_repos"],
                    "Last update": obj["updated_at"],
                },
            )
            self.alert = ""
            self.store.save()
