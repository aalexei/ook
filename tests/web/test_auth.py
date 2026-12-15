'''
Logging in and out, session cookies, redirects for anonymous users
'''
import pytest
from ook.core import auth
from ook.web import security
from .conftest import HTMX


def test_login_page(anon):
    r = anon.get("/login")
    assert r.status_code == 200 and 'name="password"' in r.text


def test_login_sets_session_and_redirects(app_client, anon, alice):
    r = anon.post("/login", data={"username": "alice@test", "password": "secret", "next": "/search"},
                  follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/search"
    cookie = r.headers["set-cookie"]
    assert security.COOKIE_NAME in cookie and "httponly" in cookie.lower() and "samesite=lax" in cookie.lower()
    assert anon.get("/").status_code == 200


@pytest.mark.parametrize("password", ["wrong", ""])
def test_bad_password(anon, alice, password):
    r = anon.post("/login", data={"username": "alice@test", "password": password, "next": "/"},
                  follow_redirects=False)
    assert r.status_code in (200, 422)
    assert security.COOKIE_NAME not in anon.cookies


def test_disabled_user_cannot_log_in(G, anon, alice):
    auth.set_disabled(G, "alice@test", True)
    r = anon.post("/login", data={"username": "alice@test", "password": "secret", "next": "/"})
    assert "Incorrect Login" in r.text


@pytest.mark.parametrize("next_url,target", [
    ("/node/X", "/node/X"),
    ("https://evil.example", "/"),
    ("//evil.example", "/"),
    ("/\\evil.example", "/"),
])
def test_no_open_redirect(anon, alice, next_url, target):
    r = anon.post("/login", data={"username": "alice@test", "password": "secret", "next": next_url},
                  follow_redirects=False)
    assert r.headers["location"] == target


def test_login_without_next(anon, alice):
    # the login page opened directly (e.g. after logout) posts an empty next
    for data in ({"next": ""}, {}):
        r = anon.post("/login", data={"username": "alice@test", "password": "secret", **data},
                      follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"


def test_logout_ends_session(G, client):
    assert client.get("/").status_code == 200
    r = client.get("/logout", follow_redirects=False)
    assert r.headers["location"] == "/login"
    # the server forgot the session, even if a client kept the cookie
    assert G.getsetting("sessions") == {}


@pytest.mark.parametrize("path", ["/", "/search", "/space/", "/x/images", "/x/add", "/node/X", "/view/X"])
def test_anonymous_redirected_to_login(anon, path):
    r = anon.get(path, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"].startswith("/login?next=")


def test_anonymous_htmx_gets_hx_redirect(anon):
    r = anon.get("/x/images", headers=HTMX)
    assert r.status_code == 401 and r.headers["HX-Redirect"].startswith("/login?")


def test_deleted_user_session_rejected(G, client):
    auth.delete_user(G, "alice@test")
    assert client.get("/", follow_redirects=False).status_code == 303


def test_unknown_route_404(client):
    r = client.get("/no/such/page")
    assert r.status_code == 404
