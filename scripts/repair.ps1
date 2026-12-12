param(
  [string]$Target = $PSScriptRoot,
  [string]$Manifest = "",
  [switch]$Check,
  [switch]$Restore,
  [switch]$Force
)

# Rin Launcher standalone repair helper.
# Keep this file ASCII-only: Windows PowerShell 5.1 parses it without BOM.
#
#   repair.ps1 -Check
#       Verify install-manifest.json (missing / hash mismatch).
#   repair.ps1 -Restore
#       Reinstall program files from repair.zip in the install directory.
#       data/ is always kept; repair.zip itself is kept for the next repair.
#   repair.ps1 -Restore -Force
#       Same, but does not ask for confirmation.
#
# -Restore must work when RinLauncher cannot start at all: it only needs this
# script, repair.zip and the install directory.

$ErrorActionPreference = 'Stop'
$Target = (Resolve-Path -LiteralPath $Target).Path
if (-not $Manifest) { $Manifest = Join-Path $Target 'install-manifest.json' }

function Write-Line([string]$Text) {
  Write-Host $Text
}

# Use the .NET crypto API instead of Get-FileHash: this script may be launched
# from a PowerShell 7 environment whose PSModulePath hides Windows PowerShell
# 5.1's Microsoft.PowerShell.Utility module.
function Get-Sha256([string]$Path) {
  $stream = [System.IO.File]::OpenRead($Path)
  try {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
      $bytes = $sha.ComputeHash($stream)
      return ([System.BitConverter]::ToString($bytes) -replace '-', '').ToLower()
    } finally {
      $sha.Dispose()
    }
  } finally {
    $stream.Dispose()
  }
}

function Test-Install {
  if (-not (Test-Path -LiteralPath $Manifest)) {
    Write-Line "manifest not found: $Manifest"
    return 2
  }
  $data = Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
  $problems = 0
  foreach ($entry in $data.files.PSObject.Properties) {
    $file = Join-Path $Target $entry.Name
    if (-not (Test-Path -LiteralPath $file)) {
      Write-Line "missing: $($entry.Name)"
      $problems++
      continue
    }
    $hash = Get-Sha256 $file
    if ($hash -ne $entry.Value.ToLower()) {
      Write-Line "hash mismatch: $($entry.Name)"
      $problems++
    }
  }
  $count = @($data.files.PSObject.Properties).Count
  Write-Line "checked $count file(s), $problems problem(s)"
  if ($problems -gt 0) { return 1 }
  return 0
}

function Restore-RepairArchive {
  $archive = Join-Path $Target 'repair.zip'
  if (-not (Test-Path -LiteralPath $archive)) {
    Write-Line "repair.zip not found: $archive"
    return 2
  }
  if (-not $Force) {
    $answer = Read-Host "This overwrites program files (data/ is kept). Continue? [y/N]"
    if ($answer -notin @('y', 'Y', 'yes', 'YES')) {
      Write-Line "cancelled"
      return 3
    }
  }
  # Unpack into a temporary directory that is excluded from the wipe below.
  $restoreRoot = Join-Path $Target 'updates'
  $restoreTmp = Join-Path $restoreRoot 'restore-tmp'
  if (Test-Path -LiteralPath $restoreTmp) {
    Remove-Item -LiteralPath $restoreTmp -Recurse -Force -ErrorAction Stop
  }
  # Expand-Archive on Windows PowerShell 5.1 can pick a .NET Core-only
  # ExtractToDirectory overload and fail; call the 2-argument .NET Framework
  # API directly instead. The destination must not exist yet.
  try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($archive, $restoreTmp)
  } catch {
    Write-Line ('extract failed: ' + $_.Exception.Message)
    return 4
  }
  $exe = Get-ChildItem -LiteralPath $restoreTmp -Filter 'RinLauncher.exe' -File -Recurse |
    Select-Object -First 1
  if (-not $exe) {
    Write-Line 'repair.zip has no RinLauncher.exe'
    return 5
  }
  $payload = $exe.Directory.FullName
  Write-Line "restoring from $archive (payload: $payload)"
  # Keep data/ (user config), repair.ps1 (this script is in use) and
  # repair.zip (otherwise the next repair has nothing to use). "updates" is
  # kept only because the unpacked payload lives there right now.
  $keep = @('data', 'repair.ps1', 'repair.zip', 'updates')
  Get-ChildItem -LiteralPath $Target -Force | Where-Object {
    $keep -notcontains $_.Name
  } | ForEach-Object {
    Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction Stop
  }
  # Copy the payload over the install; never overwrite data/ or this script.
  $skip = @('data', 'repair.ps1', 'repair.zip', 'updates')
  Get-ChildItem -LiteralPath $payload -Force | Where-Object {
    $skip -notcontains $_.Name
  } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $Target -Recurse -Force -ErrorAction Stop
  }
  # Clear the interrupted-update marker left in the data directory.
  Remove-Item -LiteralPath (Join-Path $Target 'data\updates\update-in-progress.json') `
    -Force -ErrorAction SilentlyContinue
  # Drop the temporary extraction directory (and the empty staging root).
  Remove-Item -LiteralPath $restoreTmp -Recurse -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath $restoreRoot -Recurse -Force -ErrorAction SilentlyContinue
  Write-Line "restored; start RinLauncher.exe again"
  return 0
}

if ($Restore) {
  exit (Restore-RepairArchive)
}
exit (Test-Install)
