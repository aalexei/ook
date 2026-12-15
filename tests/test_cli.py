'''
The ook command line: library creation, backup, user administration, help
'''
import sys
import pytest
from ook import cli
from ook.core import auth, sessions
from ook.core.ook import OokGraph
from ook.storage import graphydb


@pytest.fixture
def run(monkeypatch, capsys):
    '''
    run("adduser", lib, "a@test", inputs=[...], passwords=[...]) -> stdout
    '''
    def run(*args, inputs=(), passwords=()):
        inputs, passwords = list(inputs), list(passwords)
        monkeypatch.setattr(sys, "argv", ["ook", *map(str, args)])
        monkeypatch.setattr("builtins.input", lambda prompt="": inputs.pop(0))
        monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": passwords.pop(0))
        cli.main()
        return capsys.readouterr().out
    return run


@pytest.fixture
def lib(library):
    '''
    A library with one user, closed so the CLI opens it itself
    '''
    G = OokGraph(str(library))
    auth.add_user(G, "alice@test", "Alice", "secret")
    G.close()
    return library


def graph(path):
    return OokGraph(str(path))


def test_createdb(run, tmp_path):
    path = tmp_path/"new.ook"
    run("createdb", path, inputs=["Alice", "alice@test"], passwords=["pw", "pw"])
    assert {p.name for p in path.iterdir()} >= {"Files", "INBOX", "TRASH", "graph.db"}
    assert not (path/"ANNOTATE").exists()
    assert auth.verify_user("alice@test", "pw", graph(path))


@pytest.mark.parametrize("name", ["exists.ook", "wrong.db"])
def test_createdb_refuses(run, tmp_path, name):
    (tmp_path/"exists.ook").mkdir()
    with pytest.raises(Exception):
        run("createdb", tmp_path/name)


def test_password_prompt_repeats_until_valid(run, lib, capsys):
    out = run("setpassword", lib, "alice@test", passwords=["", "a", "b", "new", "new"])
    assert "must not be empty" in out and "don't match" in out
    assert auth.verify_user("alice@test", "new", graph(lib))


def test_adduser_and_listusers(run, lib):
    run("adduser", lib, "bob@test", inputs=["Bob"], passwords=["pw", "pw"])
    out = run("listusers", lib)
    assert "alice@test" in out and "bob@test" in out and "2 user(s)" in out
    with pytest.raises(SystemExit, match="already exists"):
        run("adduser", lib, "bob@test")


def test_setpassword_logs_out(run, lib):
    sessions.create_session(graph(lib), "alice@test")
    out = run("setpassword", lib, "alice@test", passwords=["new", "new"])
    assert "1 session(s) logged out" in out
    with pytest.raises(SystemExit, match="No user"):
        run("setpassword", lib, "nobody@test")


def test_disable_enable(run, lib):
    run("disableuser", lib, "alice@test")
    assert "yes" in run("listusers", lib)
    run("enableuser", lib, "alice@test")
    assert auth.verify_user("alice@test", "secret", graph(lib))
    with pytest.raises(SystemExit, match="No user 'nobody@test'"):
        run("disableuser", lib, "nobody@test")


def test_deleteuser(run, lib):
    assert "Cancelled" in run("deleteuser", lib, "alice@test", inputs=["n"])
    assert graph(lib).getUser("alice@test") is not None
    run("deleteuser", lib, "alice@test", inputs=["y"])
    assert graph(lib).getUser("alice@test") is None


def test_missing_library(run, tmp_path):
    with pytest.raises(SystemExit, match="No Ook library"):
        run("listusers", tmp_path/"nowhere.ook")
    assert not (tmp_path/"nowhere.ook").exists()


def test_backup(run, lib, tmp_path):
    out = run("backup", lib)
    [copy] = (lib/"Backups").glob("graph-*.db")
    assert "quick_check ok" in out
    assert graphydb.Graph(str(copy)).fetch("(n:User)").one["email"] == "alice@test"

    target = tmp_path/"b.db"
    run("backup", lib, target)
    with pytest.raises(SystemExit, match="--overwrite"):
        run("backup", lib, target)
    run("backup", lib, target, "--overwrite", "--no-check")

    (tmp_path/"dir").mkdir()
    run("backup", lib, tmp_path/"dir")
    assert len(list((tmp_path/"dir").glob("graph-*.db"))) == 1


def test_info(run, lib):
    assert "Total nodes" in run("info", lib)


def test_help(run):
    out = run("help")
    for command in ("createdb", "backup", "adduser", "deleteuser"):
        assert command in out
    assert "annotate" not in out
    assert "--overwrite" in run("help", "backup")
    with pytest.raises(SystemExit):
        run("help", "annotate")
