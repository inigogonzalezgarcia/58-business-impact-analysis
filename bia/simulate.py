"""The fictional demo: Litware Financial Services, a financial services firm with its head office in Madrid and a DR site in
Barcelona, and its business impact analysis review on Thursday 19 November 2026. 14 processes, 19 IT services, 5 suppliers,
4 key people and the Hyper-V replication status. Every name, figure and date is made up; the problems are placed on purpose
among processes and services that are fine. The output is deterministic: the same files every run."""
from __future__ import annotations

import csv
import json
from pathlib import Path

REVIEW_DATE = "2026-11-19"

PROCESSES = [  # Process, Name, Department, Owner, Impact4h, Impact1d, Impact3d, Impact1w, Regulatory, DataLossTolerance, PeakPeriods, LastBIA, SignedOff, MinimumStaff, AltSite
    ("P01", "Client order execution", "Trading", "Laura Pérez", "severe", "severe", "severe", "severe", "yes", "5 min", "Market hours", "2026-06-12", "yes", "6 traders", "yes"),
    ("P02", "Payments processing", "Operations", "Andrés Vidal", "major", "severe", "severe", "severe", "yes", "0", "Month end", "2026-06-20", "yes", "3", "yes"),
    ("P03", "Settlement and reconciliation", "Operations", "Andrés Vidal", "moderate", "major", "severe", "severe", "yes", "1 h", "T+1 cut-off", "2026-05-08", "yes", "2", "yes"),
    ("P04", "Regulatory transaction reporting", "Compliance", "Irene Castro", "minor", "moderate", "major", "severe", "yes", "4 h", "Daily deadline", "2025-09-15", "yes", "1", "yes"),
    ("P05", "Client onboarding", "Sales", "Diego Romero", "minor", "minor", "moderate", "major", "no", "1 d", "", "2026-04-02", "no", "2", "yes"),
    ("P06", "Client service desk", "Client services", "Nuria Campos", "moderate", "major", "severe", "severe", "no", "1 h", "Market open", "2026-07-01", "yes", "4", "no"),
    ("P07", "Treasury cash management", "Finance", "Pablo Ruiz", "moderate", "severe", "severe", "severe", "yes", "1 h", "Daily cut-off", "2026-03-18", "yes", "2", "yes"),
    ("P08", "Payroll", "HR", "Beatriz León", "none", "minor", "moderate", "major", "yes", "1 d", "Last week of month", "2026-02-10", "yes", "1", "yes"),
    ("P09", "Email and collaboration", "IT", "Raúl Ortega", "moderate", "major", "severe", "severe", "no", "1 h", "", "2026-08-25", "yes", "", "yes"),
    ("P10", "Client portal", "Digital", "Marta Gil", "major", "severe", "severe", "severe", "yes", "15 min", "Market hours", "2026-09-03", "yes", "2", "yes"),
    ("P11", "Market risk calculation", "Risk", "Elena Sanz", "moderate", "major", "severe", "severe", "yes", "4 h", "End of day", "2026-07-14", "yes", "2", "yes"),
    ("P12", "Procurement", "Finance", "Teresa Gómez", "none", "minor", "minor", "moderate", "no", "", "", "2026-01-20", "yes", "1", "yes"),
    ("P13", "Internal audit", "Audit", "Hugo Ferrer", "none", "none", "minor", "minor", "no", "1 w", "", "2026-03-02", "yes", "", "yes"),
    ("P14", "Marketing website", "Marketing", "Sara Molina", "none", "minor", "minor", "moderate", "no", "1 d", "", "2026-05-19", "yes", "", "yes"),
]

DEPENDENCIES = [  # Process, Type, Name
    ("P01", "service", "OMS"), ("P01", "service", "MDF"), ("P01", "supplier", "Contoso Market Data"), ("P01", "site", "Madrid trading floor"),
    ("P02", "service", "PAY"), ("P02", "supplier", "Fabrikam Payments Bureau"), ("P02", "person", "Marta Ríos"),
    ("P03", "service", "SET"), ("P03", "person", "Jorge Ibarra"),
    ("P04", "service", "REP"), ("P04", "service", "Trade surveillance"),
    ("P05", "service", "CRM"), ("P05", "service", "DMS"), ("P05", "supplier", "Proseware CRM"),
    ("P06", "service", "TEL"), ("P06", "service", "CRM"), ("P06", "service", "M365"), ("P06", "supplier", "Northwind Telecom"), ("P06", "site", "Madrid office"),
    ("P07", "service", "TRS"),
    ("P08", "supplier", "Adatum Payroll"),
    ("P09", "service", "M365"), ("P09", "service", "AD"),
    ("P10", "service", "PORTAL"),
    ("P11", "service", "RISK"), ("P11", "person", "Elena Sanz"),
    ("P12", "service", "M365"),
    ("P13", "service", "DMS"),
    ("P14", "service", "WEB"),
]

SERVICES = [  # Service, Name, Owner, Tier, RTOClaimed, BackupInterval, DependsOn, DRMethod, VMs, LastDRTest, TestedRTO, TestResult
    ("NET", "Network core (Madrid–Barcelona)", "Network team", "1", "1 h", "", "", "Dual site", "", "2026-09-20", "1 h", "pass"),
    ("AD", "Active Directory", "Infrastructure team", "1", "1 h", "continuous", "NET", "Domain controllers at both sites", "", "2026-06-15", "1.5 h", "pass"),
    ("SQL", "SQL Server cluster", "Database team", "1", "1 h", "15 min", "AD; NET", "Availability group across sites", "", "2026-08-14", "2 h", "pass"),
    ("OMS", "Order management system", "Trading IT", "1", "1 h", "", "AD; NET", "Hyper-V Replica", "OMS-APP-01; OMS-DB-01", "2026-05-10", "1.5 h", "pass"),
    ("MDF", "Market data feed", "Trading IT", "1", "30 min", "", "NET", "Active-active", "", "2026-10-02", "30 min", "pass"),
    ("PAY", "Payments hub", "Payments IT", "1", "2 h", "15 min", "SQL; AD; NET", "Restore from backup", "", "", "", ""),
    ("SET", "Settlement application", "Operations IT", "2", "8 h", "1 h", "SQL; FS", "Restore from backup", "", "2026-03-03", "10 h", "partial"),
    ("FS", "File shares", "Infrastructure team", "3", "24 h", "24 h", "AD", "Restore from backup", "", "", "", ""),
    ("REP", "Regulatory reporting platform", "Compliance IT", "3", "24 h", "4 h", "SQL", "Restore from backup", "", "2025-10-20", "20 h", "pass"),
    ("CRM", "CRM (SaaS)", "Sales IT", "3", "8 h", "24 h", "", "Vendor", "", "", "", ""),
    ("DMS", "Document management", "Infrastructure team", "4", "72 h", "24 h", "AD; FS", "Restore from backup", "", "2026-02-10", "", "fail"),
    ("TEL", "Contact centre telephony", "Unified communications", "2", "4 h", "", "NET", "Cloud with local failover", "", "2026-07-01", "3 h", "pass"),
    ("M365", "Microsoft 365", "Workplace team", "2", "4 h", "1 h", "AD", "Vendor, third-party backup", "", "2026-04-20", "2 h", "pass"),
    ("TRS", "Treasury system", "Finance IT", "2", "6 h", "1 h", "SQL", "Restore from backup", "", "2026-04-22", "5 h", "pass"),
    ("PORTAL", "Client portal", "Digital team", "1", "1 h", "", "API; SQL; NET", "Hyper-V Replica", "PORTAL-WEB-01", "2026-09-01", "45 min", "pass"),
    ("API", "API gateway", "Digital team", "2", "1 h", "", "NET", "Active-passive", "", "2026-09-01", "1 h", "pass"),
    ("RISK", "Risk engine", "Risk IT", "2", "4 h", "4 h", "SQL", "Hyper-V Replica", "RISK-01; RISK-02", "2026-10-15", "3 h", "pass"),
    ("WEB", "Marketing website (SaaS)", "Marketing", "4", "24 h", "24 h", "", "Vendor", "", "", "", ""),
    ("BI", "Management reporting", "Finance IT", "4", "72 h", "24 h", "SQL", "Restore from backup", "", "2025-12-01", "48 h", "pass"),
]

REPLICATION = [  # VMName, State, Health, FrequencySec, LastReplicationTime, ReplicaServer
    ("OMS-APP-01", "Replicating", "Normal", 300, "2026-11-19 07:58:12", "HV-BCN-03"),
    ("OMS-DB-01", "Replicating", "Normal", 300, "2026-11-19 07:57:40", "HV-BCN-03"),
    ("PORTAL-WEB-01", "Replicating", "Normal", 300, "2026-11-19 07:56:05", "HV-BCN-04"),
    ("RISK-01", "Replicating", "Normal", 300, "2026-11-19 07:55:30", "HV-BCN-04"),
    ("RISK-02", "Error", "Critical", 300, "2026-11-18 21:10:44", "HV-BCN-04"),
]

SUPPLIERS = [  # Supplier, Provides, ContractRecovery, BCPEvidence, ExitPlan
    ("Contoso Market Data", "Price feeds", "1 h", "2026-05-04", "yes"),
    ("Fabrikam Payments Bureau", "Payment network access", "4 h", "2026-03-01", "yes"),
    ("Northwind Telecom", "Contact centre lines", "8 h", "2025-06-10", "no"),
    ("Adatum Payroll", "Payroll service", "72 h", "", "no"),
    ("Proseware CRM", "CRM platform", "8 h", "2026-09-01", "yes"),
]

PEOPLE = [  # Person, Name, Role, Backup
    ("mrios", "Marta Ríos", "Payment network operator", ""),
    ("jibarra", "Jorge Ibarra", "Reconciliation scripts", ""),
    ("esanz", "Elena Sanz", "Risk models", "Pablo Ruiz"),
    ("rortega", "Raúl Ortega", "DR coordinator", "Hugo Ferrer"),
]

SETTINGS = {
    "organisation": "Litware Financial Services",
    "review_date": REVIEW_DATE,
    "previous_score": 76.9,
    "intolerable": 4,
    "beyond": 336,
    "rto_factor": 0.5,
    "tiers": [[4, 1], [24, 2], [72, 3]],
    "test_months": {"1": 6, "2": 12, "3": 24, "4": 36},
    "bia_months": 12,
    "evidence_months": 12,
    "replication_late": 2,
    "owners": {"bcm": "Sofía Marín (Business continuity)", "it": "Raúl Ortega (IT service continuity)",
               "procurement": "Teresa Gómez (Procurement)", "hr": "Beatriz León (HR)"},
}


def _csv(path: Path, header: list[str], rows: list) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write(folder: Path) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    _csv(folder / "processes.csv", ["Process", "Name", "Department", "Owner", "Impact4h", "Impact1d", "Impact3d", "Impact1w", "Regulatory",
                                    "DataLossTolerance", "PeakPeriods", "LastBIA", "SignedOff", "MinimumStaff", "AltSite"], PROCESSES)
    _csv(folder / "dependencies.csv", ["Process", "Type", "Name"], DEPENDENCIES)
    _csv(folder / "services.csv", ["Service", "Name", "Owner", "Tier", "RTOClaimed", "BackupInterval", "DependsOn", "DRMethod", "VMs",
                                   "LastDRTest", "TestedRTO", "TestResult"], SERVICES)
    _csv(folder / "replication.csv", ["VMName", "State", "Health", "FrequencySec", "LastReplicationTime", "ReplicaServer"], REPLICATION)
    _csv(folder / "suppliers.csv", ["Supplier", "Provides", "ContractRecovery", "BCPEvidence", "ExitPlan"], SUPPLIERS)
    _csv(folder / "people.csv", ["Person", "Name", "Role", "Backup"], PEOPLE)
    (folder / "settings.json").write_text(json.dumps(SETTINGS, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return folder
