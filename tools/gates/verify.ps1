# Entry point of the gate, the one command before every push and merge
# (docs/development.md, section Gates). The stages live in verify.py, so that the gate
# is the same as in oros-odoo. Exit 0 green, 1 red, 2 environment error.
# -Strict turns a stage that is not checked into red.
param(
    [switch] $Strict
)

# The Python of the Microsoft Store is left out. Its App Execution Alias
# (WindowsApps\python.exe) only opens the Store when it is not installed, and once it is,
# Windows redirects its writes under %LOCALAPPDATA% into its package folder, where the
# Odoo of the test environment does not find the exported addons. Every candidate also
# has to prove that it runs Python.
$python = Get-Command python, python3 -All -CommandType Application -ErrorAction SilentlyContinue |
    Where-Object { $_.Source -notmatch '\\WindowsApps\\' } |
    Where-Object { & $_.Source -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null; $LASTEXITCODE -eq 0 } |
    Select-Object -First 1
if (-not $python) {
    Write-Output 'Python 3.10 or newer is not installed.'
    exit 2
}
$arguments = @(Join-Path $PSScriptRoot 'verify.py')
if ($Strict) { $arguments += '--strict' }
& $python.Source @arguments
exit $LASTEXITCODE
