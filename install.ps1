# Sync all 4 skills from agent-gates into ~/.agents/skills/ and ~/.claude/skills/
$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "skills"
$targets = @(
  (Join-Path $HOME ".agents\skills"),
  (Join-Path $HOME ".claude\skills")
)

foreach ($targetRoot in $targets) {
  New-Item -ItemType Directory -Force -Path $targetRoot | Out-Null
  Get-ChildItem -Path $src -Directory | ForEach-Object {
    $dest = Join-Path $targetRoot $_.Name
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Copy-Item -Recurse -Force $_.FullName $dest
    Write-Host "Installed $($_.Name) -> $dest"
  }
}

Write-Host "`nDone! All agent-gates skills synced."
