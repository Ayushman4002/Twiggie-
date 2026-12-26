# Final release audit

## Changes from the supplied project

- Removed installed environments, generated frontend output, dependency folders, caches, editor state and redundant interim evaluation snapshots from the delivery. Retained source, catalogue, complete current migrations, regression tests and two historical 25-intent reports.
- Consolidated fresh-install SQL under `backend/sql/`; eliminated incompatible duplicate legacy migration files. Verification now checks the versioned RPC names.
- Initialize missing profiles on verified login/refresh without replacing existing user preferences.
- Normalize MCP search arguments before duplicate detection; send effective cart budget to the model while retaining per-item price filtering and transactional enforcement.
- Recognize Gemini quota failures as well as Groq quota failures; fail promptly on clearly exhausted daily quota and display meaningful provider errors.
- Correct evaluation false positives caused by an incorrectly indented failure check, avoid auto-confirming failed turns, check the explicit profile budget, and add regression tests.
- Make local/hosted MCP port configurable; support serving the compiled frontend from the backend, exact-origin CORS configuration and a single-service Docker build. Added evaluation account creation controls. Pinned the Gemini adapter version successfully installed for this audit.
- Repaired the SQL regression rejection helper, which could previously swallow its own assertion and misreport unexpected successes; the integration test now runs both migrations twice.
- Updated the README and architecture with setup, authentication, real deployment prerequisites and honest test/evaluation status.

## Verified for this archive

| Check | Result |
|---|---|
| Install Python dependencies into a fresh Python 3.12 environment | Successful |
| Backend pytest suite (mock/in-memory contracts, constraints, graph flow, auth, new scorer and retry regressions) | 16 passed |
| Frontend dependency install | Successful |
| Frontend Node test suite | 4 passed |
| Vite production build | Successful |
| Isolated SQL integration (PGlite) | Passed: migration rerun, diet/allergen/budget/closed-restaurant restrictions, cart operations, stale confirmation, ownership, replay, high-value approval |
| Python source compilation | Successful |

The backend tests used dummy credentials and in-process/mocked calls rather than a real Supabase project. The execution environment's SOCKS proxy was disabled for this offline test run; that is not an application change.

## Prior user-run evidence

The user previously reported 13/13 backend tests, 12/12 live MCP tests, and live advanced checks for high-value approval, injected restaurant instructions and confirmation expiry passing. Those are prior results, not another live run of this archive.

The original Groq and Gemini 25-intent JSON reports are preserved unchanged. Recorded success rates were 36% and 60%, respectively. The Groq report includes six false positive passes for "temporarily busy" replies, so the retrospective conservative score is 12%. The Gemini report has 19 HTTP-completed intents and 16 marked for review, with five HTTP 502 failures and one HTTP 401 failure. Some order requests only received suggestions; the lack of observed constraint violations does not establish complete safety or end-to-end task success. No cost was measured. The updated scorer requires a fresh evaluation and manual review before asserting a final score.

## Not yet verified / limitations

- No real Supabase, SMTP, Gemini or Groq calls were made during this audit: no private credentials were supplied.
- Public deployment, live browser smoke testing, public MCP authentication, and container startup have not been rerun in this environment. The built frontend and API contract tests succeeded, but Docker configuration still needs to be exercised on the target host.
- Use one backend worker; active graph state, locks and throttling are process-local. Public evaluation account creation needs gateway protection and eventual disabling. Long-running requests may still encounter provider limits or expired authentication; inspect actual cart state before retrying a partially completed mutation.
- The seed catalogue is synthetic, allergy metadata may not reflect real-world cross-contact, and the payment/delivery flow is simulated. Do not use for real fulfillment.

The updated archive is ready for the deployment-validation stage, not a guarantee of bug-free production behavior.
