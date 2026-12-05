[CmdletBinding()]
param(
    [string]$GameRoot,
    [switch]$Offline,
    [switch]$Restore,
    [switch]$BuildOnly,
    [string]$Out,
    [string]$PreviousManifest
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'v4_preflight.ps1')
$sourceRoot = Split-Path -Parent $PSScriptRoot
$game = Resolve-GameRoot -ProvidedRoot $GameRoot
Assert-GameClosed -ResolvedGameRoot $game
$package = if ($Out) { $Out } else { Join-Path $sourceRoot 'out\Suzerain_CN_0.5.7' }
if ($Restore -and $BuildOnly) { throw '安装构建和还原需要分别运行。' }

if ($Restore) {
    $restoreScript = Join-Path $package 'restore.ps1'
    if (-not (Test-Path -LiteralPath $restoreScript -PathType Leaf)) {
        throw '当前目录没有之前生成的补丁。请从原先安装汉化的目录执行还原。'
    }
    & $restoreScript -GameRoot $game -Offline
    return
}

$installScript = Join-Path $package 'install.ps1'
if (-not (Test-Path -LiteralPath $installScript -PathType Leaf)) {
    $probe = 'import sys; sys.exit(print(sys.executable) if sys.version_info >= (3,10) else 1)'
    $python = $null
    foreach ($name in @('py.exe', 'python.exe')) {
        $command = Get-Command -Name $name -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notlike '*\Microsoft\WindowsApps\*' } | Select-Object -First 1
        if (-not $command) { continue }
        $python = & $command.Source -c $probe 2>$null
        if ($LASTEXITCODE -eq 0 -and $python) { break }
        $python = $null
    }
    if (-not $python) {
        throw '找不到 Python 3.10 或更新版本。请先安装 Python，再重开安装程序。https://www.python.org/downloads/windows/'
    }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Python 路径无效。' }

    $checkDependencies = @'
from importlib.metadata import PackageNotFoundError, version
try:
    available = version('UnityPy') == '1.25.4' and version('pefile') == '2024.8.26'
except PackageNotFoundError:
    available = False
raise SystemExit(0 if available else 1)
'@
    & $python -I -c $checkDependencies 2>$null
    if ($LASTEXITCODE -ne 0) {
        $venv = Join-Path $sourceRoot '_work\v4-python'
        $venvPython = Join-Path $venv 'Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
            if ($Offline) { throw '离线安装需要本机已安装 UnityPy 1.25.4 和 pefile 2024.8.26。' }
            & $python -m venv $venv
            if ($LASTEXITCODE -ne 0) { throw '无法创建补丁专用的 Python 环境。' }
        }
        $python = $venvPython
        & $python -I -c $checkDependencies 2>$null
        if ($LASTEXITCODE -ne 0) {
            if ($Offline) { throw '离线安装需要本机已安装 UnityPy 1.25.4 和 pefile 2024.8.26。' }
            Write-Host '首次运行，正在准备补丁所需的 UnityPy 和 pefile。'
            & $python -m pip --isolated --disable-pip-version-check install --index-url https://pypi.org/simple 'UnityPy==1.25.4' 'pefile==2024.8.26'
            if ($LASTEXITCODE -ne 0) { throw '补丁依赖安装失败，请检查网络和 Python 版本。' }
        }
    }

    Write-Host '正在用本机游戏文件生成简体中文补丁。'
    $buildArgs = @('--game', $game, '--out', $package)
    if ($PreviousManifest) { $buildArgs += @('--previous-manifest', $PreviousManifest) }
    if ($BuildOnly) {
        $sceneSource = Resolve-GameRoot -ProvidedRoot $env:SUZERAIN_GAME_ROOT
        $buildArgs += @('--scene-source', $sceneSource)
    }
    & $python -X utf8 (Join-Path $sourceRoot 'build_v4_preview.py') @buildArgs
    if ($LASTEXITCODE -ne 0) {
        throw '构建失败。此预览需要原版游戏文件。若已安装旧汉化，请先使用旧安装器还原。'
    }
}

if (-not $BuildOnly) { & $installScript -GameRoot $game -Offline:$Offline }
