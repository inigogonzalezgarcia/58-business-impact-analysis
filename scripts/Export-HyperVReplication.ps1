<#
.SYNOPSIS
    Exports the Hyper-V Replica status of every replicated VM on the given hosts into replication.csv.
.DESCRIPTION
    Read-only. For each host, reads Get-VMReplication (state, health, replication frequency, replica server) and
    Measure-VMReplication (last replication time), joins them by VM name and writes replication.csv (VMName, State, Health,
    FrequencySec, LastReplicationTime, ReplicaServer) for `python -m bia review`. List the VMs of each IT service in the VMs
    column of services.csv so the review can tell how recent the restore point on the replica really is. Changes nothing.
.EXAMPLE
    .\Export-HyperVReplication.ps1 -ComputerName HV-MAD-01,HV-MAD-02 -OutputFolder .\data
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string[]] $ComputerName,
    [string] $OutputFolder = '.'
)
$ErrorActionPreference = 'Stop'
$rows = foreach ($h in $ComputerName) {
    $stats = @{}
    Measure-VMReplication -ComputerName $h | ForEach-Object { $stats[$_.VMName] = $_ }
    foreach ($r in Get-VMReplication -ComputerName $h | Where-Object Mode -eq 'Primary') {
        $m = $stats[$r.VMName]
        [pscustomobject]@{
            VMName              = $r.VMName
            State               = $r.State
            Health              = $r.Health
            FrequencySec        = $r.FrequencySec
            LastReplicationTime = if ($m -and $m.LastReplicationTime) { $m.LastReplicationTime.ToString('yyyy-MM-dd HH:mm:ss') } else { '' }
            ReplicaServer       = $r.ReplicaServer
        }
    }
}
New-Item -ItemType Directory -Force -Path $OutputFolder | Out-Null
$out = Join-Path $OutputFolder 'replication.csv'
$rows | Sort-Object VMName | Export-Csv -Path $out -NoTypeInformation -Encoding UTF8
Write-Host "$(@($rows).Count) replicated VMs written to $out"
