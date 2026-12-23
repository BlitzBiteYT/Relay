# Test results

All 15 tests passed on Debian in a Python 3.12 virtual environment with Chromium 156. Total time was 79.251 seconds.

- Passed `test_record_and_replay`
- Passed `test_private_delivery_restart_and_no_rechecks`
- Passed `test_settings_and_private_gate`
- Passed `test_setup_stays_private`
- Passed `test_skip_then_stop`
- Passed `test_smtp_encryption`
- Passed `test_unsure_smtp`
- Passed `test_private`
- Passed `test_errors_and_manual_challenge`
- Passed `test_providers_use_only_metadata`
- Passed `test_resume_after_post`
- Passed `test_target_restrictions`
- Passed `test_vault_encryption`
- Passed `test_verification_variants_and_persistence`
- Passed `test_map_preview_and_session_rejection`

The live VM preview also completed two synthetic registrations producing two different accounts and two local report previews. The private launcher and authentication were tested on loopback port 3100 using a temporary vault. SMTP, GitHub and Mail.tm clients were tested against mock responses. No actual email was sent. Android Termux and the connection from a phone were not available to test.
