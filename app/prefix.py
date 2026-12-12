"""Serve the app under a path prefix, such as ``/apps/<slug>/`` in the App Studio.

The studio proxy strips the prefix before the request reaches the app and says
what it was in ``X-Forwarded-Prefix``. :class:`ForwardedPrefixMiddleware` turns
that into the ASGI ``root_path``, so ``url_for`` builds URLs the browser can
follow. Without a header, ``APPKIT_ROOT_PATH`` is the fallback; with neither,
the app serves at ``/`` as before.

The header comes from the client side of the app, so only a value shaped like a
studio prefix is honoured. Anything else is ignored rather than echoed into
every link on the page.
"""

from __future__ import annotations

import os
import re

from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

# /apps/<slug> or /apps/<slug>--preview. The slug rule (and its 22-character
# cap) is the studio's: see the app-studio contract.
_SLUG = r"[a-z](?:-?[a-z0-9])+"
_STUDIO_PREFIX = re.compile(rf"/apps/(?P<slug>{_SLUG})(?:--preview)?")
_MAX_SLUG = 22


def studio_prefix(value: str | None) -> str:
    """Return ``value`` if it is a well-formed studio prefix, else ``""``."""
    if not value:
        return ""
    match = _STUDIO_PREFIX.fullmatch(value)
    if match is None or len(match["slug"]) > _MAX_SLUG:
        return ""
    return value


def configured_root_path() -> str:
    """``APPKIT_ROOT_PATH``, normalised to ``/a/b`` (no trailing slash), or ``""``."""
    raw = os.getenv("APPKIT_ROOT_PATH", "").strip().rstrip("/")
    if raw and not raw.startswith("/"):
        raw = "/" + raw
    return raw


class ForwardedPrefixMiddleware:
    """Set ``root_path`` from ``X-Forwarded-Prefix`` or ``APPKIT_ROOT_PATH``.

    As uvicorn's ``--root-path`` does, the prefix is also put in front of
    ``path``, because ASGI's ``path`` includes ``root_path``; Starlette strips
    it again when routing. A request whose path already carries the prefix (a
    proxy that does not strip it) is left alone.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            header = None
            for name, value in scope.get("headers", ()):
                if name == b"x-forwarded-prefix":
                    header = value.decode("latin-1")
                    break
            prefix = studio_prefix(header) or configured_root_path()
            if prefix:
                scope = dict(scope)
                scope["root_path"] = scope.get("root_path", "") + prefix
                path = scope["path"]
                if path != prefix and not path.startswith(prefix + "/"):
                    scope["path"] = prefix + path
                    raw = scope.get("raw_path")
                    if raw is not None:
                        scope["raw_path"] = prefix.encode() + raw
        await self.app(scope, receive, send)


def url_path(request: Request, name: str, /, **path_params: object) -> str:
    """The URL of route ``name`` as a path under the prefix, e.g. ``/apps/x/``.

    Use this (or ``url_for`` in templates, which is this function) for every
    link, form action, ``hx-*`` attribute, asset and redirect. It deliberately
    drops scheme and host: behind the studio proxy the request's ``Host`` is the
    app's internal address, which a browser cannot reach.
    """
    return request.url_for(name, **path_params).path
