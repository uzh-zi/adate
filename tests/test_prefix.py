"""Every URL the app emits stays under the path prefix it is served at.

In the App Studio the app is served at ``/apps/<slug>/``: the proxy strips the
prefix and sends it in ``X-Forwarded-Prefix``. A link typed as ``"/rooms"``
would then send the browser out of the app. This test renders every page under
a prefix and fails on any ``href``, ``src``, ``action``, ``hx-*`` attribute or
``Location`` header that leaves it, or that names the request's own host (which,
behind the proxy, is an address the browser cannot reach).

It is the contract for building URLs: use ``url_for`` in templates and
``url_path`` in Python, never a literal path. See AGENTS.md.
"""

from __future__ import annotations

from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient
from starlette.routing import Route

from app.main import app
from app.prefix import studio_prefix

URL_ATTRS = {"href", "src", "action", "formaction"}
HX_VERBS = ("get", "post", "put", "patch", "delete")
URL_ATTRS |= {f"hx-{verb}" for verb in HX_VERBS} | {f"data-hx-{verb}" for verb in HX_VERBS}

HOST = "testserver"  # TestClient's Host; stands in for the internal upstream host


class _UrlCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in URL_ATTRS and value is not None:
                self.urls.append((tag, name, value))


def emitted_urls(html: str) -> list[tuple[str, str, str]]:
    collector = _UrlCollector()
    collector.feed(html)
    return collector.urls


def leaks(url: str, prefix: str) -> bool:
    """True if ``url`` leaves ``prefix`` or points at the request's own host."""
    if url.startswith("//") or "://" in url.split("?")[0]:
        return HOST in url  # an absolute URL back to ourselves; others are external
    if not url.startswith("/"):
        return False  # "#main", relative paths and the like stay where they are
    return bool(prefix) and not url.startswith(prefix + "/")


# Requests for every route a plain GET cannot cover: one with path parameters
# ("/rooms/{id}") or another method. Add an entry when you add such a route;
# test_every_route_is_covered fails until you do. Each entry is
# (label, method, path, keyword arguments for the TestClient call).
_FORM = {"recipient": "boss@uzh.ch"}
EXAMPLES: dict[tuple[str, str], list[tuple[str, str, str, dict]]] = {
    ("POST", "/mail-summary"): [
        ("htmx", "POST", "/mail-summary", {"data": _FORM, "headers": {"HX-Request": "true"}}),
        ("plain form", "POST", "/mail-summary", {"data": _FORM}),
        ("invalid", "POST", "/mail-summary", {"data": {"recipient": "nope"}}),
    ],
}
# Extra requests for routes a plain GET covers, to reach other branches.
EXTRA = [
    ("sent", "GET", "/", {"params": {"sent": 3}}),
    # Starlette's trailing-slash redirect would use the internal Host; it is off.
    ("trailing slash", "GET", "/health/", {}),
]


def route_keys() -> list[tuple[str, str]]:
    """(method, path) for every route the app serves; mounts are checked via the pages."""
    keys = []
    for route in app.routes:
        if isinstance(route, Route):
            for method in sorted((route.methods or {"GET"}) - {"HEAD"}):
                keys.append((method, route.path))
    return keys


def requests_to_make() -> list[tuple[str, str, str, dict]]:
    out = []
    for method, path in route_keys():
        if (method, path) in EXAMPLES:
            out += EXAMPLES[(method, path)]
        elif method == "GET" and "{" not in path:
            out.append(("", method, path, {}))
    return out + EXTRA


def test_every_route_is_covered():
    uncovered = [
        f"{method} {path}"
        for method, path in route_keys()
        if (method, path) not in EXAMPLES and (method != "GET" or "{" in path)
    ]
    assert not uncovered, (
        "routes the prefix test cannot request on its own; add them to EXAMPLES: "
        + ", ".join(uncovered)
    )


def pages(client: TestClient) -> list[tuple[str, object]]:
    """Every response worth checking: each route, with each example request."""
    out = []
    for label, method, path, kwargs in requests_to_make():
        resp = client.request(method, path, follow_redirects=False, **kwargs)
        out.append((f"{method} {path} {label}".strip(), resp))
    return out


def assert_stays_under(client: TestClient, prefix: str) -> None:
    problems: list[str] = []
    checked = 0
    route_paths = {path for _, path in route_keys()}
    for label, resp in pages(client):
        assert resp.status_code < 500, f"{label}: {resp.status_code}"
        location = resp.headers.get("location")
        if location is not None:
            checked += 1
            if leaks(location, prefix):
                problems.append(f"{label}: Location {location!r}")
        if "text/html" not in resp.headers.get("content-type", ""):
            continue
        for tag, attr, url in emitted_urls(resp.text):
            checked += 1
            if leaks(url, prefix):
                problems.append(f"{label}: <{tag} {attr}={url!r}>")
                continue
            if not url.startswith("/"):
                continue
            # Under the prefix. Strip it, as the proxy does, and check it resolves.
            path = url[len(prefix):].split("?")[0]
            if attr in ("href", "src", "hx-get", "data-hx-get"):
                target = client.get(path)
                if target.status_code == 404:
                    problems.append(f"{label}: <{tag} {attr}={url!r}> is a 404")
                elif "text/css" in target.headers.get("content-type", ""):
                    # Stylesheets reference fonts and images with url(...).
                    for bad in ("url(/", 'url("/', "url('/"):
                        if bad in target.text:
                            problems.append(f"{url}: root-relative {bad}...) in CSS")
            elif path not in route_paths:
                problems.append(f"{label}: <{tag} {attr}={url!r}> names no route")
    assert not problems, "URLs outside the prefix:\n" + "\n".join(problems)


@pytest.fixture
def proxied():
    """A client that talks to the app the way the studio proxy does."""

    def make(prefix: str) -> TestClient:
        return TestClient(app, headers={"X-Forwarded-Prefix": prefix})

    return make


@pytest.mark.parametrize("prefix", ["/apps/xy", "/apps/raumbuchung-test--preview"])
def test_every_url_stays_under_the_forwarded_prefix(proxied, prefix):
    assert_stays_under(proxied(prefix), prefix)


def test_every_url_stays_under_the_configured_root_path(monkeypatch):
    monkeypatch.setenv("APPKIT_ROOT_PATH", "/apps/x/")
    assert_stays_under(TestClient(app), "/apps/x")


def test_without_a_prefix_the_app_serves_at_the_root(client):
    assert_stays_under(client, "")
    body = client.get("/").text
    assert 'href="/static/app.css"' in body
    assert 'action="/mail-summary"' in body


def test_a_redirect_after_a_form_post_stays_under_the_prefix(proxied):
    resp = proxied("/apps/xy").post(
        "/mail-summary", data={"recipient": "boss@uzh.ch"}, follow_redirects=False
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/apps/xy/?sent=4"


def test_the_nav_marks_the_current_page_under_the_prefix(proxied):
    body = proxied("/apps/xy").get("/").text
    assert 'href="/apps/xy/" aria-current="page"' in body


def test_a_proxy_that_does_not_strip_the_prefix_is_served_too(proxied):
    client = proxied("/apps/xy")
    assert client.get("/apps/xy/").status_code == 200
    assert client.get("/apps/xy/static/app.css").status_code == 200


@pytest.mark.parametrize(
    "header",
    [
        "/apps/x",  # a one-character slug is not a studio slug
        "/apps/xy/",
        "//evil.example",
        "/evil",
        "/apps/a--b",
        "/apps/Upper",
        "/apps/xy--preview--preview",
        "/apps/trailing-",
        "/apps/" + "a" * 23,
        "/apps/xy/../admin",
        "",
    ],
)
def test_a_malformed_prefix_header_is_ignored(header, client):
    assert studio_prefix(header) == ""
    body = client.get("/", headers={"X-Forwarded-Prefix": header}).text
    assert 'href="/static/app.css"' in body


def test_a_slug_of_22_characters_is_accepted():
    assert studio_prefix("/apps/" + "a" * 22) == "/apps/" + "a" * 22
