# Running the BIA review

## The cycle

| When | What | Who |
|---|---|---|
| Every quarter | Export the processes and their BIA, the dependencies, the services with their last DR tests, the Hyper-V replication (`Export-HyperVReplication.ps1`), suppliers and key people | Business continuity manager, IT service continuity |
| Same week | `python -m bia review data/`; send report.html to the process owners and the service owners | Business continuity manager |
| Within two weeks | Reds: services that cannot come back in time or lose too much data for tier 1-2 processes, failed or missing tests of tier 1 services, suppliers slower than the process allows, people with no cover | Service owners, procurement, HR |
| Steering committee | bia-pack.md: decisions, processes and their objectives, the recovery order | Continuity steering committee |
| After | Actions with owner and date; the DR test plan into the change calendar; this score kept as `previous_score` | Owners |

## Reading the result

1. **Is the BIA itself sound?** An owner, the impact over time and how much data the process can lose, reviewed in the last year and signed. Without them every number below is a guess.
2. **Can IT bring back what each process needs, in time?** A process is as fast as the slowest service under it: the database or the file share often matters more than the application on top.
3. **Is it proven?** A recovery time nobody has tested is a claim. The test plan puts tier 1 first.
4. **How much data would be lost?** Backups every 24 hours for a process that can lose one hour is a gap even if the service comes back quickly.
5. **Outside IT:** suppliers with a contract recovery longer than the process allows, the one person who knows how, the office with no alternate.

## Closing gaps without surprises

- **Faster recovery:** a standby or replica, a runbook that cuts the time, or recovering a smaller part first; agree with the owner what "back" means.
- **Accepting a gap:** the process owner signs it with a date to look at it again; it stays in the report as amber.
- **Tests:** schedule them in the change calendar, outside freezes; a partial test counts, a failed one is fixed and repeated.
- **People:** a deputy, a written procedure and one supervised run.

## Evidence

findings.csv and actions.csv with their dates, the decisions in bia-pack.md, processes.csv, services.csv and test-plan.csv are
the record of the review; keep them with the committee minutes for the audit.
