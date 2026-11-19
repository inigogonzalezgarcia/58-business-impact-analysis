import csv
import json
from datetime import date
from pathlib import Path

from bia import simulate
from bia.checks import mtpd, review, summary, tier_of
from bia.cli import OUTPUTS, run
from bia.model import Process, Settings, hours, level, load

RD = "2026-11-19"
PH = ["Process", "Name", "Department", "Owner", "Impact4h", "Impact1d", "Impact3d", "Impact1w", "Regulatory", "DataLossTolerance", "LastBIA", "SignedOff", "AltSite"]
SH = ["Service", "Name", "Owner", "Tier", "RTOClaimed", "BackupInterval", "DependsOn", "DRMethod", "VMs", "LastDRTest", "TestedRTO", "TestResult"]


def write(folder: Path, files: dict, settings: dict | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, (header, rows) in files.items():
        with (folder / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
    (folder / "settings.json").write_text(json.dumps({"organisation": "Test", "review_date": RD, **(settings or {})}))
    return folder


def proc(i="P1", name="Payments", **kw):
    row = dict(zip(PH, [i, name, "Ops", "Ana", "major", "severe", "severe", "severe", "no", "1 h", "2026-06-01", "yes", "yes"]))
    row.update(kw)
    return [row[h] for h in PH]


def svc(i="APP", **kw):
    row = dict(zip(SH, [i, i + " app", "IT", "1", "1 h", "15 min", "", "Replica", "", "2026-10-01", "1 h", "pass"]))
    row.update(kw)
    return [row[h] for h in SH]


def codes(folder):
    d = load(folder)
    rv = review(d)
    return d, rv, [f.code for f in rv.findings]


def test_parsers():
    assert hours("15 min") == 0.25 and hours("4 h") == 4 and hours("1 d") == 24 and hours("2 weeks") == 336 and hours("0") == 0
    assert hours("continuous") == 0 and hours("") is None
    assert level("Severe") == 5 and level("major") == 4 and level("3") == 3 and level("") == 0


def test_mtpd_and_tier():
    s = Settings()
    p = Process("P", "x", impacts={"i4h": 2, "i1d": 4, "i3d": 5, "i1w": 5})
    assert mtpd(p, s) == 24 and tier_of(24, s) == 2
    assert mtpd(Process("Q", "y", impacts={"i4h": 1, "i1d": 1, "i3d": 2, "i1w": 3}), s) == 336 and tier_of(336, s) == 4


def test_clean_process_has_no_findings(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc()]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "APP"]]),
                         "services.csv": (SH, [svc()])})
    d, rv, c = codes(f)
    assert c == [] and rv.status == "GREEN" and rv.score == 100.0
    assert rv.processes[0]["tier"] == 1 and rv.processes[0]["rto_needed"] == "2 h"


def test_rto_gap_through_a_dependency(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc()]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "APP"]]),
                         "services.csv": (SH, [svc(DependsOn="DB"), svc("DB", TestedRTO="6 h", Tier="2")])})
    d, rv, c = codes(f)
    gap = next(x for x in rv.findings if x.code == "RTO-GAP")
    assert gap.subject == "DB" and gap.severity == "RED" and "back in 6 h" in gap.text       # the database the app runs on is too slow
    assert "TIER-LOW" in c                                                                  # and it is declared tier 2 for a tier 1 process
    assert [r["service"] for r in rv.sequence] == ["DB", "APP"]                             # it comes back first


def test_untested_and_failed_tests(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc()]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "APP"], ["P1", "service", "B"]]),
                         "services.csv": (SH, [svc(LastDRTest="", TestedRTO="", TestResult=""), svc("B", TestResult="fail")])})
    d, rv, c = codes(f)
    assert {"RTO-UNTESTED", "TEST-STALE", "TEST-FAILED"} <= set(c)
    assert {t["state"] for t in rv.tests} == {"never tested", "failed"}


def test_stale_test_by_tier(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc()]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "APP"]]),
                         "services.csv": (SH, [svc(LastDRTest="2026-04-01")])})
    d, rv, c = codes(f)
    assert next(x for x in rv.findings if x.code == "TEST-STALE").severity == "RED"        # tier 1: every 6 months


def test_rpo_gap_and_zero_loss(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc(DataLossTolerance="0")]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "APP"], ["P1", "service", "NET"]]),
                         "services.csv": (SH, [svc(), svc("NET", BackupInterval="")])})
    d, rv, c = codes(f)
    r = [x for x in rv.findings if x.code == "RPO-GAP"]
    assert [x.subject for x in r] == ["APP"] and "can lose no data" in r[0].text            # the network holds no data: no RPO check


def test_replication_late(tmp_path):
    rep = (["VMName", "State", "Health", "FrequencySec", "LastReplicationTime", "ReplicaServer"],
           [["VM1", "Replicating", "Normal", "300", "2026-11-19 07:58:00", "R"], ["VM2", "Error", "Critical", "300", "2026-11-18 20:00:00", "R"]])
    f = write(tmp_path, {"processes.csv": (PH, [proc(DataLossTolerance="10 min")]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "APP"], ["P1", "service", "B"]]),
                         "services.csv": (SH, [svc(BackupInterval="4 h", VMs="VM1"), svc("B", BackupInterval="4 h", VMs="VM2")]), "replication.csv": rep})
    d, rv, c = codes(f)
    assert "REP-LATE" in c
    assert [x.subject for x in rv.findings if x.code == "RPO-GAP"] == ["B"]                 # VM1 replicates every 5 min; VM2 falls back to the 4 h backup


def test_suppliers_people_sites(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc(AltSite="no")]),
                         "dependencies.csv": (["Process", "Type", "Name"], [["P1", "supplier", "Bureau"], ["P1", "person", "Marta"], ["P1", "site", "HQ"]]),
                         "suppliers.csv": (["Supplier", "Provides", "ContractRecovery", "BCPEvidence"], [["Bureau", "Network", "4 h", "2025-01-01"]]),
                         "people.csv": (["Person", "Name", "Role", "Backup"], [["m", "Marta", "Operator", ""]])})
    d, rv, c = codes(f)
    assert {"SUP-GAP", "SUP-EVIDENCE", "PEOPLE-SPOF", "SITE-SPOF"} <= set(c)
    assert next(x for x in rv.findings if x.code == "PEOPLE-SPOF").severity == "RED"


def test_bia_quality(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc(DataLossTolerance="", Regulatory="yes"), proc("P2", "Audit", LastBIA="2025-01-01"),
                                               proc("P3", "Sales", SignedOff="no")])})
    d, rv, c = codes(f)
    assert next(x for x in rv.findings if x.code == "BIA-INCOMPLETE").severity == "RED"
    assert {"BIA-STALE", "BIA-UNSIGNED"} <= set(c)


def test_unknown_dependency(tmp_path):
    f = write(tmp_path, {"processes.csv": (PH, [proc()]), "dependencies.csv": (["Process", "Type", "Name"], [["P1", "service", "Ghost"], ["P1", "service", "APP"]]),
                         "services.csv": (SH, [svc()])})
    d, rv, c = codes(f)
    assert [x.subject for x in rv.findings if x.code == "DEP-UNKNOWN"] == ["Ghost"]


def test_other_column_names_and_semicolons(tmp_path):
    (tmp_path / "processes.csv").write_text("Ref;Process name;Process owner;4h;1d;3d;1w;Max data loss\nX1;Billing;Ana;minor;major;severe;severe;30 min\n", encoding="utf-8")
    p = load(tmp_path).processes[0]
    assert (p.id, p.name, p.owner, p.impacts["i1d"], p.data_loss) == ("X1", "Billing", "Ana", 4, 0.5)


def test_missing_processes(tmp_path):
    try:
        load(tmp_path)
    except FileNotFoundError as exc:
        assert "processes.csv" in str(exc)
    else:
        raise AssertionError("expected FileNotFoundError")


def test_demo_end_to_end(tmp_path):
    simulate.write(tmp_path / "data")
    sm = run(tmp_path / "data", tmp_path / "out")
    for name in OUTPUTS:
        assert (tmp_path / "out" / name).exists(), name
    assert sm["status"] == "RED" and sm["tier1"] == 3 and sm["tests_due"] == 6 and sm["decisions"] == 6
    assert load(tmp_path / "data").settings.review_date == date(2026, 11, 19)
    pack = (tmp_path / "out" / "bia-pack.md").read_text(encoding="utf-8")
    assert "Payments hub" in pack and "Result: RED" in pack


def test_demo_is_deterministic(tmp_path):
    simulate.write(tmp_path / "a")
    simulate.write(tmp_path / "b")
    for f in (tmp_path / "a").iterdir():
        assert f.read_bytes() == (tmp_path / "b" / f.name).read_bytes(), f.name
    assert summary(load(tmp_path / "a"), review(load(tmp_path / "a")))["score"] == summary(load(tmp_path / "b"), review(load(tmp_path / "b")))["score"]
