$ErrorActionPreference = 'Stop'
$repository = 'PRC1978/Suzerain-zh-CN'
$api = "https://api.github.com/repos/$repository"
$headers = @{ 'User-Agent' = 'Suzerain-Zh-CN'; Accept = 'application/vnd.github+json' }

function Find-CompatibleRelease {
    $version = [regex]::Escape([string]$legacy.game_version)
    $build = [regex]::Escape([string]$legacy.steam_buildid)
    $marker = "(?m)^<!-- suzerain-patch game=$version build=$build revision=(?<revision>[1-9][0-9]{0,5}) -->\r?$"
    $candidates = foreach ($release in (Invoke-RestMethod "$api/releases?per_page=30" -Headers $headers -TimeoutSec 15)) {
        if (-not $release.draft -and -not $release.prerelease -and
            $release.tag_name -match '^v\d+\.\d+\.\d+$' -and $release.body -match $marker) {
            [pscustomobject]@{ Tag = $release.tag_name; Revision = [int]$Matches.revision }
        }
    }
    $candidates | Sort-Object Revision -Descending | Select-Object -First 1
}

function Get-ReleaseSource($Release, [string]$Folder) {
    $ref = (Invoke-RestMethod "$api/git/ref/tags/$($Release.Tag)" -Headers $headers -TimeoutSec 15).object
    if ($ref.type -eq 'tag' -and $ref.sha -match '^[0-9a-f]{40}$') {
        $ref = (Invoke-RestMethod "$api/git/tags/$($ref.sha)" -Headers $headers -TimeoutSec 15).object
    }
    if ($ref.type -ne 'commit' -or $ref.sha -notmatch '^[0-9a-f]{40}$') { throw '找不到发布标签的源码提交。' }
    $remote = "https://raw.githubusercontent.com/$repository/$($ref.sha)"
    foreach ($relative in @(
        'build_v4_preview.py', 'build_native_ui.py', 'native_literals.json', 'pack_v4.py',
        'tools/v4_database.py', 'tools/v4_install.ps1', 'tools/v4_preflight.ps1',
        'tools/v4_update_notice.ps1', 'data/tm/v4_neutral_lens_preview.json'
    )) {
        $target = Join-Path $Folder $relative
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $target))
        Invoke-WebRequest "$remote/$relative" -UseBasicParsing -TimeoutSec 60 -OutFile $target
    }
}

function Get-CachedPackage([string]$Cache) {
    $candidates = foreach ($directory in (Get-ChildItem -LiteralPath $Cache -Directory -Filter 'v*')) {
        $path = Join-Path $directory.FullName 'patch_manifest.json'
        if (Test-Path -LiteralPath $path -PathType Leaf) {
            $data = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($data.variant -eq $legacy.variant -and $data.steam_buildid -eq $legacy.steam_buildid) {
                [pscustomobject]@{ Folder = $directory.FullName; Path = $path; Data = $data }
            }
        }
    }
    $candidates | Sort-Object { [int]$_.Data.patch_revision } -Descending | Select-Object -First 1
}

function Copy-OriginalInputs([string]$Game, [string]$Stage) {
    foreach ($relative in @('Suzerain.exe', 'Suzerain_Data\boot.config', 'Suzerain_Data\StreamingAssets\aa\catalog.hash')) {
        Copy-FileLP (Join-Path $Game $relative) (Join-Path $Stage $relative)
    }
    $backups = @(Get-BackupDirectories $Game)
    $knownFiles = @{}
    foreach ($file in @($manifest.files) + @($legacy.files)) {
        Assert-SafeEntry $file
        $knownFiles[$file.relative_path] = $file
    }
    foreach ($file in $knownFiles.Values) {
        $source = Join-Path $Game $file.relative_path
        if ((Get-HashLP $source) -ne $file.original_sha256) {
            $source = Find-OriginalBackup $file $backups
            if (-not $source) { throw "找不到校验通过的原版备份。$($file.relative_path)" }
        }
        $target = Join-Path $Stage $file.relative_path
        Copy-FileLP $source $target
        if ((Get-HashLP $target) -ne $file.original_sha256) { throw "原版备份校验失败。$($file.relative_path)" }
    }
}

function Invoke-Launcher {
    Write-Host 'Suzerain 简体中文补丁'
    Write-Host '1  安装/更新'
    Write-Host '2  还原原版'
    Write-Host '3  退出'
    $choice = Read-Host '请选择操作'
    if (-not $choice -or $choice -eq '3') { exit 3 }
    if ($choice -notin @('1', '2')) { throw '请输入 1、2 或 3。' }

    $GameRoot = Resolve-GameRoot -ProvidedRoot $env:SUZERAIN_GAME_ROOT
    Assert-GameClosed -ResolvedGameRoot $GameRoot
    $manifest = $legacy
    Assert-Build -ResolvedGameRoot $GameRoot
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $gameKey = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($GameRoot.ToUpperInvariant()))).Replace('-', '') }
    finally { $sha.Dispose() }
    $cache = Join-Path $env:LOCALAPPDATA ('SuzerainZhCN\' + $gameKey.Substring(0, 24))
    [void][IO.Directory]::CreateDirectory($cache)
    $mutex = New-Object System.Threading.Mutex($false, "Local\SuzerainZhCnLauncher-$gameKey")
    $held = $false
    try {
        try { $held = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw '该游戏目录已有汉化操作正在执行。' }
        $cached = Get-CachedPackage $cache
        if ($cached) { $manifest = $cached.Data }
        if ($choice -eq '2') {
            if ($cached) { & (Join-Path $cached.Folder 'restore.ps1') -GameRoot $GameRoot -Offline }
            else { Restore-LegacyPatch }
            return
        }

        $release = Find-CompatibleRelease
        if (-not $release) { throw '没有找到适用于当前 Steam 版本的正式汉化。' }
        if ($cached -and $release.Revision -le $cached.Data.patch_revision) {
            & (Join-Path $cached.Folder 'install.ps1') -GameRoot $GameRoot -Offline
            return
        }

        $workspace = Join-Path $cache ('stage-' + [Guid]::NewGuid().ToString('N').Substring(0, 16))
        $source = Join-Path $workspace 'source'
        $original = Join-Path $workspace 'original'
        $package = Join-Path $workspace 'package'
        try {
            $previous = if ($cached) { $cached.Path } else { Join-Path $workspace 'previous.json' }
            Copy-OriginalInputs $GameRoot $original
            if (-not $cached) { $legacy | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $previous -Encoding UTF8 }
            Write-Host "正在取得汉化 $($release.Tag) 并在本机构建。"
            Get-ReleaseSource $release $source
            & (Join-Path $source 'tools/v4_install.ps1') -GameRoot $original -BuildOnly -Out $package -PreviousManifest $previous
            $next = Get-Content -LiteralPath (Join-Path $package 'patch_manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($next.patch_revision -ne $release.Revision -or "v$($next.patch_version)" -ne $release.Tag -or
                $next.steam_buildid -ne $legacy.steam_buildid) { throw '本地构建的版本与发布记录不符。' }
            $final = Join-Path $cache $release.Tag
            [IO.Directory]::Move($package, $final)
            & (Join-Path $final 'install.ps1') -GameRoot $GameRoot -Offline
            Write-Host "完成。当前汉化 $($next.patch_version)。"
        }
        finally {
            if (Test-Path -LiteralPath $workspace) {
                $path = Get-Item -LiteralPath $workspace
                if ($path.Parent.FullName -eq [IO.Path]::GetFullPath($cache) -and
                    $path.Name -match '^stage-[0-9a-f]{16}$' -and
                    -not ($path.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    try { [IO.Directory]::Delete((ToLongPath $path.FullName), $true) }
                    catch { Write-Warning "临时目录未能清理。$($path.FullName)" }
                }
            }
        }
    }
    finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}
