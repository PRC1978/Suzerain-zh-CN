"""Build the source preview's Neutral Lens database and installer from a clean Steam copy."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from pack_v4 import README, ROOT, verify_game, write_pack
from tools.v4_database import AA_REL, DATABASE, game_assets_from, safe_pair, save_bundle, sha256_file


TRANSLATIONS = ROOT / 'data' / 'tm' / 'v4_neutral_lens_preview.json'
PATCH_VERSION = '0.5.5'
PATCH_REVISION = 10


def build_database(game, output):
    bundle = game / AA_REL / DATABASE
    plan = json.loads(TRANSLATIONS.read_text(encoding='utf-8-sig'))
    if sha256_file(bundle).lower() != plan['base_sha256']:
        raise ValueError('The game database differs from the supported original Steam database.')

    env, sources = game_assets_from(bundle)
    applied = 0
    codex_aliases = plan.get('codex_keyword_aliases', [])
    if codex_aliases and 'CodexEntryData' not in plan['assets']:
        raise ValueError('Codex keyword aliases require a CodexEntryData translation plan.')
    for name, changes in plan['assets'].items():
        obj = sources[name]
        tree = obj.read_typetree()
        data = json.loads(tree['m_Script'])
        for index, path, expected, translated in changes:
            entry = data['items'][index]
            for key in path[:-1]:
                entry = entry[key]
            key = path[-1]
            source = entry[key]
            if (hashlib.sha256(source.encode('utf-8')).hexdigest() != expected
                    or not safe_pair(source, translated, structured=path == ['MenuText'])):
                raise ValueError(f'Translation failed source or format validation at {name}:{index}:{path}')
            entry[key] = translated
            applied += 1
        if name == 'CodexEntryData':
            for index, expected_id, aliases in codex_aliases:
                entry = data['items'][index]
                if entry['Id'] != expected_id:
                    raise ValueError(f'Codex keyword target changed at row {index}.')
                keywords = entry['CodexEntryProperties']['Keywords']
                for alias in aliases:
                    if alias not in keywords:
                        keywords.append(alias)
        tree['m_Script'] = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
        obj.save_typetree(tree)

    save_bundle(env, output, packer='lz4')
    _, rebuilt = game_assets_from(output)
    if rebuilt.keys() != sources.keys():
        raise ValueError('Rebuilt database index differs from the source.')
    for name, obj in sources.items():
        serialized = obj.data if obj.data is not None else obj.get_raw_data()
        if serialized != rebuilt[name].get_raw_data():
            raise ValueError(f'Rebuilt data could not be verified at {name}.')
    return applied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True, help='Clean Steam 4.0.0 game directory')
    parser.add_argument('--out', type=Path, required=True, help='New package directory outside the game')
    parser.add_argument('--previous-manifest', type=Path, help='Verified manifest of the installed patch')
    args = parser.parse_args()
    game, output = args.game.resolve(), args.out.resolve()
    if output.exists() or output.is_relative_to(game):
        parser.error('Choose a new package directory outside the game.')
    verify_game(game)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='.suz-v4-', dir=output.parent) as workspace:
        workspace = Path(workspace)
        payload = workspace / 'payload'
        count = build_database(game, payload / AA_REL / DATABASE)
        native = workspace / 'native'
        subprocess.run([sys.executable, '-I', str(ROOT / 'build_native_ui.py'),
                        '--game', str(game), '--out', str(native)], check=True)
        package = workspace / 'package'
        write_pack(game, [payload, native], package, README + '\n此版本包含剧情、资料与原生界面汉化。\n',
                   previous_manifest=args.previous_manifest, revision=PATCH_REVISION, patch_version=PATCH_VERSION)
        package.rename(output)
    print(f'Verified {count:,} translated fields. Package: {output}')


if __name__ == '__main__':
    main()
