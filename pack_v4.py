"""Build a reversible Windows installer from the local 4.0.0 payloads."""

import argparse
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from tools.v4_database import AA_REL, lp, sha256_file

CATALOG_HASH = '6bf99a48f18ebefcfe2ea13a75f4abf1'
BUILD_GUID = 'db07cd19e6854c70807c604bb236de95'
APP_ID = '1207650'
BUILD_ID = '27088448'
VARIANT = 'zh-cn-v4'
AA = Path(AA_REL).parent
EXTRA_PAYLOADS = (Path('GameAssembly.dll'), AA / 'catalog.bin', Path(r'Suzerain_Data\il2cpp_data\Metadata\global-metadata.dat'))
NATIVE_ORIGINALS = {
    Path('GameAssembly.dll'): '4745FA0065ED963145CF2D5C6993ADAE22B955638F8729C96ACC125BEB249139',
    Path(r'Suzerain_Data\il2cpp_data\Metadata\global-metadata.dat'): 'FB89304ED9D19CC9CEA60F9487AA5228CB53837964E0BB81D8051382BE506722',
}
SCRIPT_HEADER = '''[CmdletBinding()]
param(
    [string]$GameRoot,
    [switch]$Offline
)

$ErrorActionPreference = 'Stop'
$manifestPath = Join-Path $PSScriptRoot 'patch_manifest.json'
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
'''
BAT = '''@echo off
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0{script}.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
pause
exit /b %EXITCODE%
'''

COMMON = r'''
function Assert-SafeEntry($file) {
    $p = [string]$file.relative_path
    if ($p -notmatch '^Suzerain_Data\\StreamingAssets\\aa\\StandaloneWindows64\\[a-f0-9]{32}\.bundle$' -and
        $p -ne 'GameAssembly.dll' -and
        $p -ne 'Suzerain_Data\StreamingAssets\aa\catalog.bin' -and
        $p -ne 'Suzerain_Data\il2cpp_data\Metadata\global-metadata.dat') {
        throw "Unexpected payload path: $p"
    }
    if ($file.original_sha256 -notmatch '^[a-f0-9]{64}$' -or $file.patched_sha256 -notmatch '^[a-f0-9]{64}$') {
        throw "Invalid manifest hash: $p"
    }
    if ($file.previous_sha256 -and $file.previous_sha256 -notmatch '^[a-f0-9]{64}$') {
        throw "Invalid previous patch hash: $p"
    }
    if ($file.compatible_sha256 -and @($file.compatible_sha256 | Where-Object { $_ -notmatch '^[a-f0-9]{64}$' }).Count) {
        throw "Invalid compatible patch hash: $p"
    }
}

function Get-BackupDirectories([string]$GameDirectory) {
    $base = Join-Path $GameDirectory '_patch_backup'
    if (Test-Path -LiteralPath $base) {
        Get-ChildItem -LiteralPath $base -Directory |
            Where-Object { $_.Name.StartsWith($manifest.variant + '_') } |
            Sort-Object Name -Descending
    }
}

function Find-OriginalBackup($File, $Directories) {
    foreach ($directory in $Directories) {
        $candidate = Join-Path $directory.FullName $File.relative_path
        if ((Test-FileLP $candidate) -and (Get-HashLP $candidate) -eq $File.original_sha256) {
            return $candidate
        }
    }
}

function Replace-Verified([string]$Source, [string]$Target, [string]$ExpectedHash, [string]$CurrentHash) {
    $staged = $Target + '.suzpatch.' + [Guid]::NewGuid().ToString('N') + '.tmp'
    try {
        Copy-FileLP $Source $staged
        if ((Get-HashLP $staged) -ne $ExpectedHash) { throw "Staged file hash mismatch: $Target" }
        if ((Get-HashLP $Target) -ne $CurrentHash) { throw "Target changed during operation: $Target" }
        [System.IO.File]::Replace((ToLongPath $staged), (ToLongPath $Target), [NullString]::Value, $true)
    }
    finally {
        if (Test-FileLP $staged) { [System.IO.File]::Delete((ToLongPath $staged)) }
    }
}

function Invoke-Exclusive([ScriptBlock]$Operation) {
    $resolvedGameRoot = Resolve-GameRoot -ProvidedRoot $GameRoot
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $pathHash = [System.BitConverter]::ToString($sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($resolvedGameRoot.ToUpperInvariant())))
    }
    finally { $sha.Dispose() }
    $lock = New-Object System.Threading.Mutex($false, ('Local\SuzerainZhCn-' + $pathHash))
    $held = $false
    try {
        try { $held = $lock.WaitOne(0) }
        catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Another patch operation is running for this directory.' }
        Assert-GameClosed -ResolvedGameRoot $resolvedGameRoot
        Assert-Build -ResolvedGameRoot $resolvedGameRoot
        $seen = @{}
        foreach ($file in $manifest.files) {
            Assert-SafeEntry $file
            if ($seen.ContainsKey($file.relative_path)) { throw "Duplicate payload path: $($file.relative_path)" }
            $seen[$file.relative_path] = $true
        }
        & $Operation
    }
    finally {
        if ($held) { $lock.ReleaseMutex() }
        $lock.Dispose()
    }
}
'''

INSTALL = r'''
Show-PatchUpdate

Invoke-Exclusive {
    $filesToCopy = New-Object System.Collections.Generic.List[object]
    $backups = @(Get-BackupDirectories $resolvedGameRoot)
    foreach ($file in $manifest.files) {
        $target = Join-Path $resolvedGameRoot $file.relative_path
        $source = Join-Path $PSScriptRoot $file.relative_path
        if (-not (Test-FileLP $source)) { throw "Missing patch payload: $source" }
        if (-not (Test-FileLP $target)) { throw "Missing target game file: $target" }
        if ((Get-HashLP $source) -ne $file.patched_sha256) { throw "Patch payload hash mismatch: $source" }
        $current = Get-HashLP $target
        if ($current -ne $file.original_sha256) {
            if ($current -ne $file.patched_sha256 -and $current -ne $file.previous_sha256 -and
                $current -notin @($file.compatible_sha256)) {
                throw "Unexpected game file hash: $target"
            }
            if (-not (Find-OriginalBackup $file $backups)) { throw "Missing verified original backup: $target" }
        }
        if ($current -eq $file.patched_sha256) { continue }
        $filesToCopy.Add([pscustomobject]@{
            RelativePath = $file.relative_path
            Target = $target
            Source = $source
            CurrentHash = $current
            ExpectedHash = $file.patched_sha256
        })
    }
    if (-not $filesToCopy.Count) {
        Write-Host 'Nothing to install. All files already match the patch.'
        return
    }

    $timestamp = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
    $backupRoot = Join-Path $resolvedGameRoot ('_patch_backup\' + $manifest.variant + '_' + $timestamp + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
    foreach ($entry in $filesToCopy) {
        $backup = Join-Path $backupRoot $entry.RelativePath
        Copy-FileLP $entry.Target $backup
        if ((Get-HashLP $backup) -ne $entry.CurrentHash) { throw "Backup verification failed: $backup" }
    }
    $record = [pscustomobject]@{release_name = $manifest.release_name; game_root = $resolvedGameRoot; files = @($filesToCopy.ToArray())}
    [System.IO.File]::WriteAllText((ToLongPath (Join-Path $backupRoot 'install_record.json')), ($record | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($true)))
    $changed = New-Object System.Collections.Generic.List[object]
    try {
        foreach ($entry in $filesToCopy) {
            Replace-Verified $entry.Source $entry.Target $entry.ExpectedHash $entry.CurrentHash
            $changed.Add($entry)
            if ((Get-HashLP $entry.Target) -ne $entry.ExpectedHash) { throw "Installed file hash mismatch: $($entry.Target)" }
            Write-Host "[Patched] $($entry.RelativePath)"
        }
    }
    catch {
        $failure = $_
        foreach ($entry in $changed) {
            try {
                $backup = Join-Path $backupRoot $entry.RelativePath
                Replace-Verified $backup $entry.Target $entry.CurrentHash $entry.ExpectedHash
            }
            catch { Write-Warning "Rollback failed for $($entry.Target): $_" }
        }
        throw "Patch interrupted. Backup: $backupRoot. Error: $failure"
    }
    Write-Host "Install completed ($($filesToCopy.Count) file(s))."
    Write-Host "Backup: $backupRoot"
}
'''

CHECK = r'''
$root = Resolve-GameRoot -ProvidedRoot $GameRoot
Assert-Build -ResolvedGameRoot $root
$summary = @{ Original = 0; Current = 0; Previous = 0; Unknown = 0 }
foreach ($file in $manifest.files) {
    Assert-SafeEntry $file
    $target = Join-Path $root $file.relative_path
    $hash = if (Test-FileLP $target) { Get-HashLP $target }
    if ($hash -eq $file.patched_sha256) { $summary.Current++ }
    elseif ($hash -eq $file.original_sha256) { $summary.Original++ }
    elseif ($hash -and ($hash -eq $file.previous_sha256 -or $hash -in @($file.compatible_sha256))) { $summary.Previous++ }
    else {
        $summary.Unknown++
        Write-Host "文件缺失或来自其他版本：$($file.relative_path)" -ForegroundColor Yellow
    }
}
Write-Host "游戏版本匹配 Steam Build $($manifest.steam_buildid)。"
Write-Host "已是当前汉化 $($summary.Current)，原版 $($summary.Original)，可升级的旧版 $($summary.Previous)，未知 $($summary.Unknown)。"
Show-PatchUpdate
if ($summary.Unknown) { exit 2 }
'''

RESTORE = r'''
Invoke-Exclusive {
    $backups = @(Get-BackupDirectories $resolvedGameRoot)
    $filesToRestore = New-Object System.Collections.Generic.List[object]
    foreach ($file in $manifest.files) {
        $target = Join-Path $resolvedGameRoot $file.relative_path
        if (-not (Test-FileLP $target)) { throw "Missing target game file: $target" }
        $current = Get-HashLP $target
        if ($current -eq $file.original_sha256) { continue }
        $source = Find-OriginalBackup $file $backups
        if (-not $source) { throw "Missing verified original backup: $target" }
        $filesToRestore.Add([pscustomobject]@{
            RelativePath = $file.relative_path
            Target = $target
            Source = $source
            Original = $file.original_sha256
            Current = $current
        })
    }
    if ($filesToRestore.Count -gt 0) {
        $backup = Join-Path $resolvedGameRoot ('_patch_backup\before_restore_' + [Guid]::NewGuid().ToString('N'))
        foreach ($entry in $filesToRestore) {
            $saved = Join-Path $backup $entry.RelativePath
            Copy-FileLP $entry.Target $saved
            if ((Get-HashLP $saved) -ne $entry.Current) { throw "Backup verification failed: $saved" }
        }
        Write-Host "已保留还原前的文件：$backup"
        $changed = New-Object System.Collections.Generic.List[object]
        try {
            foreach ($entry in $filesToRestore) {
                Replace-Verified $entry.Source $entry.Target $entry.Original $entry.Current
                $changed.Add($entry)
                if ((Get-HashLP $entry.Target) -ne $entry.Original) { throw "Restored file hash mismatch: $($entry.Target)" }
                Write-Host "[Restored] $($entry.Target)"
            }
        }
        catch {
            $failure = $_
            for ($i = $changed.Count - 1; $i -ge 0; $i--) {
                $entry = $changed[$i]
                try {
                    Replace-Verified (Join-Path $backup $entry.RelativePath) $entry.Target $entry.Current $entry.Original
                }
                catch { Write-Warning "还原回滚失败：$($entry.Target)。还原前的文件保存在 $backup。" }
            }
            throw $failure
        }
    }
    Write-Host "Restore completed ($($filesToRestore.Count) file(s) restored)."
}
'''

README = '''Suzerain 4.0.0 简体中文补丁

适用版本为 Steam Windows 4.0.0（Build ID 27088448）。
退出游戏后双击 install.bat。脚本会检测 Steam 游戏目录并检查版本与文件哈希。
双击 check-update.bat 可查看游戏兼容性、补丁文件状态和同版游戏的 GitHub 更新提示。
安装前也会自动提示更新。使用 -Offline 可跳过联网查询。
如有多个游戏副本，可显式指定路径。

    install.bat -GameRoot "D:\\SteamLibrary\\steamapps\\common\\Suzerain"

恢复原文件时，退出游戏并双击 restore.bat，必要时指定同一个 -GameRoot。
备份由安装器创建在游戏目录的 _patch_backup 下。

译文源自社区汉化项目 UCAS-ZTC/Suzerain-zh-CN-Completion 与其基础补丁。
'''


def verify_game(game):
    if not (game / 'Suzerain.exe').is_file():
        raise ValueError(f'No Suzerain.exe in game root: {game}')
    catalog = (game / AA / 'catalog.hash').read_text(encoding='ascii').strip()
    settings = (game / 'Suzerain_Data' / 'boot.config').read_text(encoding='utf-8-sig').splitlines()
    if catalog != CATALOG_HASH or f'build-guid={BUILD_GUID}' not in settings:
        raise ValueError(f'Game root does not match Steam Build {BUILD_ID}: {game}')


def payload_files(root):
    bundle_dir = root / AA_REL
    bundles = sorted(bundle_dir.glob('*.bundle'))
    extras = [relative for relative in EXTRA_PAYLOADS if (root / relative).is_file()]
    if not bundles and not extras:
        raise ValueError(f'Payload root has no supported files: {root}')
    for path in bundles:
        if not re.fullmatch(r'[a-f0-9]{32}\.bundle', path.name):
            raise ValueError(f'Unexpected Steam 4.0.0 bundle name: {path.name}')
        yield path.relative_to(root), path
    for relative in extras:
        yield relative, root / relative


def write_scripts(out):
    prologue = SCRIPT_HEADER + '\n' + (ROOT / 'tools/v4_preflight.ps1').read_text(encoding='utf-8-sig') + '\n'
    notice = (ROOT / 'tools/v4_update_notice.ps1').read_text(encoding='utf-8-sig')
    for name, body in (
        ('check-update', notice + CHECK),
        ('install', notice + INSTALL),
        ('restore', RESTORE),
    ):
        (out / f'{name}.ps1').write_text(prologue + COMMON + body, encoding='utf-8-sig', newline='\r\n')
        (out / f'{name}.bat').write_text(BAT.format(script=name), encoding='ascii', newline='\r\n')


def previous_entries(manifest_path):
    if manifest_path is None:
        return {}
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    expected = {
        'variant': VARIANT, 'steam_appid': APP_ID, 'steam_buildid': BUILD_ID,
        'catalog_hash': CATALOG_HASH, 'build_guid': BUILD_GUID,
    }
    if any(manifest.get(name) != value for name, value in expected.items()):
        raise ValueError('Previous package does not target this game build and patch family')
    result = {}
    for file in manifest['files']:
        relative = Path(file['relative_path'])
        if relative not in EXTRA_PAYLOADS and (relative.parent != Path(AA_REL) or not re.fullmatch(r'[a-f0-9]{32}\.bundle', relative.name)):
            raise ValueError(f'Unexpected previous payload path: {relative}')
        if relative in result or not all(re.fullmatch(r'[A-Fa-f0-9]{64}', file[key]) for key in ('original_sha256', 'patched_sha256')):
            raise ValueError(f'Duplicate or invalid previous manifest entry: {relative}')
        result[relative] = file
    return result


def write_pack(game, roots, stage, readme, previous_manifest=None, revision=4, patch_version=None, *,
               extra_originals=None, compatible_hashes=None):
    previous = previous_entries(previous_manifest)
    payloads = {}
    for root in roots:
        for relative, path in payload_files(root):
            digest = sha256_file(path)
            if relative in payloads and payloads[relative][1] != digest:
                raise ValueError(f'Two payloads patch the same file differently: {relative}')
            payloads[relative] = path, digest
    for relative, file in previous.items():
        if relative not in payloads:
            path = previous_manifest.parent / relative
            digest = sha256_file(path)
            if digest != file['patched_sha256'].upper():
                raise ValueError(f'Previous payload hash mismatch: {path}')
            payloads[relative] = path, digest

    files = {}
    for relative, (path, patched_hash) in payloads.items():
        current_hash = sha256_file((extra_originals or {}).get(relative, game / relative))
        if Path('GameAssembly.dll') in payloads and relative in NATIVE_ORIGINALS:
            if current_hash != NATIVE_ORIGINALS[relative]:
                raise ValueError(f'Native source changed or does not match the original: {relative}')
        prior = previous.get(relative)
        original_hash = prior['original_sha256'].upper() if prior else current_hash
        previous_hash = prior['patched_sha256'].upper() if prior else original_hash
        if current_hash not in (original_hash, previous_hash):
            raise ValueError(f'Unexpected source game file hash: {game / relative}')
        if original_hash == patched_hash == previous_hash:
            continue
        target = stage / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(lp(path), lp(target))
        if sha256_file(target) != patched_hash:
            raise ValueError(f'Payload changed while packaging: {path}')
        files[relative] = {
            'relative_path': str(relative), 'file_name': relative.name, 'size': target.stat().st_size,
            'original_sha256': original_hash, 'patched_sha256': patched_hash,
        }
        if previous_hash != original_hash and previous_hash != patched_hash:
            files[relative]['previous_sha256'] = previous_hash
        compatible = sorted(set((compatible_hashes or {}).get(str(relative), ()))
                            - {original_hash, patched_hash, files[relative].get('previous_sha256')})
        if any(re.fullmatch(r'[0-9A-F]{64}', digest) is None for digest in compatible):
            raise ValueError(f'Invalid compatible patch hash: {relative}')
        if compatible:
            files[relative]['compatible_sha256'] = compatible
    if not files:
        raise ValueError('No changed payload files')
    manifest = {
        'release_name': 'Suzerain 4.0.0 简体中文补丁', 'variant': VARIANT,
        'game_version': '4.0.0', 'patch_revision': revision,
        'built_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'steam_appid': APP_ID, 'steam_buildid': BUILD_ID,
        'catalog_hash': CATALOG_HASH, 'build_guid': BUILD_GUID,
        'support': {'platform': 'Windows Steam', 'game_name': 'Suzerain', 'installdir': 'Suzerain'},
        'files': [files[relative] for relative in sorted(files)],
    }
    if patch_version:
        manifest['patch_version'] = patch_version
    (stage / 'patch_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    write_scripts(stage)
    (stage / 'README.txt').write_text(readme, encoding='utf-8-sig', newline='\r\n')
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True, help='Pristine 4.0.0 Steam game directory')
    parser.add_argument('--payload', type=Path, action='append', required=True, help='Generated payload root, repeatable')
    parser.add_argument('--previous-manifest', type=Path, help='Manifest of the installed earlier release and its payload directory')
    parser.add_argument('--out', type=Path, required=True, help='New package directory')
    parser.add_argument('--revision', type=int, default=4, help='Patch revision used for update notices')
    parser.add_argument('--readme', type=Path, help='README text to append to the installation instructions')
    parser.add_argument('--zip', action='store_true', help='Also create an archive alongside the package directory')
    args = parser.parse_args()
    if not 1 <= args.revision <= 999999:
        parser.error('Revision must be between 1 and 999999')
    out = args.out.resolve()
    archive = Path(str(out) + '.zip')
    if out.exists() or (args.zip and archive.exists()):
        parser.error('Output already exists; choose a new package path')
    verify_game(args.game)
    readme = README
    if args.previous_manifest:
        readme += '\n已安装前一版时可直接运行新版安装器。请保留 _patch_backup 中的原始备份，卸载时会恢复 Steam 原版文件。\n'
    if args.readme is not None:
        readme += '\n' + args.readme.read_text(encoding='utf-8-sig')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.suz-pack-', dir=out.parent) as temporary:
        stage = Path(temporary) / out.name
        count = write_pack(args.game, args.payload, stage, readme, args.previous_manifest, args.revision)
        stage.rename(out)
    print(f'Packaged {count} files: {out}')
    if args.zip:
        print(shutil.make_archive(str(out), 'zip', root_dir=out.parent, base_dir=out.name))


if __name__ == '__main__':
    main()
