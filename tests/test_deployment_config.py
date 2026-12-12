"""The deployment must configure appkit, and must fail loudly if it doesn't.

appkit refuses to guess `APPKIT_BACKEND` or `APPKIT_AUTH` on an Azure app
platform, because a wrong guess fails silently: mail is discarded, database
writes vanish on restart, and every caller is signed in as the dev user, while
each page still renders as though it worked. These tests pin the configuration
that keeps that from happening.
"""

from pathlib import Path

import pytest
from appkit import ConfigError

DOCKERFILE = (Path(__file__).parent.parent / "Dockerfile").read_text()


def test_the_image_selects_the_azure_backend():
    assert "APPKIT_BACKEND=azure" in DOCKERFILE


def test_the_image_declares_an_auth_mode():
    """Without this, the container raises on the first request it serves.

    verify is the default because it trusts no header a caller could write:
    in the App Studio, apps are reachable from other workloads in the
    environment, not only through the proxy.
    """
    assert "APPKIT_AUTH=verify" in DOCKERFILE


def test_the_image_can_verify_tokens():
    """APPKIT_AUTH=verify needs PyJWT, which comes with appkit's verify extra."""
    import jwt  # noqa: F401


def test_a_deployment_missing_its_auth_mode_refuses_to_serve(client, monkeypatch):
    monkeypatch.setenv("CONTAINER_APP_NAME", "adate")
    monkeypatch.delenv("APPKIT_AUTH", raising=False)

    with pytest.raises(ConfigError, match="APPKIT_AUTH is not set"):
        client.get("/")


def test_a_deployment_left_on_the_dev_user_refuses_to_serve(client, monkeypatch):
    """APPKIT_AUTH=dev in Azure would sign every caller in. appkit refuses."""
    monkeypatch.setenv("CONTAINER_APP_NAME", "adate")
    monkeypatch.setenv("APPKIT_AUTH", "dev")

    with pytest.raises(ConfigError, match="refused on an Azure app platform"):
        client.get("/")


def test_the_signed_in_user_is_shown(signed_in_client):
    body = signed_in_client(name="Amelia Stucki").get("/").text

    assert "Signed in as " in body
    assert "Amelia Stucki" in body


def test_the_summary_form_is_prefilled_with_the_signed_in_address(signed_in_client):
    body = signed_in_client(email="ben.marti@uzh.ch").get("/").text

    assert 'value="ben.marti@uzh.ch"' in body


def test_under_verify_forged_easy_auth_headers_sign_nobody_in(signed_in_client, monkeypatch):
    """The image default ignores identity headers a caller could write by hand."""
    monkeypatch.setenv("CONTAINER_APP_NAME", "adate")
    monkeypatch.setenv("APPKIT_AUTH", "verify")

    resp = signed_in_client(name="Mallory Forged").get("/")

    assert resp.status_code == 200
    assert "Signed in as " not in resp.text
    assert "Mallory Forged" not in resp.text
