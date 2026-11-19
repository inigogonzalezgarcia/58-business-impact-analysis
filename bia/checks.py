"""The review. For each business process: the maximum tolerable period of disruption (MTPD) from its impact over time, the
tier and the recovery objectives it needs (RTO, RPO) under the continuity policy; then whether what it depends on can meet
them: the IT services and everything they run on (tested or only claimed recovery time, restore points from backups and
Hyper-V replication, DR tests on time and passed, declared tier), suppliers (contract recovery time, continuity evidence),
key people with no cover and sites with no alternate. Each finding has a severity, an owner and a due date; a resilience
score per process and department; the order in which to bring services back; a DR test plan; and decisions."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .model import WINDOWS, Data, Process, Service, fmt_h, key

AREAS = {"bia": "Business impact analysis", "recovery": "Recovery capability", "testing": "DR testing", "third": "Suppliers, people and sites"}


@dataclass
class Finding:
    code: str
    severity: str
    area: str
    subject: str
    text: str
    items: list[str] = field(default_factory=list)       # process ids it affects
    owner: str = ""
    due: date | None = None
    action: str = ""


@dataclass
class Review:
    findings: list[Finding] = field(default_factory=list)
    processes: list[dict] = field(default_factory=list)
    services: list[dict] = field(default_factory=list)
    sequence: list[dict] = field(default_factory=list)
    tests: list[dict] = field(default_factory=list)
    departments: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    score: float = 0.0
    status: str = "GREEN"


def _due(rd: date, sev: str) -> date:
    return rd + timedelta(days=14 if sev == "RED" else 45)


def _months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            pass
    return d


def mtpd(p: Process, s) -> float:
    for k, h in WINDOWS:
        if p.impacts.get(k, 0) >= s.intolerable:
            return float(h)
    return float(s.beyond)


def tier_of(h: float, s) -> int:
    for limit, t in s.tiers:
        if h <= limit:
            return int(t)
    return int(s.tiers[-1][1]) + 1 if s.tiers else 4


def review(d: Data) -> Review:
    s, rd = d.settings, d.settings.review_date
    now = datetime.combine(rd, datetime.min.time()) + timedelta(hours=8)
    rv = Review()
    svc = {key(x.id): x for x in d.services}
    svc.update({key(x.name): x for x in d.services if key(x.name) not in svc})
    sup = {key(x.id): x for x in d.suppliers}
    ppl = {key(x.id): x for x in d.people}
    ppl.update({key(x.name): x for x in d.people if x.name})
    reps = {key(r.vm): r for r in d.replicas}
    by_id = {p.id: p for p in d.processes}
    owners = s.owners
    flags: dict[str, list[str]] = defaultdict(list)          # process id -> codes
    checks: dict[str, list[bool]] = defaultdict(list)        # process id -> pass/fail per check

    def add(f: Finding):
        f.due = f.due or _due(rd, f.severity)
        rv.findings.append(f)
        for i in f.items:
            flags[i].append(f.code)

    # --- each process: MTPD, tier, required objectives
    need = {}
    for p in d.processes:
        m = mtpd(p, s)
        need[p.id] = {"mtpd": m, "tier": tier_of(m, s), "rto": round(m * s.rto_factor, 2), "rpo": p.data_loss}

    # --- the BIA itself
    for p in d.processes:
        t = need[p.id]["tier"]
        gaps = [w for w, ok in (("owner", p.owner), ("impact over time", any(p.impacts.values())), ("data loss tolerance", p.data_loss is not None)) if not ok]
        checks[p.id].append(not gaps)
        if gaps:
            add(Finding("BIA-INCOMPLETE", "RED" if p.regulatory or t == 1 else "AMBER", "bia", p.id, f"{p.name}: no {', '.join(gaps)}", [p.id],
                        p.owner or owners["bcm"], action="Complete the BIA with the process owner"))
        fresh = p.last_bia is not None and _months(p.last_bia, s.bia_months) >= rd
        checks[p.id].append(fresh and p.signed)
        if not fresh:
            add(Finding("BIA-STALE", "AMBER", "bia", p.id, f"{p.name}: BIA " + (f"last reviewed {p.last_bia:%d %b %Y}" if p.last_bia else "never reviewed")
                        + f" (every {s.bia_months} months)", [p.id], p.owner or owners["bcm"], action="Review the BIA with the owner"))
        elif not p.signed:
            add(Finding("BIA-UNSIGNED", "AMBER", "bia", p.id, f"{p.name}: BIA of {p.last_bia:%d %b %Y} not signed off by the owner", [p.id],
                        p.owner or owners["bcm"], action="Get the owner's sign-off"))

    # --- dependencies
    deps = defaultdict(lambda: defaultdict(list))
    unknown = defaultdict(list)
    for dp in d.deps:
        if dp.process not in by_id:
            continue
        k = key(dp.name)
        if dp.kind == "service":
            if k in svc:
                deps[dp.process]["service"].append(svc[k])
            elif d.services:
                unknown[dp.name].append(dp.process)
        elif dp.kind == "supplier":
            deps[dp.process]["supplier"].append(sup.get(k) or dp.name)
        elif dp.kind == "person":
            deps[dp.process]["person"].append(ppl.get(k) or dp.name)
        elif dp.kind == "site":
            deps[dp.process]["site"].append(dp.name)
    for name, ps in sorted(unknown.items()):
        add(Finding("DEP-UNKNOWN", "AMBER", "recovery", name, f"{name} is a dependency of {', '.join(by_id[i].name for i in ps)} and is not in the service list",
                    ps, owners["it"], action="Add it to the service list with its recovery capability, or fix the dependency"))

    def closure(x: Service, seen=None) -> list[Service]:
        seen = seen if seen is not None else set()
        if key(x.id) in seen:
            return []
        seen.add(key(x.id))
        out = [x]
        for u in x.depends:
            if key(u) in svc:
                out += closure(svc[key(u)], seen)
        return out

    # what each service must meet: the most demanding of the processes that need it, directly or through another service
    req = {}
    for p in d.processes:
        for x in deps[p.id]["service"]:
            for y in closure(x):
                r = req.setdefault(y.id, {"rto": None, "rpo": None, "tier": 9, "procs": []})
                n = need[p.id]
                r["rto"] = n["rto"] if r["rto"] is None else min(r["rto"], n["rto"])
                if n["rpo"] is not None:
                    r["rpo"] = n["rpo"] if r["rpo"] is None else min(r["rpo"], n["rpo"])
                r["tier"] = min(r["tier"], n["tier"])
                if p.id not in r["procs"]:
                    r["procs"].append(p.id)

    # --- each service: what it can actually deliver
    cap, test_ok = {}, {}
    for x in d.services:
        tested_ok = x.last_test is not None and x.tested_rto is not None and not x.result.startswith("fail")
        rto = x.tested_rto if tested_ok else x.rto_claimed
        rpo, rep_note = x.backup, ""
        late = []
        for vm in x.vms:
            r = reps.get(key(vm))
            if not r:
                continue
            lag = (now - r.last).total_seconds() / 3600 if r.last else None
            ok = r.health in ("normal", "") and r.state in ("replicating", "") and lag is not None and r.freq and lag <= s.replication_late * r.freq / 3600
            if ok:
                rpo = min(rpo if rpo is not None else 1e9, max(r.freq / 3600, lag))
            else:
                rpo = x.backup          # one replica behind: the restore point to count on is the backup
                late.append(f"{r.vm} ({r.health or r.state or 'unknown'}" + (f", last {fmt_h(lag)} ago" if lag is not None else "") + ")")
        if late:
            rpo = x.backup
        cap[x.id] = {"rto": rto, "tested": tested_ok, "rpo": rpo, "late": late}
        if late:
            r = req.get(x.id)
            add(Finding("REP-LATE", "RED" if r and r["tier"] <= 2 else "AMBER", "recovery", x.id, f"{x.name}: replication behind or unhealthy for " + ", ".join(late),
                        r["procs"] if r else [], x.owner or owners["it"], action="Fix the replication and check the replica can start"))

    for x in d.services:
        r, c = req.get(x.id), cap[x.id]
        if not r:
            continue
        t, procs = r["tier"], r["procs"]
        name_procs = ", ".join(by_id[i].name for i in procs[:4]) + (f" and {len(procs) - 4} more" if len(procs) > 4 else "")
        miss_rto = [i for i in procs if c["rto"] is not None and c["rto"] > need[i]["rto"]]
        miss_rpo = [i for i in procs if need[i]["rpo"] is not None and (c["rpo"] is None or c["rpo"] > need[i]["rpo"])]
        names = lambda ids: ", ".join(by_id[i].name for i in ids[:4]) + (f" and {len(ids) - 4} more" if len(ids) > 4 else "")
        if c["rto"] is None:
            add(Finding("RTO-UNKNOWN", "RED" if t <= 2 else "AMBER", "recovery", x.id, f"{x.name}: no recovery time, claimed or tested; needed within {fmt_h(r['rto'])} by {name_procs}",
                        procs, x.owner or owners["it"], action="Set a recovery time and test it"))
        elif c["rto"] > r["rto"]:
            add(Finding("RTO-GAP", "RED" if min(need[i]["tier"] for i in miss_rto) <= 2 else "AMBER", "recovery", x.id, f"{x.name}: back in {fmt_h(c['rto'])}" + ("" if c["tested"] else " (claimed, not tested)")
                        + f", needed in {fmt_h(r['rto'])} by {names(miss_rto)}", miss_rto, x.owner or owners["it"],
                        action="Close the gap (faster recovery method, standby, runbook) or agree the risk with the process owners"))
        elif not c["tested"]:
            add(Finding("RTO-UNTESTED", "RED" if t == 1 else "AMBER", "recovery", x.id, f"{x.name}: {fmt_h(c['rto'])} is claimed, never shown in a DR test; needed in {fmt_h(r['rto'])}",
                        procs, x.owner or owners["it"], action="Prove it in the next DR test"))
        holds_data = x.backup is not None or bool(x.vms)
        if r["rpo"] is not None and holds_data and (c["rpo"] is None or c["rpo"] > r["rpo"]):
            add(Finding("RPO-GAP", "RED" if min(need[i]["tier"] for i in miss_rpo) <= 2 else "AMBER", "recovery", x.id, f"{x.name}: restore points every {fmt_h(c['rpo']) or 'unknown'}, "
                        f"{names(miss_rpo)} " + ("can lose no data" if r["rpo"] == 0 else f"can lose at most {fmt_h(r['rpo'])}"), miss_rpo, x.owner or owners["it"],
                        action="Back up or replicate more often, or agree the data loss with the owners"))
        if x.tier and x.tier > t:
            add(Finding("TIER-LOW", "AMBER", "recovery", x.id, f"{x.name} is declared tier {x.tier} and supports tier {t} processes", procs,
                        x.owner or owners["it"], action=f"Raise it to tier {t}: backups, monitoring and tests of that tier"))
        # tests
        months = int(s.test_months.get(str(t), 12))
        nxt = _months(x.last_test, months) if x.last_test else None
        state = ("never tested" if not x.last_test else "failed" if x.result.startswith("fail")
                 else "overdue" if nxt < rd else "partial" if x.result.startswith("part") else "ok")
        test_ok[x.id] = state in ("ok", "partial")
        if state != "ok" or nxt <= rd + timedelta(days=90):
            rv.tests.append({"service": x.id, "name": x.name, "tier": t, "method": x.method, "last_test": x.last_test.isoformat() if x.last_test else "",
                             "result": x.result, "next_due": nxt.isoformat() if nxt and state not in ("failed", "never tested") else rd.isoformat(),
                             "state": state, "processes": " ".join(procs)})
        if state == "failed":
            add(Finding("TEST-FAILED", "RED", "testing", x.id, f"{x.name}: last DR test failed ({x.last_test:%d %b %Y})", procs, x.owner or owners["it"],
                        action="Fix what failed and test again"))
        elif state in ("never tested", "overdue"):
            add(Finding("TEST-STALE", "RED" if t == 1 else "AMBER", "testing", x.id, f"{x.name}: " + ("never tested" if not x.last_test else f"last test {x.last_test:%d %b %Y}")
                        + f" (tier {t}: every {months} months)", procs, x.owner or owners["it"], action="Schedule the DR test"))
        rv.services.append({"service": x.id, "name": x.name, "owner": x.owner, "declared_tier": x.tier or "", "needed_tier": t,
                            "rto_needed": fmt_h(r["rto"]), "rto_capable": fmt_h(c["rto"]), "rto_tested": "yes" if c["tested"] else "no",
                            "rpo_needed": fmt_h(r["rpo"]), "rpo_capable": fmt_h(c["rpo"]), "method": x.method, "last_test": x.last_test.isoformat() if x.last_test else "",
                            "result": x.result, "processes": " ".join(procs)})

    # --- suppliers, people, sites
    for p in d.processes:
        n = need[p.id]
        for x in deps[p.id]["supplier"]:
            if isinstance(x, str):
                add(Finding("SUP-UNKNOWN", "AMBER", "third", x, f"{p.name} depends on {x}, which is not in the supplier list", [p.id], owners["procurement"],
                            action="Add the supplier with its contract recovery time"))
                continue
            ok = x.recovery is not None and x.recovery <= n["rto"]
            checks[p.id].append(ok)
            if not ok:
                add(Finding("SUP-GAP", "RED" if n["tier"] <= 2 else "AMBER", "third", f"{x.id}/{p.id}", f"{x.id} ({x.provides}): contract recovery "
                            + (fmt_h(x.recovery) if x.recovery is not None else "not stated") + f", {p.name} needs {fmt_h(n['rto'])}", [p.id],
                            owners["procurement"], action="Agree a recovery time in the contract or a workaround with the owner"))
        for x in deps[p.id]["person"]:
            person = x if not isinstance(x, str) else None
            covered = person is not None and bool(person.backup)
            checks[p.id].append(covered)
            if not covered:
                who = person.name or person.id if person else x
                add(Finding("PEOPLE-SPOF", "RED" if n["tier"] == 1 else "AMBER", "third", f"{who}/{p.id}", f"{p.name} depends on {who}"
                            + (f" ({person.role})" if person and person.role else "") + " and nobody covers them", [p.id], owners["hr"],
                            action="Name and train a deputy, and write the runbook"))
        if deps[p.id]["site"] and not p.alt_site:
            checks[p.id].append(False)
            if n["tier"] <= 2:
                add(Finding("SITE-SPOF", "RED" if n["tier"] == 1 else "AMBER", "third", p.id, f"{p.name} (tier {n['tier']}) needs {', '.join(deps[p.id]['site'])} and has no alternate site",
                            [p.id], p.owner or owners["bcm"], action="Agree remote work or a work area at the other site"))
    seen_sup = set()
    for x in d.suppliers:
        if x.id in seen_sup:
            continue
        seen_sup.add(x.id)
        users = [p.id for p in d.processes if any(not isinstance(y, str) and y.id == x.id for y in deps[p.id]["supplier"])]
        if users and (x.evidence is None or _months(x.evidence, s.evidence_months) < rd):
            t = min(need[i]["tier"] for i in users)
            add(Finding("SUP-EVIDENCE", "AMBER", "third", x.id, f"{x.id}: " + (f"continuity evidence from {x.evidence:%d %b %Y}" if x.evidence else "no continuity evidence")
                        + f" (tier {t} processes depend on it)", users, owners["procurement"], action="Ask for their continuity plan and last test"))

    # --- per process: does everything it needs meet its objectives
    for p in d.processes:
        n = need[p.id]
        svcs = {y.id: y for x in deps[p.id]["service"] for y in closure(x)}
        worst_rto = max((cap[i]["rto"] for i in svcs if cap[i]["rto"] is not None), default=None)
        worst_rpo = max((cap[i]["rpo"] for i, y in svcs.items() if cap[i]["rpo"] is not None and (y.backup is not None or y.vms)), default=None)
        for i, y in svcs.items():
            c = cap[i]
            checks[p.id].append(c["rto"] is not None and c["rto"] <= n["rto"])
            checks[p.id].append(c["tested"] and test_ok.get(i, False))
            if n["rpo"] is not None and (y.backup is not None or y.vms):
                checks[p.id].append(c["rpo"] is not None and c["rpo"] <= n["rpo"])
        ch = checks[p.id]
        score = round(100 * sum(ch) / len(ch), 1) if ch else 100.0
        rv.processes.append({"process": p.id, "name": p.name, "department": p.department, "owner": p.owner, "mtpd": fmt_h(n["mtpd"]), "tier": n["tier"],
                             "rto_needed": fmt_h(n["rto"]), "rto_capable": fmt_h(worst_rto), "rpo_needed": fmt_h(n["rpo"]), "rpo_capable": fmt_h(worst_rpo),
                             "services": " ".join(sorted(svcs)), "regulatory": "yes" if p.regulatory else "no",
                             "last_bia": p.last_bia.isoformat() if p.last_bia else "", "score": score, "findings": " ".join(sorted(set(flags.get(p.id, []))))})
    rv.processes.sort(key=lambda r: (r["tier"], r["score"]))
    rv.score = round(sum(r["score"] for r in rv.processes) / len(rv.processes), 1) if rv.processes else 0.0
    agg = defaultdict(list)
    for r in rv.processes:
        agg[r["department"] or "(none)"].append(r)
    for k, rows in sorted(agg.items(), key=lambda kv: sum(r["score"] for r in kv[1]) / len(kv[1])):
        rv.departments.append({"department": k, "processes": len(rows), "tier1": sum(1 for r in rows if r["tier"] == 1),
                               "score": round(sum(r["score"] for r in rows) / len(rows), 1), "red": sum(1 for r in rows if any(
                                   f.severity == "RED" and r["process"] in f.items for f in rv.findings))})

    # --- the order to bring services back: what others run on first, then the most urgent
    used = {i: req[i] for i in req}
    level: dict[str, int] = {}

    def depth(x: Service, stack=()) -> int:
        if x.id in level:
            return level[x.id]
        if x.id in stack:
            return 0
        ups = [svc[key(u)] for u in x.depends if key(u) in svc]
        level[x.id] = 0 if not ups else 1 + max(depth(u, stack + (x.id,)) for u in ups)
        return level[x.id]

    order = sorted((x for x in d.services if x.id in used), key=lambda x: (depth(x), used[x.id]["rto"], x.id))
    for n_, x in enumerate(order, 1):
        r, c = used[x.id], cap[x.id]
        rv.sequence.append({"step": n_, "service": x.id, "name": x.name, "after": ", ".join(x.depends), "rto_needed": fmt_h(r["rto"]),
                            "rto_capable": fmt_h(c["rto"]), "tier": r["tier"], "processes": len(r["procs"])})
    rv.tests.sort(key=lambda t: ({"failed": 0, "never tested": 1, "overdue": 2, "partial": 3, "ok": 4}[t["state"]], t["tier"], t["next_due"]))

    # --- decisions
    gaps = sorted({f.subject for f in rv.findings if f.code in ("RTO-GAP", "RTO-UNKNOWN", "RPO-GAP") and f.severity == "RED"})
    if gaps:
        rv.decisions.append({"decision": f"Close the recovery gaps of {len(gaps)} services that tier 1-2 processes need",
                             "detail": ", ".join(svc[key(g)].name for g in gaps), "owner": owners["it"], "due": _due(rd, "RED")})
    tests = [t for t in rv.tests if t["state"] in ("failed", "never tested", "overdue")]
    if tests:
        rv.decisions.append({"decision": f"Run {len(tests)} DR tests (failed, never tested or overdue) before the next review",
                             "detail": ", ".join(t["name"] for t in tests), "owner": owners["it"], "due": _due(rd, "AMBER")})
    low = [f for f in rv.findings if f.code == "TIER-LOW"]
    if low:
        rv.decisions.append({"decision": f"Raise the tier of {len(low)} services", "detail": ", ".join(svc[key(f.subject)].name for f in low),
                             "owner": owners["it"], "due": _due(rd, "AMBER")})
    sups = sorted({f.subject.split("/")[0] for f in rv.findings if f.code in ("SUP-GAP", "SUP-EVIDENCE")})
    if sups:
        rv.decisions.append({"decision": f"Review {len(sups)} supplier contracts (recovery time and continuity evidence)", "detail": ", ".join(sups),
                             "owner": owners["procurement"], "due": _due(rd, "AMBER")})
    spof = sorted({f.subject.split("/")[0] for f in rv.findings if f.code == "PEOPLE-SPOF"})
    if spof:
        rv.decisions.append({"decision": f"Name and train deputies for {len(spof)} key people", "detail": ", ".join(spof), "owner": owners["hr"],
                             "due": _due(rd, "RED" if any(f.code == "PEOPLE-SPOF" and f.severity == "RED" for f in rv.findings) else "AMBER")})
    bia = sorted({f.subject for f in rv.findings if f.area == "bia"})
    if bia:
        rv.decisions.append({"decision": f"Review and sign off the BIA of {len(bia)} processes", "detail": ", ".join(by_id[i].name for i in bia),
                             "owner": owners["bcm"], "due": _due(rd, "AMBER")})

    red = any(f.severity == "RED" for f in rv.findings)
    amber = any(f.severity == "AMBER" for f in rv.findings)
    rv.status = "RED" if red or rv.score < s.score_red else "AMBER" if amber or rv.score < s.score_amber else "GREEN"
    rv.findings.sort(key=lambda f: ({"RED": 0, "AMBER": 1}[f.severity], list(AREAS).index(f.area), f.code, f.subject))
    return rv


def summary(d: Data, rv: Review) -> dict:
    from collections import Counter
    c = Counter(f.code for f in rv.findings)
    return {"status": rv.status, "score": rv.score, "previous": d.settings.previous_score, "processes": len(d.processes),
            "tier1": sum(1 for r in rv.processes if r["tier"] == 1), "services": len(rv.services),
            "rto_gaps": c["RTO-GAP"] + c["RTO-UNKNOWN"], "rpo_gaps": c["RPO-GAP"], "tests_due": sum(1 for t in rv.tests if t["state"] in ("failed", "never tested", "overdue")),
            "red": sum(1 for f in rv.findings if f.severity == "RED"), "amber": sum(1 for f in rv.findings if f.severity == "AMBER"), "decisions": len(rv.decisions)}
