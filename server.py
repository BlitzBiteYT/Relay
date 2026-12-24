import argparse
import asyncio
import base64
import getpass
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from touchloop import Touchloop
from engine import MODES, Engine, check, get, step_of, validate
from registration import dashboard_site
from recorder import Recorder
from playwright.async_api import Error as BrowserError
from reports import REPORT_FIELDS, configure, copied_result, deliver, valid_recipient
from services import MAIL_APIS, Providers, read_inbox, availability
from site_checks import check_site, load_sites
from store import ACTIONS, READ, Store, template, uid

HERE = Path(__file__).resolve().parent
BASE = Path(os.getenv("RELAY_HOME", Path.home() / ".local/share/relay"))
os.umask(0o077)


def demo_unlock(db):
    path = db.root / "preview.key"
    if not path.exists():
        with path.open("x") as f:
            f.write(secrets.token_urlsafe(32))
    db.unlock(path.read_text(), not db.db.execute("SELECT 1 FROM state").fetchone())


def replay_tape(tape, use_mailbox, mail, *, connected_only=False):
    # Older tapes used the same action for default and explicitly chosen test mail.
    if connected_only or (use_mailbox and not tape.get("explicitEmail")):
        replace = ("email", "freshDuck") if connected_only else ("email",)
        tape = dict(tape, events=[
            dict(e, action="mail") if e["type"] == "control" and e["action"] in replace else e
            for e in tape["events"]
        ])
    check(not any(e["type"] == "control" and e["action"] == "freshDuck" for e in tape["events"]),
          "This recording uses a retired email action. Choose a connected inbox or record again.")
    if any(e["type"] == "control" and e["action"] == "mail" for e in tape["events"]):
        check(mail and mail.get("address"), "Connect a mailbox under Inboxes before replaying.")
    return tape


def create_app(root, demo=False):
    db = Store(root)
    sites = {} if demo else load_sites(Path(root).parent / "sites.json")
    engine = Engine(db, demo=demo)
    legacy = Recorder()
    recorder = Touchloop()
    external = Providers(db)
    mutex = asyncio.Lock()
    sessions = {}
    failures = []

    def recover():
        if engine.active:
            engine.mark(
                engine.active, "paused", "Interrupted. Resume your saved session."
            )
        if db.data["mail"]:
            external.listen()

    async def lock():
        await legacy.close()
        await recorder.close()
        await external.stop()
        await engine.shutdown()
        db.lock()
        sessions.clear()

    async def expire():
        while True:
            await asyncio.sleep(30)
            async with mutex:
                if recorder.owner and time.monotonic() - recorder.last > 90:
                    await recorder.close()
                if (
                    not demo
                    and db.data
                    and max(sessions.values(), default=0) < time.time()
                ):
                    await lock()

    @asynccontextmanager
    async def lifespan(app):
        if demo:
            demo_unlock(db)
            recover()
        task = asyncio.create_task(expire())
        yield
        task.cancel()
        await lock()
        db.db.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = engine

    @app.middleware("http")
    async def security(req, call):
        if req.method == "POST" and (
            req.headers.get("x-relay") != "1"
            or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        ):
            return JSONResponse({"error": "Use the dashboard."}, 403)
        res = await call(req)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'self' https://chatgpt.com https://*.chatgpt.com",
            }
        )
        return res

    @app.get("/")
    async def home():
        return FileResponse(HERE / "static/index.html")

    app.mount("/static", StaticFiles(directory=HERE / "static"))

    def snapshot():
        data = db.data
        mail = data["mail"]
        github = data["github"]
        return dict(
            demo=demo,
            reportFields=list(REPORT_FIELDS),
            reportRecipient=(data.get("smtp") or {}).get("recipient", "") if not demo else "",
            emailReady=not demo and bool(data.get("smtp")),
            flows=data["flows"],
            ops=ACTIONS,
            fields=READ,
            vault={k: v["name"] for k, v in data["vault"].items()},
            accounts=[
                dict(
                    id=k,
                    site=a["flow"]["site"],
                    address=a["address"][:6] + "•••@" + a["address"].split("@")[1],
                    result=a["result"],
                    checked=a["checked"],
                )
                for k, a in reversed(list(data["accounts"].items()))
            ],
            active=engine.public(engine.active) if engine.active else None,
            runs=[engine.public(r) for r in data["runs"][:100]],
            mailProviders=list(MAIL_APIS),
            mail=dict(provider=mail.get("provider", "Mail.tm"), **{k: mail[k] for k in ("status", "address", "paused")})
            if mail
            else None,
            github={k: github[k] for k in ("login", "result", "checked")}
            if github
            else None,
            latestSignup=data.get("latestSignup") if not demo else None,
            recording=legacy.summary(),
            recordings=[dict(id=item["id"], name=item["name"], url=item["url"],
                             count=len(item["steps"])) for item in data.get("recordings", [])],
            signupSites=[name for name, site in sites.items() if "signup" in site],
            sites={name: data.get("checks", {}).get(name) for name in sites},
            device=external.device,
            alert=external.alert,
        )

    async def touch(x, token):
        check(not legacy.session, "Stop the site recorder first.")
        check(not demo and not engine.active, "Use an idle private workspace.")
        op = x["op"]
        tapes = db.data.get("touchloop", {})
        if op == "list":
            return {"items": [dict(id=k, url=v["url"], created=v["created"],
                                   guided=v.get("guided", False), legacyEmail=not v.get("explicitEmail"),
                                   reports=["Review required" for e in v["events"]
                                            if e.get("action") == "copyReport"],
                                   fills=sorted({e["action"] for e in v["events"]
                                                 if e["type"] == "control" and
                                                 e["action"] in ("email", "mail", "password", "freshDuck")}))
                              for k, v in reversed(tapes.items())]}
        if op == "delete":
            check(not recorder.owner and x["id"] in tapes)
            del tapes[x["id"]]
            db.save()
            return {}
        owner = (token, x["tab"])
        check(isinstance(owner[1], str) and 0 < len(owner[1]) <= 64)
        if op == "connectedInbox":
            check(not recorder.owner or recorder.owner == owner, "Another tab owns the recorder.")
            return await read_inbox(db.data.get("mail"), x.get("message"))
        if op == "record":
            check(len(tapes) < 40, "Delete a recording to make space.")
            await recorder.start(owner, x["url"], guided=x.get("guided") is True, data=db.data)
            return {}
        if op == "play":
            tape = replay_tape(tapes[x["id"]], x.get("useMailbox") is True, db.data.get("mail"),
                               connected_only=x.get("connectedOnly") is True)
            await recorder.start(owner, tape["url"], tape, x["speed"], data=db.data)
            return {}
        check(recorder.owner == owner, "Recorder session ended.")
        if op == "inbox":
            check(recorder.mode == "code", "Inbox is available during code entry only.")
            return await read_inbox(recorder.controls.current_mail, x.get("message"))
        if op == "frames":
            # Bind to this specific run, even if the same tab starts another one.
            page = recorder.page

            async def frames():
                sent = 0
                while (recorder.owner == owner and recorder.page is page
                       and sessions.get(token, 0) > time.time()):
                    if recorder.serial != sent:
                        sent = recorder.serial
                        yield f"{sent}:{recorder.frame}\n"
                    await asyncio.sleep(1 / 30)

            return StreamingResponse(frames(), media_type="application/octet-stream",
                                     headers={"X-Accel-Buffering": "no"})
        if op == "tick":
            return await recorder.tick(x["events"], x["seen"], x.get("manual") is True)
        check(op in ("save", "stop"))
        if op == "save":
            await recorder.scroll_checkpoint()
        key = recorder.save(db) if op == "save" else None
        await recorder.close()
        return {"id": key}

    async def dispatch(action, x):
        if action in ("begin", "check", "quickSignup", "sitecheck", "register"):
            check(not recorder.owner, "Stop Touchloop first.")
        d = db.data
        r = engine.active
        if legacy.session:
            check(action not in ("begin", "check", "register", "sitecheck", "quickSignup"),
                  "Finish the site recording in Live recorder first.")
        if action == "recorder":
            check(not recorder.owner, "Stop Touchloop first.")
            check(not demo and not engine.active, "Use an idle private workspace.")
            try:
                frame = await legacy.command(x["op"], x, d.setdefault("recordings", []))
            except BrowserError:
                raise ValueError("Browser action failed. Check the URL or refresh the view.") from None
            if frame is not None:
                return frame
            if x["op"] not in ("save", "delete"):
                return snapshot()
        elif action == "save":
            inp = x["flow"]
            check(
                inp["site"] in ("orbit", "grove")
                and type(inp["timeout"]) is int
                and type(inp["delay"]) is int
            )
            check(
                isinstance(inp["fields"], list)
                and isinstance(inp["steps"], list)
                and isinstance(inp["name"], str)
            )
            flow = template(inp["site"])
            flow["repeat"] = inp.get("repeat", 1)
            for k in ("name", "scenario", "timeout", "delay", "fields", "steps"):
                flow[k] = inp[k]
            validate(flow, d["vault"])
            if inp.get("id"):
                old = get(d["flows"], inp["id"])
                check(
                    old["site"] == flow["site"]
                    and (not r or r["flow"]["id"] != old["id"]),
                    "Stop the current session to edit.",
                )
                old.update(flow, id=old["id"], labels=old["labels"])
            else:
                check(len(d["flows"]) < 50, "Workflow limit reached.")
                d["flows"].append(flow)
        elif action == "begin":
            check(x["mode"] in MODES | {"run"})
            await engine.begin(get(d["flows"], x["id"]), x["mode"])
        elif action == "check":
            a = d["accounts"][x["id"]]
            await engine.begin(a["flow"], "check", a)
        elif action == "control":
            check(r and r["id"] == x["id"], "Session changed. Refresh the dashboard.")
            await engine.control(x["op"], x.get("arg"))
        elif action == "switch":
            check(
                r
                and r["id"] == x["id"]
                and r["mode"] in {"browse", "map"}
                and r["state"] == "interactive"
            )
            r["mode"] = "map" if r["mode"] == "browse" else "browse"
        elif action in ("step", "frame", "label", "move", "recognize"):
            check(
                r and r["id"] == x["id"] and engine.lab.alive(),
                "Open the session first.",
            )
            check(
                r["state"] in ("interactive", "paused", "challenge"),
                "Wait for the current step.",
            )
            if action == "recognize":
                check(r["mode"] == "map" and r["state"] == "interactive")
                return {"suggestion": await engine.lab.recognize()}
            if action == "frame":
                png, boxes, scroll = await engine.lab.view()
                return dict(
                    image=base64.b64encode(png).decode(), boxes=boxes, scroll=scroll
                )
            if action == "label":
                check(
                    r["mode"] in {"record", "map"}
                    and x["key"] in ACTIONS
                    and len(x["text"]) <= 40
                )
                check(isinstance(x["text"], str))
                r["flow"]["labels"][x["key"]] = x["text"]
                if r["mode"] == "map":
                    r["mapping"] = True
            elif action == "move":
                await engine.lab.scroll(int(x["value"]))
            else:
                await engine.interact(
                    r, step_of(x["op"], x.get("value", ""), d["vault"])
                )
        elif action == "vault":
            check(
                not demo
                and 0 < len(x["name"]) <= 35
                and 12 <= len(x["password"]) <= 128,
                "Use a name and at least 12 characters.",
            )
            d["vault"][uid()] = dict(name=x["name"], secret=x["password"])
        elif action == "state":
            return snapshot()
        else:
            check(
                not demo,
                "Real services and private passwords are disabled in the demo.",
            )
            if action == "mailAvailability":
                return await availability()
            if action in ("mail", "connectMail") or (action == "disconnect" and x.get("service") == "mail"):
                check(not recorder.owner and not legacy.session, "Finish recording before switching inboxes.")
            if action == "mail":
                await external.mailbox(x["password"], x.get("provider", "Mail.tm"))
            elif action == "connectMail":
                await external.connect_mailbox(x["address"].strip(), x["password"], x.get("provider", "Mail.tm"))
            elif action == "listen":
                check(d["mail"])
                external.listen()
            elif action == "ack":
                check(d["mail"])
                d["mail"].update(
                    paused=False, status="Manual verification acknowledged"
                )
            elif action == "quickSignup":
                check(not engine.active, "Stop the active browser session first.")
                check(d.get("smtp"), "Configure report email with sh vm.sh setup first.")
                recipient = x["recipient"].strip()
                check(valid_recipient(recipient), "Enter one report email address.")
                field = x.get("field", "Status")
                check(field in REPORT_FIELDS, "Choose a supported result field.")
                site = await dashboard_site(x["url"].strip(), sites)
                details = {}
                result = await check_site(site, details)
                verified = result.startswith("Verified test account")
                details["Status"] = "Verified" if verified else "Verification not confirmed"
                copied = copied_result(field, details.get(field, "Unavailable"))
                body = "\n".join([
                    f"Site: {urlsplit(site['url']).hostname}",
                    time.strftime("Checked: %Y-%m-%d %H:%M:%S UTC", time.gmtime()),
                    "Signup: " + details["Status"],
                    "Copied result: " + copied,
                    *(f"{key}: {details.get(key, 'Unavailable')}" for key in ("Plan", "Region", "Renewal")),
                ])
                latest = d["latestSignup"] = dict(
                    url=site["url"], recipient=recipient, field=field, result=result, body=body,
                    delivery="Delivery unconfirmed",
                )
                db.save()
                try:
                    await asyncio.to_thread(
                        deliver, dict(d["smtp"], recipient=recipient), body, uid(), signup=True
                    )
                except Exception:
                    pass  # Keep an uncertain delivery visible. Never retry registration.
                else:
                    latest["delivery"] = "Accepted by SMTP server"
            elif action in ("sitecheck", "register"):
                check((action == "register") == ("signup" in sites.get(x["name"], {})),
                      "Site configuration changed. Refresh before continuing.")
                name = x["name"]
                check(name in sites, "Unknown site.")
                check(not engine.active, "Stop the active browser session first.")
                result = await check_site(sites[name])
                d.setdefault("checks", {})[name] = dict(
                    result=result, checked=time.time(), url=sites[name]["url"]
                )
            elif action == "github":
                await external.github(x["client"])
            elif action == "refresh":
                await external.refresh()
            elif action == "disconnect":
                check(x["service"] in ("mail", "github"))
                await external.stop()
                d[x["service"]] = None
                if d["mail"]:
                    external.listen()
            else:
                raise ValueError("Unknown command.")
        db.save()
        return snapshot()

    @app.post("/api/{action}")
    async def api(action: str, request: Request):
        if len(await request.body()) > 65536:
            return JSONResponse({"error": "Request too large"}, 413)
        async with mutex:
            token = request.cookies.get("relay", "")
            now = time.time()
            try:
                x = await request.json()
                if action == "login":
                    if not demo:
                        failures[:] = [t for t in failures if t > now - 60]
                        check(len(failures) < 5, "Too many attempts. Wait one minute.")
                        try:
                            if db.data:
                                # Check the key without replacing running state.
                                probe = Store(db.root)
                                try:
                                    probe.unlock(x["password"])
                                finally:
                                    probe.db.close()
                            else:
                                db.unlock(x["password"])
                                recover()
                        except Exception:
                            failures.append(now)
                            return JSONResponse({"error": "Unlock failed."}, 401)
                    token = secrets.token_urlsafe(32)
                    sessions[token] = now + 8 * 3600
                    response = JSONResponse(snapshot())
                    secure = (
                        request.url.hostname not in ("localhost", "127.0.0.1")
                        or request.url.scheme == "https"
                    )
                    response.set_cookie(
                        "relay",
                        token,
                        httponly=True,
                        secure=secure,
                        samesite="lax",
                        max_age=28800,
                    )
                    return response
                if sessions.get(token, 0) < now:
                    return JSONResponse(
                        {"locked": True, "demo": demo},
                        200 if demo and action == "state" else 401,
                    )
                if action == "logout":
                    sessions.pop(token, None)
                    if not demo:
                        await lock()
                    res = JSONResponse({"locked": True, "demo": demo})
                    res.delete_cookie("relay")
                    return res
                if action == "touch":
                    return await touch(x, token)
                return await dispatch(action, x)
            except (KeyError, TypeError, AttributeError, IndexError, OverflowError):
                return JSONResponse(
                    {"error": "Invalid selection or missing data."}, 400
                )
            except ValueError as e:
                return JSONResponse(
                    {
                        "error": str(e)
                        if type(e) is ValueError
                        and not any(c in str(e) for c in ["'", "\n"])
                        else "Invalid value."
                    },
                    400,
                )
            except Exception:
                return JSONResponse(
                    {
                        "error": "Could not complete the action. Check the connection and session."
                    },
                    409,
                )

    return app


async def seed():
    db = Store(BASE / "demo")
    demo_unlock(db)
    worker = Engine(db, demo=True)
    try:
        if not db.data["runs"]:
            for flow in db.data["flows"]:
                r = await worker.begin(flow)
                if worker.task:
                    await worker.task
                check(r["state"] == "completed", r["message"])
    finally:
        await worker.shutdown()
        db.db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["init", "serve", "seed", "email"])
    p.add_argument("--if-missing", action="store_true", help="Skip existing SMTP configuration")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--data-dir", type=Path, default=BASE)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", default=3000, type=int)
    args = p.parse_args()
    BASE = args.data_dir
    if args.command in ("serve", "email", "init", "seed"):
        import fcntl

        BASE.mkdir(parents=True, mode=0o700, exist_ok=True)
        guard = (
            BASE
            / (
                "demo.lock"
                if args.command == "seed" or args.command == "serve" and args.demo
                else "private.lock"
            )
        ).open("a")
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Stop the running server before changing this workspace.")
    if args.command == "email":
        db = Store(BASE / "private")
        try:
            db.unlock(getpass.getpass("Private vault passphrase: "))
        except Exception:
            raise SystemExit("Unlock failed. Run python server.py init if needed.")
        if not args.if_missing or not db.data.get("smtp"):
            configure(db)
        db.db.close()
    elif args.command == "init":
        phrase = getpass.getpass("New private passphrase (16+ characters): ")
        if len(phrase) < 16 or phrase != getpass.getpass("Confirm passphrase: "):
            raise SystemExit("Passphrases did not match or were too short.")
        Store(BASE / "private").unlock(phrase, True)
        print("Vault created. Start with python server.py serve")
    elif args.command == "seed":
        asyncio.run(seed())
    else:
        uvicorn.run(
            create_app(BASE / ("demo" if args.demo else "private"), args.demo),
            host=args.host,
            port=args.port,
            access_log=False,
        )
