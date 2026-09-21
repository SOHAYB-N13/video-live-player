<#
.SYNOPSIS
    Build a complete, installable Windows release of LiveStreamer.

.DESCRIPTION
    One command, from a clean checkout to a signed-in-shape release directory:

        1. clean     -- delete previous build/, dist/ and release/ artefacts
        2. resources -- regenerate resources/logo.ico and build/version_info.txt from the
                        application's own logo and version
        3. bundle    -- run PyInstaller against LiveStreamer.spec (one directory, with the
                        complete libVLC distribution alongside the executable)
        4. audit     -- verify every runtime file the application needs is actually present
        5. portable  -- zip the bundle (optional)
        6. installer -- compile installer/LiveStreamer.iss with Inno Setup

    Nothing is built "on top of" a previous run: a stale DLL or a plugin left over from an
    older libVLC is precisely the kind of contamination that makes a development build work
    and an installed build fail, so step 1 is not optional.

.PARAMETER SkipClean
    Reuse the existing build/ and dist/ directories. Faster, and only appropriate when you
    know why you are doing it.

.PARAMETER SkipInstaller
    Stop after the portable build.

.PARAMETER SkipPortable
    Do not produce release/LiveStreamer-Portable.zip.

.PARAMETER SkipAudit
    Do not verify the payload. Not recommended: the audit is what catches a missing
    subtitle renderer or TLS module, neither of which stops the application from starting.

.PARAMETER Python
    Interpreter to build with. Defaults to .venv\Scripts\python.exe, then to
    LIVESTREAMER_PYTHON, then to whatever `python` resolves to on PATH.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File build_windows.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File build_windows.ps1 -SkipClean -SkipPortable
#>
[CmdletBinding()]
param(
    [switch]$SkipClean,
    [switch]$SkipInstaller,
    [switch]$SkipPortable,
    [switch]$SkipAudit,
    [string]$Python = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ProjectRoot = $PSScriptRoot
$BuildDir    = Join-Path $ProjectRoot 'build'
$DistDir     = Join-Path $ProjectRoot 'dist'
$ReleaseDir  = Join-Path $ProjectRoot 'release'
$BundleDir   = Join-Path $DistDir 'LiveStreamer'

# Inno Setup installs per-user by default in recent versions and machine-wide in older
# ones, so both locations are probed rather than assuming either.  Built defensively:
# `ProgramFiles(x86)` is absent on a 32-bit-only host, and StrictMode turns a null path
# into a hard error.
$InnoCandidates = New-Object System.Collections.Generic.List[string]
foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs'))) {
    if ($base) { $InnoCandidates.Add((Join-Path $base 'Inno Setup 6\ISCC.exe')) }
}

function Write-Step {
    param([string]$Message)
    Write-Host ''
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-Detail {
    param([string]$Message)
    Write-Host "    $Message" -ForegroundColor DarkGray
}

function Invoke-Checked {
    <# Run a native command and fail the build if it returns non-zero.

       PowerShell 5.1 does not treat a non-zero exit code as an error, so without this a
       failed PyInstaller run would be followed by a cheerful "build complete". #>
    param([string]$FilePath, [string[]]$Arguments)
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "'$FilePath' failed with exit code $LASTEXITCODE"
    }
}

function Format-Size {
    param([long]$Bytes)
    if ($Bytes -ge 1GB) { return ('{0:N2} GB' -f ($Bytes / 1GB)) }
    if ($Bytes -ge 1MB) { return ('{0:N1} MB' -f ($Bytes / 1MB)) }
    return ('{0:N0} KB' -f ($Bytes / 1KB))
}

# ---------------------------------------------------------------------------------------
# 0. Locate the interpreter
# ---------------------------------------------------------------------------------------
Write-Step 'Locating the build interpreter'

if (-not $Python) {
    $venvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (Test-Path $venvPython) {
        $Python = $venvPython
    } elseif ($env:LIVESTREAMER_PYTHON) {
        $Python = $env:LIVESTREAMER_PYTHON
    } else {
        $onPath = Get-Command python -ErrorAction SilentlyContinue
        if ($onPath) { $Python = $onPath.Source }
    }
}
if (-not $Python -or -not (Test-Path $Python)) {
    throw "No Python interpreter found. Create .venv, or pass -Python <path>."
}
$Python = (Resolve-Path $Python).Path
Write-Detail $Python

$pythonVersion = & $Python -c "import sys; print('%d.%d.%d' % sys.version_info[:3])"
Write-Detail "Python $pythonVersion"

& $Python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is not installed for this interpreter. Run: `"$Python`" -m pip install pyinstaller"
}

# `import LiveStreamer` resolves against the *parent* of the project directory, because the
# project directory is itself the package.  Setting it once here covers every later step.
$env:PYTHONPATH = (Split-Path $ProjectRoot -Parent)

# The application's version, read from the package rather than repeated here, so the
# executable, the installer and the About dialog cannot disagree.
$AppVersion = (& $Python -c "import LiveStreamer; print(LiveStreamer.__version__)").Trim()
if (-not $AppVersion) { throw 'Could not read the application version from LiveStreamer/__init__.py' }
Write-Detail "LiveStreamer $AppVersion"

# ---------------------------------------------------------------------------------------
# 1. Clean
# ---------------------------------------------------------------------------------------
if (-not $SkipClean) {
    Write-Step 'Cleaning previous artefacts'
    foreach ($dir in @($BuildDir, $DistDir, $ReleaseDir)) {
        if (Test-Path $dir) {
            Write-Detail "removing $dir"
            Remove-Item -LiteralPath $dir -Recurse -Force
        }
    }
    # Byte-code caches would otherwise be collected into the bundle from the source tree.
    Get-ChildItem -Path $ProjectRoot -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notlike '*\.venv\*' } |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
} else {
    Write-Step 'Skipping clean (-SkipClean)'
}

New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

# ---------------------------------------------------------------------------------------
# 2. Icon and version resource
# ---------------------------------------------------------------------------------------
Write-Step 'Generating icon and version resource'
Invoke-Checked -FilePath $Python -Arguments @(
    (Join-Path $ProjectRoot 'tools\build_resources.py')
)

# ---------------------------------------------------------------------------------------
# 3. Bundle
# ---------------------------------------------------------------------------------------
Write-Step 'Building the application bundle (PyInstaller)'
Push-Location $ProjectRoot
try {
    Invoke-Checked -FilePath $Python -Arguments @(
        '-m', 'PyInstaller',
        '--noconfirm',
        '--log-level', 'WARN',
        (Join-Path $ProjectRoot 'LiveStreamer.spec')
    )
} finally {
    Pop-Location
}

$exePath = Join-Path $BundleDir 'LiveStreamer.exe'
if (-not (Test-Path $exePath)) { throw "PyInstaller did not produce $exePath" }
$payloadBytes = (Get-ChildItem -LiteralPath $BundleDir -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Detail "bundle: $BundleDir ($(Format-Size $payloadBytes))"

# ---------------------------------------------------------------------------------------
# 4. Runtime dependency audit
# ---------------------------------------------------------------------------------------
if (-not $SkipAudit) {
    Write-Step 'Auditing the bundled runtime'
    Invoke-Checked -FilePath $Python -Arguments @(
        (Join-Path $ProjectRoot 'tools\audit_bundle.py'),
        $BundleDir
    )
}

# ---------------------------------------------------------------------------------------
# 5. Portable build
# ---------------------------------------------------------------------------------------
if (-not $SkipPortable) {
    Write-Step 'Creating the portable archive'
    $portableZip = Join-Path $ReleaseDir 'LiveStreamer-Portable.zip'
    if (Test-Path $portableZip) { Remove-Item -LiteralPath $portableZip -Force }
    # Compress-Archive is slow on a payload this size; the .NET API with Optimal level is
    # several times faster and produces a comparable archive.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory(
        $BundleDir, $portableZip,
        [System.IO.Compression.CompressionLevel]::Optimal, $false
    )
    Write-Detail "portable: $portableZip ($(Format-Size (Get-Item $portableZip).Length))"
}

# ---------------------------------------------------------------------------------------
# 6. Installer
# ---------------------------------------------------------------------------------------
if (-not $SkipInstaller) {
    Write-Step 'Compiling the installer (Inno Setup)'

    $iscc = $InnoCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $iscc) {
        throw @"
Inno Setup 6 was not found. Install it and re-run, or pass -SkipInstaller.

    winget install --id JRSoftware.InnoSetup --exact

Looked in:
$($InnoCandidates -join "`n")
"@
    }
    Write-Detail $iscc

    # The version is passed in rather than re-derived by the preprocessor so that the
    # installer, the executable and the About dialog all report the same number.
    Invoke-Checked -FilePath $iscc -Arguments @(
        "/DAppVersion=$AppVersion",
        "/DProjectDir=$ProjectRoot",
        (Join-Path $ProjectRoot 'installer\LiveStreamer.iss')
    )

    $setupPath = Join-Path $ReleaseDir 'LiveStreamer-Setup.exe'
    if (-not (Test-Path $setupPath)) { throw "Inno Setup did not produce $setupPath" }
    Write-Detail "installer: $setupPath ($(Format-Size (Get-Item $setupPath).Length))"
}

# ---------------------------------------------------------------------------------------
# 7. Release notes
# ---------------------------------------------------------------------------------------
Write-Step 'Copying the release notes'
$readmeSource = Join-Path $ProjectRoot 'installer\README.txt'
if (Test-Path $readmeSource) {
    Copy-Item -LiteralPath $readmeSource -Destination (Join-Path $ReleaseDir 'README.txt') -Force
    Write-Detail (Join-Path $ReleaseDir 'README.txt')
} else {
    Write-Detail 'no installer\README.txt to copy'
}

# ---------------------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------------------
Write-Step "Release $AppVersion built"
Get-ChildItem -LiteralPath $ReleaseDir -File |
    Sort-Object Name |
    ForEach-Object { Write-Host ("    {0,-32} {1,10}" -f $_.Name, (Format-Size $_.Length)) }
Write-Host ''
Write-Host '    Install and test with:' -ForegroundColor DarkGray
Write-Host "      $ReleaseDir\LiveStreamer-Setup.exe" -ForegroundColor DarkGray
Write-Host ''
