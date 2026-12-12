# adate — UZH Python ADmin App TEmplate (golden-path)

A ready-to-clone starting point for internal business apps at UZH.

**Stack:** FastAPI · Jinja2 · HTMX 2 (vendored) · [appkit](https://github.com/uzh-zi/appkit)
· uv · ruff · pytest · pa11y

The template ships one **working example app** that lists rows from a SharePoint
list and emails a summary — the shape of a typical internal tool. Everything
runs locally with no Azure and no network, because [appkit](https://github.com/uzh-zi/appkit)
provides in-memory fakes; in production the same code authenticates with the
app's **managed identity**.

## Why this template exists

Internal apps here are increasingly written with an AI assistant driving. This
template plus **[AGENTS.md](AGENTS.md)** keeps that work on a golden path:

- **Routes stay thin** — request in, `logic.py` does the work, template out.
- **No raw integrations** — SharePoint, mail, DB, and auth go through appkit;
  app code never imports `httpx` or `psycopg`.
- **No hand-written form/table markup** — an accessible Jinja **macro library**
  (`field`, `select`, `button`, `table`, `alert`, `nav`) is the only sanctioned
  way to emit UI, and CI runs **pa11y** to enforce WCAG 2.1 AA.

Read [AGENTS.md](AGENTS.md) first — it's the rulebook the assistant must follow.

## Layout

```
app/
  main.py            # FastAPI app — thin routes
  logic.py           # business logic (imports appkit only)
  prefix.py          # serving under a path prefix (X-Forwarded-Prefix)
  templates/
    base.html        # page shell: <html lang>, skip link, <main>, nav
    _macros.html     # accessible macro library
    index.html       # the example page
    _summary.html    # HTMX partial (mail confirmation)
  static/
    htmx.min.js       # HTMX 2.0.4, vendored — no CDN
    app.css           # UZH corporate design (frontend framework 2.10.0)
    uzh_logo.svg      # vendored from the 2.10.0 release
    fonts/            # Source Sans, vendored — no CDN
tests/               # pytest, runs on appkit's fake backend
.devcontainer/       # the dev container — see "Getting started"
.python-version      # 3.11, for dev, CI and production alike
Dockerfile           # multi-stage, non-root, managed-identity runtime
AGENTS.md            # house rules for the AI assistant
.pa11yci.json        # accessibility config (WCAG2AA)
.github/workflows/   # ruff + pytest + pa11y
.gitlab-ci.yml       # the same checks, for merge requests in the App Studio
```

## Getting started

### In the dev container (recommended)

The container is the stack. It carries the pinned interpreter, the linters, a
browser for the accessibility check, and Claude Code already configured with
UZH's defaults — so "it works on my machine" and "it works in CI" stop being two
different claims.

One-time setup — two things, and no account anywhere:

- Docker Desktop or Podman
- VS Code with the **Dev Containers** extension, or IntelliJ IDEA

Then:

**VS Code:**

```sh
git clone git@github.com:uzh-zi/adate.git && cd adate
code .                           # VS Code offers "Reopen in Container" — accept
```

**IntelliJ IDEA:** start from the **Welcome screen** — *Remote Development* →
*Create Dev Container* → pick a backend IDE → point it at this repository. The
project then opens in a JetBrains Client window.

Do not start from an already-open project ("Reopen in Container" inside the
IDE). That path works, but it leaves you with two windows: the original local
one, which shows the container in the *Services* tool window, plus the Client
window you actually work in. Starting from the Welcome screen never opens the
local window in the first place. Either way, *Services* → *Show Dev Containers*
is where you stop or restart it.

On first start IntelliJ downloads its backend IDE into the container, so that
run takes noticeably longer than later ones.

The container pulls, then `uv sync --locked --extra dev` runs on its own. When
it finishes:

```sh
uv run uvicorn app.main:app --reload --port 8080
# open http://localhost:8080  — you're the local "Dev User"
```

That is the whole setup. No Python to install, no Node, no account to create,
and no network: [appkit](https://github.com/uzh-zi/appkit) serves in-memory fakes
locally, so SharePoint and mail work without touching either.

What you get, without configuring any of it:

| | |
| --- | --- |
| Python | 3.11, from `.python-version` — the same interpreter CI and production run |
| `ruff`, `pytest` | resolved from `uv.lock`, so the linter that fails a pull request is the one you ran |
| `pa11y` | works offline — Chromium is in the image |
| Claude Code | installed, with UZH's managed settings applied and not overridable |
| the user | non-root, no password, able to install packages and nothing more |

The image is
`cr.gitlab.uzh.ch/zi-cloud-projekt/base-container-images/python-dev:3.11`, built
from [base-container-images](https://gitlab.uzh.ch/zi-cloud-projekt/base-container-images).
That project is no longer public, so log in once before the first pull, with a
gitlab.uzh.ch personal access token that has the `read_registry` scope:

```sh
podman login cr.gitlab.uzh.ch   # or: docker login cr.gitlab.uzh.ch
```

The same login is needed to build the `Dockerfile` locally, whose base images
come from the same project. CI pulls with a deploy token instead (see
`.github/workflows/ci.yml`), and GitLab pipelines with their job token. Its `doc/agentic-dev-containers.md` explains what the
container does and — just as important — does not enforce.

It is built for amd64, so on an Apple Silicon Mac it runs under emulation. That
is slower, and deliberate: the architecture a developer runs is the architecture
that ships.

### Without a container

You will need [uv](https://docs.astral.sh/uv/) and, for the accessibility check,
Node.

```sh
uv sync --locked --extra dev     # installs appkit (from git) + app deps
uv run uvicorn app.main:app --reload --port 8080
# open http://localhost:8080  — you're the local "Dev User"
```

Run the checks CI runs:

```sh
uv run ruff check .
uv run pytest
```

Run the accessibility check locally (needs Node):

```sh
uv run uvicorn app.main:app --port 8080 &
npx pa11y-ci --config .pa11yci.json
```

uv reads `.python-version` and fetches Python 3.11 if you do not have it, so the
interpreter still matches. Everything else — the linter version, the browser —
is yours to keep in step, which is the reason the container exists.

## Corporate design

Styling follows the **UZH frontend framework 2.10.0**
(https://www.frontend.uzh.ch/prod/index.html): its palette, its type scale
(42/26/18px headings at weight 600, 18px body copy), Source Sans as the
corporate typeface, pill buttons, and the UZH wordmark in the header. The
custom properties in `app.css` use the framework's own names and values, so
`--c-blue: 0, 40, 165` means the same here as it does there — **use the tokens**
rather than typing a hex code.

The framework's own 220 KB stylesheet is deliberately *not* used: it targets the
university web platform's markup, while an app built from this template renders
the macros below. Taking the tokens gets the look without the coupling. Fonts
and the logo are vendored into `app/static/`; nothing is fetched from a CDN,
which also keeps visitors' IP addresses off third-party servers.

`tests/test_corporate_design.py` pins the palette, the type scale, the vendored
assets, the no-CDN rule and — see below — the focus ring, so an app that
inherits this template inherits the checks too.

**One deliberate deviation.** The framework sets
`:focus-visible { outline: none !important }` and supplies its own per-component
focus indicators. This template does not ship those components, so dropping the
outline would leave keyboard users with no visible focus at all — a WCAG 2.4.7
failure that no automated checker flags, because it cannot distinguish a styled
focus state from a missing one. The template keeps a visible focus ring in UZH
blue. Don't "fix" it to match.

## The macro library

```jinja
{% from "_macros.html" import field, select, button, table, alert, nav %}

{{ table(columns, rows, caption="Current requests", row_header="Title") }}
{{ field("recipient", "Recipient email", type="email", required=true,
         help="We’ll email the summary here.") }}
{{ button("Send summary", type="submit") }}
{{ alert("Summary sent.", kind="success") }}
```

Each macro bakes in the accessibility details that are easy to forget: `<label
for>` tied to every input, `aria-describedby` for help/error text, `<th
scope>` on tables, `role="status"`/`role="alert"` on banners (meaning carried by
text, not colour), and `aria-current="page"` in the nav.

## Configuration

Local dev needs nothing. In production the app reads its configuration from the
environment and authenticates with its managed identity; see the
[appkit README](https://github.com/uzh-zi/appkit) for the full list
(`APPKIT_SHAREPOINT_SITE`, `APPKIT_MAIL_SENDER`, `APPKIT_DB_DSN`, …).

Two variables are **required** on Container Apps — appkit raises rather than
guessing them, because a wrong guess fails silently:

| Variable | Local | Container Apps | What a wrong value does |
| --- | --- | --- | --- |
| `APPKIT_BACKEND` | `fake` | `azure` | On `fake`, mail is discarded and database writes vanish on restart, while every call still looks like it worked. |
| `APPKIT_AUTH` | `dev` | `verify` | On `dev`, every caller is signed in as the dev user. appkit refuses this one outright on Container Apps. On `easyauth`, anyone who reaches the container around Easy Auth picks their own identity. |

The `Dockerfile` sets both. Local dev and the tests keep `dev`.

### Serving under a path prefix

An app can be served below a path rather than at the root of a host — in the
App Studio, at `https://apps-test.azr.uzh.ch/apps/<slug>/`. The proxy in front
strips the prefix and passes it on in `X-Forwarded-Prefix`; `app/prefix.py`
turns that into the ASGI `root_path`, so `url_for` puts it in front of every
URL. Without the header, `APPKIT_ROOT_PATH` (e.g. `/apps/raumbuchung-test`) is
the fallback; with neither, the app serves at `/`.

| Variable / header | Set by | Example |
| --- | --- | --- |
| `X-Forwarded-Prefix` | the studio proxy, per request | `/apps/raumbuchung-test`, `/apps/raumbuchung-test--preview` |
| `APPKIT_ROOT_PATH` | the deployment, if no proxy sends the header | `/apps/raumbuchung-test` |

Three details are deliberate:

- **Only a studio-shaped header is honoured** (`/apps/<slug>` or
  `/apps/<slug>--preview`, with the studio's slug rule). The header can come
  from anyone who reaches the app, and the value is echoed into every link on
  the page, so anything else is ignored.
- **`url_for` returns a path, not an absolute URL.** Starlette's own `url_for`
  builds `http://<Host>/…` from the request, and behind the studio proxy the
  `Host` is the app's internal address, over plain HTTP. The template replaces
  it in Jinja, and `url_path()` is the same thing for Python (redirects).
- **Trailing-slash redirects are off** (`redirect_slashes=False`) for the same
  reason: Starlette builds that `Location` from the internal `Host`. `/health/`
  is a 404, not a redirect to `/health`.

`tests/test_prefix.py` renders every page under a prefix and fails on any
`href`, `src`, `action`, `hx-*` or `Location` that leaves it.

## Deploying

```sh
docker build -t uzh-app .
```

The image runs as a non-root user, serves on port 8080, exposes `/health`, and
sets `APPKIT_BACKEND=azure` and `APPKIT_AUTH=verify`. Deploy to Azure Container
Apps with a managed identity granted the Graph and Postgres permissions appkit
needs, and with authentication configured as below. Variables set on the
Container App override the image's defaults.

### `verify`: believe only a signed token

`APPKIT_AUTH=verify` ignores every identity header a caller could write and
accepts only a token whose signature checks out. Missing configuration fails
closed. Which token is checked depends on the deployment:

**In the App Studio**, the studio proxy signs in the visitor and mints a
short-lived token for this one app, in `X-Studio-Token`. Infra (`infra/apps` in
uzh-app-platform) sets, per app:

| Variable | Value |
| --- | --- |
| `APPKIT_AUTH_ISSUER` | `https://apps-test.azr.uzh.ch/studio-auth` |
| `APPKIT_AUTH_JWKS_URL` | the studio proxy's `/studio-auth/jwks.json` |
| `APPKIT_AUTH_AUDIENCE` | `studio:<slug>` |
| `APPKIT_AUTH_HEADER` | `X-Studio-Token` |

Don't set these in the code or the image; they belong to the deployment. A
token minted for another app is refused, because its audience is that app's.
These four variables need an appkit that reads them; `uv.lock` must point at
one before a studio app can sign anyone in.

**Elsewhere**, with `APPKIT_AUTH_ISSUER` unset, appkit verifies the Entra id
token Easy Auth forwards. That needs the Easy Auth **token store** enabled and
`APPKIT_AUTH_TENANT_ID` / `APPKIT_AUTH_CLIENT_ID`. The `appkit[verify]` extra
(PyJWT) is a dependency of this template either way.

### `easyauth`: Easy Auth is load-bearing, not decoration

A deployment may set `APPKIT_AUTH=easyauth` instead, which tells appkit to believe the `X-MS-CLIENT-PRINCIPAL`
headers on incoming requests. Easy Auth strips client-supplied copies of those
headers and injects its own, so **behind it** they are trustworthy. Any request
path that skips it lets the caller write them by hand — and with them their own
roles. So when you deploy:

- Enable authentication on the Container App, and set unauthenticated requests
  to be **rejected** (HTTP 302 to the login, or 401), not allowed through.
- Keep ingress external-only. If other apps in the same environment can reach
  this one directly, they bypass the auth proxy along with everything else.

Never use `easyauth` in the App Studio: studio apps are reachable from other
workloads in the environment without passing Easy Auth.

## appkit dependency

This template depends on [appkit](https://github.com/uzh-zi/appkit) via a git
source in `pyproject.toml`, tracking appkit's `main` branch. Pin it to a tag
once appkit publishes releases.
