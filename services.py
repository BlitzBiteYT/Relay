"""Optional private-mode providers. Message text is available only on request during verification."""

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

    async def connect_mailbox(self, address, password):
        check(not self.store.data["mail"], "One mailbox is already connected.")
        check(isinstance(address, str) and len(address) <= 254 and
              re.fullmatch(r"[^@\s]+@[^@\s]+", address) and
              isinstance(password, str) and 0 < len(password) <= 256,
              "Enter your Mail.tm address and password.")
        credentials = dict(address=address, password=password)
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                auth = await client.post(MAIL + "/token", json=credentials)
                auth.raise_for_status()
                profile = await client.get(MAIL + "/me", headers={
                    "Authorization": "Bearer " + auth.json()["token"]})
                profile.raise_for_status()
                account = profile.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (400, 401, 422):
                raise ValueError("Check the Mail.tm address and password.") from None
            raise ValueError("Mail.tm is unavailable. Try again later.") from None
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise ValueError("Cannot verify this mailbox with Mail.tm. Try again later.") from None
        check(isinstance(account, dict) and str(account.get("address")).casefold() == address.casefold()
              and not account.get("isDisabled") and not account.get("isDeleted"),
              "Mail.tm did not confirm an active mailbox for this address.")
        self.store.data["mail"] = dict(**credentials, status="Connected", used=account.get("used", 0), paused=True)
        self.store.save()
        self.listen()

    async def mailbox(self, password):
        check(not self.store.data["mail"], "One mailbox is already connected.")
        check(
            isinstance(password, str) and 16 <= len(password) <= 128,
            "Choose a separate inbox password of 16+ characters.",
        )
        async with httpx.AsyncClient(timeout=12) as client:
            try:
                reply = await client.get(MAIL + "/domains")
                reply.raise_for_status()
                payload = reply.json()
            except (httpx.HTTPError, ValueError):
                raise ValueError("Cannot load Mail.tm domains. Try again later.") from None
            domains = payload.get("hydra:member", payload.get("member")) if isinstance(payload, dict) else payload
            check(isinstance(domains, list), "Mail.tm returned an unexpected domain list.")
            domain = next((d["domain"] for d in domains if isinstance(d, dict)
                           and d.get("isActive") is True and not d.get("isPrivate")
                           and isinstance(d.get("domain"), str)
                           and re.fullmatch(r"[a-zA-Z0-9.-]+", d["domain"])), None)
            check(domain, "Mail.tm has no public domains available. No inbox was created. Retry later or connect an existing Mail.tm inbox.")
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

async def read_inbox(mail, message_id=None):
    """Return only display text. Never save messages or render remote markup."""
    check(mail, "Connect Mail.tm under Inboxes first.")
    if message_id is not None:
        check(isinstance(message_id, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", message_id))
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            auth = await client.post(MAIL + "/token", json={k: mail[k] for k in ("address", "password")})
            auth.raise_for_status()
            headers = {"Authorization": "Bearer " + auth.json()["token"]}
            path = "/messages/" + message_id if message_id else "/messages"
            response = await client.get(MAIL + path, headers=headers)
            response.raise_for_status()
            data = response.json()
            if message_id:
                return {"text": (data.get("text") or "No plain text available.")[:32000]}
            return {"messages": [dict(id=m["id"], sender=m["from"]["address"][:254],
                                      subject=(m.get("subject") or "(No subject)")[:200],
                                      date=m.get("createdAt", "")[:19])
                                 for m in data["hydra:member"][:15]]}
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("Mail.tm unavailable. Refresh the inbox to retry.") from None
