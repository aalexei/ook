'''
Web fixtures: the real app (lifespan included) on the test library.

`G` is overridden with the app's own graph, so make_user / make_document build
data the app sees. Clients other than `app_client` share the running app without
starting it again.
'''
import pytest
from fastapi.testclient import TestClient
from ook.config import settings
from ook.core import sessions
from ook.web import security
from ook.web.app import app


@pytest.fixture
def app_client(library, monkeypatch):
    monkeypatch.setattr(settings, "library", library)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def G(app_client):
    return app_client.app.state.G


def logged_in(G, email):
    client = TestClient(app)
    client.cookies.set(security.COOKIE_NAME, sessions.create_session(G, email))
    return client


@pytest.fixture
def alice(make_user):
    return make_user("alice@test", "Alice", "secret")


@pytest.fixture
def bob(make_user):
    return make_user("bob@test", "Bob", "hunter2")


@pytest.fixture
def client(G, alice):
    '''
    Logged in as alice
    '''
    return logged_in(G, "alice@test")


@pytest.fixture
def bob_client(G, bob):
    return logged_in(G, "bob@test")


@pytest.fixture
def anon(app_client):
    return TestClient(app)


HTMX = {"HX-Request": "true"}
