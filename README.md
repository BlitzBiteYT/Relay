# Relay

Relay is a single-user, single-VM browser workflow lab and account monitor. The dashboard controls one Playwright browser session at a time. It includes two offline sites, a live recorder, a synthetic inbox, an encrypted vault and optional private integrations. No GitHub email list or cloud AI service is required.

## Codex Cloud

Connect this repository to your environment and enable an owner-only HTTP preview on port 3000. From the repository root, use Python 3.12 with sandboxed Chromium installed. Run these setup commands once in a new workspace.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip check
.venv/bin/python server.py seed --data-dir /workspace/relay-data
```

Start the synthetic dashboard with the following command and open the preview for this workspace.

```bash
.venv/bin/python server.py serve --demo --host 0.0.0.0 --port 3000 --data-dir /workspace/relay-data
```

The demo uses test accounts and previews email locally. Keep the preview private. For private mode, use the SSH settings for your new environment and follow the instructions below. Keep all vaults and session files outside the checkout.

[Dashboard](previews/desktop.png) · [Mobile](previews/mobile.png) · [Recorder](previews/recorder.png)

## Quick start on Linux

Use a regular Linux account with Python 3.12 and a working Chromium sandbox. These commands target Debian. Chromium in the system package and the bundled Playwright Chromium are alternatives. Relay prefers the system `chromium` command. Tesseract provides local OCR suggestions.

```bash
sudo apt-get update
sudo apt-get install -y python3-venv chromium tesseract-ocr tesseract-ocr-eng
# Run the remaining commands from the repository root.
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip check
python server.py seed
python server.py serve --demo
```

If your distribution has no Chromium package, install the browser with `python -m playwright install --with-deps chromium` inside the virtual environment. Ensure your VM permits sandboxed Chromium. Do not run it as root. A test browser launch is the first part of the seed command.

Visit [localhost on port 3000](http://127.0.0.1:3000/). Seeding runs Orbit and Grove once in a fresh demo. The demo signs visitors in automatically, permits synthetic data only, and disables external integrations and custom passwords. Keep it behind an owner-only Cloud preview or SSH tunnel. Never expose the demo on a public port.

## Try a workflow

1. Choose **Run** next to Orbit. The browser opens an isolated account, waits for a test delivery and checks account details. Grove uses six separate digit fields.
2. Open **Run history** and select a row for results and executed steps. Use **Accounts → Check again** to restore an existing session. This does not submit another registration.
3. Choose **New workflow**, select a site, name the template and choose the fields to collect. Save it. Each new registration has a separate synthetic address. Running or resuming an existing check reuses its session.
4. Use a workflow's **…** menu to browse, map or preview. In Map, select an outlined control and save a descriptive role. Switch to Browse to navigate. Use **Suggest button label with local OCR** to send only the known, static test button crop to local Tesseract. Preview cannot submit a form.
5. **Record** starts an empty recording for the selected template. Select the signup button, assign the email and password, optionally choose a workspace name and region, then confirm test account creation. On the verification screen select a code field, apply the wait step, then select **Verify email** after the synthetic delivery arrives. Select a result row to collect the fields configured in the editor. Use **Save & finish**. **Stop** discards an unsaved recording. Use a new template if you want to keep the original.
6. **Edit steps** supports inserting, changing, deleting and reordering steps with undo and redo. A runnable signup needs registration, email, vault password, submission, verification wait, confirmation and results in order. The prefilled templates demonstrate the sequence. Labels are descriptive. Values and actions are constrained to the relevant test controls.

The live view shows the current Playwright page with selectable overlays. It refreshes after each interaction. Scroll with a wheel, swipe or the arrow buttons. Consecutive vertical scroll movements combine into the last position. Credentials and code fields are masked. There is no system-wide input recorder. Keep custom names and labels free of secrets.

## Repeat synthetic signups and email a result

Open **Workflows → Edit steps**. Set **Total signup runs** to 1–20. Two means two registrations in total. Each uses a fresh synthetic inbox, account ID and browser context at Orbit or Grove. The VM processes one at a time. **Pause** holds the current run. **Skip** moves to the next run. **Stop** cancels the remainder. Resuming and checking an existing account do not consume new inboxes. No batch uses an external email service for registrations.

For reports, select **Add step → Copy result and email** after **Collect account details**. Choose a collected field from Status, Plan, Renewal, Notifications, Alert or Region. The email contains the test site, run number and selected structured result. It never uses the system clipboard, free-form workspace name, credentials, verification codes or email body text.

**Demo** shows the report under Run history without sending. In **private mode**, stop the server, initialize the vault once if needed, and run the following with the same data directory as the server.

```bash
python server.py email
python server.py serve --port 3100
```

Enter the SMTP hostname, port 465 (TLS) or 587 (STARTTLS), login email, one notification address you control and a dedicated app password. Settings are stored in the private vault. Re-run the email command with the server stopped to change them. Real sends require working outbound SMTP and your confirmation of the batch. One report is attempted per successful synthetic signup. An SMTP acceptance is not proof of final inbox delivery. A failure or interruption may leave delivery unconfirmed. Relay does not automatically retry that message because the server might already have accepted it.

For the configured Codex VM, `sh vm.sh setup` handles private initialization and email setup, then serves privately on 127.0.0.1 port 3100 using /workspace/relay-data. For later starts run `sh vm.sh`. Access the VM from your phone with an SSH port forward. Keep the SSH session open, or use the owner-only Cloud link for a separate demo.

## Verification and failure tests

- **Manual CAPTCHA** pauses at a local shape challenge. Open the live browser, follow the instruction yourself and press **Resume**. Resuming early leaves the run paused. Enable audio and optional browser notifications in **Settings** with the tab open. Mobile browser support varies.
- **Missing email** and **Expired code** exercise failure paths. Set a short timeout for a quick test. Use **Retry delivery** to simulate a fresh successful message for the current test. Normal polling is once per second with a default timeout of 120 seconds. Change the delay or timeout per workflow in seconds.
- Pause, stop or skip from the session controls. A server restart leaves unfinished work paused. Unlock if needed, open the session and press **Resume**. The mock server records a receipt before proceeding past a form submission. Recovery checks this receipt, restores cookies and reissues a synthetic delivery if needed. Real codes are never read by this mechanism.
- Each test origin is implemented inside Playwright using request interception. Only `orbit.test` and `grove.test` are supported, with a different form layout for each. There is no arbitrary URL runner. Unknown destinations and resource requests are blocked. Test codes stay in memory. The browser handles verification exclusively on synthetic forms.

## Private mode and SSH

Stop any server already using your chosen port or choose a different port. Initialize once. Choose a unique passphrase of at least 16 characters at the terminal prompts and keep it in your password manager. The dashboard uses it to unlock the private vault.

```bash
source .venv/bin/activate
python server.py init
python server.py serve --port 3100
```

On a local computer, forward the loopback port over SSH. Replace `my-vm` with your SSH host alias.

```bash
ssh -N -L 3100:127.0.0.1:3100 my-vm
```

Open [the private dashboard](http://127.0.0.1:3100/) on the device running the tunnel. For Codex Cloud, use **Set up SSH** in the desktop app to create the host alias. For mobile, use an SSH client with local forwarding or a configured owner-only HTTPS preview. The included Cloud preview is the synthetic demo. To run the private application on a separate owner-only HTTPS preview, configure its port and run `python server.py serve --host 0.0.0.0 --port 3100` only behind that access control. Never place a passphrase in the launch command. Cloud workspaces can sleep. The app does not promise continuous monitoring when the VM is offline.

Use a single server process per data directory. The default directory is `~/.local/share/relay`. To change it, pass the same `--data-dir /path/outside/the/source` option to every command, or set `RELAY_HOME`. The demo and private vault have separate subdirectories. On the supplied Cloud preview, the synthetic data directory is `/workspace/relay-data/demo`.

- Private records, session cookies, workflow configurations, passwords and results are sealed together in SQLite using AES-256-GCM with a random nonce per save. The passphrase derives a key with scrypt and a random salt. Private mode does not save that key. The demo stores a convenience key alongside demo data and must never hold secrets.
- Lock with the exit icon or **Settings → Lock workspace**. Sessions expire after eight hours. Locking pauses active work and clears server-side login sessions. The vault needs its passphrase after a restart. The application runs as a single trusted user. VM administrators and processes with access to unlocked process memory are inside the trust boundary.
- Back up the private SQLite file only with the service stopped. A lost passphrase cannot be recovered. Never commit runtime data, application secrets or real account information. Playwright tracing and server access logs are disabled. Do not enable browser debug logging on sessions with secrets.
- Vault entries are for dedicated test passwords. Workflows store opaque references. Use a separate password for any external mailbox.

## Optional real integrations

External calls require private mode and explicit user action. The application never creates third-party website accounts or replays captured login credentials across websites.

**Mail.tm** — In **Inboxes**, choose **Create Mail.tm inbox** for a permitted manual use. Supply a new dedicated password and keep a copy privately. Relay creates one external mailbox and shows the address in this authenticated view. Use **Open Mail.tm** to log in there yourself with that address and password. Handle verification on the real service yourself, then acknowledge it in Relay. The app checks mailbox storage metadata every 15 seconds while unlocked. An increase indicates possible incoming mail. It cannot tell which message arrived or whether it contains a code. No message body or verification code is collected. Disconnection removes the local link only. Manage the external mailbox separately at [Mail.tm](https://mail.tm/). Check its [API terms](https://docs.mail.tm/) and the destination site's rules. Temporary addresses may be rejected and are unsuitable for important accounts or recovery.

**GitHub** — To monitor your own account, enable device flow for your GitHub OAuth app. Choose **Accounts → Connect GitHub**, enter its client ID and authorize at the official GitHub device page. The short-lived device code is shown only during authorization. Relay requests `read:user`, then reads the authenticated profile on demand, including plan when available. Notifications are unavailable with this grant. Disconnecting removes the local link. Revoke the grant on GitHub as well if needed. There is no repository access or email-list import.

## Verification and maintenance

Run from the application directory with your virtual environment active.

```bash
python -m unittest discover -s tests -v
```

The suite starts disposable local services and Chromium. It exercises both code layouts, delayed, expired and missing mail, challenge handoff, resume after submission, mapping, preview, session separation, private authentication, encrypted storage and UI recording and replay. It checks 360, 390, 768 and 1440 pixel widths. Mail.tm and GitHub HTTP responses and SMTP delivery are simulated during tests. Tests also cover repeat counts, separate inboxes, skip and stop, report previews, delivery interruption and TLS selection. Live provider access requires a network connection, service availability and your authorization.

- `server.py` contains the FastAPI service, authentication and CLI.
- `engine.py` and `mocks.py` handle single-session execution and isolated test websites.
- `store.py` manages the encrypted snapshot. `services.py` handles optional private integrations.
- `static/` contains the responsive dashboard. All UI assets are local.
- `requirements.txt` pins the direct packages. `requirements.lock` includes the tested transitive set on Python 3.12 Linux.
