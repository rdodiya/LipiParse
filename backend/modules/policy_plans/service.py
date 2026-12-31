"""The plans policy (PRD Task 16), no HTTP: a free trial page cap, page packs, an annual plan. Prices live in the config
file only (`POLICY_PLANS_CONFIG`), never in code.

Rules
- A user (`client_id` + `user_id`) has a balance of pages: `trial_pages` from the config, plus every pack granted to them.
  Pages are spent trial first, then pack pages. An active annual plan removes the cap (and spends no balance).
- `authorize(scan)` RESERVES the pages in one write transaction (`BEGIN IMMEDIATE`: one writer at a time), so a burst of
  uploads cannot pass a balance that is not there. Pages known at upload (a readable PDF) are held in full and the allowed
  scan comes back with `limits.max_pages` = the held pages, so the core's worker fails a longer file (`page_limit`).
  Unknown count (an image, an unreadable PDF): allowed while any balance is left, 1 page is held, and `limits.max_pages` is
  the whole balance at that moment. That is the one soft spot: several such uploads at once can each be bounded by the
  same balance, so the balance can end up a few pages negative (never more pages than the files hold).
- `usage` after a job RECORDS the pages the job used (once per `job_id`: a replay changes nothing) and releases the oldest
  hold of that user. The core also reports a failed job with `pages: 0`, which gives its hold back. A hold nobody reports
  on (job deleted while queued, worker crash) expires after `hold_minutes`, so a lost job cannot lock a balance for good.
- Nothing is spent at authorize: the balance is `granted - used - open holds`, so only finished jobs consume pages.

State is this module's own SQLite file. Parameterised SQL only. No document content ever reaches this module.
"""
import json
import sqlite3
import sys
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, ValidationError, model_validator

from .schemas import Manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

SCHEMA = """
CREATE TABLE IF NOT EXISTS grants (
    grant_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    pack_id TEXT,
    pages INTEGER NOT NULL,
    annual_until TEXT,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS grants_by_user ON grants (client_id, user_id);
CREATE TABLE IF NOT EXISTS holds (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    pages INTEGER NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS holds_by_user ON holds (client_id, user_id);
CREATE TABLE IF NOT EXISTS usage (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    pages INTEGER NOT NULL,
    job_id TEXT,
    covered INTEGER NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_by_user ON usage (client_id, user_id);
CREATE UNIQUE INDEX IF NOT EXISTS usage_once_per_job ON usage (client_id, user_id, job_id) WHERE job_id IS NOT NULL;
"""


# ---- config ---------------------------------------------------------------------------------------------------------

class ConfigError(ValueError):
    """The plans config cannot be used; the message says what to fix and never quotes a value."""


Price = Annotated[StrictInt, Field(ge=0)] | Annotated[StrictFloat, Field(ge=0, allow_inf_nan=False)]  # a real number, not "100"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a typo such as `trial_page` is an error, not a silently missing rule


class Pack(_Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    pages: StrictInt = Field(ge=1, le=1_000_000)
    price: Price


class Annual(_Strict):
    price: Price
    days: StrictInt = Field(ge=1, le=3660)


class PlansConfig(_Strict):
    trial_pages: StrictInt = Field(ge=0, le=1_000_000)  # required: leaving it out must not silently mean "no trial"
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    packs: list[Pack] = []
    annual: Annual | None = None
    hold_minutes: StrictInt = Field(default=120, ge=1, le=10_080)

    @model_validator(mode="after")
    def pack_ids_are_unique(self):
        ids = [p.id for p in self.packs]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate pack id: {sorted({i for i in ids if ids.count(i) > 1})}")
        return self


def load_config(path: str) -> PlansConfig:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"plans config not found: {path} (set POLICY_PLANS_CONFIG)")
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"plans config {path} cannot be read: {type(e).__name__}")
    except yaml.YAMLError:
        raise ConfigError(f"plans config {path} is not valid YAML")
    if not isinstance(data, dict):
        raise ConfigError(f"plans config {path} must be a mapping with trial_pages, packs, annual")
    try:
        return PlansConfig(**data)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(str(p) for p in err['loc']) or 'config'}: {err['msg']}" for err in e.errors())
        raise ConfigError(f"plans config {path} is not valid: {problems}")  # error messages carry no input values


def public_plans(cfg: PlansConfig) -> dict | None:
    """The `plans` block of `public-config` (frontend: `{currency?, packs?: [{id, pages, price}], annual?: {price}}`), from
    this config and nothing else. None when nothing is for sale: the frontend then says plans are not available yet."""
    plans: dict = {}
    if cfg.currency:
        plans["currency"] = cfg.currency
    if cfg.packs:
        plans["packs"] = [{"id": p.id, "pages": p.pages, "price": p.price} for p in cfg.packs]
    if cfg.annual:
        plans["annual"] = {"price": cfg.annual.price}
    return plans if ("packs" in plans or "annual" in plans) else None


def check_public_config(cfg: PlansConfig, path: str) -> None:
    """The core serves `plans` from the client's public-config.json; this module enforces from its own config. Both must
    say the same, so with POLICY_PLANS_PUBLIC_CONFIG set the module refuses to start when they differ."""
    try:
        published = json.loads(Path(path).read_text(encoding="utf-8")).get("plans")
    except (OSError, ValueError, AttributeError):
        raise ConfigError(f"POLICY_PLANS_PUBLIC_CONFIG {path} is not a readable JSON object")
    if published != public_plans(cfg):
        raise ConfigError(f"the 'plans' block of {path} differs from the plans config; regenerate it with "
                          f"`python -m modules.policy_plans.service <plans config>` and paste it under \"plans\"")


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest(**yaml.safe_load(path.read_text(encoding="utf-8")))


# ---- policy ---------------------------------------------------------------------------------------------------------

class UnknownPlan(LookupError):
    """A grant names a pack or plan the config does not have."""


class GrantConflict(Exception):
    """A grant_id already used for a different grant."""


def stamp(moment: datetime) -> str:
    """UTC, fixed width: stored timestamps compare correctly as text."""
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


class PlansPolicy:
    def __init__(self, db_path: str, config: PlansConfig):
        self.db_path, self.config = db_path, config
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.db_path, timeout=10, isolation_level=None)) as db:
            yield db

    @contextmanager
    def _write(self):
        """One write transaction: the reads and writes inside it cannot interleave with another writer's."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    # -- reads (inside or outside a transaction) --

    def _annual_until(self, db, client: str, user: str, now: datetime) -> str | None:
        """When the user's annual plan ends, if it is running at `now` (the end itself is already expired)."""
        until = db.execute("SELECT MAX(annual_until) FROM grants WHERE client_id = ? AND user_id = ? AND kind = 'annual'",
                           (client, user)).fetchone()[0]
        return until if until and until > stamp(now) else None

    def _figures(self, db, client: str, user: str, now: datetime) -> tuple[int, int, int]:
        """(pages granted by packs, pages used and not covered by an annual plan, pages held by running jobs)."""
        packs = db.execute("SELECT COALESCE(SUM(pages), 0) FROM grants WHERE client_id = ? AND user_id = ? AND kind = 'pack'",
                           (client, user)).fetchone()[0]
        used = db.execute("SELECT COALESCE(SUM(pages), 0) FROM usage WHERE client_id = ? AND user_id = ? AND covered = 0",
                          (client, user)).fetchone()[0]
        held = db.execute("SELECT COALESCE(SUM(pages), 0) FROM holds WHERE client_id = ? AND user_id = ? AND expires_at > ?",
                          (client, user, stamp(now))).fetchone()[0]
        return packs, used, held

    def balance(self, client_id: str, user_id: str, now: datetime) -> dict:
        """What the user has left, for GET /balance. Keys are present only when they mean something."""
        with self._db() as db:
            packs, used, held = self._figures(db, client_id, user_id, now)
            until = self._annual_until(db, client_id, user_id, now)
        trial, spent = self.config.trial_pages, used + held
        out: dict = {}
        if trial > 0:
            out["trial_pages_left"] = max(trial - spent, 0)
        if packs > 0:
            out["pages_left"] = max(packs - max(spent - trial, 0), 0)
        if until:
            out["annual_until"] = datetime.fromisoformat(until).isoformat()
        return out

    # -- the contract --

    def authorize(self, caller: dict, action: str, pages: int | None, now: datetime) -> dict:
        if action != "scan":
            return {"allow": True, "reason": None, "limits": {}}
        client, user = caller["client_id"], caller["user_id"]
        with self._write() as db:
            if self._annual_until(db, client, user, now):
                return {"allow": True, "reason": None, "limits": {}}
            db.execute("DELETE FROM holds WHERE expires_at <= ?", (stamp(now),))
            packs, used, held = self._figures(db, client, user, now)
            available = self.config.trial_pages + packs - used - held
            need = max(pages, 1) if pages is not None else 1
            if available < need:
                return {"allow": False, "reason": "trial_exhausted", "limits": {"pages_left": max(available, 0)}}  # for the core's message
            expires = stamp(now + timedelta(minutes=self.config.hold_minutes))
            db.execute("INSERT INTO holds (client_id, user_id, pages, expires_at) VALUES (?, ?, ?, ?)", (client, user, need, expires))
        return {"allow": True, "reason": None, "limits": {"max_pages": need if pages is not None else available}}

    def usage(self, caller: dict, action: str, pages: int, job_id: str | None, now: datetime) -> None:
        if action != "scan":
            return
        client, user = caller["client_id"], caller["user_id"]
        with self._write() as db:
            covered = 1 if self._annual_until(db, client, user, now) else 0
            inserted = db.execute("INSERT OR IGNORE INTO usage (client_id, user_id, action, pages, job_id, covered, at) "
                                  "VALUES (?, ?, ?, ?, ?, ?, ?)", (client, user, action, pages, job_id, covered, stamp(now))).rowcount
            if inserted:  # a replay of the same job releases nothing more
                db.execute("DELETE FROM holds WHERE seq = (SELECT seq FROM holds WHERE client_id = ? AND user_id = ? AND expires_at > ? "
                           "ORDER BY pages = ? DESC, seq LIMIT 1)", (client, user, stamp(now), pages))

    def grant(self, client_id: str, user_id: str, kind: str, pack_id: str | None, grant_id: str | None, now: datetime) -> dict:
        """Credit a pack or start/extend the annual plan. With a `grant_id` the same call again changes nothing.
        Raises UnknownPlan (the config has no such pack, or no annual plan) and GrantConflict (id used for another grant)."""
        if kind == "pack":
            pack = next((p for p in self.config.packs if p.id == pack_id), None)
            if pack is None:
                raise UnknownPlan(f"no pack {pack_id!r} in the plans config")
        elif self.config.annual is None:
            raise UnknownPlan("the plans config has no annual plan")
        grant_id, replayed = grant_id or uuid.uuid4().hex, False
        with self._write() as db:
            row = db.execute("SELECT client_id, user_id, kind, pack_id FROM grants WHERE grant_id = ?", (grant_id,)).fetchone()
            if row:
                if tuple(row) != (client_id, user_id, kind, pack_id if kind == "pack" else None):
                    raise GrantConflict(f"grant_id {grant_id!r} was used for a different grant")
                replayed = True
            elif kind == "pack":
                db.execute("INSERT INTO grants (grant_id, client_id, user_id, kind, pack_id, pages, annual_until, at) "
                           "VALUES (?, ?, ?, 'pack', ?, ?, NULL, ?)", (grant_id, client_id, user_id, pack.id, pack.pages, stamp(now)))
            else:  # annual: from now, or from the end of the plan still running
                current = self._annual_until(db, client_id, user_id, now)
                start = max(now, datetime.fromisoformat(current)) if current else now
                db.execute("INSERT INTO grants (grant_id, client_id, user_id, kind, pack_id, pages, annual_until, at) "
                           "VALUES (?, ?, ?, 'annual', NULL, 0, ?, ?)",
                           (grant_id, client_id, user_id, stamp(start + timedelta(days=self.config.annual.days)), stamp(now)))
        return {"ok": True, "replayed": replayed, "grant_id": grant_id, **self.balance(client_id, user_id, now)}


if __name__ == "__main__":  # python -m modules.policy_plans.service <plans config>: print the `plans` block for public-config.json
    if len(sys.argv) != 2:
        sys.exit("usage: python -m modules.policy_plans.service <plans config.yaml>")
    try:
        block = public_plans(load_config(sys.argv[1]))
    except ConfigError as e:
        sys.exit(str(e))
    print(json.dumps({"plans": block} if block else {}, indent=2))
