"""Build the source preview's Neutral Lens database and installer from a clean Steam copy."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from pack_v4 import README, ROOT, verify_game, write_pack
from tools.v4_database import AA_REL, DATABASE, game_assets_from, safe_pair, save_bundle, sha256_file


TRANSLATIONS = ROOT / 'data' / 'tm' / 'v4_neutral_lens_preview.json'
PATCH_VERSION = '0.5.7'
PATCH_REVISION = 12


def build_database(game, output, plan=None):
    bundle = game / AA_REL / DATABASE
    if plan is None:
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


def build_scene(source, output, plan):
    if sha256_file(source).lower() != plan['base_sha256']:
        raise ValueError(f'Scene differs from the supported original: {source.name}')
    env, _ = game_assets_from(source)
    by_object = {}
    for asset, path_id, field, expected, translated in plan['fields']:
        fields = by_object.setdefault((asset, path_id), {})
        if field in fields or field not in ('m_text', 'locaId'):
            raise ValueError(f'Unexpected scene field: {source.name}:{path_id}:{field}')
        fields[field] = expected, translated
    changes = {}
    for obj in env.objects:
        key = (obj.assets_file.name, obj.path_id)
        if key not in by_object:
            continue
        if obj.type.name != 'MonoBehaviour':
            raise ValueError(f'Unexpected scene object type: {source.name}:{key}')
        tree = obj.read_typetree()
        for field, (expected, translated) in by_object[key].items():
            original = tree[field]
            if hashlib.sha256(original.encode()).hexdigest() != expected or not safe_pair(original, translated):
                raise ValueError(f'Scene text changed: {source.name}:{key}:{field}')
            tree[field] = translated
        obj.save_typetree(tree)
        changes[key] = obj.data
    if changes.keys() != by_object.keys():
        raise ValueError(f'Scene translation targets are missing: {source.name}')
    save_bundle(env, output)
    rebuilt, _ = game_assets_from(output)
    original_keys = {(obj.assets_file.name, obj.path_id) for obj in env.objects}
    if original_keys != {(obj.assets_file.name, obj.path_id) for obj in rebuilt.objects}:
        raise ValueError(f'Object index changed: {source.name}')
    for obj in rebuilt.objects:
        key = (obj.assets_file.name, obj.path_id)
        if key in changes and obj.get_raw_data() != changes[key]:
            raise ValueError(f'Rebuilt scene could not be verified: {source.name}:{key}')
    return len(plan['fields'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True, help='Clean Steam 4.0.0 game directory')
    parser.add_argument('--out', type=Path, required=True, help='New package directory outside the game')
    parser.add_argument('--previous-manifest', type=Path, help='Verified manifest of the installed patch')
    parser.add_argument('--scene-source', type=Path, help='Game directory containing additional scene bundles')
    args = parser.parse_args()
    game, output = args.game.resolve(), args.out.resolve()
    if output.exists() or output.is_relative_to(game):
        parser.error('Choose a new package directory outside the game.')
    verify_game(game)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='.suz-v4-', dir=output.parent) as workspace:
        workspace = Path(workspace)
        payload = workspace / 'payload'
        plan = json.loads(TRANSLATIONS.read_text(encoding='utf-8-sig'))
        count = build_database(game, payload / AA_REL / DATABASE, plan)
        extra_originals = {}
        for bundle, scene in plan.get('scenes', {}).items():
            if re.fullmatch(r'[a-f0-9]{32}\.bundle', bundle) is None or bundle == DATABASE:
                raise ValueError(f'Invalid scene bundle name: {bundle}')
            relative = Path(AA_REL) / bundle
            source = game / relative
            if not source.is_file() and args.scene_source:
                source = args.scene_source / relative
                extra_originals[relative] = source
            count += build_scene(source, payload / relative, scene)
        native = workspace / 'native'
        subprocess.run([sys.executable, '-I', str(ROOT / 'build_native_ui.py'),
                        '--game', str(game), '--out', str(native)], check=True)
        package = workspace / 'package'
        write_pack(game, [payload, native], package, README + '\n此版本包含剧情、资料与原生界面汉化。\n',
                   previous_manifest=args.previous_manifest, revision=PATCH_REVISION, patch_version=PATCH_VERSION,
                   extra_originals=extra_originals)
        package.rename(output)
    print(f'Verified {count:,} translated fields. Package: {output}')


if __name__ == '__main__':
    main()
