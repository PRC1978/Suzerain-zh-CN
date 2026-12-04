$ErrorActionPreference = 'Stop'
$manifestPath = Join-Path $PSScriptRoot 'patch_manifest.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json

function Resolve-GameRoot([string]$ProvidedRoot) {
    if ($ProvidedRoot) { return (Resolve-Path -LiteralPath $ProvidedRoot).Path }

    $steam = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    $libraries = @($steam)
    if ($steam) {
        $configuration = Join-Path $steam 'steamapps\libraryfolders.vdf'
        if (Test-Path -LiteralPath $configuration) {
            $libraries += @(Get-Content -LiteralPath $configuration | ForEach-Object {
                if ($_ -match '^\s*"path"\s+"([^"]+)"') { $Matches[1].Replace('\\', '\') }
            })
        }
    }
    $candidates = @($libraries | Where-Object { $_ } | Select-Object -Unique | ForEach-Object {
        $steamApps = Join-Path $_ 'steamapps'
        $appManifest = Join-Path $steamApps 'appmanifest_1207650.acf'
        if ((Test-Path -LiteralPath $appManifest) -and
            ((Get-Content -LiteralPath $appManifest -Raw) -match '"installdir"\s+"([^"]+)"')) {
            $root = Join-Path (Join-Path $steamApps 'common') $Matches[1]
            if (Test-Path -LiteralPath (Join-Path $root 'Suzerain.exe')) { $root }
        }
    } | Select-Object -Unique)
    if ($candidates.Count -eq 1) { return $candidates[0] }

    $candidates | ForEach-Object { Write-Host $_ }
    $manual = Read-Host '请输入 Suzerain 游戏目录'
    if (-not $manual) { throw '未指定游戏目录。' }
    return (Resolve-Path -LiteralPath $manual.Trim('"')).Path
}

function Assert-Build([string]$ResolvedGameRoot) {
    $data = Join-Path $ResolvedGameRoot 'Suzerain_Data'
    $catalog = Join-Path $data 'StreamingAssets\aa\catalog.hash'
    $config = Join-Path $data 'boot.config'
    if (-not (Test-Path -LiteralPath $catalog) -or -not (Test-Path -LiteralPath $config)) {
        throw '缺少游戏版本文件。请检查游戏路径或在 Steam 验证游戏文件。'
    }
    if (((Get-Content -LiteralPath $catalog -Raw).Trim() -ne $manifest.catalog_hash) -or
        ((Get-Content -LiteralPath $config) -notcontains ('build-guid=' + $manifest.build_guid))) {
        throw "游戏文件与预览支持的 Steam Build $($manifest.steam_buildid) 不一致。请等待对应版本的适配。"
    }

    $steamApps = Split-Path -Parent (Split-Path -Parent $ResolvedGameRoot)
    $appManifest = Join-Path $steamApps 'appmanifest_1207650.acf'
    if (Test-Path -LiteralPath $appManifest) {
        $state = Get-Content -LiteralPath $appManifest -Raw
        if ($state -match '"buildid"\s+"(\d+)"' -and $Matches[1] -ne $manifest.steam_buildid) {
            throw "Steam 已安装 Build $($Matches[1])。此预览只适配 Build $($manifest.steam_buildid)。"
        }
    }
}
