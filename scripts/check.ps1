$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    Write-Host "==> Checking Python syntax"
    $pyFiles = Get-ChildItem -Path "src", "scripts", "tests" -Filter "*.py" | ForEach-Object { $_.FullName }
    python -m py_compile $pyFiles
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "==> Running Python unit tests"
    python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    if (Get-Command cargo -ErrorAction SilentlyContinue) {
        Write-Host "==> Checking Rust TUI (cargo check)"
        Push-Location (Join-Path $Root "retro18-tui")
        try {
            cargo check
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "==> Skipping Rust check (cargo not on PATH)"
    }

    Write-Host "All retro18 checks passed."
} finally {
    Pop-Location
}
