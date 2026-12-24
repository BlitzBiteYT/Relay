# Relay

Relay is a single-user, single-VM browser workflow lab and account monitor. The dashboard controls one Playwright browser session at a time. It includes two offline sites, a live recorder, a synthetic inbox, an encrypted vault and optional private integrations. No GitHub email list or cloud AI service is required.

## Touchloop live recorder

[Mobile preview](previews/touchloop.png)

Unlock the private workspace and open **Live recorder** at `/#studio`. Finish any active workflow first. The recorder runs inside Relay with the existing Python dependencies. A phone only needs a browser and the existing private tunnel.

1. Enter a public HTTPS address for a site you have permission to use. Start with a domain and path, without a query string, fragment, credentials or custom port.
2. Press **Record**. The centered view streams a fresh Chromium tab at 390 × 844. Tap, drag, swipe with one finger or use a mouse wheel. Wait for scrolling to settle.
3. **Save** stores gestures, URLs, scroll positions and timings in the encrypted vault. Screenshots, typed text and the browser profile are excluded. URLs can contain secrets, so avoid sensitive pages. **Stop** discards the session. Leaving the recorder also discards unsaved gestures.
4. Select a recording, choose 0.5×, 1× or 2× and press **Replay**. Confirm only when safe. Playback repeats real actions, including submissions. **Stop** interrupts playback, and **×** deletes the selected recording.

### Repeat a DuckMail recording

Select a saved recording and choose **1 run** through **10 runs** beside the playback speed. Press **Replay** and check the count and destination before confirming. Each run can submit real forms. The count excludes the original recording.

To enable multiple runs, use **Email · Fresh DuckMail each run** for every email field and **Verification code · Auto-fill from fresh DuckMail** for the code field on an opted-in test site. Leave connected inbox reuse unchecked. Each replay starts a new browser session and requests a new inbox when it reaches the email step. Manual checkpoints and code fallback still pause the current run.

**Stop** cancels the remaining runs. An interrupted replay also ends the sequence. Completed runs count recordings that reached the last step, regardless of whether the site accepted the form. The selector resets to one after playback.

### Single verification field

For an opted-in test site, choose **Email · Fresh DuckMail each run** on the email field. Then select **Verification code · Auto-fill from fresh DuckMail** on a single text, telephone or number input. Save the recording to repeat this on replay. Filling a code may submit the form immediately.

Relay waits up to 60 seconds for one message whose sender domain matches the exact test host. For example, use `verify@app.example.com` for `https://app.example.com`. The sender address is a filter and does not prove identity. Put a labeled 4–8 digit code such as “Verification code is 012345” in the subject or plain text. Relay saves the step without the code. You can enter a code manually at any time. Ambiguous messages, additional challenges, connected inbox overrides and failed lookups use manual entry.

In Outline controls, tap a single text, telephone or number input and choose **Verification code · Ask me each run**. Paste a fresh code from your inbox and tap **Fill code**. Replay pauses for another code. Use 4–16 letters, digits or hyphens. The step stores the target field without the entered value. The destination site receives the code and may immediately submit it.

With a mailbox connected under **Inboxes**, tap **Inbox** in Touchloop before recording, while recording or during playback to read messages without leaving the recorder. While idle, check **Use this address for all email steps on next replay** to use the connected address in place of generated addresses for that replay only. The confirmation shows the address and the original recording stays unchanged. During recording, choose **Email · Connected inbox** on the outlined email field.

At a verification pause, Relay automatically displays the inbox used for the current code step. Tap a message, select and copy the code from its plain text, then paste it into **Verification code**. Use **Refresh** for delayed mail. Relay removes the panel on resume and never saves message bodies in recordings.

### Copy button reports

With SMTP configured and **Outline controls** on, select **Copy · Review & Email** and tap **Apply**. Relay clicks the button and opens an editable draft using the button’s declared text (`data-clipboard-text`) or visible non-input target (`data-clipboard-target`). This can differ from the final clipboard if the site modifies it. Relay does not monitor your phone or VM clipboard. If the button only uses JavaScript, paste the text manually or skip.

Review up to 4,096 characters, remove any private data and check the recipient. **Send .txt** attaches the reviewed text as `relay-result.txt` via your configured SMTP sender. **Skip** continues without sending. Saved steps remember the recipient of a confirmed send and the control reference, excluding the draft. Each replay pauses for fresh confirmation, including for older Copy reports. Mail.tm is receive-only.

### Manual CAPTCHA checkpoints

Tap a recognized CAPTCHA to pause. When **CAPTCHA · Paused** appears, complete the challenge yourself in the live preview and press **Resume**. Relay saves a checkpoint and excludes taps and swipes made during the pause. Replay waits at that checkpoint for you to complete verification again. The alert appears inside the open dashboard.

Detection uses visible controls and common widget identifiers. For a custom challenge, press **CAPTCHA** before interacting or assign **CAPTCHA · Pause for me** to an outlined button. Add checkpoints by recording a new run. Existing recordings are unchanged.

### Outline controls mode

[Outlined controls](previews/outline.png) · [Password prompt](previews/choice.png)

In **Live recorder**, check **Outline controls** before pressing **Record**. Green outlines mark fields and dropdowns. Purple outlines mark buttons, links and toggles. Tap an outline to choose an action. **Cancel** leaves the page untouched. Swipes scroll and taps outside the outlines do nothing.

- **Email · Connected inbox** is the default for email inputs when an inbox is connected. Replay uses the currently connected address shown in the confirmation. If a recording requires Mail.tm and the inbox is disconnected, reconnect it under **Inboxes** first.
- **Email · Fresh DuckMail each run** creates one temporary inbox on the first assigned field in each recording or replay on an opted-in test origin. For `https://app.example.com`, add a DNS TXT record at `_relay-recorder.app.example.com` with value `relay-duckmail=allow`. In the `example.com` DNS zone the relative name is `_relay-recorder.app`. Keep the record published. It applies to all paths on that exact host. This publicly signals consent to Fresh DuckMail for any Relay installation. The existing [file marker](static/relay-recorder.txt) still works. If it is absent, Relay queries Google Public DNS for the TXT name only. DNS changes can take time to propagate. Relay checks permission before creating the inbox, reuses it for further fresh-email fields within that run and shows it during verification. Choose automatic or manual entry as described under [Single verification field](#single-verification-field). The connected mailbox remains unchanged. Run-specific credentials stay in memory and access ends when the recorder closes. DuckMail controls expiry. Never use these addresses for account recovery.
- **Test only · @relay.test** generates a fresh test address per run. It is the default without a connected inbox. New recordings keep this choice on replay. Older recordings cannot distinguish an explicit test choice from the previous default, so replay offers the connected address when available. Check the confirmation before continuing. Saved recordings are unchanged.
- **Password** fills a password input with the test password you select from **Secure vault**. This sends the password to the displayed site. Use dedicated test credentials only. The recording references the vault entry and the recorder never uses the workspace unlock phrase.
- **Focus only** focuses a field. For a dropdown, choose an option. For a button, classify the click as a normal click, Next, Submit or Toggle. Each performs one click.

The mode checks visible controls on the main document of the initial loaded HTTPS origin. Embedded frames, shadow DOM, canvas controls and some custom widgets are unsupported. Changes to the URL, control identity or options can interrupt replay. The recorder never falls back to a coordinate tap in this mode. Leave the switch off for free gestures.

Coordinate replay depends on layout, navigation, timing and the initial state. The view supports one tab. Popups, typing, native pickers and multi-touch gestures are unsupported. A changed URL may interrupt playback. Each recording allows up to one hour and 20,000 events. The vault holds up to 40 recordings. The private recorder uses a loopback-only CONNECT proxy for public HTTPS destinations on port 443. If configured, an unauthenticated HTTP proxy from `HTTPS_PROXY` or `https_proxy` handles upstream connections and must enforce public-only destinations.

The demo remains offline. Recording on a synthetic workflow card still edits its test steps. Those steps and private gesture recordings are separate.

## Codex Cloud private workspace

Install the locked dependencies in .venv as shown below. From a local terminal with Codex signed in, replace ENV_ID with the current Cloud environment ID and run

```bash
ssh -t -L 127.0.0.1:3000:127.0.0.1:3100 -o ExitOnForwardFailure=yes -o 'ProxyCommand=codex tcp-tunnel --environment-id %n' agent@ENV_ID 'cd /workspace/Relay && sh vm.sh launch'
```

On first launch, choose a private passphrase of at least 16 characters at the terminal prompts. Keep the session open and unlock http://127.0.0.1:3000 in your local browser. Stop any existing local tunnel on port 3000 first.

The launch command checks the encrypted vault for outbound SMTP settings and prompts for them if needed. Use your sending provider's SMTP server and app password. Press Enter for the default workflow recipient if you only use dashboard signups. The dashboard email overrides it for a single signup. The launcher reuses a local Mailpit or starts the installed binary for the session. Follow the Mailpit routing instructions below before registering.

### Record your own site

1. Unlock the private dashboard and open **Live recorder → Record my site**. Paste a public HTTPS URL you own, such as `https://staging.example.com/signup`. Use a direct URL without credentials, custom port, query or fragment. No sites.json entry or outbound SMTP login is needed.
2. Tap outlined links, buttons and form controls in the VM browser. Use the arrow buttons to scroll. **Refresh view** updates the screenshot without reloading the site. Actions happen immediately, including form submissions.
3. Use disposable test text only. For an unrecognized text field, **Fill with** lets you choose a generated test email, generated password or Mailpit code instead. For codes, route staging mail to this VM's Mailpit first. The sender domain must match the starting hostname and the recipient must be the @relay.test address generated in this session.
4. Choose **Save recording** and name it. **Replay** repeats the steps in a fresh browser, including any submissions. It stops if a recorded control cannot be matched. Review the resulting page before closing. Closing without saving discards the unsaved steps.

The private vault stores the starting URL, control selectors, labels, selected options and ordinary test text. Keep secrets out of these. Generated credentials and Mailpit codes are filled at runtime. The browser uses a single tab with same-origin GET and POST requests. Cross-origin assets, SSO, embedded frames, file uploads, WebSockets and custom canvas controls may prevent recording. The recorder refreshes after each step. Dynamic layouts or changing control labels may require a new recording. The demo only supports the offline workflows.

**Interactive preview** keeps the recorder browser open as you navigate. For sites that use external assets, download [relay-recorder.txt](static/relay-recorder.txt) from **Record my site** and serve it once per hostname at `https://your-host/.well-known/relay-recorder.txt`. Return the file directly with HTTP 200, without redirects or HTML. Keep it there while recording is enabled. Relay checks it automatically on each new recording and replay. Removing it disables this option for future sessions.

Alternatively, return this HTTP response header on every HTML page in the recording.

```http
X-Relay-Recorder: allow
```

Start a new recording after enabling either option. Relay switches to a 390 × 844 viewport and allows anonymous HTTPS requests for external scripts, stylesheets, fonts and images. Other requests remain limited to the starting origin. Use **Interactive preview** to refresh the current view, **Zoom in** for small controls and the arrows to scroll. Tap an outlined field, type test text and press Enter or **Apply and record**. Save as usual. Replay requires the site to keep opting in. External authentication pages, CAPTCHA challenges and cross-origin frames are outside this recorder.

On sites with neither option, **Page preview** displays a separate read-only mobile snapshot of the original URL. Relay tries it automatically after a blank recording frame. Public scripts, styles, images and fonts may load from other HTTPS hosts. The preview uses no recorder cookies or saved steps, blocks form submissions and closes after capture. Zoom or scroll to inspect the image. **Refresh view** returns to the recorder. Use **Open original page in browser** for interactive third-party pages.

### Two-field signup

In **Accounts → New signup test**, enter the HTTPS signup URL of your staging site and the report email, then choose **Register and email report**. Each click runs once. The optional **Copy result and email** menu defaults to Status and can select Plan, Renewal, Region, Notifications or Alert. The latest report appears on Accounts. The email body and `relay-signup.txt` contain the site hostname, UTC time, verification outcome, selected result and available plan, region and renewal. The existing workflow email step also attaches its result as `relay-result.txt`. SMTP acceptance does not guarantee inbox delivery.

The automatic path uses a public HTTPS hostname with no custom port, query or fragment. It expects standard same-origin forms with one email input, up to two password fields, a single code input and one submit button per form. Mailpit must receive a unique 4–8 digit code from the signup hostname (for example, qa@staging.example.com for staging.example.com). Show a visible verified marker such as `#verified`, `[data-test="verified-account"]` or “Email verified”. Show account details as visible labeled lines such as `Plan: Pro` and `Region: Europe` on that page. Only recognized values from registration.py are copied. Missing or ambiguous details appear as Unavailable. No passwords, verification codes, inbox messages or arbitrary page text are emailed.

### Optional site configuration

For custom selectors or another sender, the dashboard uses a configured signup entry matching the exact URL. For read-only field checks, create `/workspace/relay-data/sites.json` on the VM (or `$RELAY_HOME/sites.json` for custom installations). Replace these examples with your own test pages and restart the private server.

```json
{
  "Store": {"url": "https://store.example.test/verify"},
  "Portal": {"url": "https://portal.example.test/check", "selector": "#verificationCode"}
}
```

Choose **Check code field** on each site. The VM opens a fresh sandboxed Chromium session, permits same-origin GET requests and checks for exactly one visible, editable field. By default it matches inputs with autocomplete one-time-code or name code or otp. Supply a CSS selector for other markup. Use direct test pages without secrets in the URL. Pages requiring a previous login, cross-origin scripts or POST requests need a dedicated test page. Checks do not request, retrieve or submit codes. Orbit and Grove remain offline browser tests.

### Register and verify a staging account with Mailpit

Install Mailpit on the VM (tested with v1.35.1). If running without the launch command, in a separate VM terminal run `cd /workspace/Relay && sh vm.sh mailpit` and leave it running. The launcher uses `/workspace/relay-tools/mailpit`, a binary specified by `MAILPIT_BIN`, or mailpit on PATH. Skip this step if Mailpit is already running on the following ports.

Configure your staging application's SMTP transport to deliver test mail to the VM's Mailpit on loopback port 1025. For a remote staging app, use a private tunnel from that host to the VM. Loopback on the staging host alone cannot reach the VM. Keep the SMTP service and Mailpit API (127.0.0.1 port 8025) private. Use a test-only instance without outbound forwarding. Staging must accept addresses ending in @relay.test.

Add a signup entry to sites.json and restart Relay. Use the signup URL and your site's actual CSS selectors and sender.

```json
{
  "Store QA": {
    "url": "https://staging.example.test/signup",
    "selector": "#verificationCode",
    "signup": {
      "email": "#email",
      "password": "#password",
      "confirm": "#repeat-password",
      "submit": "#create-account",
      "sender": "accounts@example.test",
      "digits": 6,
      "verify": "#verify",
      "success": "[data-test='verified-account']"
    }
  }
}
```

Omit password and confirm selectors for fields your form doesn't have. The top-level selector identifies the single code input. Choose a success element only shown after verification. Use same-origin GET/POST pages without third-party dependencies. The test leaves challenges and additional signup fields to the site operator.

In private **Accounts**, choose **Register test account** and confirm. Each click creates one new test address and a random throwaway password. Relay checks Mailpit before signup, waits up to 45 seconds for mail addressed only to that recipient from the specified sender, and requires one distinct numeric code of the configured length (4–8 digits, default 6) in the message text. It fills the code, clicks verify and waits for the success element. No external inbox is read.

Relay stores the latest result and test address in the private vault. It does not retain the password, code or message. Mailpit retains mail according to its own settings. A failed run can leave an unverified account. Check staging before retrying and clean up test accounts there.

Run the end-to-end test with `RELAY_TEST_MAILPIT=/workspace/relay-tools/mailpit .venv/bin/python -m unittest discover -s tests -p test_registration.py -v`. It starts a separate Mailpit on loopback ports 11025 and 18025 and a temporary signup server.

## Optional Codex Cloud demo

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
- Each offline workflow origin is implemented inside Playwright using request interception. Only `orbit.test` and `grove.test` are supported, with a different form layout for each. There is no arbitrary URL runner. Unknown destinations and resource requests are blocked. Test codes stay in memory. The private Mailpit signup check is separate from these offline workflows.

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

**Temporary inboxes** — In **Inboxes**, select **Check availability** to query public domains at [Mail.tm](https://mail.tm/), [DuckMail](https://www.duckmail.sbs/en) and [Mail.gw](https://mail.gw/). A listed domain does not guarantee account creation or delivery. Select **Create inbox** or **Connect existing** under your chosen provider. Use a different dedicated password for each provider. Relay stores the active mailbox login in the encrypted vault. Existing connections without a provider label continue to use Mail.tm.

To switch, finish any recording, save your current login in a password manager, then disconnect and choose another provider. Disconnect removes the local link only. Relay never switches automatically. The recorder uses the connected address and shows recent messages during manual code entry. Background monitoring checks the latest message ID for DuckMail and storage usage for the other providers. Temporary mail can expire and is unsuitable for recovery or important accounts.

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
