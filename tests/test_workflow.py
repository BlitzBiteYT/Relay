import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from cryptography.exceptions import InvalidTag

from engine import Engine, validate
from server import create_app
from services import Providers
from store import Store, template

PHRASE = "synthetic-private-test-string"


class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Store(self.dir.name)
        self.db.unlock(PHRASE, True)
        self.worker = Engine(self.db)

    async def asyncTearDown(self):
        await self.worker.shutdown()
        self.db.db.close()
        self.dir.cleanup()

    async def start(self, **updates):
        f = template("orbit")
        f.update(delay=0)
        f.update(updates)
        r = await self.worker.begin(f)
        await self.worker.task
        return r

    async def test_verification_variants_and_persistence(self):
        r = await self.start(delay=2)
        self.assertEqual(r["state"], "completed")
        self.assertGreaterEqual(r["events"][4][0] - r["events"][3][0], 1.7)
        with patch("mocks.secrets.randbelow", return_value=529431):
            other = await self.start(site="grove")
        self.assertEqual(other["state"], "completed")
        self.assertNotEqual(other["address"], r["address"])
        self.assertNotEqual(other["storage"]["cookies"], r["storage"]["cookies"])
        self.assertIsNone(self.worker.lab.pin)
        self.assertNotIn("529431", str(self.db.data["vault"]))
        self.assertNotIn("529431", str(other["flow"]))
        a = self.db.data["accounts"][r["id"]]
        refresh = await self.worker.begin(a["flow"], "check", a)
        await self.worker.task
        self.assertEqual(refresh["result"], r["result"])
        self.assertEqual(refresh["state"], "completed")
        self.assertEqual(self.db.data["fixtures"][r["fixture"]]["submissions"], 1)

    async def test_errors_and_manual_challenge(self):
        for scenario, word in [("expired", "expired"), ("missing", "timeout")]:
            r = await self.start(scenario=scenario, timeout=1)
            self.assertEqual(r["state"], "paused")
            self.assertIn(word, r["message"])
            await self.worker.control("retry")
            await self.worker.task
            self.assertEqual(r["state"], "completed")
        r = await self.start(scenario="challenge")
        self.assertEqual(r["state"], "challenge")
        await self.worker.resume(r)
        self.assertEqual(r["state"], "challenge")
        f = self.worker.lab.fixture
        await self.worker.control("human", f["shapes"].index("■"))
        self.assertEqual(r["state"], "challenge")
        await self.worker.control("human", f["shapes"].index("●"))
        self.assertEqual(r["state"], "paused")
        await self.worker.control("resume")
        await self.worker.task
        self.assertEqual(r["state"], "completed")

    async def test_resume_after_post(self):
        f = template("grove")
        f.update(delay=1)
        r = await self.worker.begin(f)
        for _ in range(160):
            if r["state"] == "waiting":
                break
            await asyncio.sleep(0.1)
        self.assertEqual(r["state"], "waiting")
        with self.assertRaises(ValueError):
            await self.worker.begin(f)
        await self.worker.shutdown()
        self.db.lock()
        self.db.unlock(PHRASE)
        self.worker = Engine(self.db)
        stored = self.worker.active
        self.assertEqual(stored["address"], r["address"])
        await self.worker.control("resume")
        await self.worker.task
        self.assertEqual(stored["state"], "completed")
        self.assertEqual(self.db.data["fixtures"][r["fixture"]]["submissions"], 1)

    async def test_target_restrictions(self):
        for bad in ["example.com", "../../not-a-fixture", "http://localhost"]:
            f = template("orbit")
            f["site"] = bad
            with self.assertRaises(ValueError):
                await self.worker.begin(f)
        f = template("orbit")
        f["steps"].insert(1, {"op": "eval"})
        with self.assertRaises(ValueError):
            validate(f, self.db.data["vault"])

    async def test_vault_encryption(self):
        raw = (Path(self.dir.name) / "relay.sqlite").read_bytes()
        self.assertNotIn(self.db.data["vault"]["default"]["secret"].encode(), raw)
        self.assertNotIn(PHRASE.encode(), raw)
        self.assertNotIn(b"Orbit signup", raw)
        self.db.lock()
        with self.assertRaises(InvalidTag):
            self.db.unlock("wrong key")
        self.db.unlock(PHRASE)

    async def test_providers_use_only_metadata(self):
        requests = []

        def fake(req):
            path = req.url.path
            requests.append(path)
            responses = {
                "/domains": {
                    "hydra:member": [dict(domain="example.test", isActive=True)]
                },
                "/accounts": {},
                "/token": {"token": "a"},
                "/me": {"used": 500},
                "/user": dict(id=2, login="demo", public_repos=5, updated_at="now"),
            }
            return httpx.Response(200, json=responses[path])

        providers = Providers(self.db)
        original = httpx.AsyncClient
        with patch(
            "services.httpx.AsyncClient",
            side_effect=lambda **k: original(transport=httpx.MockTransport(fake), **k),
        ):
            await providers.mailbox("synthetic-fixture-only")
            await asyncio.sleep(0.1)
            self.assertTrue(self.db.data["mail"]["paused"])
            self.assertIn("New inbox", self.db.data["mail"]["status"])
            await providers.refresh("test")
            self.assertEqual(self.db.data["github"]["login"], "demo")
            await providers.stop()
        self.assertEqual(requests, ["/domains", "/accounts", "/token", "/me", "/user"])


class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_private(self):
        with tempfile.TemporaryDirectory() as root:
            db = Store(root)
            db.unlock(PHRASE, True)
            db.db.close()
            app = create_app(root)
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="https://test"
                ) as c,
            ):
                self.assertEqual((await c.post("/api/state", json={})).status_code, 403)
                c.headers["X-Relay"] = "1"
                self.assertEqual((await c.post("/api/state", json={})).status_code, 401)
                self.assertEqual(
                    (await c.post("/api/login", json={"password": "no"})).status_code,
                    401,
                )
                res = await c.post("/api/login", json={"password": PHRASE})
                self.assertIn("HttpOnly", res.headers["set-cookie"])
                self.assertIn("Secure", res.headers["set-cookie"])
                self.assertNotIn(PHRASE, res.text)
                result = await c.post(
                    "/api/vault",
                    json={"name": "synthetic", "password": "synthetic-only-secret"},
                )
                self.assertEqual(result.status_code, 200)
                self.assertNotIn("synthetic-only-secret", result.text)
                await c.post("/api/logout", json={})
                self.assertEqual((await c.post("/api/state", json={})).status_code, 401)
                self.assertIsNone(app.state.engine.store.key)


class MappingTests(unittest.IsolatedAsyncioTestCase):
    async def test_map_preview_and_session_rejection(self):
        with tempfile.TemporaryDirectory() as root:
            app = create_app(root, demo=True)
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="https://test"
                ) as client,
            ):
                client.headers["X-Relay"] = "1"

                async def req(a, **params):
                    resp = await client.post("/api/" + a, json=params)
                    self.assertEqual(resp.status_code, 200)
                    return resp.json()

                data = await req("login")
                flow = data["flows"][0]
                run = (await req("begin", id=flow["id"], mode="map"))["active"]
                rid = run["id"]
                view = await req("frame", id=rid)
                self.assertEqual(view["boxes"][0]["key"], "join")
                import shutil

                if shutil.which("tesseract"):
                    suggestion = (await req("recognize", id=rid))["suggestion"]
                    self.assertEqual(suggestion["key"], "join")
                await req("label", id=rid, key="join", text="Start signup")
                await req("switch", id=rid)
                await req("step", id=rid, op="join")
                await req("switch", id=rid)
                state = await req("control", id=rid, op="finish")
                self.assertEqual(state["flows"][0]["labels"], {"join": "Start signup"})
                rid = (await req("begin", id=flow["id"], mode="preview"))["active"][
                    "id"
                ]
                res = await client.post("/api/step", json={"id": rid, "op": "join"})
                self.assertEqual(res.status_code, 400)
                await req("control", id=rid, op="stop")
                self.assertEqual(
                    (
                        await client.post("/api/mail", json={"password": "test"})
                    ).status_code,
                    400,
                )
