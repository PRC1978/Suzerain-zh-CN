"""Build the source preview's Neutral Lens database and installer from a clean Steam copy."""

import argparse
import base64
import hashlib
import io
import json
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

from pack_v4 import README, ROOT, verify_game, write_pack
from tools.v4_database import AA_REL, DATABASE, game_assets_from, safe_pair, save_bundle, sha256_file


TRANSLATIONS = ROOT / 'data' / 'tm' / 'v4_neutral_lens_preview.json'
PATCH_VERSION = '0.5.10'
PATCH_REVISION = 15
REPORT_HEADERS = {
    'c215fb8b197dc75c1945f9903f831585.bundle': (
        'E8860152F41D24999E7C740CF0B179A6A1B9F86639663480BA4DBFF30BDAEC0A',
        {'logo_archived_TNL': -4882446388991209123},
    ),
    'f8b1f95c54a9b060ae4930e5a711b60e.bundle': (
        'E2CCAF92ADF7E35A89C6FD4B84389D09F7DED807B77BD84E81C52E800CA1A4DF',
        {'logo_confidential': -1542697422381668484, 'logo_confidential_TNL': -6298338654112099760},
    ),
}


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


def replace_texture_stream(env, stream, original, data):
    from UnityPy.streams.EndianBinaryReader import EndianBinaryReader_Memoryview

    name = stream.path.rsplit('/', 1)[-1]
    old_reader = env.file.files[name]
    raw = old_reader.bytes
    offset = stream.offset
    if len(data) != stream.size or raw[offset:offset + stream.size] != original:
        raise ValueError(f'Texture stream changed: {name}:{offset}')
    new_reader = EndianBinaryReader_Memoryview(raw[:offset] + data + raw[offset + stream.size:])
    for attribute in ('flags', 'name', 'path'):
        if hasattr(old_reader, attribute):
            setattr(new_reader, attribute, getattr(old_reader, attribute))
    env.file.files[name] = new_reader


def build_report_headers(source, output, textures, images):
    from PIL import Image
    from UnityPy.export.Texture2DConverter import image_to_texture2d

    env, _ = game_assets_from(source)
    objects = {obj.path_id: obj for obj in env.objects if obj.type.name == 'Texture2D'}
    encoded_by_id = {}
    for name, path_id in textures.items():
        obj = objects[path_id]
        texture = obj.read()
        png = base64.b64decode(images[name], validate=True)
        with Image.open(io.BytesIO(png), formats=('PNG',)) as image:
            if texture.m_Name != name or image.size != (texture.m_Width, texture.m_Height):
                raise ValueError(f'Report header name or dimensions differ: {name}')
            data, texture_format = image_to_texture2d(
                image, texture.m_TextureFormat, obj.platform, texture.m_PlatformBlob)
        if texture_format != texture.m_TextureFormat or texture.m_MipCount != 1:
            raise ValueError(f'Report header format differs: {name}')
        replace_texture_stream(env, texture.m_StreamData, bytes(texture.get_image_data()), data)
        encoded_by_id[path_id] = data

    save_bundle(env, output, packer='original')
    rebuilt, _ = game_assets_from(output)
    verified = {
        obj.path_id: bytes(obj.read().get_image_data())
        for obj in rebuilt.objects
        if obj.type.name == 'Texture2D' and obj.path_id in encoded_by_id
    }
    if verified != encoded_by_id:
        raise ValueError(f'Rebuilt report headers differ: {source.name}')


def build_map(source, output, plan):
    from texture2ddecoder import unpack_unity_crunch
    from UnityPy.enums import TextureFormat

    if sha256_file(source) != plan['base_sha256']:
        raise ValueError(f'Map bundle differs from the supported original: {source.name}')
    env, _ = game_assets_from(source)
    (obj,) = (obj for obj in env.objects
              if obj.path_id == plan['path_id'] and obj.type.name == 'Texture2D')
    texture = obj.read()
    plain_format = TextureFormat(plan['format'])
    block_size = {TextureFormat.DXT1: 8, TextureFormat.DXT5: 16}[plain_format]
    original_format = texture.m_TextureFormat
    if texture.m_Name != plan['name'] or original_format not in (
            plain_format, TextureFormat.DXT5Crunched):
        raise ValueError(f'Map texture identity changed: {source.name}')
    original = bytes(texture.get_image_data())
    decoded = unpack_unity_crunch(original) if original_format != plain_format else original
    data = bytearray(decoded)
    delta = zlib.decompress(base64.b64decode(plan['delta'], validate=True))
    cursor = previous_end = 0
    while cursor < len(delta):
        first_block, block_count = struct.unpack_from('<II', delta, cursor)
        start = first_block * block_size
        length = block_count * block_size
        end = start + length
        cursor += 8
        if not length or start < previous_end or end > len(data) or cursor + length > len(delta):
            raise ValueError(f'Map overlay contains an invalid block range: {source.name}')
        difference = delta[cursor:cursor + length]
        data[start:end] = bytes(before ^ change for before, change in zip(data[start:end], difference))
        previous_end = end
        cursor += length

    stream = texture.m_StreamData
    if original_format == plain_format and stream.path and stream.size == len(data):
        replace_texture_stream(env, stream, original, data)
    else:
        texture.image_data = bytes(data)
        texture.m_CompleteImageSize = len(data)
        texture.m_TextureFormat = plain_format
        stream.path, stream.offset, stream.size = '', 0, 0
        texture.save()

    save_bundle(env, output, packer='original')
    if sha256_file(output) != plan['patched_sha256']:
        raise ValueError(f'Rebuilt map differs from the verified translation: {source.name}')


def texture_original(relative, game, game_source, expected):
    staged = game / relative
    if staged.is_file():
        return staged
    if game_source:
        installed = game_source / relative
        if installed.is_file() and sha256_file(installed) == expected:
            return installed
        for backup in sorted((game_source / '_patch_backup').glob('zh-cn-v4_*'), reverse=True):
            candidate = backup / relative
            if candidate.is_file() and sha256_file(candidate) == expected:
                return candidate
    raise ValueError(f'Original texture bundle not found: {relative.name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True, help='Clean Steam 4.0.0 game directory')
    parser.add_argument('--out', type=Path, required=True, help='New package directory outside the game')
    parser.add_argument('--previous-manifest', type=Path, help='Verified manifest of the installed patch')
    parser.add_argument('--scene-source', type=Path, help='Installed game directory for additional scene and texture bundles')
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
        scenes = plan.get('scenes', {})
        maps = plan['map_overlays']
        total = 3 + len(scenes) + len(maps) + len(REPORT_HEADERS)
        completed = 0

        def progress(label):
            filled = 20 * completed // total
            bar = '#' * filled + '-' * (20 - filled)
            print(f'[{bar}] {completed}/{total}  {label}', flush=True)

        progress('正在构建并校验剧情和简报数据库')
        count = build_database(game, payload / AA_REL / DATABASE, plan)
        completed += 1
        extra_originals = {}
        for index, (bundle, scene) in enumerate(scenes.items(), 1):
            progress(f'正在处理界面场景 {index}/{len(scenes)}')
            if re.fullmatch(r'[a-f0-9]{32}\.bundle', bundle) is None or bundle == DATABASE:
                raise ValueError(f'Invalid scene bundle name: {bundle}')
            relative = Path(AA_REL) / bundle
            source = game / relative
            if not source.is_file() and args.scene_source:
                source = args.scene_source / relative
                extra_originals[relative] = source
            count += build_scene(source, payload / relative, scene)
            completed += 1
        for index, (bundle, overlay) in enumerate(maps.items(), 1):
            if index == 1 or (index - 1) % 5 == 0 or index == len(maps):
                progress(f'正在处理地图 {index}/{len(maps)}')
            if re.fullmatch(r'[a-f0-9]{32}\.bundle', bundle) is None or bundle in scenes or bundle == DATABASE:
                raise ValueError(f'Invalid map bundle name: {bundle}')
            relative = Path(AA_REL) / bundle
            source = texture_original(relative, game, args.scene_source, overlay['base_sha256'])
            extra_originals[relative] = source
            build_map(source, payload / relative, overlay)
            completed += 1
        progress('正在处理并校验简报页眉印章')
        for bundle, (expected, textures) in REPORT_HEADERS.items():
            relative = Path(AA_REL) / bundle
            source = texture_original(relative, game, args.scene_source, expected)
            if sha256_file(source) != expected:
                raise ValueError(f'Report header bundle differs from the supported original: {source.name}')
            extra_originals[relative] = source
            build_report_headers(source, payload / relative, textures, plan['report_headers'])
            completed += 1
        progress('正在构建并校验游戏界面汉化')
        native = workspace / 'native'
        subprocess.run([sys.executable, '-I', str(ROOT / 'build_native_ui.py'),
                        '--game', str(game), '--out', str(native)], check=True)
        completed += 1
        progress('正在打包并核对文件')
        package = workspace / 'package'
        write_pack(game, [payload, native], package, README + '\n此版本包含剧情、资料与原生界面汉化。\n',
                   previous_manifest=args.previous_manifest, revision=PATCH_REVISION, patch_version=PATCH_VERSION,
                   extra_originals=extra_originals, compatible_hashes=plan.get('upgrade_compatible_hashes'))
        package.rename(output)
        completed += 1
        progress('补丁构建完成')
    print(f'Verified {count:,} translated fields, {len(maps)} map bundles, and 3 report headers. Package: {output}')


if __name__ == '__main__':
    main()
