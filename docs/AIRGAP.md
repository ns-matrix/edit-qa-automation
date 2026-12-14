# Air-gapped deployment and threat boundary

## Scope
The product runs entirely inside your network. Local LLM inference is optional. It does not call OpenAI, cloud analytics, tracking beacons or external asset CDNs.

## Preflight
1. Build, dependency-lock, scan and sign an artifact on an approved build machine.
2. Transfer Python wheels and Chromium for the **exact target OS/architecture**.
3. Provision OS shared libraries, certificates, DNS and proxy trust anchors locally.
4. Configure `QA_DATA_DIR` on encrypted persistent storage with backups.
5. Set a strong admin password before first boot. Keep `data/bootstrap-password.txt`, `data/states`, `data/evidence` off the source tree and inaccessible to unprivileged users.
6. Bind to loopback; expose remote clients only through internal TLS/reverse proxy and firewall.
7. Provide allowlisted internal hostnames and records for application targets.
8. If LLM enabled, run model inference on local loopback and review model data governance.
9. Confirm fully disconnected operations with egress-deny tests at host and network layer.

## Browser isolation
The Playwright runner blocks requests not matching the registered origin. This is not a substitute for an OS-level egress firewall or per-worker container isolation. Sites can still call privileged internal routes on their own origin. Authorize target applications and test suites.

## Export and backups
All evidence and database contents are under `QA_DATA_DIR`; the SQLite DB is `qa.sqlite3`, and screenshots/traces are under `evidence/<run_id>`. Exported reports may contain sensitive business data. Apply your organization's retention and access policies.

## Known installation limits
`scripts/make-offline-bundle.sh` downloads wheels and copies the Playwright browser cache; it does **not** install the target OS's native Chromium libraries. The Dockerfile builds online, so export the built image to the isolated environment instead of building it there.

## Production hardening backlog
Use a secrets manager, MFA/SSO as applicable, password-reset workflows, CSRF protection defense in depth, per-target allowlists, isolated runner containers with resource quotas, audit log immutability, signed offline dependencies, vulnerability scanning, disaster recovery and full operational monitoring before broad enterprise access.
