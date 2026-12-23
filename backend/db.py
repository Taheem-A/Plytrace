import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import psutil
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(
    os.getenv(
        "PLYTRACE_DATA",
        Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share")) / "Plytrace" / "Study-v1",
    )
).resolve()
ENGINE = ROOT / ".tools/sf/stockfish/stockfish-windows-x86-64-universal.exe"
SHA = "45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0"
CPU = max(1, min((os.cpu_count() or 2) - 1, 16))
MEM = max(32, min(4096, psutil.virtual_memory().total // (8 * 1024**2)))
PRESETS = {
    "Preview": 100000,
    "Standard": 300000,
    "Deep": 1500000,
    "Quality": 10000000,
    "Exhaustive": 30000000,
}
VERSION = "1.0"
now = time.time


def dump(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


load = json.loads


def digest(x):
    return hashlib.sha256(dump(x).encode()).hexdigest()


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False, allow_inf_nan=False)


Preset = Literal["Standard", "Preview", "Deep", "Quality", "Exhaustive", "Custom"]


class Settings(Model):
    username: str = Field(default="LeShuriken1", pattern=r"^[a-zA-Z0-9_-]{2,50}$")
    threads: int = Field(default=min(CPU, 4), ge=1, le=CPU)
    hash: int = Field(default=min(MEM, 256), ge=32, le=MEM)
    preset: Preset = "Standard"
    custom: int = Field(default=150000, ge=10000, le=100000000)
    customCap: int = Field(default=5000000, ge=10000, le=100000000)
    timeCap: int = Field(default=0, ge=0, le=7200)
    interactive: Literal["Preview", "Standard", "Deep"] = "Preview"
    syzygy: str = Field(default="", max_length=500)
    lc0: str = Field(default="", max_length=500)
    weights: str = Field(default="", max_length=500)
    backend: str = Field(default="", pattern=r"^[a-zA-Z0-9_.-]{0,64}$")
    visits: int = Field(default=5000, ge=100, le=200000)
    lcSeconds: int = Field(default=30, ge=1, le=300)

    @model_validator(mode="after")
    def limits(self):
        if self.customCap < self.custom:
            raise ValueError("Custom cap must reach the initial target")
        return self

    sync: bool = True
    auto: bool = True
    agent: str = Field(default="Plytrace/1.0", pattern=r"^[ -~]{3,120}$")
    engine: str = Field(default=str(ENGINE), max_length=500)

    @property
    def owner(self):
        return self.username.lower()

    @property
    def nodes(self):
        return PRESETS.get(self.preset, self.custom)


@contextmanager
def db(write=False):
    c = sqlite3.connect(HOME / "study.sqlite", timeout=10)
    c.row_factory = sqlite3.Row
    try:
        c.execute("pragma foreign_keys=ON")
        if write:
            c.execute("BEGIN IMMEDIATE")
        with c:
            yield c
    finally:
        c.close()


def init():
    HOME.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.execute("pragma journal_mode=WAL")
        c.execute("create table if not exists migrations(version text primary key, applied real)")
        for path in sorted((ROOT / "backend/migrations").glob("*.sql")):
            if not c.execute("select 1 from migrations where version=?", (path.name,)).fetchone():
                c.executescript("BEGIN IMMEDIATE;\n" + path.read_text())
                c.execute("insert into migrations values(?,?)", (path.name, now()))
        c.execute(
            "insert or ignore into settings values(1,?)",
            (Settings(sync=os.getenv("PLYTRACE_OFFLINE") != "1").model_dump_json(),),
        )


def settings(c):
    return Settings.model_validate_json(c.execute("select value from settings").fetchone()[0])


def one(c, sql, *args):
    r = c.execute(sql, args).fetchone()
    if not r:
        raise ValueError("Record not found for this profile")
    return dict(r)


def game(c, gid):
    return one(c, "select * from games where owner=? and id=?", settings(c).owner, gid)


def rows(c, sql, *args):
    return [dict(r) for r in c.execute(sql, args)]


def insert(c, table, **values):
    return c.execute(
        f"insert into {table} ({','.join(values)}) values ({','.join('?' for _ in values)})",
        list(values.values()),
    ).lastrowid
