"""Migrate the 3.1 translation onto pristine Steam 4.0.0 JSON assets."""

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
from lib_su import AA_REL, CJK, load_env, save_bundle
from su_scope import TRANSLATE, is_translatable_leaf, needs_translation

CATALOG = '6bf99a48f18ebefcfe2ea13a75f4abf1'
GUID = 'db07cd19e6854c70807c604bb236de95'
DATABASE = '6a3ab0140c3b400647df52886c717f4a.bundle'
PROTECTED = re.compile(r'<[^<>\n]+>|\{[^{}\n]+\}|\[[^\[\]\n]{1,130}\]|%\d*\$?[sdf]|\\[nrt]')
DISPLAY_BRACKETS = {'[资源更宽裕]': '[Easier Resources]', '[资源更紧张]': '[Harder Resources]'}
STAT_LABELS = {
    'TV Budget per turn': '电视节目经费/回合',
    'TV Budget': '电视节目经费',
    'Personal Wealth': '个人财富',
    'Stress': '压力',
}
STAT_CHANGE_ITEM = r'[+-]\d+ (?:' + '|'.join(map(re.escape, STAT_LABELS)) + ')'
STAT_CHANGE = re.compile(rf'\[{STAT_CHANGE_ITEM}(?:, {STAT_CHANGE_ITEM})*\]')
PUNCTUATION = str.maketrans('‘’“”\u00a0', '\'\'"" ')
DIALOGUE_KEYS = {'Text': ('en', 'Dialogue Text'), 'MenuText': ('Menu Text en', 'Menu Text')}
RENAMED = {
    'CodexEntry': 'CodexEntries', 'Policy': 'Policies', 'JournalEntry': 'JournalEntries',
    'StoryPackDetails': 'StoryPack', 'TokenStatusEffect': 'TokenStatusEffects',
    'MapToken': 'MapTokens', 'Decision': 'Decisions', 'Report': 'Reports',
    'Conversation': 'Conversations', 'Bill': 'Bills', '_GameFlow': 'GameFlow',
}
DISPLAY = {
    'Character': {'CharacterName', 'CharacterTitle'},
    'StoryPack': {'Title', 'Value', 'QuoteText', 'QuoteAuthor', 'LeaderName', 'LeaderTitle',
                  'CountryName', 'StoryPackTitle', 'LeaderDescription'},
    'CodexCategory': {'Title'}, 'CodexTopic': {'Title'}, 'NewsCategory': {'Title'},
    'Decree': {'Title', 'Description'}, 'Bills': {'Title', 'Description'},
    'Situation': {'Title', 'Description'}, 'Narration': {'Title', 'Subtitle'},
    'Tooltip': {'Title', 'Description', 'Text'}, 'TimelineElement': {'Title', 'Description'},
    'MultipleChoicePage': {'Title', 'Description'}, 'MultipleChoiceOption': {'Title', 'Description'},
    'CarouselChoicePage': {'Title', 'Description'}, 'CarouselChoiceOption': {'Title', 'Description'},
    'CharacterCustomizationOption': {'Title', 'Description'},
    'CharacterCustomizationType': {'Title', 'Description'},
    'CharacterCustomizationPanel': {'Title', 'Description'},
    'TokenStatusEffects': {'Title', 'Description'}, 'ReminderPanel': {'Title', 'Subtitle'},
    'TutorialPage': {'Title', 'Description', 'Text'}, 'TutorialPanel': {'Title', 'Description'},
    'HUDStat': {'Title', 'Description'}, 'HUDTextStat': {'Title', 'Description'},
    'HUDPortraitStat': {'Title'}, '_StoryPacks': {'DisplayName'},
    'HUDPeriodicStatModifier': {'Title', 'Description'}, 'CompassTitle': {'Title', 'MainTitle', 'Description'},
    'SummarySegment': {'Title', 'Description', 'Text'}, 'AssignmentEntry': {'Title', 'Description'},
    'AssignmentPanel': {'Title', 'Description', 'StatText'}, 'Faction': {'Title', 'Description'},
    'GraphPanel': {'Title', 'Description'},
}


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).translate(PUNCTUATION).split())


def safe_pair(source, target, *, structured=False):
    source_markup = PROTECTED.findall(source)
    target_markup = PROTECTED.findall(target)
    if target == source or not CJK.search(target) or len(source_markup) != len(target_markup):
        return False
    for source_token, target_token in zip(source_markup, target_markup, strict=True):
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


def translate_stat_change(token):
    for english, chinese in STAT_LABELS.items():
        token = token.replace(english, chinese)
    return token.replace(', ', '，')


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def manual_translations():
    combined = {}
    for path in sorted((ROOT / 'data' / 'tm').glob('v4_manual*.json')):
        for en, zh in load(path).items():
            if en in combined and combined[en] != zh:
                raise ValueError(f'Conflicting manual translations for {en!r} in {path.name}')
            combined[en] = zh
    return combined


def leaves(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from leaves(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from leaves(child, path + (index,))
    elif isinstance(value, str):
        yield path, value


def old_monobehaviour(root, prefix):
    (path,) = (root / AA_REL).glob(prefix + '*.bundle')
    (obj,) = (obj for obj in load_env(path).objects if obj.type.name == 'MonoBehaviour')
    return obj.read_typetree()


def fields(item):
    return {field['title']: field['value'] for field in item['fields']}


def asset_items(tree):
    return (item for item in tree.get('items', ()) if isinstance(item, dict))


def entity_key(name):
    key = name.removesuffix('Data')
    return RENAMED.get(key, key)


def old_entity_groups(tree):
    for key, value in tree.items():
        if key.endswith('DataJson'):
            yield key.removesuffix('DataJson'), {
                item.get('Id', item.get('id')): item for item in asset_items(json.loads(value))
            }


def game_assets(game):
    return game_assets_from(game / AA_REL / DATABASE)


class Memory:
    def __init__(self):
        self.context = defaultdict(set)
        self.text = defaultdict(set)

    def add(self, context, en, zh):
        if en and zh and safe_pair(en, zh):
            source = normalized(en)
            self.context[context, source].add(zh)
            self.text[source].add(zh)

    def translate(self, context, en):
        source = normalized(en)
        for matches in (self.context.get((context, source)), self.text.get(source)):
            if matches and len(matches) == 1:
                zh = next(iter(matches))
                if safe_pair(en, zh):
                    return zh
        return None


def conversation_fields(tree):
    for conversation in tree['conversations']:
        for entry in conversation['dialogueEntries']:
            row = fields(entry)
            if row.get('Articy Id'):
                yield (conversation['id'], entry['id']), row


def collect_memory(original, translated):
    memory = Memory()
    prefix = 'database_assets_all_'
    en = dict(conversation_fields(old_monobehaviour(original, prefix)))
    for key_id, zh in conversation_fields(old_monobehaviour(translated, prefix)):
        source = en.get(key_id, {})
        for key, aliases in DIALOGUE_KEYS.items():
            for alias in aliases:
                memory.add((zh['Articy Id'], key), source.get(alias), zh.get(alias))
    prefix = 'defaultlocalgroup_assets_assets_database_entitytextassets'
    groups = dict(old_entity_groups(old_monobehaviour(original, prefix)))
    for group, items in old_entity_groups(old_monobehaviour(translated, prefix)):
        source = groups.get(group, {})
        for entry, zh in items.items():
            en_leaves = dict(leaves(source.get(entry, {})))
            for path, text in leaves(zh):
                memory.add((group, entry, path), en_leaves.get(path), text)
    return memory


def keep_display(name, group, path):
    key = path[-1]
    if name == 'FlowDialogueFragmentData':
        return len(path) == 1 and key in DIALOGUE_KEYS
    return key in DISPLAY.get(group, ()) or is_translatable_leaf(group, path)


def prepare(args):
    memory = collect_memory(args.old_game, args.old_patch)
    print(f'Translation memory: {len(memory.text):,} source strings', flush=True)
    _, assets = game_assets(args.game)
    edits = {}
    jobs = {}
    summary = Counter()
    for name, obj in sorted(assets.items()):
        group = entity_key(name)
        if (name != 'FlowDialogueFragmentData' and group not in DISPLAY
                and group not in TRANSLATE and group != 'MapTokens'):
            continue
        items = asset_items(json.loads(obj.read_typetree()['m_Script']))
        changes = []
        for index, item in enumerate(items):
            if item.get('IsWIP'):
                continue
            if name == '_StoryPacks' and item.get('Store', {}).get('IsHidden') == 'true':
                continue
            entry = item.get('Id') or item.get('id') or item.get('NameInDatabase')
            paths = leaves(item) if name != 'FlowDialogueFragmentData' else (
                ((key,), item[key]) for key in DIALOGUE_KEYS if item.get(key)
            )
            for path, en in paths:
                if not keep_display(name, group, path) or not needs_translation(en):
                    continue
                context = (entry, path[-1]) if name == 'FlowDialogueFragmentData' else (group, entry, path)
                zh = memory.translate(context, en)
                if zh:
                    summary[name, 'reused'] += 1
                else:
                    summary[name, 'pending'] += 1
                    jobs.setdefault(en, name)
                changes.append((index, path, en, zh))
        if changes:
            edits[name] = changes
            print(name, summary[name, 'reused'], summary[name, 'pending'], flush=True)
    args.work.mkdir(parents=True, exist_ok=True)
    dump(args.work / 'edits.json', edits)
    dump(args.work / 'pending.json', jobs)
    print(f'{len(jobs):,} unique strings pending', flush=True)


def apply(args):
    env, assets = game_assets(args.game)
    machine = {}
    for machine_path in sorted(args.work.glob('machine*.json')):
        machine.update(load(machine_path))
    manual = manual_translations()
    report = {}
    for name, changes in load(args.work / 'edits.json').items():
        obj = assets[name]
        tree = obj.read_typetree()
        data = json.loads(tree['m_Script'])
        counts = Counter()
        for index, path, en, reused, *validation_source in changes:
            target = data['items'][index]
            for key in path[:-1]:
                target = target[key]
            if target[path[-1]] != en:
                raise ValueError(f'Original changed at {name}:{index}:{path}')
            output = manual.get(en) or reused or machine.get(en)
            check_text = validation_source[0] if validation_source else en
            if output and safe_pair(check_text, output, structured=name == 'FlowDialogueFragmentData' and path == ['MenuText']):
                target[path[-1]] = output
                counts['manual' if en in manual else 'reviewed' if validation_source else 'reused' if reused else 'machine'] += 1
            else:
                counts['pending'] += 1
        report[name] = dict(counts)
        if sum(counts.values()) > counts['pending']:
            tree['m_Script'] = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
            obj.save_typetree(tree)
    out = args.out / AA_REL / DATABASE
    save_bundle(env, out, packer='lz4')
    _, regenerated = game_assets_from(out)
    if set(regenerated) != set(assets):
        raise ValueError('Rebuilt bundle has a different asset index')
    for name in regenerated:
        original = assets[name]
        expected = original.data if original.data is not None else original.get_raw_data()
        if expected != regenerated[name].get_raw_data():
            raise ValueError(f'Asset failed roundtrip: {name}')
    dump(args.work / 'database-report.json', report)
    print('Database:', dict(sum((Counter(v) for v in report.values()), Counter())), flush=True)


def game_assets_from(path):
    env = load_env(path)
    return env, {obj.peek_name(): obj for obj in env.objects if obj.type.name == 'TextAsset'}


def check_game(game):
    data = game / 'Suzerain_Data'
    if ((data / 'StreamingAssets' / 'aa' / 'catalog.hash').read_text().strip() != CATALOG
            or f'build-guid={GUID}' not in (data / 'boot.config').read_text().splitlines()):
        raise ValueError('Expected pristine Steam Windows build 27088448')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=('prepare', 'apply'))
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--old-game', type=Path)
    parser.add_argument('--old-patch', type=Path)
    parser.add_argument('--work', type=Path, default=ROOT / '_work' / 'v4')
    parser.add_argument('--out', type=Path, default=ROOT / 'out' / 'Suzerain_CN_4.0.0')
    args = parser.parse_args()
    check_game(args.game)
    if args.step == 'prepare':
        if args.old_game is None or args.old_patch is None:
            parser.error('prepare requires --old-game and --old-patch')
        prepare(args)
    else:
        apply(args)


if __name__ == '__main__':
    main()
