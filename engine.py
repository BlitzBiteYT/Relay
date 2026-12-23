import asyncio
import copy
import time

from mocks import Lab
from reports import REPORT_FIELDS, report
from store import ACTIONS, READ, SITES, uid

DONE = {"completed", "stopped", "skipped"}
MODES = {"browse", "map", "record", "preview"}
SCENARIOS = {"normal", "challenge", "missing", "expired"}
ORDER = ["join", "email", "password", "submit", "code", "verify", "read"]


def check(condition, message="Invalid selection."):
    if not condition:
        raise ValueError(message)


def get(items, key):
    found = next((x for x in items if x["id"] == key), None)
    check(found, "Item not found.")
    return found


def step_of(op, value, vault):
    check(op in ACTIONS)
    value = str(value)
    if op == "scroll":
        value = str(max(0, min(2000, int(value))))
    elif op == "report":
        check(value in REPORT_FIELDS, "Choose a supported test result.")
    elif op == "password":
        check(value in vault, "Choose a vault entry.")
    elif op == "name":
        check(
            0 < len(value.strip()) <= 45, "Use a short, non-sensitive workspace name."
        )
    elif op == "region":
        check(value in ("Europe", "Americas", "Asia Pacific"))
    else:
        value = ""
    return {"op": op, "value": value}


def validate(flow, vault, runnable=False):
    check(flow["site"] in SITES and flow["scenario"] in SCENARIOS)
    check(
        0 < len(flow["name"].strip()) <= 60
        and 1 <= flow["timeout"] <= 600
        and 0 <= flow["delay"] <= 600
    )
    check(
        set(flow["fields"]) <= set(READ) and flow["fields"],
        "Select at least one result field.",
    )
    count = flow.setdefault("repeat", 1)
    check(type(count) is int and 1 <= count <= 20, "Choose 1 to 20 total test runs.")
    check(len(flow["steps"]) <= 100)
    flow["steps"] = [step_of(s["op"], s.get("value", ""), vault) for s in flow["steps"]]
    ops = [s["op"] for s in flow["steps"] if s["op"] != "scroll"]
    if "report" in ops:
        check(
            ops.count("report") == 1 and ops[-2:] == ["read", "report"],
            "Place one email step immediately after Collect account details.",
        )
        check(
            next(s["value"] for s in flow["steps"] if s["op"] == "report")
            in flow["fields"],
            "Also select the emailed field under Collect on completion.",
        )
        ops.pop()
    if runnable:
        check(
            len(ops) >= 7
            and ops[0] == "join"
            and ops[-4:] == ORDER[-4:]
            and set(ops[1:-4]) <= set(("email", "password", "name", "region"))
            and {"email", "password"} <= set(ops[1:-4]),
            "Start with registration, assign email and password, then create, wait, verify and collect.",
        )


class Engine:
    def __init__(self, store, demo=False):
        self.demo = demo
        self.store = store
        self.lab = Lab(store)
        self.task = None

    @property
    def data(self):
        return self.store.data

    @property
    def active(self):
        return next((r for r in self.data["runs"] if r["state"] not in DONE), None)

    def mark(self, r, state, msg):
        r.update(state=state, message=msg, updated=time.time())
        self.store.save()

    async def halt(self):
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.task = None

    async def shutdown(self):
        await self.halt()
        if self.data and self.active:
            self.mark(
                self.active,
                "paused",
                "Session closed. Resume from the last checkpoint.",
            )
        await self.lab.close()

    async def begin(self, flow, mode="run", account=None):
        check(not self.active, "Finish or stop the current session first.")
        if self.task and not self.task.done():
            await self.task
        check(mode in MODES | {"run", "check"})
        flow = copy.deepcopy(flow)
        validate(flow, self.data["vault"], mode == "run")
        if mode == "run" and any(step["op"] == "report" for step in flow["steps"]):
            check(
                self.demo or self.data.get("smtp"),
                "Set up email with python server.py email before starting.",
            )
        if mode == "record":
            flow["steps"] = []
        r = self.new_run(flow, mode, account)
        await self.resume(r)
        return r

    def new_run(self, flow, mode="run", account=None, number=1, batch=None):
        key = uid()
        fixture = account["fixture"] if account else key
        if not account:
            self.data["fixtures"][key] = {}
        r = dict(
            id=key,
            number=number,
            batch=batch or key,
            total=flow["repeat"] if mode == "run" else 1,
            report=None,
            fixture=fixture,
            flow=flow,
            mode=mode,
            stage="account" if account else "home",
            address=account["address"]
            if account
            else "lab-" + key + "@" + flow["site"] + ".test",
            started=time.time(),
            index=0,
            inputs={},
            result={},
            events=[],
            scroll=0,
        )
        if account:
            r["storage"] = account["storage"]
            flow["steps"] = [{"op": "read", "value": ""}]
        self.data["runs"].insert(0, r)
        self.mark(r, "starting", "Opening browser")
        return r

    def advance(self, r, state, message):
        # Commit the completed run and the next inbox in a single durable snapshot.
        r.update(state=state, message=message, updated=time.time())
        if r.get("number", 1) < r.get("total", 1) and state in ("completed", "skipped"):
            return self.new_run(
                copy.deepcopy(r["flow"]), number=r["number"] + 1, batch=r["batch"]
            )
        self.store.save()
        return None

    async def resume(self, r):
        check(not self.task or self.task.done(), "Already running.")
        if not self.lab.alive() or self.lab.run is not r:
            try:
                await self.lab.open(r)
            except Exception:
                self.mark(
                    r, "paused", "Browser unavailable. Check Chromium and resume."
                )
                raise ValueError(r["message"]) from None
            if (
                r["stage"] == "verify"
                and r["mode"] == "record"
                and r["flow"]["steps"]
                and r["flow"]["steps"][-1]["op"] == "code"
            ):
                r["flow"]["steps"].pop()
            if r["stage"] == "verify" and r["mode"] in {"run", "check"}:
                for i, s in enumerate(r["flow"]["steps"]):
                    if s["op"] == "code":
                        r["index"] = i
                        break
            if r["mode"] == "run" and r["stage"] == "account":
                r["index"] = max(
                    r["index"],
                    next(
                        i for i, s in enumerate(r["flow"]["steps"]) if s["op"] == "read"
                    ),
                )
        if r["stage"] == "challenge" or await self.lab.challenge():
            self.mark(r, "challenge", "Human check required. Open the live browser.")
            return
        if r["mode"] in MODES:
            self.mark(r, "interactive", "Ready for input")
        else:
            self.mark(r, "running", "Running workflow")
            self.task = asyncio.create_task(self.play(r))

    async def play(self, r):
        try:
            while True:
                steps = r["flow"]["steps"]
                while r["index"] < len(steps):
                    await self.execute(r, steps[r["index"]])
                    if r["state"] == "challenge":
                        return
                    await asyncio.sleep(0.28)
                check(r["result"], "No results collected. Review the workflow.")
                await self.lab.close_page()
                status = (r.get("report") or {}).get("state")
                following = self.advance(
                    r,
                    "completed",
                    "Account check complete" + (" · " + status if status else ""),
                )
                if not following:
                    return
                r = following
                await self.lab.open(r)
                self.mark(r, "running", "Running workflow")
        except asyncio.CancelledError:
            raise
        except ValueError as exc:
            self.mark(r, "paused", str(exc))
        except Exception:
            self.mark(
                r,
                "paused",
                "Page changed or session unavailable. Check the current step before resuming.",
            )

    async def execute(self, r, step):
        op = step["op"]
        f = self.lab.fixture
        if op == "report":
            check(
                r["mode"] == "run" and f.get("verified"),
                "Reports are for completed synthetic signups only.",
            )
            check(self.demo or self.data.get("smtp"), "Set up email before resuming.")
            await report(self.store, r, step["value"], self.demo)
        elif op == "submit" and f.get("accepted"):
            await self.lab.open(r)
            r["storage"] = await self.lab.checkpoint()
        elif op == "verify" and f.get("verified"):
            await self.lab.open(r)
        elif op == "scroll":
            await self.lab.scroll(step["value"])
            r["scroll"] = int(step["value"])
        else:
            check(
                await self.lab.contains(op),
                "Control not visible on this page. Review the workflow.",
            )
            if op in ("join", "submit", "verify"):
                if op == "submit":
                    check(
                        {"email", "password"} <= set(r["inputs"]),
                        "Assign the email and password first.",
                    )
                if op == "verify":
                    check(
                        await self.lab.code_entered(),
                        "Run the verification wait step first.",
                    )
                await self.lab.click(op)
                if op == "verify":
                    check(
                        f.get("verified"),
                        "Verification failed. Request a new test delivery.",
                    )
                r["storage"] = await self.lab.checkpoint()
            elif op == "code":
                self.mark(r, "waiting", "Waiting for synthetic email")
                await self.lab.fill_code()
            elif op == "read":
                check(f.get("verified"), "Verify your account first.")
                r["result"] = await self.lab.collect(r["flow"]["fields"])
                self.data["accounts"][r["fixture"]] = dict(
                    fixture=r["fixture"],
                    address=r["address"],
                    flow=copy.deepcopy(r["flow"]),
                    storage=await self.lab.checkpoint(),
                    result=r["result"],
                    checked=time.time(),
                )
            else:
                await self.lab.assign(step)
                r["inputs"][op] = step
        if r["mode"] == "record":
            # A redelivery replaces the previous test wait.
            if (
                op == "code"
                and r["flow"]["steps"]
                and r["flow"]["steps"][-1]["op"] == "code"
            ):
                r["flow"]["steps"].pop()
            # Consecutive scroll events have the same effect as their final position.
            if (
                op == "scroll"
                and r["flow"]["steps"]
                and r["flow"]["steps"][-1]["op"] == "scroll"
            ):
                r["flow"]["steps"].pop()
            r["flow"]["steps"].append(step)
        r["events"].append([time.time(), op])
        r["index"] += 1
        if r["stage"] == "challenge":
            self.mark(r, "challenge", "Human check required. Open the live browser.")
        else:
            self.mark(
                r, "interactive" if r["mode"] in MODES else "running", ACTIONS[op]
            )

    async def interact(self, r, step):
        check(
            r["state"] == "interactive" and r["mode"] in {"record", "browse"},
            "Switch to Record or Browse.",
        )
        check(len(r["events"]) < 100, "Finish this session before continuing.")
        if step["op"] == "code":

            async def wait():
                try:
                    await self.execute(r, step)
                except ValueError as e:
                    self.mark(r, "paused", str(e))
                except Exception:
                    self.mark(r, "paused", "Test delivery failed.")

            self.mark(r, "waiting", "Waiting for synthetic email")
            self.task = asyncio.create_task(wait())
        else:
            try:
                await self.execute(r, step)
            except ValueError as exc:
                if step["op"] == "verify" and self.lab.fixture.get("accepted"):
                    self.mark(r, "paused", str(exc))
                else:
                    raise

    async def control(self, action, arg=None):
        r = self.active
        check(r, "No active session.")
        if action in ("pause", "stop", "skip", "finish"):
            if action == "finish":
                check(r["mode"] in MODES and r["state"] == "interactive")
                if r["mode"] in ("record", "map") or r.get("mapping"):
                    validate(r["flow"], self.data["vault"])
                    get(self.data["flows"], r["flow"]["id"]).update(
                        copy.deepcopy(r["flow"])
                    )
            await self.halt()
            state = {
                "pause": "paused",
                "skip": "skipped",
                "stop": "stopped",
                "finish": "completed",
            }[action]
            if state in DONE:
                await self.lab.close_page()
                if r["fixture"] not in self.data["accounts"]:
                    self.data["fixtures"].pop(r["fixture"], None)
            following = self.advance(
                r,
                state,
                "Template saved"
                if action == "finish" and r["mode"] in ("record", "map")
                else state.capitalize(),
            )
            if following:
                await self.resume(following)
        elif action == "human":
            check(
                r["state"] == "challenge"
                and self.lab.alive()
                and r["stage"] == "challenge",
                "Resume to reopen the browser.",
            )
            check(type(arg) is int and arg in range(3))
            await self.lab.click("human", arg)
            if r["stage"] != "challenge":
                self.mark(r, "paused", "Challenge cleared. Press Resume.")
            else:
                self.mark(r, "challenge", "Try the human check again.")
        elif action == "retry":
            check(r["state"] == "paused" and r["stage"] == "verify")
            if not self.lab.alive():
                await self.lab.open(r)
            r["retry_delivery"] = True
            self.lab.issue()
            if r["mode"] == "run":
                r["index"] = next(
                    i for i, s in enumerate(r["flow"]["steps"]) if s["op"] == "code"
                )
            await self.resume(r)
        elif action == "resume":
            check(r["state"] in ("paused", "challenge"))
            await self.resume(r)
        else:
            raise ValueError("Unknown action.")

    def public(self, r):
        keys = (
            "id",
            "flow",
            "mode",
            "stage",
            "state",
            "message",
            "started",
            "updated",
            "index",
            "events",
            "result",
        )
        return {k: r[k] for k in keys} | {
            "number": r.get("number", 1),
            "total": r.get("total", 1),
            "report": r.get("report"),
            "address": r["address"][:6] + "•••@" + r["address"].split("@")[1],
        }
