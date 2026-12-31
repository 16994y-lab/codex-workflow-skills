# One local snapshot. No remote access, file output, scheduled tasks or settings changes.
#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Report')]
param(
    [ValidateNotNullOrEmpty()][string] $ExpectedComputerName,
    [Parameter(ParameterSetName = 'Report')]
    [ValidateRange(1, 2147483647)][int] $TargetProcessId,
    [Parameter(ParameterSetName = 'Report')][switch] $CheckPrintScan,
    [Parameter(ParameterSetName = 'Sample', Mandatory = $true)][switch] $Sample
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Requires Windows.' }
if ($ExpectedComputerName -and $ExpectedComputerName -ine $env:COMPUTERNAME) {
    throw 'Unexpected computer. No snapshot collected.'
}

function Format-SnapshotUtc([datetime] $When) {
    $When.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", [cultureinfo]::InvariantCulture)
}

function Get-TargetSummary([int] $Number) {
    $fields = @('Name','ProcessId','ParentProcessId','CreationDate','SessionId','HandleCount')
    $process = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$Number" -Property $fields
    if (-not $process) { return [ordered]@{ state = 'not_found' } }

    $result = [ordered]@{
        state = 'observed'
        name = $process.Name
        process_id = $process.ProcessId
        session = $process.SessionId
        handles = $process.HandleCount
        started_utc = $null
        runtime_seconds = $null
        parent_state = 'unconfirmed'
        parent = $null
    }
    if (-not $process.CreationDate) { return $result }
    $result.started_utc = Format-SnapshotUtc $process.CreationDate
    $elapsed = ([datetime]::UtcNow - $process.CreationDate.ToUniversalTime()).TotalSeconds
    if ($elapsed -ge 0) { $result.runtime_seconds = [long][math]::Floor($elapsed) }
    if (-not $process.ParentProcessId) { return $result }
    $parent = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$($process.ParentProcessId)" -Property $fields
    if (-not $parent) {
        $result.parent_state = 'not_present'
    } elseif ($parent.CreationDate -and $parent.CreationDate -gt $process.CreationDate) {
        $result.parent_state = 'pid_reused'
    } elseif ($parent.CreationDate) {
        $result.parent_state = 'time_consistent'
        $result.parent = [ordered]@{
            name = $parent.Name
            process_id = $parent.ProcessId
            started_utc = Format-SnapshotUtc $parent.CreationDate
        }
    }
    return $result
}

function Get-LocalDeviceSummary {
    $summary = [ordered]@{}
    foreach ($name in 'Spooler','StiSvc') {
        try {
            $service = Get-CimInstance -ClassName Win32_Service -Filter "Name='$name'" -Property State,ProcessId
            $summary[$name] = if ($service) {
                [ordered]@{ state = $service.State; process_id = $service.ProcessId }
            } else { 'not_found' }
        } catch { $summary[$name] = 'unavailable' }
    }
    try {
        $queues = @(Get-CimInstance -ClassName Win32_Printer -Property WorkOffline)
        $summary.queue_count = $queues.Count
        $summary.marked_offline = @($queues | Where-Object { $_.WorkOffline -eq $true }).Count
    } catch { $summary.queue_count = $null }
    try {
        $devices = @(Get-CimInstance -ClassName Win32_PnPEntity -Filter "PNPClass='Image'" -Property Status)
        $summary.image_devices = $devices.Count
        $summary.image_devices_ok = @($devices | Where-Object { $_.Status -eq 'OK' }).Count
    } catch { $summary.image_devices = $null }
    return $summary
}

$os = Get-CimInstance -ClassName Win32_OperatingSystem -Property LastBootUpTime
if (-not $os.LastBootUpTime) { throw 'Boot time unavailable.' }
$boot = $os.LastBootUpTime.ToUniversalTime()
$system = Get-Process -Id 4
if ($system.ProcessName -ne 'System' -or $system.HandleCount -le 0) {
    throw 'Cannot verify a positive handle count for System (PID 4).'
}
$now = [datetime]::UtcNow
if ($now -lt $boot) { throw 'Clock precedes boot time.' }
$row = [ordered]@{
    utc = Format-SnapshotUtc $now
    system_handles = $system.HandleCount
    boot_id = Format-SnapshotUtc $boot
}
if ($Sample) {
    # Return an object for Export-Csv. Keep the column set stable across samples.
    [pscustomobject] $row
    return
}
$row.uptime_seconds = [long][math]::Floor(($now - $boot).TotalSeconds)
$row.observer_session = (Get-Process -Id $PID).SessionId
$row.nonpaged_MiB = $null
try {
    $memory = Get-CimInstance -ClassName Win32_PerfFormattedData_PerfOS_Memory -Property PoolNonpagedBytes
    if ($null -ne $memory.PoolNonpagedBytes) {
        $row.nonpaged_MiB = [math]::Round($memory.PoolNonpagedBytes / 1MB, 1)
    }
} catch { $row.nonpaged_MiB = $null }
if ($PSBoundParameters.ContainsKey('TargetProcessId')) {
    $row.target = Get-TargetSummary $TargetProcessId
}
if ($CheckPrintScan) { $row.devices = Get-LocalDeviceSummary }
$row | ConvertTo-Json -Depth 6
