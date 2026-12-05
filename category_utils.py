from __future__ import annotations

import re

CATEGORY_LABELS: dict[str, str] = {
    "situation": "状況",
    "noun": "名詞",
    "adjective": "形容詞",
    "verb": "動詞",
    "other": "その他",
}

CATEGORY_KEYS: list[str] = ["situation", "noun", "adjective", "verb", "other"]


def guess_category(furi_text: str) -> str:
    """フリの文言からカテゴリー初期値を推測する（最終決定はUIで選択可能）。"""
    text = (furi_text or "").strip()
    if not text:
        return "other"

    # 1. 状況
    situation_suffixes = (
        "状況", "場面", "とき", "時", "瞬間", "タイミング", "展開",
        "中", "前", "後", "状態", "雰囲気", "空気", "シチュエーション",
    )
    if text.endswith(situation_suffixes) or "状況" in text or "とき" in text:
        return "situation"

    # 2. 動詞（代表的な終止・連体・て形など）
    verb_suffixes = (
        "する", "なる", "れる", "られる", "せる", "させる",
        "いる", "ある", "くる", "いく", "行く",
        "った", "んだ", "いて", "いで", "って", "んで",
        "る", "う", "つ", "ぶ", "む", "ぬ", "ぐ", "く", "す",
    )
    # 「〜い」形容詞を誤爆させないためのチェック
    adj_exceptions = ("あつい", "熱い", "さむい", "寒い", "いたい", "痛い", "すごい", "怖い", "こわい", "眠い", "ねむい", "長い", "ながい", "短い", "みじかい", "重い", "おもい", "軽い", "かるい", "高い", "たかい", "安い", "やすい", "遅い", "おそい", "早い", "はやい", "強い", "つよい", "弱い", "よわい", "暗い", "くらい", "明るい", "あかるい", "悪い", "わるい", "良い", "いい", "よい", "丸い", "まるい", "硬い", "かたい", "柔らかい", "やわらかい", "臭い", "くさい", "辛い", "からい", "甘い", "あまい", "苦い", "にがい", "酸っぱい", "すっぱい")
    if text in adj_exceptions:
        return "adjective"

    if text.endswith("い") and len(text) >= 2 and not text.endswith(("ない", "たい", "らしい")):
        return "adjective"

    if text.endswith(verb_suffixes) and len(text) >= 2:
        return "verb"

    return "noun"


def parse_quick_memo(raw_text: str) -> tuple[str, str, str]:
    """
    メモ箱の1行/複数行テキストを (furi_text, tsukkomi_text, memo_text) に自動分解する。
    """
    raw = (raw_text or "").strip()
    if not raw:
        return "", "", ""

    # 改行がある場合は行単位で処理
    if "\n" in raw:
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        furi = lines[0] if len(lines) >= 1 else ""
        tsukkomi = lines[1] if len(lines) >= 2 else ""
        memo = " / ".join(lines[2:]) if len(lines) >= 3 else ""
        return furi, tsukkomi, memo

    # 優先順位順に区切り文字で分割（最大2回分割→3要素）
    delimiters = ["→", "⇒", "->", "＞", ">", "／", "/", "｜", "|"]
    for delim in delimiters:
        if delim in raw:
            parts = [p.strip() for p in raw.split(delim, 2)]
            furi = parts[0] if len(parts) >= 1 else ""
            tsukkomi = parts[1] if len(parts) >= 2 else ""
            memo = parts[2] if len(parts) >= 3 else ""
            return furi, tsukkomi, memo

    # 12:30 や http:// 以外のコロン区切り
    colon_match = re.split(r"(?<!\d)[:：](?!\d|/)", raw, maxsplit=1)
    if len(colon_match) == 2 and colon_match[0].strip() and colon_match[1].strip():
        return colon_match[0].strip(), colon_match[1].strip(), ""

    # 区切り文字がない場合：語尾でフリかツッコミかを推測
    tsukkomi_endings = (
        "！", "!", "？", "?",
        "か！", "かい！", "だろ", "やろ", "やん", "すぎ", "なわけあるか", "んかい",
    )
    if raw.endswith(tsukkomi_endings):
        return "", raw, ""

    return raw, "", ""