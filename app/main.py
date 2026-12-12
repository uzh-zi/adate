"""FastAPI entrypoint.

Routes are deliberately thin: read input, call ``app.logic``, render a
template. No integration code, no data shaping, no hand-written HTML.
"""

from __future__ import annotations

from pathlib import Path

from appkit import auth
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context

from . import logic
from .prefix import ForwardedPrefixMiddleware, url_path

BASE_DIR = Path(__file__).parent

# redirect_slashes=False: Starlette's "/x/" -> "/x" redirect is an absolute URL
# built from the request's Host, which behind the studio proxy is an address
# the browser cannot reach.
app = FastAPI(title="UZH Requests", redirect_slashes=False)
# The app may be served under a path prefix (/apps/<slug>/ in the App Studio),
# so every URL it emits is built with url_for / url_path, never typed as "/...".
app.add_middleware(ForwardedPrefixMiddleware)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@pass_context
def _template_url_for(ctx, name: str, /, **path_params) -> str:
    return url_path(ctx["request"], name, **path_params)


# Replaces Starlette's url_for, which returns an absolute URL built from the
# request's Host: behind the studio proxy that is an internal address.
templates.env.globals["url_for"] = _template_url_for

APP_NAME = "Requests"
# Nav entries name a route; context() turns each into a URL under the prefix.
NAV_ITEMS = [{"route": "index", "label": "Requests"}]


def context(request: Request, **extra) -> dict:
    """Common template context: signed-in user and page chrome."""
    return {
        "user": auth.user(request),
        "app_name": APP_NAME,
        "nav_items": [
            {"href": url_path(request, item["route"]), "label": item["label"]}
            for item in NAV_ITEMS
        ],
        "current_path": request.url.path,
        **extra,
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request, sent: int | None = None) -> HTMLResponse:
    rows = logic.list_requests()
    return templates.TemplateResponse(
        request,
        "index.html",
        context(
            request,
            title="Requests",
            columns=logic.COLUMNS,
            rows=rows,
            summary=logic.summarize(rows),
            list_name=logic.REQUESTS_LIST,
            sent=sent,
        ),
    )


@app.post("/mail-summary", response_class=HTMLResponse)
def mail_summary(request: Request, recipient: str = Form(...)) -> Response:
    try:
        summary = logic.send_summary(recipient)
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "_summary.html",
            context(request, error=str(exc), recipient=recipient),
            status_code=400,
        )
    if "hx-request" not in request.headers:
        # A plain form post (no JavaScript): redirect back to the page, so a
        # reload does not send the mail twice. The URL comes from url_path, so
        # it stays under the prefix.
        target = f"{url_path(request, 'index')}?sent={summary.total}"
        return RedirectResponse(target, status_code=303)
    return templates.TemplateResponse(
        request,
        "_summary.html",
        context(request, summary=summary, recipient=recipient),
    )


@app.get("/health")
def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})
