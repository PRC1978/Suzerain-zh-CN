"""Read and validate the Steam 4.0 translation database."""

import hashlib
import os
import re


AA_REL = r'Suzerain_Data\StreamingAssets\aa\StandaloneWindows64'
DATABASE = '6a3ab0140c3b400647df52886c717f4a.bundle'
CJK = re.compile(r'[\u4e00-\u9fff]')
PROTECTED = re.compile(r'<[^<>\n]+>|\{[^{}\n]+\}|\[[^\[\]\n]{1,130}\]|%\d*\$?[sdf]|\\[nrt]')
DISPLAY_BRACKETS = {
    '[资源更宽裕]': '[Easier Resources]',
    '[资源更紧张]': '[Harder Resources]',
    '[若已扩充边防部队，则无需花费]': '[No Cost if Expanded Border Guards]',
    '[展示烟盒。]': '[Show the pack of cigarettes.]',
    '[展示沙丁鱼罐头。]': '[Show the tin of sardines.]',
    '[展示烟盒]': '[Show the pack of cigarettes]',
    '[展示内罗辛药瓶]': '[Show the bottle of Nerocyne]',
    '[展示沙丁鱼罐头]': '[Show the tin of sardines]',
    '[展示糖果盒]': '[Show the box of confections]',
    '[开玩笑]': '[Kidding]',
    '[脱稿]': '[Off-Script]',
    '[展示照片。]': '[Show the photograph.]',
    '[不提停职一事]': "[Don't Reveal Suspension]",
    '[请她搬来同住]': '[Ask her to move in]',
    '[把水递给她。]': '[Pass her the water.]',
    '[收视率下降]': '[Ratings down]',
    '[收视率上升]': '[Ratings up]',
    '[完全跳过这个话题。]': '[Skip the topic entirely.]',
    '[分手]': '[Breakup]',
    '[透露工作条件]': '[Reveal Working Conditions]',
    '[不透露工作条件]': "[Don't Reveal Working Conditions]",
    '[把香水送给雷娜塔]': '[Give Renata perfume]',
    '[坐回去。]': '[Sit back down.]',
}
STAT_LABELS = {
    'TV Budget per turn': '电视节目经费/回合',
    'TV Budget': '电视节目经费',
    'Personal Wealth': '个人财富',
    'Stress': '压力',
}
STAT_CHANGE_ITEM = r'[+-]\d+ (?:' + '|'.join(map(re.escape, STAT_LABELS)) + ')'
STAT_CHANGE = re.compile(rf'\[{STAT_CHANGE_ITEM}(?:, {STAT_CHANGE_ITEM})*\]')


def translate_stat_change(token):
    for english, chinese in STAT_LABELS.items():
        token = token.replace(english, chinese)
    return token.replace(', ', '，')


def safe_pair(source, target, *, structured=False):
    source_markup = PROTECTED.findall(source)
    target_markup = PROTECTED.findall(target)
    if target == source or not CJK.search(target) or len(source_markup) != len(target_markup):
        return False
    for source_token, target_token in zip(source_markup, target_markup, strict=True):
        if source_token == '[Off-script]' and target_token == '[脱稿]':
            continue
        if DISPLAY_BRACKETS.get(target_token, target_token) != DISPLAY_BRACKETS.get(source_token, source_token) and (
                not STAT_CHANGE.fullmatch(source_token)
                or translate_stat_change(source_token) != target_token):
            return False
    if structured and '|' in source:
        original_fields = source.split('|')
        translated_fields = target.split('|')
        if len(original_fields) != len(translated_fields):
            return False
        for original, translated in zip(original_fields, translated_fields, strict=True):
            if (not original.strip() or original.strip().isascii() and original.strip().isdigit()) and original != translated:
                return False
    return True


def lp(path):
    path = os.path.abspath(path)
    if path.startswith('\\\\?\\'):
        return path
    if path.startswith('\\\\'):
        return '\\\\?\\UNC\\' + path[2:]
    return '\\\\?\\' + path


def sha256_file(path):
    result = hashlib.sha256()
    with open(lp(path), 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest().upper()


def game_assets_from(path):
    import UnityPy

    with open(lp(path), 'rb') as handle:
        env = UnityPy.load(handle.read())
    assets = {obj.peek_name(): obj for obj in env.objects if obj.type.name == 'TextAsset'}
    return env, assets


def save_bundle(env, path, packer='lz4'):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(lp(path), 'wb') as handle:
        handle.write(env.file.save(packer=packer))
