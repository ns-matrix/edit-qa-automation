# Evaluation checklist

## Smoke test
Run `pytest -q`, then launch the sample target with `python -m examples.demo_site`. Start the dashboard service. Sign in and register the sample URL `http://127.0.0.1:8010`.

## Workflow
- Crawl the target and verify the expected four page paths.
- Generate draft cases; verify none can run without approval.
- Approve a navigation check and execute build `demo-001`.
- Inspect result status, screenshot and Playwright trace zip.
- Change the sample site's instrumented value for `order_total`, run `demo-002` and check the changed-metric entry.
- Add a custom numeric rule for `order_total` with an expected range, approve, and execute another build.
- Mark a completed run as an approved baseline; compare future builds.
- Export the same run in HTML/PDF/XLSX; inspect generated content.
- Verify viewers cannot approve cases or queue runs.
- Check audit events and local scheduling.
- Disconnect external networking and repeat against the local target.

## Notes
Automated regression only claims observed deterministic checks. A changed number without an approved assertion is not automatically a defect. Basic pixel diff percentages flag possible changes for review but do not fail the case; no visual similarity pass is claimed without an approved visual policy.

## Diagnostics
- Missing browser binary: run `python -m playwright install chromium` before disconnecting, or set `PLAYWRIGHT_BROWSERS_PATH` to the transferred cache.
- Empty generated cases: wait for discovery status `completed` and review discovery errors.
- Run status `failed`: inspect `run.error` in Execution Results and server logs.
- Evidence URL returns 404: verify the run completed and screenshot/trace actually exists.
