import pytest

from backend import db


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setenv("PLYTRACE_OFFLINE", "1")
    db.init()
