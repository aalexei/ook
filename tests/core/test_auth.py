'''
Users (core/auth.py) and server-side sessions (core/sessions.py)
'''
import time
import pytest
from ook.core import auth, sessions
from ook.core.exceptions import ResourceNotFoundException, UnauthorizedException, ValidationException


def test_add_and_verify_user(G, make_user):
    user = make_user("  alice@test ", "Alice", "secret")
    assert user["email"] == "alice@test"
    assert "secret" not in user["hashedpass"]
    assert auth.verify_user("alice@test", "secret", G) == "alice@test"
    assert auth.verify_user("alice@test", "wrong", G) is None
    assert auth.verify_user("nobody@test", "secret", G) is None


@pytest.mark.parametrize("email,password,message", [
    ("", "pw", "Email must not be empty"),
    ("a@test", "", "Password must not be empty"),
])
def test_add_user_validation(G, email, password, message):
    with pytest.raises(ValidationException, match=message):
        auth.add_user(G, email, "A", password)


def test_duplicate_user_rejected(G, make_user):
    make_user("alice@test")
    with pytest.raises(ValidationException, match="already exists"):
        make_user("alice@test")


def test_list_users_sorted(G, make_user):
    make_user("bob@test")
    make_user("alice@test")
    assert [u["email"] for u in auth.list_users(G)] == ["alice@test", "bob@test"]


def test_set_password_ends_sessions(G, make_user):
    make_user("alice@test", password="old")
    sid = sessions.create_session(G, "alice@test")
    assert auth.set_password(G, "alice@test", "new") == 1
    assert auth.verify_user("alice@test", "new", G)
    assert not auth.verify_user("alice@test", "old", G)
    with pytest.raises(UnauthorizedException):
        sessions.session_user(G, sid)
    with pytest.raises(ResourceNotFoundException):
        auth.set_password(G, "nobody@test", "x")


def test_disable_and_enable(G, make_user):
    make_user("alice@test")
    sessions.create_session(G, "alice@test")
    assert auth.set_disabled(G, "alice@test", True) == 1
    assert auth.verify_user("alice@test", "secret", G) is None
    auth.set_disabled(G, "alice@test", False)
    assert auth.verify_user("alice@test", "secret", G) == "alice@test"


def test_delete_user_keeps_spaces(G, make_user):
    user = make_user("alice@test")
    space = G.Node("Space", name="Mine").save()
    G.Edge(user, "Has", space).save()
    sessions.create_session(G, "alice@test")
    assert auth.delete_user(G, "alice@test") == {"sessions": 1, "spaces": 1}
    assert G.getUser("alice@test") is None
    assert G.getuid(space["uid"]) is not None
    with pytest.raises(ResourceNotFoundException):
        auth.delete_user(G, "alice@test")


def test_sessions(G):
    sid = sessions.create_session(G, "alice@test")
    assert sessions.session_user(G, sid) == "alice@test"
    # only a hash of the id is stored
    assert sid not in str(sessions.load_sessions(G))
    for bad in (None, "", "made-up"):
        with pytest.raises(UnauthorizedException):
            sessions.session_user(G, bad)
    sessions.delete_session(G, sid)
    with pytest.raises(UnauthorizedException):
        sessions.session_user(G, sid)


def test_expired_session_rejected_and_pruned(G, monkeypatch):
    sid = sessions.create_session(G, "alice@test")
    later = time.time() + 60*60*24*365
    monkeypatch.setattr(sessions.time, "time", lambda: later)
    with pytest.raises(UnauthorizedException):
        sessions.session_user(G, sid)
    sessions.create_session(G, "bob@test")
    assert [s["user"] for s in sessions.load_sessions(G).values()] == ["bob@test"]


def test_delete_user_sessions(G):
    for user in ("alice@test", "alice@test", "bob@test"):
        sessions.create_session(G, user)
    assert sessions.delete_user_sessions(G, "alice@test") == 2
    assert [s["user"] for s in sessions.load_sessions(G).values()] == ["bob@test"]
