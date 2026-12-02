# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Azuregos is a service-desk front end for Azure DevOps (ADO): non-ADO users submit and track tickets through admin-defined **portals**; each ticket becomes an ADO work item.

## Commands

Full stack (Docker; `docker-compose.override.yml` is auto-merged for hot reload):
```bash
make up                      # creates .env from .env.example if missing, then compose up --build
docker compose -f docker-compose.yml up --build   # prod-like, no dev override
```

Backend (`cd backend`):
```bash
pip install ".[dev]"
ruff check .
pytest -q -m "not functional"                          # unit tests
pytest tests/test_ticket_service.py::test_build_tags   # single test
pytest -q -m functional       # live ADO tests; needs ADO_ORG_URL/ADO_PAT in env or backend/.env.test (auto-skipped otherwise)
alembic upgrade head
uvicorn app.main:app --reload
celery -A app.workers.celery_app.celery_app worker --beat --loglevel=info
```

Frontend (`cd frontend`):
```bash
npm install
npm run dev                          # Vite on :5173; set VITE_API_BASE_URL=http://localhost:8000
npm run build                        # tsc (strict, noUnused*) + vite build
npm test                             # vitest
npx vitest run src/api/client.test.ts   # single test file
```

Ansible collection (repo root; needs the backend installed for `--export-spec`):
```bash
python ansible/generator/generate.py --export-spec   # after ANY API change: spec snapshot + modules
python ansible/generator/generate.py --export-spec --check   # what CI runs
pytest -q ansible/tests/unit && ruff check ansible
(cd ansible/ansible_collections/zollo/azuregos && ansible-test sanity --venv --python 3.12)
AZUREGOS_URL=http://localhost:8000 AZUREGOS_USERNAME=… AZUREGOS_PASSWORD=… ansible/tests/run-e2e.sh  # empty DB
```

The primary dev box (WSL) has no `pip`, `node`, or `docker`, so local checks are limited to `python3 -m compileall`; CI is the real validator for lint, `tsc`, tests, and container builds.

## Architecture

**Services:** `backend` (FastAPI), `worker` (same backend image running Celery + embedded beat), `frontend` (React/Vite SPA served by nginx), Postgres, Redis (Celery broker only — no durable data).

**Shared code** comes from the `zollo-platform` package (zollo/platform `python/`, installed from its GitHub release wheel): the DB session (and the per-task Celery engine), passwords (bcrypt) and session JWTs, the bearer-auth dependency, the at-rest `SecretBox` (context `azuregos-secret`, so saved secrets stay readable), and JSON logging with request ids + Prometheus `/metrics` (`install_observability`; the Celery worker and beat log JSON too, via `setup_logging`). Azuregos's modules (`db.py`, `core/security.py`, `api/deps.py`) are thin wrappers that keep the old names; fix shared behaviour in zollo/platform and bump the wheel version here. `user_service.resolve_token` turns a bearer token (session JWT or API key) into an active user (None otherwise).

**API keys** (`models/api_key.py`, `services/api_key_service.py`, `/api/api-keys`): `azuregos_` + random, SHA-256 at rest, shown once, 25 per user. A key acts as its owner with the owner's role, anywhere a session works, except key management itself (`deps.get_session_user`) and setting a password (`create_user`, `update_user` with `password`: `deps.refuse_password_from_api_key`), so a leaked key can't become a sign-in that outlives revoking it. The MCP tool list isn't filtered by role; the API answers 403. Managed on the SPA's AI tools page (`pages/Integrations.tsx`, `/integrations`; client snippets in `lib/mcp.ts`).

**Ticket lifecycle / offline cache** (`services/ticket_service.py`, `workers/tasks.py`): a submission is always persisted to the `tickets` table first, then pushed to ADO best-effort. If the push fails the row stays `pending` and the beat-scheduled `retry_pending_tickets` task retries it every `ADO_RETRY_INTERVAL_SECONDS`. `SyncStatus`: `pending → syncing → synced`, or `failed` once a non-retryable error (4xx other than 429) occurs or `ADO_MAX_RETRY_ATTEMPTS` is hit. The `tickets` table *is* the offline cache.

**ADO connection** (`services/ado_connection.py`): either the `ADO_*` env vars or a connection an admin saves at `/admin/ado` (singleton `ado_connection` row, PAT Fernet-encrypted with a key derived from `SECRET_KEY`). A saved connection wins and replaces the env vars as a whole; deleting it reverts. It's read per call, so always get a client via `await get_ado_client(db)` and use `client.default_project`, never `settings.ado_*` directly.

**ADO integration** (`services/ado_client.py`): thin httpx client over REST 7.1 with PAT Basic auth; `ADOError.retryable` drives the retry loop. Azuregos metadata lives in ADO **tags**, not custom fields: `azuregos`, `azuregos-portal:<slug>`, `azuregos-submitter:<email>` (lets "my tickets" be recovered via WIQL). Notable conversions:
- Area paths: classification nodes come back as `\Proj\Area\Team`; `System.AreaPath` wants `Proj\Team` (`area_node_to_path`).
- Discussion uses the comments **preview** API (`7.1-preview.4`). Replies are posted under the PAT identity, so the API prepends a `Name (email) via Azuregos:` attribution. ADO HTML is converted to plain text (`html_to_text`) before reaching the UI.

**Portals** are modular forms: `Portal.fields` is JSONB of `FieldDefinition`. Title and Description ("Discussion") are implicit and never stored in `fields`. A field with `ado_field_ref` maps onto a real ADO field; unmapped fields are appended to the work-item description. `build_ado_fields` applies the portal's `area_path` **after** custom mappings so a submitter can't override it. On save, `work_item_type` and `area_path` are validated against live ADO data — skipped when ADO is unconfigured or the error is transient, but a 404 project is rejected.

**Icons & catalog** (`api/routes/portals.py`): an empty `icon` means "inherit/default". `effective_portal_icon` = portal icon → category icon → `ticket`; it's returned as `PortalRead.effective_icon` and as the icon in catalog summaries. The frontend renders names through a curated Lucide map in `components/Icon.tsx` — new icons must be added there. `GET /api/portals/catalog` returns every category (empty ones are greyed out in the UI); the virtual `General` group appears only when uncategorized portals exist. Descriptions are Markdown, rendered with `react-markdown` (raw HTML disabled).

**Frontend ↔ API is same-origin:** the SPA calls relative `/api`; the frontend nginx reverse-proxies `/api`, `/mcp` (unbuffered), `/docs`, `/openapi.json` to `backend:8000` using Docker's resolver (`127.0.0.11`) so nginx boots even when the backend is down. `VITE_API_BASE_URL` is only for the Vite dev server. In k8s the ingress routes `/api` and `/mcp` to the backend instead.

**Auth:** JWT bearer stored in localStorage. Local accounts, OIDC (stateless — `state` is a short-lived signed JWT), and SAML (python3-saml, imported lazily so the app boots without xmlsec). OIDC/SAML config resolves per call via `services/sso_settings.py` (`resolve_oidc`/`resolve_saml`), never `settings.oidc_*`/`saml_*` directly: settings a super admin saves at `/admin/sso` (`oidc_settings`/`saml_settings` singletons, client secret / SP key Fernet-encrypted) replace that provider's env vars as a whole, including `enabled`; deleting reverts. Blank redirect/ACS URLs default to `<first CORS origin>/api/auth/{oidc/callback,saml/acs}`. Federated logins redirect to `<first CORS_ORIGINS entry>/auth/callback#token=…`. A bootstrap super admin is created on startup from `BOOTSTRAP_ADMIN_*`.

**Roles** (`models/user.py`): `super_admin` > `admin` > `portal_admin` > `end_user`. Super admins do everything, and only they can grant `super_admin`, change a super admin's account, or use the ADO connection (`/api/ado/connection*`) and SSO settings (`/api/sso/*`). Admins manage portals, categories, users and the whole queue. Portal admins are assigned portals via the `portal_admins` table and can list/edit only those portals and see/retry their tickets; they can't create or delete portals. Route deps: `get_current_staff` (any admin role; the route must still check `user.can_manage_portal`), `get_current_admin` (admin or super), `get_current_super_admin`. The last active super admin can't be demoted, disabled or deleted. The frontend mirrors the rules in `src/auth/roles.ts` for what it shows; the API is what enforces them.

**Branding:** the mark (azure crystal crossed by a ticket on a light blue rounded square, styled after Navi's logo) is rendered by `frontend/scripts/make_icons.py` (Pillow) into `frontend/public/`: `icons/logo-256.png` (used by `components/Logo.tsx`), `favicon.ico`, `icons/favicon-32.png`, `apple-touch-icon.png` (full-bleed), 192/512 + maskable PWA icons; `site.webmanifest` and the `<link>`s are in `index.html`. Edit the script and re-run it rather than editing the PNGs. Brand blues are `--brand-gradient` / `--button-gradient` / `--primary` in `index.css`; keep the script's `GRADIENT` and `--brand-gradient` in step.

**OpenAPI contract & MCP server** (`app/api/openapi.py`, `app/mcp_server.py`): operation IDs are the route function names (`generate_unique_id_function`), so route functions must be unique, descriptive verbs (`list_ado_projects`, not `list_projects`); renaming one renames its MCP tool. The MCP server is mounted in the app at `/mcp` (streamable HTTP, stateless JSON): `zollo_platform.mcp` generates one tool per operation from `app.openapi()` (path/query params plus the JSON body's fields flattened into arguments) and runs each call through the real route in-process with the caller's bearer, so the API enforces the caller's role. Auth is checked up front (401 + `WWW-Authenticate`); `?key=` is accepted for URL-only clients (nginx logs `/mcp` without the query). A route an MCP client can't meaningfully call (browser redirect, an endpoint returning a bearer token, API-key management) gets `openapi_extra=mcp_exclude("<reason>")`; everything else is a tool. `create_mcp` reads those exclusions from `app.openapi()`, so it runs after every route is added. `docs/openapi.json` (spec snapshot) and `docs/mcp-tools.json` (tool list) are committed: **every API change must ship with** `cd backend && python scripts/export_openapi.py`; CI fails otherwise (`tests/test_openapi.py`).

**Build info:** `APP_VERSION`/`GIT_COMMIT`/`BUILD_TIME` build-args are baked into both images (backend `AZUREGOS_*` env, frontend `VITE_*`), surfaced by auth-only `GET /api/build-info` and the `/info` page. Keep these ARGs late in the Dockerfiles to avoid busting cached layers.

**Ansible collection** (`ansible/`): `zollo.azuregos` modules are generated by `ansible/generator/generate.py` from `docs/openapi.json` (a snapshot of the app's spec) plus `ansible/generator/resources.yml`, which only groups operations into modules (`collection`/`singleton`/`info`/`action`) and names identity keys, write-only fields and role references. Options, types, choices, constraints, defaults and docs come from the Pydantic schemas, so describe fields with `Field(description=...)` there, never in the generated files. The hand-written runtime is `plugins/module_utils/azuregos.py` (auth, client-side schema checks, idempotent diffing; singleton PUTs merge saved values so unset options are kept). The `configure` role's per-resource task files, its `argument_specs.yml` and the export role's field list are generated too. CI fails if the snapshot or any generated file is stale, or if an API operation is neither in a module nor under `ignore` with a reason: **every new endpoint needs a decision in resources.yml**. Connection options are `api_*`-prefixed because a user has a `password`; the generator rejects API fields that clash. Releases: the `collection` job attaches `zollo-azuregos-<server version>.tar.gz` to the GitHub release when `ansible/` changed since the last `collection/*` tag. Never publish it to Galaxy.

## Gotchas (each has bitten this repo)

- **FastAPI:** don't annotate 204 routes with `-> None` — it's inferred as a response model and crashes app startup. `tests/test_app_smoke.py` builds the app + OpenAPI schema to catch this class of bug.
- **Tests** are mostly unit tests with dependency overrides; `tests/conftest.py`'s `live_db`/`client`/`make_user` fixtures run the whole app (REST and `/mcp`) on a throwaway SQLite file with real sign-in. The MCP server resolves keys through `app.mcp_server.AsyncSessionLocal`, which `live_db` patches.
- **Celery tasks** run each invocation in a fresh `asyncio.run`; use `db.create_worker_engine()` (NullPool, disposed per run), never the shared pooled engine.
- **Migrations** are hand-written in `app/migrations/versions/` and chained via `down_revision`. That directory has relaxed ruff rules (E501/I001).
- **Slugs** regenerate only when the name actually changes, and `_unique_slug` must exclude the current row.
- bcrypt ≥ 5 raises on passwords > 72 bytes; `zollo_platform.security` truncates explicitly. Hashes made by the old passlib code are plain `$2b$` and still verify.
- Saved secrets are encrypted with a `SecretBox` built at import: tests that simulate a rotated `SECRET_KEY` patch `security._box`, not `settings.secret_key`.
- SQLAlchemy relationship forward refs stay quoted; ruff `UP037` is intentionally ignored. `known-first-party = ["app"]`.
- **TypeScript:** import `type FormEvent` / `type ReactNode` from `react`; don't use the `React.*` namespace (it's a UMD global in modules and fails strict `tsc`).
- JSX attribute strings don't process backslash escapes (`"Proj\Team"`, not `"Proj\\Team"`).
- **Healthchecks:** the worker reuses the backend image, so any compose that runs it must override the inherited HTTP healthcheck (it uses `celery inspect ping`). Frontend checks must hit `127.0.0.1`, not `localhost` — busybox wget tries `::1` first and nginx listens IPv4-only. TrueNAS stays "Deploying" until every container is healthy.

## CI, releases & conventions

`.github/workflows/ci.yml` is assembled from the zollo/platform reusable workflows (`@main`): backend (`python-ci`: ruff, unit tests incl. the `docs/openapi.json` + `docs/mcp-tools.json` freshness check, pip-audit), frontend (`frontend-ci`: build, vitest, npm audit), smoke (`compose-smoke`: the base compose boots the whole stack; azuregos's checks cover readiness, the nginx proxy, SPA fallback, `/openapi.json`, that `/api/tickets` and `/mcp` need auth, and that the worker answers a ping), azuregos's own `ansible` job, chart-lint and security (gitleaks, CodeQL; a release needs it green). Audits are advisory for now. **Only on push to `main`:** `version` (`release`) computes the next semver and creates a GitHub release; `images` builds both images, scans them with Grype, signs them with cosign, attests provenance and attaches SBOMs, then tags `latest`/`X.Y.Z`/`X.Y` (`sha-<short>` first); `chart` (`chart-publish`) publishes the Helm chart; `collection` (below) attaches the Ansible collection. Change shared CI behaviour in zollo/platform, not here.

The repo is **squash-merge only**, with the squash commit title = PR title, and merged branches are auto-deleted. The PR title therefore drives the version bump and must be a Conventional Commit (enforced by `.github/workflows/pr-title.yml`): `feat:` → minor, `fix:`/other types → patch, `!` or a `BREAKING CHANGE` footer → major. Work happens on a branch with a PR into `main` (see `CONTRIBUTING.md`).

## Deployments

- `docker-compose.yml` (+ dev override) — local/dev; builds images from source.
- `deploy/truenas/` — TrueNAS SCALE compose using the published GHCR images. Only the frontend port (default 30080) is published, Postgres data lives on a host dataset, and every secret is an env var with an insecure placeholder default.
- `charts/azuregos/` — Helm chart, published by CI to `oci://ghcr.io/zollo/charts/azuregos` (version = release). Names, labels, Services, PodDisruptionBudgets, the optional `metrics.serviceMonitor` and the worker Deployment (`zollo-app.worker`, a Recreate singleton because it embeds beat) come from the `zollo-app` library chart (zollo/platform `charts/zollo-app`); the Postgres and Redis pods use `stablePodLabels`, so a release doesn't restart them. Run `helm dependency build charts/azuregos` before `helm lint` or `helm template`. The backend runs `alembic upgrade head` in an init container and can scale horizontally; scale the worker with `worker.concurrency`.
- GHCR packages `ghcr.io/zollo/azuregos-{backend,frontend}` are public (no pull secret needed).

<!-- zollo-platform:begin (managed by zollo/platform tools/bootstrap; edit there) -->
## Zollo Platform

This repo is one of the Zollo Platform apps; shared patterns, workflows and Claude skills live in
[zollo/platform](https://github.com/zollo/platform). Long-form docs are in Notion (Homelab →
Zollo Platform). Write new code in Python unless this repo is already another language.

- **Before opening a PR, run the `zollo-pr-ready` skill**: repo checks → two-axis code review
  (`mattpocock-skills:code-review`, standards + spec, against `origin/main`) plus the built-in
  bug-focused `/code-review` → fix every reasonable finding and re-commit until clean → open the
  PR with a "Review" section listing what was fixed or skipped. Copilot review is not used.
- The `claude-review` check re-runs the review on every PR and posts one comment; address its
  reasonable findings the same way.
- PR titles are Conventional Commits (squash merge; the title drives the release version).
- Dependency updates come from Renovate (`renovate.json` extends the platform preset).
- Files marked "Managed by zollo/platform tools/bootstrap" are regenerated by that script; change
  them in zollo/platform.

## Agent skills

### Issue tracker

GitHub Issues for this repo, through `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default roles (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`,
`wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root, created when needed. See
`docs/agents/domain.md`.
<!-- zollo-platform:end -->
