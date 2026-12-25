<#
.SYNOPSIS
  Copy Online Store product catalog and optional scraper state between laptops.

.DESCRIPTION
  The products/ tree is too large for git (~40+ GB). Use Push on the old machine
  or Pull on the new machine over SMB share or external drive.

.PARAMETER Direction
  Push = copy FROM this repo TO -Destination
  Pull = copy FROM -Source TO this repo

.PARAMETER IncludeScraperState
  Also mirror scripts/product_scraper/state/ (large; optional).

.EXAMPLE
  .\transfer_laptop_catalog.ps1 -Direction Push -Destination "E:\handoff"
.EXAMPLE
  .\transfer_laptop_catalog.ps1 -Direction Pull -Source "\\OLDPC\Users\ezeki\PycharmProjects\Online Store\products"
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Push", "Pull")]
    [string] $Direction,

    [string] $Destination,
    [string] $Source,

    [switch] $IncludeScraperState
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ProductsDir = Join-Path $RepoRoot "products"
$StateDir = Join-Path $RepoRoot "scripts\product_scraper\state"

function Invoke-Robo([string] $From, [string] $To) {
    if (-not (Test-Path -LiteralPath $From)) {
        throw "Source path missing: $From"
    }
    $parent = Split-Path -Parent $To
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Write-Host "Robocopy: $From -> $To"
    $args = @(
        $From, $To,
        "/E", "/Z", "/FFT", "/R:2", "/W:5",
        "/XD", "_repair_tmp", "chrome_bg_profile",
        "/XF", "*.lock", "chrome_daemon.pid"
    )
    & robocopy @args
    $code = $LASTEXITCODE
  # Robocopy: 0-7 = success with various copy stats
    if ($code -ge 8) {
        throw "Robocopy failed with exit code $code"
    }
}

if ($Direction -eq "Push") {
    if (-not $Destination) { throw "Push requires -Destination" }
    Invoke-Robo -From $ProductsDir -To (Join-Path $Destination "products")
    if ($IncludeScraperState) {
        Invoke-Robo -From $StateDir -To (Join-Path $Destination "product_scraper_state")
    }
    Write-Host "Done. On the new laptop, Pull from: $Destination"
}
else {
    if (-not $Source) { throw "Pull requires -Source (folder that contains products\ or products itself)" }
    $srcProducts = $Source
    if ((Split-Path -Leaf $Source) -ne "products") {
        $candidate = Join-Path $Source "products"
        if (Test-Path -LiteralPath $candidate) { $srcProducts = $candidate }
    }
    Invoke-Robo -From $srcProducts -To $ProductsDir
    if ($IncludeScraperState) {
        $srcState = Join-Path (Split-Path -Parent $srcProducts) "product_scraper_state"
        if (Test-Path -LiteralPath $srcState) {
            Invoke-Robo -From $srcState -To $StateDir
        } else {
            Write-Warning "No product_scraper_state next to source; skipped."
        }
    }
    Write-Host "Catalog installed under $ProductsDir"
}