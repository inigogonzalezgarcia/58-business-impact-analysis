"""Loading: the business processes and their impact over time (processes.csv), what each one depends on (dependencies.csv),
the IT services with their recovery capability and DR tests (services.csv), the Hyper-V replication status
(replication.csv), the suppliers (suppliers.csv), the people with their backups (people.csv) and the continuity policy
(settings.json). Forgiving column names, into plain dataclasses. processes.csv is required; every other file adds its checks
when it is there."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

PROC_ALIASES = {
    "id": ["Process", "Id", "Process id", "Ref"],
    "name": ["Name", "Process name", "Title"],
    "department": ["Department", "Business unit", "Area"],
    "owner": ["Owner", "Process owner", "Accountable"],
    "i4h": ["Impact4h", "Impact 4h", "4h"],
    "i1d": ["Impact1d", "Impact 1d", "1d", "Impact24h"],
    "i3d": ["Impact3d", "Impact 3d", "3d", "Impact72h"],
    "i1w": ["Impact1w", "Impact 1w", "1w", "Impact1week"],
    "regulatory": ["Regulatory", "Regulated", "Legal obligation"],
    "data_loss": ["DataLossTolerance", "Data loss tolerance", "Max data loss", "RPO"],
    "peak": ["PeakPeriods", "Peak periods", "Peak"],
    "last_bia": ["LastBIA", "Last BIA", "Reviewed"],
    "signed": ["SignedOff", "Signed off", "Approved"],
    "min_staff": ["MinimumStaff", "Minimum staff", "Min staff"],
    "alt_site": ["AltSite", "Alternate site", "Work area recovery"],
}
DEP_ALIASES = {
    "process": ["Process", "Process id"],
    "kind": ["Type", "Kind", "Dependency type"],
    "name": ["Name", "Dependency", "Service", "Supplier", "Person", "Site"],
}
SVC_ALIASES = {
    "id": ["Service", "Id", "Service id", "Application"],
    "name": ["Name", "Service name"],
    "owner": ["Owner", "Service owner"],
    "tier": ["Tier", "DeclaredTier", "Declared tier", "Criticality"],
    "rto_claimed": ["RTOClaimed", "RTO claimed", "RTO", "Declared RTO"],
    "backup": ["BackupInterval", "Backup interval", "RPOBackupInterval", "Backup frequency"],
    "depends": ["DependsOn", "Depends on", "Upstream"],
    "method": ["DRMethod", "DR method", "Recovery method"],
    "vms": ["VMs", "Servers", "Hosts"],
    "last_test": ["LastDRTest", "Last DR test", "Last test"],
    "tested_rto": ["TestedRTO", "Tested RTO", "Measured RTO"],
    "result": ["TestResult", "Test result", "Result"],
}
REP_ALIASES = {
    "vm": ["VMName", "VM", "Name"],
    "state": ["State", "ReplicationState"],
    "health": ["Health", "ReplicationHealth"],
    "freq": ["FrequencySec", "Frequency", "ReplicationFrequencySec"],
    "last": ["LastReplicationTime", "Last replication", "LastReplication"],
    "replica": ["ReplicaServer", "Replica server"],
}
SUP_ALIASES = {
    "id": ["Supplier", "Name", "Vendor"],
    "provides": ["Provides", "Service provided", "Service"],
    "recovery": ["ContractRecovery", "Contract recovery", "Recovery time", "Contract RTO"],
    "evidence": ["BCPEvidence", "BCP evidence", "Continuity evidence"],
    "exit": ["ExitPlan", "Exit plan"],
}
PEOPLE_ALIASES = {
    "id": ["Person", "User", "Id"],
    "name": ["Name", "DisplayName"],
    "role": ["Role", "Skills", "Knows"],
    "backup": ["Backup", "Deputy", "Cover"],
}
YES = {"yes", "y", "true", "1", "x", "si", "done", "signed", "approved"}
NO = {"no", "n", "false", "0", "none", "-", "n/a", "na", "pending", "todo", "missing", ""}
LEVELS = {"none": 1, "minor": 2, "moderate": 3, "major": 4, "severe": 5}
WINDOWS = [("i4h", 4), ("i1d", 24), ("i3d", 72), ("i1w", 168)]       # hours after the disruption
FILES = {"processes.csv": "Business processes", "dependencies.csv": "Dependencies", "services.csv": "IT services",
         "replication.csv": "Hyper-V replication", "suppliers.csv": "Suppliers", "people.csv": "People"}


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def key(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", _norm(s))


def yes(v) -> bool:
    return _norm(v) in YES


def done(v) -> bool:
    return _norm(v) not in NO


def parse_dt(v) -> datetime | None:
    s = str(v or "").strip()[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s if "%H" in fmt else s[:10], fmt)
        except ValueError:
            pass
    return None


def parse_d(v) -> date | None:
    x = parse_dt(v)
    return x.date() if x else None


def hours(v) -> float | None:
    """'15 min', '4 h', '1 d', '2 days', '1 week', '0.5', 'continuous' -> hours."""
    n = _norm(v)
    if n in ("0", "0 h", "0 min", "none", "no loss"):
        return 0.0
    if not n or n in NO:
        return None
    if any(w in n for w in ("continuous", "real time", "realtime", "zero", "sync")):
        return 0.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*([a-z]*)", n)
    if not m:
        return None
    x, u = float(m.group(1).replace(",", ".")), m.group(2)
    if u.startswith(("m", "min")) and not u.startswith("mo"):
        return x / 60
    if u.startswith("s"):
        return x / 3600
    if u.startswith("d"):
        return x * 24
    if u.startswith("w"):
        return x * 168
    return x


def level(v) -> int:
    n = _norm(v)
    if n.isdigit():
        return max(1, min(5, int(n)))
    for w, lv in LEVELS.items():
        if n.startswith(w[:4]):
            return lv
    return 0


def fmt_h(h: float | None) -> str:
    if h is None:
        return ""
    if h == 0:
        return "0"
    if h < 1:
        return f"{round(h * 60):g} min"
    if h < 48:
        return f"{round(h, 1):g} h"
    return f"{round(h / 24, 1):g} d"


@dataclass
class Process:
    id: str
    name: str
    department: str = ""
    owner: str = ""
    impacts: dict = field(default_factory=dict)     # window key -> level 1-5 (0 when empty)
    regulatory: bool = False
    data_loss: float | None = None                  # hours of data it can lose
    peak: str = ""
    last_bia: date | None = None
    signed: bool = False
    min_staff: str = ""
    alt_site: bool = True


@dataclass
class Dep:
    process: str
    kind: str        # service, supplier, person, site
    name: str


@dataclass
class Service:
    id: str
    name: str
    owner: str = ""
    tier: int = 0
    rto_claimed: float | None = None
    backup: float | None = None          # hours between restore points
    depends: list[str] = field(default_factory=list)
    method: str = ""
    vms: list[str] = field(default_factory=list)
    last_test: date | None = None
    tested_rto: float | None = None
    result: str = ""


@dataclass
class Replica:
    vm: str
    state: str = ""
    health: str = ""
    freq: float | None = None            # seconds
    last: datetime | None = None
    replica: str = ""


@dataclass
class Supplier:
    id: str
    provides: str = ""
    recovery: float | None = None
    evidence: date | None = None
    exit: bool = False


@dataclass
class Person:
    id: str
    name: str = ""
    role: str = ""
    backup: str = ""


@dataclass
class Settings:
    organisation: str = "Your organisation"
    review_date: date = field(default_factory=date.today)
    intolerable: int = 4                  # impact level at which the disruption can no longer be tolerated (4 = major)
    beyond: float = 336.0                 # MTPD when no window reaches it (two weeks)
    rto_factor: float = 0.5               # required RTO = MTPD x factor, to leave time to decide and to catch up
    tiers: list = field(default_factory=lambda: [[4, 1], [24, 2], [72, 3]])     # MTPD up to N hours -> tier; above: 4
    test_months: dict = field(default_factory=lambda: {"1": 6, "2": 12, "3": 24, "4": 36})
    bia_months: int = 12
    evidence_months: int = 12
    replication_late: float = 2.0         # a replica this many times its frequency behind is late
    score_amber: float = 90.0
    score_red: float = 75.0
    previous_score: float | None = None
    owners: dict = field(default_factory=lambda: {"bcm": "Business continuity manager", "it": "IT service continuity",
                                                  "procurement": "Procurement", "hr": "HR business partner"})


@dataclass
class Data:
    processes: list[Process]
    deps: list[Dep] = field(default_factory=list)
    services: list[Service] = field(default_factory=list)
    replicas: list[Replica] = field(default_factory=list)
    suppliers: list[Supplier] = field(default_factory=list)
    people: list[Person] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    sources: dict = field(default_factory=dict)


def _read(path: Path) -> list[dict]:
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    return list(csv.DictReader(text.splitlines(), delimiter=delim))


def _rows(path: Path, aliases: dict) -> list[dict]:
    rows = _read(path)
    fields = list(rows[0].keys()) if rows else []
    lower = {_norm(f): f for f in fields if f}
    pick = {}
    for k, names in aliases.items():
        for n in names:
            if _norm(n) in lower:
                pick[k] = lower[_norm(n)]
                break
    return [{k: str(r.get(col) or "").strip() for k, col in pick.items()} for r in rows]


def _list(v) -> list[str]:
    return [x.strip() for x in re.split(r"[;,|]+", str(v or "")) if x.strip()]


def _settings(path: Path) -> Settings:
    s = Settings()
    if not path.exists():
        return s
    for k, v in json.loads(path.read_text(encoding="utf-8")).items():
        if k == "review_date":
            s.review_date = parse_d(v) or s.review_date
        elif k in ("test_months", "owners") and isinstance(v, dict):
            getattr(s, k).update({str(a): b for a, b in v.items()})
        elif hasattr(s, k):
            setattr(s, k, v)
    return s


def kind(v) -> str:
    n = _norm(v)
    for k, words in (("service", ("service", "app", "system", "it")), ("supplier", ("supplier", "vendor", "third", "provider")),
                     ("person", ("person", "people", "staff", "key")), ("site", ("site", "office", "building", "location"))):
        if any(n.startswith(w) for w in words):
            return k
    return n


def load(folder: Path) -> Data:
    folder = Path(folder)
    p = folder / "processes.csv"
    if not p.exists():
        raise FileNotFoundError(f"{p} not found: export the business processes to processes.csv (docs/data-format.md)")
    d = Data(processes=[], settings=_settings(folder / "settings.json"))
    for r in _rows(p, PROC_ALIASES):
        if not r.get("id") and not r.get("name"):
            continue
        d.processes.append(Process(
            id=r.get("id") or r.get("name"), name=r.get("name") or r.get("id"), department=r.get("department", ""), owner=r.get("owner", ""),
            impacts={k: level(r.get(k)) for k, _ in WINDOWS}, regulatory=yes(r.get("regulatory")), data_loss=hours(r.get("data_loss")),
            peak=r.get("peak", ""), last_bia=parse_d(r.get("last_bia")), signed=done(r.get("signed")), min_staff=r.get("min_staff", ""),
            alt_site=_norm(r.get("alt_site")) not in ("no", "n", "false", "0", "none")))
    d.sources["processes.csv"] = len(d.processes)
    readers = (
        ("dependencies.csv", DEP_ALIASES, d.deps, lambda r: Dep(r.get("process", ""), kind(r.get("kind")), r.get("name", ""))),
        ("services.csv", SVC_ALIASES, d.services, lambda r: Service(
            r.get("id") or r.get("name", ""), r.get("name") or r.get("id", ""), r.get("owner", ""),
            int(re.sub(r"\D", "", r.get("tier", "")) or 0), hours(r.get("rto_claimed")), hours(r.get("backup")), _list(r.get("depends")),
            _norm(r.get("method")), _list(r.get("vms")), parse_d(r.get("last_test")), hours(r.get("tested_rto")), _norm(r.get("result")))),
        ("replication.csv", REP_ALIASES, d.replicas, lambda r: Replica(
            r.get("vm", ""), _norm(r.get("state")), _norm(r.get("health")), float(r.get("freq")) if re.fullmatch(r"\d+(\.\d+)?", r.get("freq", "")) else None,
            parse_dt(r.get("last")), r.get("replica", ""))),
        ("suppliers.csv", SUP_ALIASES, d.suppliers, lambda r: Supplier(r.get("id", ""), r.get("provides", ""), hours(r.get("recovery")),
                                                                         parse_d(r.get("evidence")), done(r.get("exit")))),
        ("people.csv", PEOPLE_ALIASES, d.people, lambda r: Person(r.get("id", ""), r.get("name", ""), r.get("role", ""), r.get("backup", ""))),
    )
    for name, aliases, target, make in readers:
        f = folder / name
        if f.exists():
            target.extend(x for x in (make(r) for r in _rows(f, aliases)) if any(str(v) for v in vars(x).values()))
            d.sources[name] = len(target)
    return d
