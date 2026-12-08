# Install agent-gates skills into ~/.agents/skills/ and ~/.claude/skills/.
#
# Default: directory junctions pointing back to this repo, so a `git pull` updates
#          every agent at once (junctions need no admin rights).
# -Copy:   copy the files instead (for environments that cannot follow junctions).
# -Targets: override the destination roots, e.g. -Targets "$HOME\.claude\skills".
#           Several roots: -Targets a,b inside PowerShell, or "a;b" when called via
#           `powershell -File` (which passes arrays as one string).
param(
  [switch]$Copy,
  [string[]]$Targets = @(
    (Join-Path $HOME ".agents\skills"),
    (Join-Path $HOME ".claude\skills")
  )
)
$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "skills"
$Targets = @($Targets | ForEach-Object { $_ -split ';' } | Where-Object { $_.Trim() } | ForEach-Object { $_.Trim() })

function Remove-Existing([string]$Path) {
  $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
  if (-not $item) { return }
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    # Junction or symlink: remove only the link itself, never recurse into the
    # folder it points to (that folder is this repo).
    [IO.Directory]::Delete($item.FullName, $false)
  } else {
    Remove-Item -LiteralPath $item.FullName -Recurse -Force
  }
}

foreach ($targetRoot in $Targets) {
  New-Item -ItemType Directory -Force -Path $targetRoot | Out-Null
  Get-ChildItem -LiteralPath $src -Directory | ForEach-Object {
    $dest = Join-Path $targetRoot $_.Name
    Remove-Existing $dest
    if ($Copy) {
      Copy-Item -Recurse -Force -LiteralPath $_.FullName -Destination $dest
      Write-Host "Copied $($_.Name) -> $dest"
    } else {
      New-Item -ItemType Junction -Path $dest -Target $_.FullName | Out-Null
      Write-Host "Linked $($_.Name) -> $dest"
    }
  }
}

Write-Host "`nDone! All agent-gates skills installed."
