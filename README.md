# Business Impact Analysis Review

The question for the business continuity manager and the steering committee: if a process stops, how long can the business live without it, and can what it runs on really come back in that time without losing more data than it can afford? From the business processes and their impact over time, what each one depends on (IT services, suppliers, key people, sites), the IT services with their DR tests, the Hyper-V replication status and the continuity policy, it puts together:

- **The BIA:** for each process, the maximum tolerable period of disruption (MTPD), its tier and the recovery objectives it needs (RTO and RPO); and whether the BIA has an owner, the impact over time and the data loss tolerance, is current and is signed off.
- **Recovery capability:** what every IT service must meet (the most demanding of the processes that need it, directly or through another service) against what it can do: tested or only claimed recovery time, restore points from backups and Hyper-V Replica, and the tier IT runs it at.
- **DR testing:** tests that failed, never ran or are overdue for their tier, and a test plan.
- **Suppliers, people and sites:** contract recovery times longer than the process allows, missing continuity evidence, the one person nobody covers, and tier 1-2 processes with no alternate site.

Every finding has an owner and a due date, every process and department gets a **resilience score**, the services come out in the **order to bring them back**, the choices (close a gap, run the tests, raise a tier, renegotiate a supplier, train a deputy, sign off the BIA) become **decisions**, and `bia-pack.md` is the page for the steering committee.

Python 3.10+, standard library only. It runs with fictional demo data out of the box. A read-only PowerShell script exports the Hyper-V Replica status.

It sits next to [32-backup-restore-test-tracker](https://github.com/inigogonzalezgarcia/32-backup-restore-test-tracker), which checks that backups and restore tests are on time, and [36-major-incident-command-kit](https://github.com/inigogonzalezgarcia/36-major-incident-command-kit), which runs the incident when recovery is needed.

![Report generated from the demo data](docs/report.webp)

## Why

A BIA is usually a spreadsheet signed once a year, and the gaps sit between it and what IT can actually do:

- payments cannot lose any data, and the database they run on has a restore point every 15 minutes;
- settlement needs to be back in 12 hours, and the file share it reads is a tier 3 service that would take a day and has never been tested;
- the payments hub claims two hours and has never had a DR test;
- one replica of the risk engine stopped replicating last night;
- the payment bureau's contract promises four hours for a process that can only wait two;
- one person runs the payment network and nobody covers her;
- a BIA was last reviewed fourteen months ago, another was never signed.

The review reads them together against the policy and turns the result into a short list of fixes and decisions. The policy is in `settings.json`; the rules are in `bia/checks.py`.

## What it checks

| Area | Code | Finding | Severity |
|---|---|---|---|
| BIA | BIA-INCOMPLETE, BIA-STALE, BIA-UNSIGNED | No owner, impact or data loss tolerance; BIA older than the policy; not signed off | AMBER (RED if regulatory or tier 1) |
| Recovery | RTO-GAP, RTO-UNKNOWN | A service the process needs comes back later than the process allows, or has no recovery time | AMBER (RED for tier 1-2) |
| Recovery | RTO-UNTESTED | The recovery time is claimed, never shown in a test | AMBER (RED for tier 1) |
| Recovery | RPO-GAP, REP-LATE | Restore points older than the data the process can lose; Hyper-V replica behind or unhealthy | AMBER (RED for tier 1-2) |
| Recovery | TIER-LOW, DEP-UNKNOWN | Service declared in a lower tier than its processes need; dependency not in the service list | AMBER |
| Testing | TEST-FAILED, TEST-STALE | Last DR test failed; never tested or overdue for its tier | RED; AMBER (RED for tier 1) |
| Third parties | SUP-GAP, SUP-EVIDENCE | Contract recovery longer than the process allows; continuity evidence missing or old | AMBER or RED; AMBER |
| Third parties | PEOPLE-SPOF, SITE-SPOF | Key person with no deputy; tier 1-2 process with no alternate site | AMBER (RED for tier 1) |

MTPD, tiers, the RTO factor and test frequency are the organisation's own continuity policy in `settings.json`; the defaults are an example. [docs/data-format.md](docs/data-format.md) has every rule, column, setting and how the score is calculated.

## Outputs

| File | What |
|---|---|
| `report.html` | Score with its trend, tiles, decisions, processes with their objectives, every finding by area, services against what they must meet, recovery order, DR test plan and departments |
| `bia-pack.md` | One page for the steering committee: result, headlines, decisions, processes, red findings, recovery order and sources |
| `processes.csv` | One row per process: MTPD, tier, RTO and RPO needed and achievable, services, score and findings |
| `services.csv`, `recovery-sequence.csv` | Every service against what its processes need; the order to bring them back |
| `test-plan.csv`, `departments.csv` | DR tests failed, never run, overdue or due in 90 days; score per department |
| `findings.csv`, `actions.csv` | Every finding with severity, the processes it affects, owner and due date; the same as actions with a reference and a done column |

## Try it

```bash
git clone https://github.com/inigogonzalezgarcia/58-business-impact-analysis.git
cd 58-business-impact-analysis
python -m bia demo
```

Open `output/report.html` and `output/bia-pack.md`.

### The demo data

The demo is a made-up financial services firm, Litware Financial Services, with its head office in Madrid and a DR site in Barcelona: 14 business processes (3 of them tier 1), 19 IT services, 5 suppliers, 4 key people and 5 replicated VMs. The review runs on Thursday 19 November 2026.

Everything is fictional: names, services, suppliers, figures and dates. The problems are placed on purpose among processes and services that are fine:

- **BIA:** procurement with no data loss tolerance, regulatory reporting last reviewed in September 2025, client onboarding not signed off.
- **Recovery:** the file shares behind settlement claim 24 hours for a process that needs 12, back up once a day and are declared tier 3; the CRM backs up once a day for a service desk that can lose one hour; payments cannot lose data and the payments hub and SQL cluster keep a restore point every 15 minutes; one replica of the risk engine stopped last night; the API gateway is tier 2 under a tier 1 portal; a dependency nobody registered.
- **Testing:** the payments hub never tested, the order management system overdue, document management failed in February.
- **Third parties:** the payment bureau's contract promises four hours for a process that can only wait two, two suppliers without current continuity evidence, nobody covers the payment network operator or the person who runs the reconciliation scripts, and the client service desk has no alternate site.

The result: **RED**; resilience 88.5 % (11.6 points up on the last review); 12 red and 17 amber findings and 6 decisions: close the recovery gaps of four services, run six DR tests, raise the tier of three services, review three supplier contracts, train two deputies and review three BIAs.

## Use it with your own data

1. Export (read-only):
   ```powershell
   .\scripts\Export-HyperVReplication.ps1 -ComputerName HV-01,HV-02 -OutputFolder .\data
   ```
   It reads `Get-VMReplication` and `Measure-VMReplication` on each host and changes nothing.
2. Add the rest:
   - `processes.csv` and `dependencies.csv` from the BIA (one row per process, one per dependency);
   - `services.csv` from the service catalogue or the CMDB, with the declared recovery times, backup intervals and the last DR test of each service;
   - `suppliers.csv` and `people.csv`;
   - `data/settings.json`: your continuity policy ([docs/data-format.md](docs/data-format.md) has every column and setting).
3. Build the outputs:
   ```bash
   python -m bia review data/
   ```

[docs/continuity-runbook.md](docs/continuity-runbook.md) has the cycle, how to read the result (is the BIA sound, can IT bring back what each process needs in time, is it proven, how much data would be lost, what lies outside IT), how to close gaps without surprises and what to keep as evidence for the audit.

The exports contain process names, owners, suppliers and server names. Keep them inside your organisation:

- real files at the top level (`processes*.csv`, `dependencies*.csv`, `services*.csv`, `replication*.csv`, `suppliers*.csv`, `people*.csv`, `settings.json`, `data/`) and the `output/` folder are excluded from Git by `.gitignore`;
- only the fictional files in `sample_data/` are committed.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions runs them on Python 3.10 and 3.12 on every push, checks that the committed sample data is what the simulator writes, and keeps the demo report and a screenshot as build artifacts.

15 tests: the parsers (times and impact levels); MTPD and tier; a clean process with no findings; a recovery gap through a dependency and the recovery order; untested and failed tests; stale tests by tier; data loss gaps and processes that cannot lose data; late replication; suppliers, people and sites; BIA quality; an unknown dependency; other column names and semicolons; a missing processes file; the demo end to end; and a deterministic demo.

## Next steps

- Run it every quarter before the continuity steering committee and keep the score as `previous_score`.
- Read the services and their dependencies from the CMDB, and the backups and restore tests from the backup tool.
- Put the DR test plan in the change calendar with its freezes.
- Add the cost of downtime per hour to turn the gaps into a business case.

## Background

Built from my work keeping IT running in critical environments:

- supervising DR and business continuity tests, and designing and testing backup and DR plans;
- ISO 22301 and ISO 27001 applied;
- Veeam and Commvault backups, Hyper-V, vSphere and high availability for databases;
- availability and capacity management, process ownership of incidents, changes and problems;
- PowerShell automation.

Written from scratch with fictional data; no employer data, systems or exports are used.

## Customisation and contact

Want this adapted to your environment? For example:

- your continuity policy: impact scales, tiers, recovery objectives and test frequency;
- your sources: the CMDB, the backup tool, your replication or DR platform;
- the dependency map of your services;
- the pack in the format of your steering committee.

Get in touch:

- Website (contact form): [inigogonzalezgarcia.github.io](https://inigogonzalezgarcia.github.io/about.html#contacto)
- LinkedIn: [linkedin.com/in/igonzalez93](https://www.linkedin.com/in/igonzalez93)

## License

MIT
