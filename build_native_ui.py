"""Build the tested QA4 native subsystems from a pristine Steam 4.0.0 copy."""

import argparse
import collections
import hashlib
import json
import re
import struct
from pathlib import Path

import pefile


ASSEMBLY = Path('GameAssembly.dll')
METADATA = Path('Suzerain_Data', 'il2cpp_data', 'Metadata', 'global-metadata.dat')
SOURCE_METADATA_SHA256 = 'fb89304ed9d19cc9cea60f9487aa5228cb53837964e0bb81d8051382be506722'
OUTPUT_ASSEMBLY_SHA256 = 'aa0878f4e67c97410af497b68b443a1727e4aa88589946e6df8bacbbcc006f07'
OUTPUT_METADATA_SHA256 = '6b8f4f68273f393b61eeaff47477dd8c264e4b84418c626ad06f60b7991d56a9'



# Existing metadata reader from tools/meta_lib.py, with game-path helpers omitted.


SANITY = 0xFAB11BAF


VERSION = 39


N_TRIPLETS = 31


class Meta:
    def __init__(self, b):
        self.b = b
        san, ver = struct.unpack_from("<II", b, 0)
        if san != SANITY or ver != VERSION:
            raise ValueError(f"unexpected metadata header: sanity {san:#x} version {ver}")
        words = struct.unpack_from("<%dI" % (2 + 3 * N_TRIPLETS), b, 0)
        self.trip = [tuple(words[2 + 3 * k: 5 + 3 * k]) for k in range(N_TRIPLETS)]
        self.hdr_size = 4 * (2 + 3 * N_TRIPLETS)
        (o0, s0, c0), (o1, s1, c1) = self.trip[0], self.trip[1]
        assert o0 == self.hdr_size, (o0, self.hdr_size)
        assert o0 + s0 == o1, "literal offset table must be followed directly by the data blob"
        assert s0 == 4 * c0 and c0 == c1 + 1, (s0, c0, c1)
        self.off_tab, self.n_lit = o0, c1
        self.data_off, self.data_size = o1, s1
        self.offs = struct.unpack_from("<%dI" % c0, b, o0)
        assert self.offs[0] == 0 and self.offs[-1] == s1, (self.offs[0], self.offs[-1], s1)
        assert all(a <= b_ for a, b_ in zip(self.offs, self.offs[1:])), "offsets not monotonic"
        self._lits = None

    def raw(self, i):
        return self.b[self.data_off + self.offs[i]: self.data_off + self.offs[i + 1]]

    @property
    def lits(self):
        """all literals as bytes"""
        if self._lits is None:
            self._lits = [self.raw(i) for i in range(self.n_lit)]
        return self._lits

    def text(self, i):
        return self.raw(i).decode("utf-8", "replace")


PH = re.compile(r"\{\d+\}")


TAG = re.compile(r"<[^<>]*>")


CJKRX = re.compile(r"[\u4e00-\u9fff]")


def check_pair(en, zh):
    """problems with a (english, chinese) pair; [] when the Chinese keeps every placeholder / tag / line break"""
    p = []
    if collections.Counter(PH.findall(en)) != collections.Counter(PH.findall(zh)):
        p.append("placeholders differ")
    if collections.Counter(TAG.findall(en)) != collections.Counter(TAG.findall(zh)):
        p.append("rich-text tags differ")
    for ch, nm in (("\r", "CR"), ("\n", "LF")):
        if en.count(ch) != zh.count(ch):
            p.append(f"{nm} count differs")
    if en.startswith(("\r", "\n")) != zh.startswith(("\r", "\n")):
        p.append("leading line break differs")
    if en.endswith(("\r", "\n")) != zh.endswith(("\r", "\n")):
        p.append("trailing line break differs")
    if CJKRX.search(en):
        p.append("english side contains CJK")
    if not CJKRX.search(zh):
        p.append("chinese side has no CJK character")
    if en == zh:
        p.append("unchanged")
    return p


# Existing native UI routines, scoped to display characters and labels.


SOURCE_SHA256 = '4745fa0065ed963145cf2d5c6993adae22b955638f8729c96acc125beb249139'


CATEGORY_CALL = 0x5B7E0C


NO_CALL = 0x5AE818


YES_CALL = 0x5AE83E


ENUM_LOCALIZE = 0xDE95C0


STRING_LOCALIZE = 0x59AC80


STRING_NEW_UTF16 = 0x4FE2E0


CATEGORIES = ('背景', '服装', '发型', '胡须', '配饰')


def relative(next_rva, target):
    return struct.pack('<i', target - next_rva)


def text_loader(rva, labels_rva, length):
    # Load il2cpp_string_new_utf16(label, length) arguments and tail-call it.
    return (b'\x48\x8d\x0d' + relative(rva + 7, labels_rva)
            + b'\xba' + struct.pack('<I', length)
            + b'\xe9' + relative(rva + 17, STRING_NEW_UTF16))


def build_labels(start):
    enum_stub = start
    no_stub = enum_stub + 30
    yes_stub = no_stub + 17
    labels = yes_stub + 17
    # ECX contains the original enum. Use the original generic function for
    # values outside 0–4, preserving its ECX and RDX arguments.
    category_code = (
        b'\x83\xf9\x04'  # cmp ecx, 4
        + b'\x0f\x87' + relative(enum_stub + 9, ENUM_LOCALIZE)  # ja original
        + b'\x48\x8d\x05' + relative(enum_stub + 16, labels)  # lea rax, [rip + labels]
        + b'\x48\x8d\x0c\x88'  # lea rcx, [rax + rcx*4]
        + b'\xba\x02\x00\x00\x00'  # mov edx, 2
        + b'\xe9' + relative(enum_stub + 30, STRING_NEW_UTF16)
    )
    assert len(category_code) == no_stub - enum_stub
    no_code = text_loader(no_stub, labels + 20, 1)
    yes_code = text_loader(yes_stub, labels + 22, 1)
    return (category_code + no_code + yes_code + (''.join(CATEGORIES) + '否是').encode('utf-16-le'),
            {CATEGORY_CALL: (ENUM_LOCALIZE, enum_stub),
             NO_CALL: (STRING_LOCALIZE, no_stub), YES_CALL: (STRING_LOCALIZE, yes_stub)})


def customize_assembly(original):
    if hashlib.sha256(original).hexdigest() != SOURCE_SHA256:
        raise ValueError('GameAssembly.dll does not match the supported Steam 4.0 build')
    pe = pefile.PE(data=original, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT']])
    exports = {symbol.name: symbol.address for symbol in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert exports[b'il2cpp_string_new_utf16'] == STRING_NEW_UTF16
    section = pe.sections[0]
    assert section.Name.rstrip(b'\0') == b'.text'
    start = section.VirtualAddress + section.Misc_VirtualSize
    offset = section.PointerToRawData + section.Misc_VirtualSize
    payload, calls = build_labels(start)
    assert section.Misc_VirtualSize + len(payload) <= section.SizeOfRawData
    assert offset + len(payload) <= len(original) and not any(original[offset:offset + len(payload)])

    patched = bytearray(original)
    virtual_size_offset = section.get_field_absolute_offset('Misc_VirtualSize')
    struct.pack_into('<I', patched, virtual_size_offset, section.Misc_VirtualSize + len(payload))
    patched[offset:offset + len(payload)] = payload
    for call, (old_target, new_target) in calls.items():
        position = pe.get_offset_from_rva(call)
        assert original[position:position + 5] == b'\xe8' + relative(call + 5, old_target)
        patched[position + 1:position + 5] = relative(call + 5, new_target)

    reopened = pefile.PE(data=bytes(patched), fast_load=True)
    assert len(patched) == len(original)
    assert reopened.OPTIONAL_HEADER.SizeOfImage == pe.OPTIONAL_HEADER.SizeOfImage
    assert reopened.get_data(start, len(payload)) == payload
    for call, (_, target) in calls.items():
        assert reopened.get_data(call, 5) == b'\xe8' + relative(call + 5, target)
    return bytes(patched)


TURN_LABEL = '第{0}回合'


TOKEN_LABELS = ('城市', '国家', '事件', '地点')


TURN_DISPLAY_CALLS = (0x665EA0, 0x665FC1, 0x6670A0, 0x6671C6)


COUNTRY_LABEL_SITES = {
    # (fallback literal load RVA, localization call RVA, old literal pointer RVA)
    '政体': ((0x7F5D37, 0x7F5D44, 0x42CB630), (0x8214C5, 0x8214D2, 0x42CB630)),
    '首都': ((0x7F5D5F, 0x7F5D6C, 0x42CB228), (0x821556, 0x821563, 0x42CB228)),
    '人口': ((0x821690, 0x82169D, 0x42FC8E0),),
}


OPTION_TITLE_SITES = (
    (0x5C9C18, 0x5C9C1F, 0x42E67C0),  # EscapeMenuPanel.OnOptionsClick
    (0x5F0FF8, 0x5F0FFF, 0x42E67C0),  # MainMenuPanel.OnOptionsClick
    (0x5F1293, 0x5F129A, 0x42E67C0),  # MainMenuPanel.SetLocalizableTexts
)


OPTION_LABELS = {
    'graphics': ('高', '中', '低', '自定'),
    'antialiasing': ('高', '中', '低', '关闭'),
    'shadow': ('高', '低', '关闭'),
    'off_on': ('关闭', '开启'),
    'on_off': ('开启', '关闭'),
    'font': ('默认', '原版', '易读'),
}


OPTION_ENUM_SITES = (
    ('graphics', 0x608620, 0x60862A, 0x42D1958),      # preset asset enum
    ('antialiasing', 0x608888, 0x608891, 0x42D1698),
    ('graphics', 0x608B28, 0x608B31, 0x42D1FD0),      # texture quality
    ('shadow', 0x608DC8, 0x608DD1, 0x42D1DF8),
    ('shadow', 0x609068, 0x609071, 0x42D1A48),        # lighting quality
    ('on_off', 0x609308, 0x609311, 0x42D1B30),         # post-processing
    ('graphics', 0x6095A8, 0x6095B1, 0x42D1C20),      # render scale
    ('off_on', 0x6098C8, 0x6098D1, 0x42D21A8),        # VSync
    ('off_on', 0x609BE8, 0x609BF1, 0x42D1D08),        # SSAO
    ('font', 0x60A0D8, 0x60A0E1, 0x42D1870),
    ('on_off', 0x60A3F8, 0x60A401, 0x42D20B8),        # typewriter
    ('on_off', 0x60A748, 0x60A751, 0x42D1780),        # camera motion
    ('off_on', 0x60AA68, 0x60AA71, 0x42D1EE0),        # skip read dialogue
)


OPTION_TITLE = '设置'
LOAD_TITLE_SITES = ((0x5C9637, 0x5C963E), (0x5F0C09, 0x5F0C10))
SAVE_TYPE_DISPLAY_CALLS = {
    0x5ED21C: b'\x8b\xcf', 0x613F59: b'\x8b\xcd', 0x615CE0: b'\x8b\xcf',
    0x6160E1: b'\x8b\xcd', 0x6162BE: b'\x8b\xcd', 0x616661: b'\x8b\xcf',
}
SAVE_STORY_TITLE_CALLS = (0x5ED502, 0x60FC45, 0x611398)
SAVE_TYPE_LABELS = ('自动存档', '', '回合存档', '手动存档', '最终存档', '当前存档')


def localize_map_and_options(original):
    pe = pefile.PE(data=original, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT']])
    exports = {symbol.name: symbol.address for symbol in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert exports[b'il2cpp_string_new_utf16'] == STRING_NEW_UTF16
    sections = {section.Name.rstrip(b'\0'): section for section in pe.sections}
    patches = {}

    def stage_tail(section_name, payload):
        section = sections[section_name]
        virtual_size = section.Misc_VirtualSize
        assert virtual_size + len(payload) <= section.SizeOfRawData
        offset = section.PointerToRawData + virtual_size
        assert original[offset:offset + len(payload)] == bytes(len(payload))
        patches[offset] = payload
        size_offset = section.get_field_absolute_offset('Misc_VirtualSize')
        patches[size_offset] = struct.pack('<I', virtual_size + len(payload))

    def patch_rva(rva, old, new):
        assert len(old) == len(new)
        offset = pe.get_offset_from_rva(rva)
        assert original[offset:offset + len(old)] == old, hex(rva)
        patches[offset] = new

    def redirect_call(rva, old, new):
        patch_rva(rva, b'\xe8' + relative(rva + 5, old), b'\xe8' + relative(rva + 5, new))

    def redirect_string(rva, call_rva, old_address, new_address, target):
        patch_rva(rva, b'\x48\x8b\x0d' + relative(rva + 7, old_address),
                  b'\x48\x8d\x0d' + relative(rva + 7, new_address))
        redirect_call(call_rva, STRING_LOCALIZE, target)

    def tail_rva(section_name):
        section = sections[section_name]
        return section.VirtualAddress + section.Misc_VirtualSize

    turn_rva = tail_rva(b'.text')
    token_rva = tail_rva(b'il2cpp')
    words_rva = tail_rva(b'.rdata')
    turn_data = TURN_LABEL.encode('utf-16-le')
    token_data = ''.join(TOKEN_LABELS).encode('utf-16-le')
    words = bytearray(turn_data + token_data + ''.join(COUNTRY_LABEL_SITES).encode('utf-16-le'))
    option_title_rva = words_rva + len(words)
    words.extend(OPTION_TITLE.encode('utf-16-le'))
    option_table_rvas = {}
    for group, labels in OPTION_LABELS.items():
        option_table_rvas[group] = words_rva + len(words)
        for label in labels:
            assert len(label) in (1, 2)
            words.extend(struct.pack('<H', len(label)))
            words.extend(label.encode('utf-16-le').ljust(4, b'\0'))
    stage_tail(b'.rdata', bytes(words))

    turn_stub = text_loader(turn_rva, words_rva, len(TURN_LABEL))
    label_rva = turn_rva + len(turn_stub)
    label_stub = b'\xba\x02\x00\x00\x00\xe9' + relative(label_rva + 10, STRING_NEW_UTF16)
    stage_tail(b'.text', turn_stub + label_stub)

    # This one call supplies the enum label only to the map information button.
    token_stub = (
        b'\x83\xf9\x03' + b'\x0f\x87' + relative(token_rva + 9, ENUM_LOCALIZE)
        + b'\x48\x8d\x05' + relative(token_rva + 16, words_rva + len(turn_data))
        + b'\x48\x8d\x0c\x88\xba\x02\x00\x00\x00\xe9' + relative(token_rva + 30, STRING_NEW_UTF16)
    )
    assert len(token_stub) == 30
    option_stub_rva = token_rva + len(token_stub)
    # RCX is the enum value, RDX points to records of length and two UTF-16 units.
    option_stub = (
        b'\x48\x8d\x04\x49\x48\x8d\x04\x42'  # rax = rdx + 6*rcx
        b'\x0f\xb7\x10\x48\x8d\x48\x02'          # edx = word [rax], rcx = rax + 2
        b'\xe9' + relative(option_stub_rva + 20, STRING_NEW_UTF16)
    )
    assert len(option_stub) == 20
    stage_tail(b'il2cpp', token_stub + option_stub)
    redirect_call(0x67BC48, ENUM_LOCALIZE, token_rva)
    for rva in TURN_DISPLAY_CALLS:
        redirect_call(rva, STRING_LOCALIZE, turn_rva)

    # The three English literals remain intact for UpdateCountry* state and save keys.
    for index, (label, sites) in enumerate(COUNTRY_LABEL_SITES.items()):
        assert len(label) == 2
        address = words_rva + len(turn_data) + len(token_data) + 4 * index
        for load_rva, call_rva, previous_address in sites:
            redirect_string(load_rva, call_rva, previous_address, address, label_rva)

    assert len(OPTION_TITLE) == 2
    for load_rva, call_rva, previous_address in OPTION_TITLE_SITES:
        redirect_string(load_rva, call_rva, previous_address, option_title_rva, label_rva)
    # The secondary-language carousel shows this value for a disabled secondary language.
    redirect_string(0x60AF5A, 0x60AF64, 0x42C75F8, option_table_rvas['off_on'] + 2, label_rva)
    for group, load_rva, call_rva, previous_address in OPTION_ENUM_SITES:
        patch_rva(load_rva, b'\x48\x8b\x15' + relative(load_rva + 7, previous_address),
                  b'\x48\x8d\x15' + relative(load_rva + 7, option_table_rvas[group]))
        redirect_call(call_rva, ENUM_LOCALIZE, option_stub_rva)

    # IntegerExtensions.DisplayWithSuffix has three direct uses, all in TokenInformationPanel.
    # Return its existing integer string with the existing stack frame unwound.
    patch_rva(0x574B5D, bytes.fromhex('48 8b d8 48 85 c0'), bytes.fromhex('48 83 c4 20 5b c3'))

    patched = bytearray()
    end = 0
    for offset, payload in sorted(patches.items()):
        assert offset >= end
        patched.extend(original[end:offset])
        patched.extend(payload)
        end = offset + len(payload)
    patched.extend(original[end:])
    reopened = pefile.PE(data=bytes(patched), fast_load=True)
    assert len(patched) == len(original) and reopened.OPTIONAL_HEADER.SizeOfImage == pe.OPTIONAL_HEADER.SizeOfImage
    assert reopened.get_data(turn_rva, len(turn_stub)) == turn_stub
    assert reopened.get_data(token_rva, len(token_stub)) == token_stub
    assert reopened.get_data(option_stub_rva, len(option_stub)) == option_stub
    assert reopened.get_data(words_rva, len(words)) == words
    return bytes(patched)


COLLECTION_DISPLAY = {
    '收藏': (0x42D8540, (0x5C88F2, 0x5C8AB6, 0x5EF8E9)),
    '全部故事包': (0x426B1C0, (0x5E24CD,)),
    '未知': (0x429EE08, (0x5E05D2, 0x61236F, 0x612700)),
    '未解锁': (0x428FA70, (0x5E0649, 0x6123D6, 0x61276F)),
    '已解锁': (0x42A2638, (0x5E0632, 0x6123BF, 0x612758)),
}


CALLS = (
    0x5C88F9, 0x5C8ABD, 0x5EF8F0,  # Collection title in main and in-game menus
    0x5E24D4,  # Collection story-pack filter
    0x5E05DF, 0x61237C, 0x61270D,  # Unknown item name in details and both templates
    0x5E0656, 0x6123E3, 0x61277C,  # Locked/Unlocked status in the same views
)


def localize_collections(original):
    pe = pefile.PE(data=original, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT']])
    exports = {symbol.name: symbol.address for symbol in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    assert exports[b'il2cpp_string_new_utf16'] == STRING_NEW_UTF16
    sections = {section.Name.rstrip(b'\0'): section for section in pe.sections}
    patched = bytearray(original)

    def append_tail(section, payload):
        size = section.Misc_VirtualSize
        offset = section.PointerToRawData + size
        assert size + len(payload) <= section.SizeOfRawData
        assert patched[offset:offset + len(payload)] == bytes(len(payload))
        patched[offset:offset + len(payload)] = payload
        struct.pack_into('<I', patched, section.get_field_absolute_offset('Misc_VirtualSize'), size + len(payload))

    def replace(rva, old, new):
        offset = pe.get_offset_from_rva(rva)
        assert len(old) == len(new) and patched[offset:offset + len(old)] == old, hex(rva)
        patched[offset:offset + len(new)] = new

    data = sections[b'_RDATA']
    assert data.Characteristics == 0x40000040  # Read-only and retained by the loader.
    data_rva = data.VirtualAddress + data.Misc_VirtualSize
    labels = bytearray()
    for label, (source_rva, loads) in COLLECTION_DISPLAY.items():
        label_rva = data_rva + len(labels)
        labels.extend(struct.pack('<H', len(label)))
        labels.extend(label.encode('utf-16-le'))
        for load in loads:
            replace(load, b'\x48\x8b\x0d' + relative(load + 7, source_rva),
                    b'\x48\x8d\x0d' + relative(load + 7, label_rva))
    append_tail(data, labels)

    code = sections[b'.text']
    assert code.Characteristics == 0x60000020
    loader = code.VirtualAddress + code.Misc_VirtualSize
    # Convert the display record into il2cpp_string_new_utf16(chars, length).
    stub = b'\x0f\xb7\x11\x48\x83\xc1\x02\xe9' + relative(loader + 12, STRING_NEW_UTF16)
    assert len(stub) == 12
    append_tail(code, stub)
    for call in CALLS:
        replace(call, b'\xe8' + relative(call + 5, STRING_LOCALIZE), b'\xe8' + relative(call + 5, loader))

    reopened = pefile.PE(data=bytes(patched), fast_load=True)
    assert len(patched) == len(original) and reopened.OPTIONAL_HEADER.SizeOfImage == pe.OPTIONAL_HEADER.SizeOfImage
    assert reopened.get_data(loader, len(stub)) == stub
    assert reopened.get_data(data_rva, len(labels)) == labels
    assert all(reopened.get_data(call, 5) == b'\xe8' + relative(call + 5, loader) for call in CALLS)
    return bytes(patched)


CONFIRMATIONS = {
    # Each location loads the display literal and immediately calls Localize.
    'AssignmentPanel.OnFinish': (0x7DDD95, 0x7DDDBB),
    'SummaryPanel.OnEndClick': (0x66C593, 0x66C5B9),
    'JournalNotepadPage.OnClearButtonClicked': (0x652F32, 0x652F58),
    'OptionsPage.OnApplyClick': (0x6059B8, 0x6059DE),
    'OptionsPage.OnRestoreDefaultsClick': (0x607288, 0x6072AE),
    'OptionsPage.OnRestoreDefaultsPressed': (0x6074FC, 0x607522),
}


BUTTONS = (
    ('No', '否', 9640, 0x42BE3C8, NO_CALL),
    ('Yes', '是', 15417, 0x42D0840, YES_CALL),
)


def localize_confirmations(original, metadata):
    pe = pefile.PE(data=original, fast_load=True)
    buttons = []
    for english, chinese, index, literal_rva, existing_call in BUTTONS:
        assert metadata.text(index) == english
        assert pe.get_data(literal_rva, 8) == struct.pack('<Q', 0xA0000001 | (index << 1))
        call = pe.get_data(existing_call, 5)
        assert call[:1] == b'\xe8'
        target = existing_call + 5 + struct.unpack_from('<i', call, 1)[0]
        loader = pe.get_data(target, 17)
        label_rva = target + 7 + struct.unpack_from('<i', loader, 3)[0]
        assert loader == text_loader(target, label_rva, len(chinese))
        assert pe.get_data(label_rva, 2 * len(chinese)) == chinese.encode('utf-16-le')
        buttons.append((chinese, literal_rva, target))

    patched = bytearray(original)
    changed = []
    for method, loads in CONFIRMATIONS.items():
        for load, (label, literal_rva, target) in zip(loads, buttons, strict=True):
            prefix = b'\x48\x8b\x0d' + relative(load + 7, literal_rva) + b'\xe8'
            before = relative(load + 12, STRING_LOCALIZE)
            after = relative(load + 12, target)
            offset = pe.get_offset_from_rva(load)
            assert original[offset:offset + 12] == prefix + before, hex(load)
            patched[offset + 8:offset + 12] = after
            changed.append((method, label, load + 7, target, offset + 8, after))

    reopened = pefile.PE(data=bytes(patched), fast_load=True)
    assert len(patched) == len(original)
    assert reopened.OPTIONAL_HEADER.SizeOfImage == pe.OPTIONAL_HEADER.SizeOfImage
    assert [section.__pack__() for section in reopened.sections] == [section.__pack__() for section in pe.sections]
    actual = {offset for offset, (old, new) in enumerate(zip(original, patched)) if old != new}
    expected = {offset + i for _, _, _, _, offset, after in changed
                for i, value in enumerate(after) if original[offset + i] != value}
    assert actual == expected
    for _, _, call, _, _, displacement in changed:
        assert reopened.get_data(call, 5) == b'\xe8' + displacement
    return bytes(patched), [{'method': method, 'label': label, 'call_rva': hex(call), 'target_rva': hex(target)}
                            for method, label, call, target, _, _ in changed]


def country_leader_display(rva):
    english = 'Prime Minister Patricio Alvarez'
    chinese = '帕特里西奥·阿尔瓦雷斯总理'
    getter = 0x216A910
    # Compare the saved display value exactly. Other leaders still use the original getter.
    fallback = rva + 96
    source_text = rva + 101
    target_text = source_text + 2 * len(english)
    stub = (
        b'\x48\x8b\x41\x60\x48\x85\xc0\x0f\x84' + relative(rva + 13, fallback)
        + b'\x4c\x8b\x50\x18\x4d\x85\xd2\x0f\x84' + relative(rva + 26, fallback)
        + b'\x41\x83\x7a\x10' + bytes([len(english)])
        + b'\x0f\x85' + relative(rva + 37, fallback)
        + b'\x49\x83\xc2\x14\x4c\x8d\x1d' + relative(rva + 48, source_text)
        + b'\xba' + struct.pack('<I', len(english))
        + b'\x41\x0f\xb7\x02\x66\x41\x3b\x03\x0f\x85' + relative(rva + 67, fallback)
        + b'\x49\x83\xc2\x02\x49\x83\xc3\x02\xff\xca\x75\xe6'
    )
    assert len(stub) == 79
    return (stub + text_loader(rva + 79, target_text, len(chinese))
            + b'\xe9' + relative(source_text, getter) + (english + chinese).encode('utf-16-le'))


def localize_save_menu(original):
    pe = pefile.PE(data=original, fast_load=True)
    opt = pe.OPTIONAL_HEADER
    last = pe.sections[-1]
    header = last.get_file_offset() + 40
    assert header + 40 <= opt.SizeOfHeaders
    assert original[header:header + 40] == bytes(40)
    assert len(original) == last.PointerToRawData + last.SizeOfRawData
    assert opt.SizeOfImage % opt.SectionAlignment == len(original) % opt.FileAlignment == 0
    assert pe.get_data(0x428C050, 8) == struct.pack('<Q', 0xA0000001 | (8810 << 1))
    assert pe.get_data(0x42D2290, 8) == struct.pack('<Q', 0xC00609FB)

    start = opt.SizeOfImage
    save_type_rva = start + 17
    load_title_rva = save_type_rva + 44
    save_types_rva = load_title_rva + 4
    # SaveFileType 1 is reserved. Preserve the stock handler for that and any unknown value.
    save_type_stub = (
        b'\x83\xf9\x05\x0f\x87' + relative(save_type_rva + 9, ENUM_LOCALIZE)
        + b'\x83\xf9\x01\x0f\x84' + relative(save_type_rva + 18, ENUM_LOCALIZE)
        + b'\x48\x8d\x15' + relative(save_type_rva + 25, save_types_rva)
        + b'\x8b\xc1\x48\xc1\xe0\x04'  # rax = rcx * 16
        + b'\x48\x8d\x4c\x02\x04\x8b\x14\x02'
        + b'\xe9' + relative(save_type_rva + 44, STRING_NEW_UTF16)
    )
    assert len(save_type_stub) == 44
    records = b''.join(struct.pack('<I', len(label)) + label.encode('utf-16-le').ljust(12, b'\0')
                       for label in SAVE_TYPE_LABELS)
    story_rva = save_types_rva + len(records)
    rizia_loader = story_rva + 31
    sordland_loader = rizia_loader + 17
    story_words = sordland_loader + 17
    story_stub = (
        b'\x48\x3b\x0d' + relative(story_rva + 7, 0x42863A8)
        + b'\x0f\x84' + relative(story_rva + 13, rizia_loader)
        + b'\x48\x3b\x0d' + relative(story_rva + 20, 0x42AE3A8)
        + b'\x0f\x84' + relative(story_rva + 26, sordland_loader)
        + b'\xe9' + relative(story_rva + 31, STRING_LOCALIZE)
    )
    payload = (text_loader(start, load_title_rva, 2) + save_type_stub + '读档'.encode('utf-16-le') + records
               + story_stub + text_loader(rizia_loader, story_words, 3)
               + text_loader(sordland_loader, story_words + 6, 3) + '里齐亚索德兰'.encode('utf-16-le'))
    leader_rva = start + len(payload)
    payload += country_leader_display(leader_rva)
    assert len(payload) <= min(opt.FileAlignment, opt.SectionAlignment)
    patched = bytearray(original)
    struct.pack_into('<8sIIIIIIHHI', patched, header, b'.suzui', len(payload), start,
                     opt.FileAlignment, len(original), 0, 0, 0, 0, 0x60000020)
    struct.pack_into('<H', patched, pe.FILE_HEADER.get_field_absolute_offset('NumberOfSections'), len(pe.sections) + 1)
    struct.pack_into('<I', patched, opt.get_field_absolute_offset('SizeOfImage'), start + opt.SectionAlignment)
    struct.pack_into('<I', patched, opt.get_field_absolute_offset('SizeOfCode'), opt.SizeOfCode + opt.FileAlignment)
    patched.extend(payload.ljust(opt.FileAlignment, b'\0'))

    for load, call in LOAD_TITLE_SITES:
        assert call == load + 7
        assert pe.get_data(load, 7) == b'\x48\x8b\x0d' + relative(call, 0x428C050)
        assert pe.get_data(call, 5) == b'\xe8' + relative(call + 5, STRING_LOCALIZE)
        offset = pe.get_offset_from_rva(call)
        patched[offset:offset + 5] = b'\xe8' + relative(call + 5, start)
    for call, move in SAVE_TYPE_DISPLAY_CALLS.items():
        assert pe.get_data(call - 9, 9) == b'\x48\x8b\x15' + relative(call - 2, 0x42D2290) + move
        assert pe.get_data(call, 5) == b'\xe8' + relative(call + 5, ENUM_LOCALIZE)
        offset = pe.get_offset_from_rva(call)
        patched[offset:offset + 5] = b'\xe8' + relative(call + 5, save_type_rva)
    for call in SAVE_STORY_TITLE_CALLS:
        assert pe.get_data(call, 5) == b'\xe8' + relative(call + 5, STRING_LOCALIZE)
        offset = pe.get_offset_from_rva(call)
        patched[offset:offset + 5] = b'\xe8' + relative(call + 5, story_rva)
    leader_call = 0x821455
    assert pe.get_data(leader_call - 6, 11) == b'\x48\x8b\xcf\x48\x8b\xd8\xe8' + relative(leader_call + 5, 0x216A910)
    offset = pe.get_offset_from_rva(leader_call)
    patched[offset:offset + 5] = b'\xe8' + relative(leader_call + 5, leader_rva)
    rebuilt = pefile.PE(data=bytes(patched), fast_load=True)
    assert [s.__pack__() for s in rebuilt.sections[:-1]] == [s.__pack__() for s in pe.sections]
    assert rebuilt.get_data(start, len(payload)) == payload
    return bytes(patched)


def checked_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f'File does not match the supported Steam build: {path}')
    return data


def localize_metadata(original, plan):
    metadata = Meta(original)
    literals = list(metadata.lits)
    changed = set()
    for index, expected, translation in plan['literals']:
        if not 0 <= index < len(literals) or index in changed:
            raise ValueError(f'Invalid or duplicate literal index: {index}')
        source = literals[index]
        if hashlib.sha256(source).hexdigest() != expected or check_pair(source.decode('utf-8'), translation):
            raise ValueError(f'Unexpected source or invalid display text at literal {index}')
        literals[index] = translation.encode('utf-8')
        changed.add(index)

    padding = plan['padding_index']
    if padding in changed or not 0 <= padding < len(literals):
        raise ValueError('Invalid metadata padding slot.')
    if hashlib.sha256(literals[padding]).hexdigest() != plan['padding_sha256']:
        raise ValueError('Metadata padding slot does not match the supported Steam build.')
    spare_bytes = metadata.data_size - sum(map(len, literals))
    if spare_bytes < 0:
        raise ValueError('Metadata localization is longer than the original literal section.')
    literals[padding] += b' ' * spare_bytes

    offsets = [0]
    for literal in literals:
        offsets.append(offsets[-1] + len(literal))
    table = struct.pack(f'<{len(offsets)}I', *offsets)
    tail_offset = metadata.data_off + metadata.data_size
    result = original[:metadata.off_tab] + table + b''.join(literals) + original[tail_offset:]
    rebuilt = Meta(result)
    if rebuilt.trip != metadata.trip or rebuilt.lits != literals:
        raise ValueError('Metadata validation failed after localization.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    game, output = args.game.resolve(), args.out.resolve()
    if not __debug__:
        parser.error('Run Python without -O so the native build checks are enabled.')
    if output.exists() or output.is_relative_to(game):
        parser.error('Use a new output directory outside the game folder.')

    assembly = checked_bytes(game / ASSEMBLY, SOURCE_SHA256)
    metadata = checked_bytes(game / METADATA, SOURCE_METADATA_SHA256)
    plan = json.loads(Path(__file__).with_name('native_literals.json').read_text(encoding='utf-8'))
    assembly = customize_assembly(assembly)
    assembly = localize_map_and_options(assembly)
    assembly = localize_collections(assembly)
    assembly, sites = localize_confirmations(assembly, Meta(metadata))
    assembly = localize_save_menu(assembly)
    metadata = localize_metadata(metadata, plan)
    if hashlib.sha256(assembly).hexdigest() != OUTPUT_ASSEMBLY_SHA256:
        raise ValueError('Rebuilt GameAssembly.dll differed from the verified QA4 version.')
    if hashlib.sha256(metadata).hexdigest() != OUTPUT_METADATA_SHA256:
        raise ValueError('Rebuilt global-metadata.dat differed from the verified QA4 version.')

    output.mkdir(parents=True, exist_ok=False)
    (output / METADATA).parent.mkdir(parents=True)
    (output / ASSEMBLY).write_bytes(assembly)
    (output / METADATA).write_bytes(metadata)
    print(f'Rebuilt the verified QA4 native UI with {len(sites)} confirmation display calls.')


if __name__ == '__main__':
    main()
