# Data format

Every file is CSV (comma or semicolon, UTF-8 or UTF-16), column names are matched without case, spaces or accents. Only
`processes.csv` is required; each other file turns on its checks.

## processes.csv (required): the business processes and their BIA

| Column | Also read as | Notes |
|---|---|---|
| Process | Id, Ref | Unique id; the name is used when empty |
| Name, Department, Owner | Process name, Business unit, Process owner | |
| Impact4h, Impact1d, Impact3d, Impact1w | 4h, 1d, 3d, 1w | Impact if the process stops for that long: none, minor, moderate, major, severe (or 1–5) |
| Regulatory | Regulated | yes: gaps in its BIA are red |
| DataLossTolerance | Max data loss, RPO | How much data it can lose: 0, 15 min, 1 h, 1 d… |
| PeakPeriods, MinimumStaff | | Shown in the outputs |
| LastBIA, SignedOff | Reviewed, Approved | Date of the last BIA and the owner's sign-off |
| AltSite | Alternate site | no: a tier 1-2 process that needs a site has no alternate |

## dependencies.csv

Process, Type (service, supplier, person, site), Name. A service is matched to services.csv by id or name, a supplier to
suppliers.csv, a person to people.csv.

## services.csv: the IT services and their recovery capability

| Column | Also read as | Notes |
|---|---|---|
| Service, Name, Owner | Id, Application | |
| Tier | Declared tier | The tier IT runs it at; compared with the tier its processes need |
| RTOClaimed | RTO | The recovery time IT says it can do |
| BackupInterval | Backup frequency | Time between restore points; empty for services that hold no data (the network) |
| DependsOn | Upstream | Other services it needs, separated by `;` |
| DRMethod, VMs | Recovery method, Servers | VMs are matched to replication.csv |
| LastDRTest, TestedRTO, TestResult | Last test, Measured RTO, Result | pass, partial or fail; a passed or partial test replaces the claim |

## replication.csv (`scripts/Export-HyperVReplication.ps1`)

VMName, State, Health, FrequencySec, LastReplicationTime, ReplicaServer. A healthy replica gives a restore point every
FrequencySec; one that is unhealthy or more than `replication_late` times its frequency behind falls back to the backup.

## suppliers.csv, people.csv

Supplier, Provides, ContractRecovery, BCPEvidence (date), ExitPlan. Person, Name, Role, Backup (the deputy; empty = nobody).

## settings.json: the continuity policy

| Key | Default | Meaning |
|---|---|---|
| intolerable | 4 (major) | Impact level at which a disruption can no longer be tolerated |
| beyond | 336 | MTPD in hours when no window reaches it |
| rto_factor | 0.5 | Required RTO = MTPD x factor |
| tiers | [[4,1],[24,2],[72,3]] | MTPD up to N hours → tier; above the last, the next tier |
| test_months | 1: 6, 2: 12, 3: 24, 4: 36 | DR test frequency per tier |
| bia_months, evidence_months | 12, 12 | How long a BIA and a supplier's continuity evidence stay valid |
| replication_late | 2 | Replica behind by this many times its frequency |
| score_amber, score_red, previous_score | 90, 75, none | Status and trend |
| owners | bcm, it, procurement, hr | Who owns each kind of finding |

## How it is worked out

1. **MTPD:** the first window (4 h, 1 d, 3 d, 1 w) where the impact reaches `intolerable`.
2. **Tier and required RTO:** from the MTPD with `tiers` and `rto_factor`. **Required RPO:** the data loss tolerance.
3. **What a service must meet:** the most demanding of the processes that need it, directly or through another service.
4. **What a service can do:** the tested RTO when the last test passed (or was partial), otherwise the claim; restore
   points from the backup, or from Hyper-V Replica when every VM of the service replicates on time.
5. **A process** is as fast as the slowest service it runs on, and loses as much data as the worst restore point.
6. **Score per process:** the share of its checks that pass (BIA complete, current and signed; every service in time, tested
   and with recent enough data; suppliers, people and site). Status: RED with any red finding or a score below `score_red`,
   AMBER with any amber finding or below `score_amber`.
7. **Recovery order:** services others run on first, then by the time they are needed.

The tiers, factors and frequencies are the organisation's own policy; the defaults are an example.
