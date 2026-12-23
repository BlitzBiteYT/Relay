import tempfile
import unittest
from unittest.mock import patch

from engine import Engine, validate
from reports import deliver, report
from store import Store, template


class RepeatTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Store(self.dir.name)
        self.db.unlock("demo-only", True)
        self.e = Engine(self.db)
        self.flow = template("orbit")
        self.flow.update(repeat=2, delay=0)
        self.flow["steps"].append({"op": "report", "value": "Plan"})

    async def asyncTearDown(self):
        await self.e.shutdown()
        self.db.db.close()
        self.dir.cleanup()

    async def test_settings_and_private_gate(self):
        for x in [0, -1, 21, True, "2", 2.25]:
            with self.assertRaises(ValueError):
                validate(dict(self.flow, repeat=x), self.db.data["vault"], True)
        with self.assertRaisesRegex(ValueError, "Set up email"):
            await self.e.begin(self.flow)
        for field in ("Workspace", "password", "code", "Clipboard"):
            self.flow["steps"][-1]["value"] = field
            with self.assertRaises(ValueError):
                validate(self.flow, self.db.data["vault"])
        self.assertFalse(self.db.data["runs"])

    async def test_private_delivery_restart_and_no_rechecks(self):
        self.db.data["smtp"] = {"host": "mail.example.test", "password": "local-only"}
        with patch("reports.deliver") as send:
            first = await self.e.begin(self.flow)
            await self.e.task
            last = self.e.data["runs"][0]
            self.assertEqual(last["state"], "completed")
            self.assertEqual(len(self.e.data["runs"]), 2)
            self.assertEqual(send.call_count, 2)
            self.assertNotEqual(last["address"], first["address"])
            self.assertEqual(first["batch"], last["batch"])
            self.assertEqual(
                send.call_args.args[1], "Orbit test signup · run 2 of 2\nPlan: Pro"
            )
            self.assertNotIn("local-only", str(self.e.public(last)))
            # Simulate re-entry immediately after handoff, before the step counter advances.
            await report(self.db, last, "Plan", False)
            self.assertEqual(send.call_count, 2)
            account = self.e.data["accounts"][first["id"]]
            check_run = await self.e.begin(account["flow"], "check", account)
            await self.e.task
            self.assertEqual(send.call_count, 2)
            self.assertEqual(check_run["total"], 1)

    async def test_skip_then_stop(self):
        self.e.demo = True
        self.flow.update(repeat=3, scenario="challenge")
        r = await self.e.begin(self.flow)
        await self.e.task
        self.assertEqual(r["state"], "challenge")
        await self.e.control("skip")
        self.assertEqual(self.e.active["number"], 2)
        await self.e.control("stop")
        self.assertIsNone(self.e.active)
        self.assertEqual(len(self.e.data["runs"]), 2)

    async def test_unsure_smtp(self):
        self.db.data["smtp"] = {}
        r = {
            "site": "orbit",
            "flow": self.flow,
            "number": 1,
            "total": 2,
            "result": {"Plan": "Pro"},
            "id": "test",
        }
        with patch(
            "reports.deliver", side_effect=OSError("private smtp error")
        ) as send:
            await report(self.db, r, "Plan", False)
            await report(self.db, r, "Plan", False)
            self.assertEqual(r["report"]["state"], "Delivery unconfirmed")
            self.assertNotIn("private smtp", str(r["report"]))
            self.assertEqual(send.call_count, 1)

    async def test_setup_stays_private(self):
        from reports import configure

        credentials = [
            "smtp.example.test",
            "465",
            "owner@example.test",
            "reports@example.test",
        ]
        with (
            patch("builtins.input", side_effect=credentials),
            patch("reports.getpass.getpass", return_value="my-test-app-password"),
            patch("builtins.print"),
        ):
            configure(self.db)
        self.db.lock()
        self.db.unlock("demo-only")
        config = self.db.data["smtp"]
        self.assertEqual(config["recipient"], "reports@example.test")
        self.assertNotIn(
            b"my-test-app-password", (self.db.root / "relay.sqlite").read_bytes()
        )

    async def test_smtp_encryption(self):
        for port, api in [(465, "SMTP_SSL"), (587, "SMTP")]:
            with patch("reports.smtplib." + api) as smtp:
                deliver(
                    dict(
                        host="smtp.example.test",
                        port=port,
                        sender="owner@example.test",
                        recipient="alerts@example.test",
                        password="app-pass",
                    ),
                    "Status: Active",
                    "fakeid",
                )
                client = smtp.return_value.__enter__.return_value
                if port == 587:
                    client.starttls.assert_called_once()
                client.login.assert_called_once()
                letter = client.send_message.call_args.args[0]
                self.assertEqual(letter["To"], "alerts@example.test")
                self.assertNotIn("app-pass", letter.as_string())
                attachment, = letter.iter_attachments()
                self.assertEqual(attachment.get_filename(), "relay-result.txt")
                self.assertEqual(attachment.get_content().strip(), "Status: Active")
