# Downloads and validates the latest Flowseal zapret-discord-youtube bundle
# into vendor\zapret so build.bat can embed a complete offline baseline.
$ErrorActionPreference = 'Stop'

$repo = 'Flowseal/zapret-discord-youtube'
$dest = Join-Path $PSScriptRoot 'vendor\zapret'

# Always resolve and stage the current release. Checking only for winws.exe
# previously let an old or half-populated vendor bundle survive forever.
# Enable TLS 1.2 AND TLS 1.3 (if available) so GitHub API + release downloads
# work on modern Windows. Windows PowerShell 5.1 only knows about TLS 1.2 by
# default; PowerShell 7+ adds 1.3 automatically. We OR the flags together so
# both versions are happy.
try {
    $tls = [Net.SecurityProtocolType]::Tls12
    if ([enum]::IsDefined([Net.SecurityProtocolType], 12288)) {  # Tls13 = 12288
        $tls = $tls -bor [Net.SecurityProtocolType]12288
    }
    [Net.ServicePointManager]::SecurityProtocol = $tls
} catch {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
}
$headers = @{ 'User-Agent' = 'ZapretGUI-build'; 'Accept' = 'application/vnd.github+json' }
# GitHub-hosted runners share public IPs, so unauthenticated API requests can
# hit the 60 req/hour limit before this job starts. Use the workflow token when
# it is available; local builds still work without one.
$githubToken = if ($env:GH_TOKEN) { $env:GH_TOKEN } elseif ($env:GITHUB_TOKEN) { $env:GITHUB_TOKEN } else { '' }
if ($githubToken) {
    $headers['Authorization'] = "Bearer $githubToken"
}

Write-Host 'Querying the latest Flowseal release...'
try {
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases/latest" -Headers $headers
} catch {
    Write-Error "GitHub API call failed: $($_.Exception.Message)"
    Write-Error 'If this is a rate-limit (60 req/hr unauthenticated), wait a few minutes and rerun build.bat.'
    exit 1
}

$tmp = Join-Path $env:TEMP ("zapret_" + [guid]::NewGuid().ToString())
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$zip = Join-Path $tmp 'zapret.zip'

$asset = $rel.assets | Where-Object {
    $_.name -like '*.zip' -and $_.digest -match '^sha256:[0-9a-fA-F]{64}$'
} | Select-Object -First 1
if (-not $asset) {
    throw 'Flowseal published no ZIP asset with a SHA-256 digest.'
}
Write-Host ("Downloading asset: " + $asset.name)
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -Headers $headers
$actual = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash.ToLower()
$expected = ($asset.digest -replace '^sha256:', '').ToLower()
if ($actual -ne $expected) {
    throw "SHA-256 mismatch: expected $expected, got $actual"
}
Write-Host "SHA-256 verified: $actual"

$ext = Join-Path $tmp 'x'
Expand-Archive -Path $zip -DestinationPath $ext -Force

# Flowseal's release asset is produced on Windows and currently omits the
# hidden .service directory. Fetch the immutable tag source zipball as a
# supplement so HOSTS, ipset-service.txt and future service files are embedded.
$sourceZip = Join-Path $tmp 'source.zip'
$sourceExt = Join-Path $tmp 'source'
Write-Host 'Downloading source supplement for .service HOSTS/IPSet files...'
Invoke-WebRequest -Uri $rel.zipball_url -OutFile $sourceZip -Headers $headers
Expand-Archive -Path $sourceZip -DestinationPath $sourceExt -Force
$serviceDir = Get-ChildItem -Path $sourceExt -Directory -Force -Recurse |
    Where-Object { $_.Name -eq '.service' } |
    Select-Object -First 1
if (-not $serviceDir) {
    Write-Error '.service directory was not found in the tagged source archive.'
    exit 1
}

# Flowseal 2.x uses winws2 and Lua scripts.
$engineName = if ($rel.tag_name -match '^v?2\.') { 'winws2.exe' } else { 'winws.exe' }
$winws = Get-ChildItem -LiteralPath $ext -Recurse -Filter $engineName -File -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $winws) {
    throw "$engineName was not found in the downloaded archive."
}
# If winws.exe sits directly inside the extraction folder, "$winws.Directory"
# IS the root we want. Only go one level up when winws is inside a real
# subfolder (e.g. bin\winws.exe or <repo>-main\bin\winws.exe). Previously the
# code always took ".Parent", which on a flat layout would copy the entire
# TEMP directory into vendor\zapret.
if ($winws.Directory.FullName -eq $ext) {
    $srcRoot = $ext
} else {
    $srcRoot = $winws.Directory.Parent.FullName
}

$staged = Join-Path $tmp 'validated'
New-Item -ItemType Directory -Force -Path $staged | Out-Null
# Wildcard Copy-Item silently skipped dot-directories. Enumerating with -Force
# keeps hidden upstream content when the primary archive contains any.
Get-ChildItem -LiteralPath $srcRoot -Force |
    Copy-Item -Destination $staged -Recurse -Force
Copy-Item -LiteralPath $serviceDir.FullName -Destination $staged -Recurse -Force

$required = @(
    ('bin\' + $engineName),
    'bin\WinDivert.dll',
    'bin\WinDivert64.sys',
    '.service\hosts',
    '.service\ipset-service.txt',
    'lists\list-general.txt',
    'lists\list-exclude.txt',
    'lists\ipset-all.txt',
    'service.bat'
)
if ($engineName -eq 'winws2.exe') {
    $required += @(
        'bin\cygwin1.dll',
        'lua\blobs.lua', 'lua\zapret-lib.lua', 'lua\zapret-antidpi.lua',
        'lua\quic-upgrade.lua', 'lua\wssize-compensate.lua', 'lua\wssize-retry.lua',
        'lists\list-google.txt', 'lists\ipset-exclude.txt'
    )
}
$missing = @($required | Where-Object { -not (Test-Path (Join-Path $staged $_)) })
$hasStrategy = @(Get-ChildItem -Path $staged -Filter 'general*.bat' -File -ErrorAction SilentlyContinue).Count -gt 0
if ($missing.Count -gt 0 -or -not $hasStrategy) {
    $details = if ($missing.Count -gt 0) { $missing -join ', ' } else { '*.bat strategies' }
    Write-Error "Downloaded archive is incomplete or unsupported. Missing: $details"
    exit 1
}

# Record provenance inside the embedded bundle and replace it only after the
# staged copy passed all checks. This prevents a stale mixed-version vendor.
# Tags and digests are ASCII. Avoid Windows PowerShell 5.1's UTF-8 BOM,
# which would otherwise become part of the version string read by Python.
Set-Content -Path (Join-Path $staged '.zapret_gui_version') -Value $rel.tag_name -Encoding ASCII
Set-Content -Path (Join-Path $staged '.zapret_gui_sha256') -Value $actual -Encoding ASCII
if (Test-Path $dest) {
    Remove-Item -Path $dest -Recurse -Force
}
Move-Item -Path $staged -Destination $dest

try { Remove-Item -Path $tmp -Recurse -Force -ErrorAction SilentlyContinue } catch {}
Write-Host ("zapret " + $rel.tag_name + " complete bundle ready at " + $dest)
exit 0
