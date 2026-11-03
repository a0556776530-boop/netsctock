# NetStock updater for the closed network.
# Run it from the folder that holds netstock-image-<tag>.tar and netstock-<ver>.tgz
# (double-click install.bat, or: powershell -ExecutionPolicy Bypass -File install.ps1).
# It finds the running NetStock, shows what it will do, asks once, then
# loads the image, pushes it to the same registry, and upgrades the release.
# Nothing in the database is touched.

param(
    [string]$Namespace,
    [string]$Repository,
    [switch]$Yes
)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logFile = Join-Path $here ('install-log-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
try { Start-Transcript -Path $logFile | Out-Null } catch { }

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }
function Step($n, $text) { Say ''; Say "[$n/6] $text" 'Cyan' }
function Ok($text) { Say "      OK  $text" 'Green' }
function Stop-Install($text) {
    Say ''
    Say "STOPPED: $text" 'Red'
    Say "Nothing after this point was changed. Log: $logFile" 'Yellow'
    try { Stop-Transcript | Out-Null } catch { }
    exit 1
}
function Confirm-Step($question) {
    if ($Yes) { return $true }
    $a = Read-Host "      $question [y/n]"
    return ($a -match '^\s*(y|yes)\s*$')
}
# Captures output of a native tool without letting stderr abort the script (PS 5.1 quirk).
function Invoke-Quiet($exe, [string[]]$argList) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = & $exe @argList 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    return [pscustomobject]@{ Code = $code; Out = ($out -join "`n").Trim() }
}
# Runs a native tool with its output shown live; returns the exit code.
function Invoke-Live($exe, [string[]]$argList) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $exe @argList | Out-Host
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    return $code
}

Say '============================================================' 'White'
Say '  NetStock - update installer' 'White'
Say '============================================================' 'White'

# -- 1. Files and tools --------------------------------------------------------
Step 1 'Checking files and tools'
$tar = Get-ChildItem -Path $here -Filter 'netstock-image-*.tar' | Sort-Object Name | Select-Object -Last 1
if (-not $tar) { Stop-Install "netstock-image-*.tar not found next to this script ($here)." }
$chart = Get-ChildItem -Path $here -Filter 'netstock-*.tgz' | Sort-Object Name | Select-Object -Last 1
if (-not $chart) { Stop-Install "Helm chart netstock-*.tgz not found next to this script ($here)." }
$newTag = $tar.BaseName.Substring('netstock-image-'.Length)
$localImage = "netstock:$newTag"
Ok "new version: $newTag"

$ctr = $null
foreach ($c in 'docker', 'podman') { if (Get-Command $c -ErrorAction SilentlyContinue) { $ctr = $c; break } }
if (-not $ctr) { Stop-Install 'Neither docker nor podman is installed on this machine.' }
$kc = $null
foreach ($c in 'oc', 'kubectl') { if (Get-Command $c -ErrorAction SilentlyContinue) { $kc = $c; break } }
if (-not $kc) { Stop-Install 'Neither oc nor kubectl is installed on this machine.' }
$hasHelm = [bool](Get-Command helm -ErrorAction SilentlyContinue)
Ok "using $ctr, $kc$(if ($hasHelm) { ', helm' } else { ' (helm not found)' })"

# -- 2. Find the running NetStock ----------------------------------------------
Step 2 'Finding the running NetStock'
$who = if ($kc -eq 'oc') { Invoke-Quiet 'oc' @('whoami') } else { Invoke-Quiet 'kubectl' @('version', '--request-timeout=15s') }
if ($who.Code -ne 0) { Stop-Install "Not logged in to the cluster. Log in first (e.g. 'oc login ...') and run again.`n$($who.Out)" }

if (-not $Namespace) {
    $cur = if ($kc -eq 'oc') { Invoke-Quiet 'oc' @('project', '-q') } else { Invoke-Quiet 'kubectl' @('config', 'view', '--minify', '-o', 'jsonpath={..namespace}') }
    $candidates = @()
    if ($cur.Code -eq 0 -and $cur.Out) { $candidates += $cur.Out }
    $found = $null
    foreach ($ns in $candidates) {
        $r = Invoke-Quiet $kc @('get', 'deployment', '-n', $ns, '-l', 'app.kubernetes.io/name=netstock', '-o', 'json')
        if ($r.Code -eq 0 -and (($r.Out | ConvertFrom-Json).items.Count -gt 0)) { $found = $ns; break }
    }
    if (-not $found) {
        $r = Invoke-Quiet $kc @('get', 'deployment', '-A', '-l', 'app.kubernetes.io/name=netstock', '-o', 'json')
        if ($r.Code -eq 0) {
            $items = @(($r.Out | ConvertFrom-Json).items)
            if ($items.Count -eq 1) { $found = $items[0].metadata.namespace }
            elseif ($items.Count -gt 1) {
                Say '      NetStock is installed in more than one namespace:' 'Yellow'
                $items | ForEach-Object { Say "        - $($_.metadata.namespace)" 'Yellow' }
            }
        }
    }
    if (-not $found) {
        $found = (Read-Host '      Type the namespace (project) where NetStock runs').Trim()
    }
    $Namespace = $found
}
if (-not $Namespace) { Stop-Install 'No namespace given.' }

$r = Invoke-Quiet $kc @('get', 'deployment', '-n', $Namespace, '-l', 'app.kubernetes.io/name=netstock', '-o', 'json')
if ($r.Code -ne 0) { Stop-Install "Could not read deployments in '$Namespace'.`n$($r.Out)" }
$deps = @(($r.Out | ConvertFrom-Json).items)
if ($deps.Count -eq 0) { Stop-Install "No NetStock deployment found in namespace '$Namespace'." }
if ($deps.Count -gt 1) { Stop-Install "More than one NetStock deployment in '$Namespace' - run again with -Namespace and check manually." }
$dep = $deps[0]
$depName = $dep.metadata.name
$release = $dep.metadata.labels.'app.kubernetes.io/instance'
$currentImage = $dep.spec.template.spec.containers[0].image
$cut = $currentImage.LastIndexOf(':')
if ($cut -gt $currentImage.LastIndexOf('/')) { $currentRepo = $currentImage.Substring(0, $cut); $currentTag = $currentImage.Substring($cut + 1) }
else { $currentRepo = $currentImage; $currentTag = 'latest' }
if (-not $Repository) { $Repository = $currentRepo }
$target = "${Repository}:$newTag"

$viaHelm = $false
if ($hasHelm -and $release) {
    $hs = Invoke-Quiet 'helm' @('status', $release, '-n', $Namespace)
    $viaHelm = ($hs.Code -eq 0)
}
Ok "namespace: $Namespace   deployment: $depName"
Ok "running now: $currentImage"
Ok "managed by: $(if ($viaHelm) { "Helm release '$release'" } else { 'not a Helm release (probably ArgoCD)' })"

# -- 3. Confirm ----------------------------------------------------------------
Step 3 'Plan'
Say "      1. load   $($tar.Name)"
Say "      2. push   $target"
if ($viaHelm) { Say "      3. helm upgrade '$release' to version $newTag and wait until it is running" }
else { Say "      3. you then switch the version in ArgoCD (instructions at the end)" }
if ($currentTag -eq $newTag) { Say "      Note: version $newTag is already the one running." 'Yellow' }
Say ''
Say '      Recommended first: back up the database (mongodump). The update does not' 'Yellow'
Say '      touch the data, but a backup costs one minute.' 'Yellow'
if (-not (Confirm-Step 'Continue with the update?')) { Stop-Install 'Cancelled by user.' }

# -- 4. Load image -------------------------------------------------------------
Step 4 "Loading the image (this can take a minute)"
if ((Invoke-Live $ctr @('load', '-i', $tar.FullName)) -ne 0) { Stop-Install "$ctr load failed." }
if ((Invoke-Live $ctr @('tag', $localImage, $target)) -ne 0) { Stop-Install "Could not tag $localImage as $target." }
Ok "loaded and tagged $target"

# -- 5. Push image -------------------------------------------------------------
Step 5 "Pushing to $Repository"
$pushed = ((Invoke-Live $ctr @('push', $target)) -eq 0)
if (-not $pushed -and $kc -eq 'oc') {
    Say '      push failed - trying to log in to the registry with your oc session...' 'Yellow'
    $regHost = $Repository.Split('/')[0]
    $user = (Invoke-Quiet 'oc' @('whoami')).Out
    $token = (Invoke-Quiet 'oc' @('whoami', '-t')).Out
    if ($user -and $token) {
        $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        $token | & $ctr login -u $user --password-stdin $regHost
        $ErrorActionPreference = $prev
        $pushed = ((Invoke-Live $ctr @('push', $target)) -eq 0)
    }
}
if (-not $pushed) {
    Stop-Install ("Could not push to $Repository. Log in to the registry ($ctr login <registry>) and run again." +
                  $(if ($ctr -eq 'podman') { " If the registry uses a self-signed certificate: podman push --tls-verify=false $target" } else { '' }))
}
Ok 'image is in the registry'

# -- 6. Switch the running version --------------------------------------------
if (-not $viaHelm) {
    Step 6 'Switch the version in ArgoCD'
    Say "      The image is ready. In ArgoCD, set the Helm parameter image.tag = $newTag" 'Yellow'
    Say "      (and image.repository = $Repository if it differs), then press Sync." 'Yellow'
    try { Stop-Transcript | Out-Null } catch { }
    exit 0
}

Step 6 "Upgrading '$release' (waits until the new version is healthy, up to 10 min)"
$code = Invoke-Live 'helm' @('upgrade', $release, $chart.FullName, '-n', $Namespace, '--reuse-values',
                             '--set', "image.repository=$Repository", '--set', "image.tag=$newTag",
                             '--wait', '--timeout', '10m')
if ($code -ne 0) {
    Say ''
    Say '      The new version did not become healthy. Current pods:' 'Red'
    Invoke-Live $kc @('get', 'pods', '-n', $Namespace, '-l', 'app.kubernetes.io/name=netstock') | Out-Null
    if (Confirm-Step 'Roll back to the previous version now?') {
        Invoke-Live 'helm' @('rollback', $release, '-n', $Namespace, '--wait', '--timeout', '10m') | Out-Null
        Stop-Install 'Upgrade failed and was rolled back to the previous version.'
    }
    Stop-Install "Upgrade failed. To go back later: helm rollback $release -n $Namespace"
}

$img = (Invoke-Quiet $kc @('get', 'deployment', $depName, '-n', $Namespace, '-o', 'jsonpath={.spec.template.spec.containers[0].image}')).Out
Ok "running now: $img"
if ($kc -eq 'oc') {
    $h = Invoke-Quiet 'oc' @('get', 'route', '-n', $Namespace, '-l', "app.kubernetes.io/instance=$release", '-o', 'jsonpath={.items[0].spec.host}')
    if ($h.Code -eq 0 -and $h.Out) { Ok "site: https://$($h.Out)" }
}
Say ''
Say '============================================================' 'Green'
Say '  DONE. Open the site and press Ctrl+F5.' 'Green'
Say '  Check: the inventory page shows the red reset-stock button.' 'Green'
Say "  To undo: helm rollback $release -n $Namespace" 'Green'
Say '============================================================' 'Green'
try { Stop-Transcript | Out-Null } catch { }
exit 0
