import sqlite3

import pytest

from DB.engine import get_engine, init_db, session_scope
from DB.users_DB.models import Credential, User
from demo.make_copy import make_copy


@pytest.fixture
def live(tmp_path):
    path = tmp_path / "live.db"
    eng = get_engine(str(path))
    init_db(eng)
    with session_scope(eng) as s:
        people = [User(display_name="Jay Example", sensorbio_user_id="sb-1"),
                  User(display_name="Maya (demo)", sensorbio_user_id="demo:maya"),
                  User(display_name="Riley Sample", sensorbio_user_id="sb-2")]
        s.add_all(people)
        s.flush()
        s.add(Credential(user_id=people[0].id, email="jay@example.com", password_hash="scrypt$secret"))
    eng.dispose()
    return path


def test_copy_renames_others_keeps_presenter_and_drops_logins(live, tmp_path):
    out = tmp_path / "share.db"
    counts = make_copy(live, out, keep=("jay",))
    assert counts == {"renamed": 1, "kept": 1, "logins_removed": 1}
    db = sqlite3.connect(out)
    names = [r[0] for r in db.execute("select display_name from user order by id")]
    assert names == ["Jay Example", "Maya (demo)", "Participant 2"]  # replay numbering
    assert db.execute("select count(*) from credential").fetchone()[0] == 0
    db.close()
    assert not (tmp_path / "share.db-wal").exists()  # one file to send
    assert b"scrypt$secret" not in out.read_bytes() and b"Riley" not in out.read_bytes()
    live_db = sqlite3.connect(live)  # the live database is untouched
    assert live_db.execute("select count(*) from credential").fetchone()[0] == 1


def test_never_overwrites_the_live_database(live):
    with pytest.raises(ValueError, match="different file"):
        make_copy(live, live)
