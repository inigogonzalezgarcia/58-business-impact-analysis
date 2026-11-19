"""Command line: `demo` writes the fictional Litware Financial Services data to sample_data/ and builds the outputs; `review`
runs on your own files."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import report, simulate
from .checks import review, summary
from .model import load

OUTPUTS = ("report.html", "bia-pack.md", "processes.csv", "services.csv", "recovery-sequence.csv", "test-plan.csv", "departments.csv",
           "findings.csv", "actions.csv")


def run(data: Path, out: Path, title: str | None = None) -> dict:
    d = load(data)
    rv = review(d)
    title = title or f"{d.settings.organisation} · business impact analysis review"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(report.render_html(d, rv, title), encoding="utf-8")
    (out / "bia-pack.md").write_text(report.pack_md(d, rv, title), encoding="utf-8")
    report.write_csv(out / "processes.csv", rv.processes)
    report.write_csv(out / "services.csv", rv.services)
    report.write_csv(out / "recovery-sequence.csv", rv.sequence)
    report.write_csv(out / "test-plan.csv", rv.tests, ["service", "name", "tier", "method", "last_test", "result", "next_due", "state", "processes"])
    report.write_csv(out / "departments.csv", rv.departments, ["department", "processes", "tier1", "score", "red"])
    report.write_findings(rv, out / "findings.csv")
    report.write_actions(rv, out / "actions.csv")
    return summary(d, rv)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bia", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    dm = sub.add_parser("demo", help="write the fictional data to sample_data/ and build the outputs")
    dm.add_argument("--data", type=Path, default=Path("sample_data"))
    dm.add_argument("--out", type=Path, default=Path("output"))
    rv = sub.add_parser("review", help="build the outputs from your own files")
    rv.add_argument("data", type=Path, help="folder with processes.csv and the optional exports")
    rv.add_argument("--out", type=Path, default=Path("output"))
    rv.add_argument("--title", help="title of the report and the pack")
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            simulate.write(a.data)
            sm = run(a.data, a.out)
        else:
            sm = run(a.data, a.out, a.title)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{sm['status']}: resilience {sm['score']} % across {sm['processes']} processes ({sm['tier1']} tier 1), {sm['rto_gaps']} service(s) that "
          f"cannot recover in time, {sm['rpo_gaps']} data loss gaps, {sm['tests_due']} DR tests due, {sm['red']} red and {sm['amber']} amber findings, "
          f"{sm['decisions']} decisions")
    print(f"outputs in {a.out}/: {', '.join(OUTPUTS)}")
    return 0
