from __future__ import annotations

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class SoundItem:
    sound_code: str
    kana: str
    sound_group: str  # "hiragana" | "dakuon_handakuon" | "youon" | "other"
    sort_order: int


# ひらがな 46音
HIRAGANA_46: list[tuple[str, str]] = [
    ("a", "あ"), ("i", "い"), ("u", "う"), ("e", "え"), ("o", "お"),
    ("ka", "か"), ("ki", "き"), ("ku", "く"), ("ke", "け"), ("ko", "こ"),
    ("sa", "さ"), ("shi", "し"), ("su", "す"), ("se", "せ"), ("so", "そ"),
    ("ta", "た"), ("chi", "ち"), ("tsu", "つ"), ("te", "て"), ("to", "と"),
    ("na", "な"), ("ni", "に"), ("nu", "ぬ"), ("ne", "ね"), ("no", "の"),
    ("ha", "は"), ("hi", "ひ"), ("fu", "ふ"), ("he", "へ"), ("ho", "ほ"),
    ("ma", "ま"), ("mi", "み"), ("mu", "む"), ("me", "め"), ("mo", "も"),
    ("ya", "や"), ("yu", "ゆ"), ("yo", "よ"),
    ("ra", "ら"), ("ri", "り"), ("ru", "る"), ("re", "れ"), ("ro", "ろ"),
    ("wa", "わ"), ("wo", "を"), ("n", "ん"),
]

# 濁音・半濁音 23音（が行5 + ざ行5 + だ行5 + ば行5 + ぱ行3 = 23音）
DAKUON_HANDAKUON_23: list[tuple[str, str]] = [
    ("ga", "が"), ("gi", "ぎ"), ("gu", "ぐ"), ("ge", "げ"), ("go", "ご"),
    ("za", "ざ"), ("ji", "じ"), ("zu", "ず"), ("ze", "ぜ"), ("zo", "ぞ"),
    ("da", "だ"), ("dji", "ぢ"), ("dzu", "づ"), ("de", "で"), ("do", "ど"),
    ("ba", "ば"), ("bi", "び"), ("bu", "ぶ"), ("be", "べ"), ("bo", "ぼ"),
    ("pa", "ぱ"), ("pi", "ぴ"), ("pu", "ぷ"),
]

# 拗音 33音（清音21音 + 濁音/半濁音系12音 = 33音）
YOUON_33: list[tuple[str, str]] = [
    ("kya", "きゃ"), ("kyu", "きゅ"), ("kyo", "きょ"),
    ("sha", "しゃ"), ("shu", "しゅ"), ("sho", "しょ"),
    ("cha", "ちゃ"), ("chu", "ちゅ"), ("cho", "ちょ"),
    ("nya", "にゃ"), ("nyu", "にゅ"), ("nyo", "にょ"),
    ("hya", "ひゃ"), ("hyu", "ひゅ"), ("hyo", "ひょ"),
    ("mya", "みゃ"), ("myu", "みゅ"), ("myo", "みょ"),
    ("rya", "りゃ"), ("ryu", "りゅ"), ("ryo", "りょ"),
    ("gya", "ぎゃ"), ("gyu", "ぎゅ"), ("gyo", "ぎょ"),
    ("ja", "じゃ"), ("ju", "じゅ"), ("jo", "じょ"),
    ("bya", "びゃ"), ("byu", "びゅ"), ("byo", "びょ"),
    ("pya", "ぴゃ"), ("pyu", "ぴゅ"), ("pyo", "ぴょ"),
]


def build_sound_master() -> list[SoundItem]:
    items: list[SoundItem] = []
    order = 1

    for code, kana in HIRAGANA_46:
        items.append(SoundItem(code, kana, "hiragana", order))
        order += 1

    for code, kana in DAKUON_HANDAKUON_23:
        items.append(SoundItem(code, kana, "dakuon_handakuon", order))
        order += 1

    for code, kana in YOUON_33:
        items.append(SoundItem(code, kana, "youon", order))
        order += 1

    items.append(SoundItem("other", "他", "other", 999))
    return items


SOUND_MASTER_ITEMS: list[SoundItem] = build_sound_master()
SOUND_BY_CODE: dict[str, SoundItem] = {item.sound_code: item for item in SOUND_MASTER_ITEMS}
YOUON_BY_KANA: dict[str, SoundItem] = {
    item.kana: item for item in SOUND_MASTER_ITEMS if item.sound_group == "youon"
}
DAKUON_BY_KANA: dict[str, SoundItem] = {
    item.kana: item for item in SOUND_MASTER_ITEMS if item.sound_group == "dakuon_handakuon"
}
HIRAGANA_BY_KANA: dict[str, SoundItem] = {
    item.kana: item for item in SOUND_MASTER_ITEMS if item.sound_group == "hiragana"
}

GROUP_LABELS: dict[str, str] = {
    "hiragana": "ひらがな（46音）",
    "dakuon_handakuon": "濁音・半濁音（23音）",
    "youon": "拗音（33音）",
    "other": "その他",
}


def katakana_to_hiragana(text: str) -> str:
    result: list[str] = []
    for ch in text:
        code = ord(ch)
        # カタカナ（ァ〜ヶ: 0x30A1〜0x30F6）をひらがなへ変換
        if 0x30A1 <= code <= 0x30F6:
            result.append(chr(code - 0x60))
        else:
            result.append(ch)
    return "".join(result)


def normalize_reading(raw: str) -> str:
    norm = unicodedata.normalize("NFKC", raw or "").strip()
    hira = katakana_to_hiragana(norm)
    # 空白除去
    return "".join(hira.split())


def detect_sound_code(reading: str) -> str:
    """最長一致（拗音2文字 → 濁音/半濁音1文字 → ひらがな1文字 → その他）で音コードを返す。"""
    hira = normalize_reading(reading)
    if not hira:
        return "other"

    head2 = hira[:2]
    if head2 in YOUON_BY_KANA:
        return YOUON_BY_KANA[head2].sound_code

    head1 = hira[:1]
    if head1 in DAKUON_BY_KANA:
        return DAKUON_BY_KANA[head1].sound_code

    if head1 in HIRAGANA_BY_KANA:
        return HIRAGANA_BY_KANA[head1].sound_code

    return "other"


def extract_kana_only(text: str) -> str:
    """漢字混じりのフリからひらがな・カタカナ部分を抽出して読みの初期候補を作る。"""
    hira = katakana_to_hiragana(unicodedata.normalize("NFKC", text or ""))
    extracted = [ch for ch in hira if ("\u3040" <= ch <= "\u309F") or ch == "ー"]
    return "".join(extracted)