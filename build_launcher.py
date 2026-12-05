"""Generate the standalone Windows install, update and restore menu."""

import argparse
import json
from pathlib import Path

from pack_v4 import COMMON, RESTORE, ROOT


CMD = r'''@echo off
setlocal
set "SUZERAIN_LAUNCHER=%~f0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$file=[IO.File]::ReadAllText($env:SUZERAIN_LAUNCHER); $parts=$file -split '(?m)^# BEGIN POWERSHELL\r?$',2; if ($parts.Count -ne 2) { exit 1 }; & ([ScriptBlock]::Create($parts[1]))"
set "RESULT=%ERRORLEVEL%"
if "%RESULT%"=="3" exit /b 0
pause
exit /b %RESULT%
# BEGIN POWERSHELL
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    preflight = (ROOT / 'tools/v4_preflight.ps1').read_text(encoding='utf-8-sig')
    launcher = (ROOT / 'tools/v4_launcher.ps1').read_text(encoding='utf-8-sig')
    legacy = json.loads((ROOT / 'data/v050_manifest.json').read_text(encoding='utf-8'))
    manifest = json.dumps(legacy, ensure_ascii=True, separators=(',', ':'))
    script = f"$legacy = '{manifest}' | ConvertFrom-Json\n"
    script += preflight + '\n' + COMMON + '\n'
    script += 'function Restore-LegacyPatch {\n' + RESTORE + '\n}\n'
    script += launcher + "\ntry { Invoke-Launcher } catch { Write-Host ('操作失败：' + $_.Exception.Message) -ForegroundColor Red; exit 1 }\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8', newline='\r\n') as stream:
        stream.write(CMD + script)


if __name__ == '__main__':
    main()
