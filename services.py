"""Optional private-mode providers. Message text is available on request in the private recorder."""

import asyncio
import re
import secrets
import time

import httpx

from engine import check

MAIL_APIS = {
    "Mail.tm": "https://api.mail.tm",
    "DuckMail": "https://api.duckmail.sbs",
    "Mail.gw": "https://api.mail.gw",
}


def mail_api(provider):
    check(isinstance(provider, str) and provider in MAIL_APIS, "Unknown inbox provider.")
    return MAIL_APIS[provider]


def collection(payload):
    rows = payload.get("hydra:member", payload.get("member")) if isinstance(payload, dict) else payload
    check(isinstance(rows, list), "Unexpected provider response.")
    return rows


async def public_domains(client, provider):
    url = mail_api(provider)
    try:
        reply = await client.get(url + "/domains")
        reply.raise_for_status()
        rows = collection(reply.json())
    except (httpx.HTTPError, ValueError):
        raise ValueError(f"Cannot load {provider} domains. Choose another provider or retry later.") from None
    return [d["domain"] for d in rows if isinstance(d, dict)
            and d.get("isActive", provider == "DuckMail") is True
            and (provider != "DuckMail" or d.get("isVerified", True) is True)
            and not d.get("isPrivate") and isinstance(d.get("domain"), str)
            and re.fullmatch(r"[a-zA-Z0-9.-]+", d["domain"])]


async def availability():
    async def probe(provider):
        try:
            # Separate clients prevent sharing provider cookies or credentials.
            async with httpx.AsyncClient(timeout=4) as client:
                return "Domains available" if await public_domains(client, provider) else "No public domains"
        except ValueError:
            return "Unavailable"
    return dict(zip(MAIL_APIS, await asyncio.gather(*(probe(p) for p in MAIL_APIS))))


GH = "https://api.github.com"
OAUTH = "https://github.com/login/"
HEAD = {"Accept": "application/json"}


async def create_mailbox(provider, password):
    api = mail_api(provider)
    async with httpx.AsyncClient(timeout=12) as client:
        domains = await public_domains(client, provider)
        check(domains, f"{provider} has no public domains available. Choose another provider or connect an existing inbox.")
        domain = secrets.choice(domains) if provider == "DuckMail" else domains[0]
        credentials = {
            "address": secrets.token_hex(10) + "@" + domain,
            "password": password,
        }
        try:
            response = await client.post(api + "/accounts", json=credentials)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            if provider == "DuckMail" and exc.response.status_code == 429:
                raise ValueError("DuckMail rate limit reached. Try again later.") from None
            raise ValueError(f"{provider} returned HTTP {exc.response.status_code}. Check availability or select another provider.") from None
        except httpx.HTTPError:
            raise ValueError(f"{provider} did not confirm creation. Check the provider before retrying.") from None
        if provider == "DuckMail":
            try:
                account = response.json()
            except ValueError:
                account = None
            check(isinstance(account, dict) and account.get("address") == credentials["address"],
                  "DuckMail did not confirm the requested address.")
    return dict(**credentials, provider=provider, status="Waiting for mail", used=0, paused=True)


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

    async def connect_mailbox(self, address, password, provider="Mail.tm"):
        api = mail_api(provider)
        check(not self.store.data["mail"], "One mailbox is already connected.")
        check(isinstance(address, str) and len(address) <= 254 and
              re.fullmatch(r"[^@\s]+@[^@\s]+", address) and
              isinstance(password, str) and 0 < len(password) <= 256,
              f"Enter your {provider} address and password.")
        credentials = dict(address=address, password=password)
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                auth = await client.post(api + "/token", json=credentials)
                auth.raise_for_status()
                profile = await client.get(api + "/me", headers={
                    "Authorization": "Bearer " + auth.json()["token"]})
                profile.raise_for_status()
                account = profile.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (400, 401, 422):
                raise ValueError(f"Check the {provider} address and password.") from None
            raise ValueError(f"{provider} is unavailable. Try again later.") from None
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise ValueError(f"Cannot verify this mailbox with {provider}. Try again later.") from None
        check(isinstance(account, dict) and str(account.get("address")).casefold() == address.casefold()
              and not account.get("isDisabled") and not account.get("isDeleted"),
              f"{provider} did not confirm an active mailbox for this address.")
        self.store.data["mail"] = dict(**credentials, provider=provider, status="Connected", used=account.get("used", 0), paused=True)
        self.store.save()
        self.listen()

    async def mailbox(self, password, provider="Mail.tm"):
        check(not self.store.data["mail"], "One mailbox is already connected.")
        check(
            isinstance(password, str) and 16 <= len(password) <= 128,
            "Choose a separate inbox password of 16+ characters.",
        )
        self.store.data["mail"] = await create_mailbox(provider, password)
        self.store.save()
        self.listen()

    def listen(self):
        if not self.watch or self.watch.done():
            self.watch = asyncio.create_task(self.poll())

    async def poll(self):
        m = self.store.data["mail"]
        provider = m.get("provider", "Mail.tm")
        api = mail_api(provider)
        try:
            async with httpx.AsyncClient(timeout=12) as client:
                resp = await client.post(
                    api + "/token", json={k: m[k] for k in ("address", "password")}
                )
                resp.raise_for_status()
                token = resp.json()["token"]
                while True:
                    resp = await client.get(
                        api + ("/messages" if provider == "DuckMail" else "/me"), headers={"Authorization": "Bearer " + token}
                    )
                    if resp.status_code == 429:
                        await asyncio.sleep(
                            max(60, int(resp.headers.get("Retry-After", "60")))
                        )
                        continue
                    resp.raise_for_status()
                    if provider == "DuckMail":
                        rows = collection(resp.json())
                        newest = rows[0]["id"] if rows else None
                        if newest != m.get("latestMessage"):
                            m["latestMessage"] = newest
                            if newest:
                                m.update(status="New inbox activity · check DuckMail", paused=True)
                            self.store.save()
                        await asyncio.sleep(15)
                        continue
                    used = resp.json().get("used", m["used"])
                    if used != m["used"]:
                        if used > m["used"]:
                            m.update(
                                status=f"New inbox activity · check {provider}", paused=True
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
    check(mail, "Connect a mailbox under Inboxes first.")
    provider = mail.get("provider", "Mail.tm")
    api = mail_api(provider)
    if message_id is not None:
        check(isinstance(message_id, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", message_id))
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            auth = await client.post(api + "/token", json={k: mail[k] for k in ("address", "password")})
            auth.raise_for_status()
            headers = {"Authorization": "Bearer " + auth.json()["token"]}
            path = "/messages/" + message_id if message_id else "/messages"
            response = await client.get(api + path, headers=headers)
            response.raise_for_status()
            data = response.json()
            if message_id:
                return {"text": (data.get("text") or "No plain text available.")[:32000]}
            return {"messages": [dict(id=m["id"], sender=m["from"]["address"][:254],
                                      subject=(m.get("subject") or "(No subject)")[:200],
                                      date=m.get("createdAt", "")[:19])
                                 for m in collection(data)[:15]]}
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
        raise ValueError(f"{provider} unavailable. Refresh the inbox to retry.") from None


_CODE_LABEL = r"(?:verification code|security code|confirmation code|one[- ]time (?:code|password|passcode)|passcode|OTP|code)"
_CODE = re.compile(
    rf"\b{_CODE_LABEL}\b(?:\s+is)?[\s:#–-]*([0-9]{{4,8}})\b"
    rf"|\b([0-9]{{4,8}})\s+is (?:your |the )?{_CODE_LABEL}\b", re.I)


async def wait_duckmail_code(mail, host):
    """Read only the current test run's inbox. Never guess between messages."""
    try:
        async with asyncio.timeout(60):
            while True:
                listing = await read_inbox(mail)
                matches = [m for m in listing["messages"]
                           if m["sender"].lower().endswith("@" + host.lower())]
                if matches:
                    if len(matches) != 1:
                        return None
                    message = matches[0]
                    body = await read_inbox(mail, message["id"])
                    codes = {a or b for text in (message["subject"], body["text"])
                             for a, b in _CODE.findall(text)}
                    return codes.pop() if len(codes) == 1 else None
                await asyncio.sleep(4)
    except (TimeoutError, ValueError, KeyError, TypeError, AttributeError):
        return None
