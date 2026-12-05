"""Package the Windows installer source and translation data."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
MEMBERS = (
    '安装汉化.bat',
    'README.md',
    'NOTICE.md',
    'LICENSE',
    'LICENSE-TRANSLATIONS.txt',
    'build_v4_preview.py',
    'build_native_ui.py',
    'native_literals.json',
    'requirements-native.txt',
    'pack_v4.py',
    'tools/v4_database.py',
    'tools/v4_install.ps1',
    'tools/v4_preflight.ps1',
    'tools/v4_update_notice.ps1',
    'data/tm/v4_neutral_lens_preview.json',
    'docs/V4_PREVIEW.md',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New source zip path')
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Output already exists.')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.out, 'x', ZIP_DEFLATED, compresslevel=9) as archive:
        for member in MEMBERS:
            archive.write(ROOT / member, member)
    print(f'{len(MEMBERS)} source and documentation files: {args.out}')


if __name__ == '__main__':
    main()
