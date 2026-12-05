from __future__ import annotations

from sqlalchemy import func, select

from db import Prompt, SessionLocal, create_prompt_with_tsukkomi, init_db


def seed_if_empty() -> None:
    init_db()
    with SessionLocal() as session:
        count = session.scalar(select(func.count(Prompt.id))) or 0
        if count > 0:
            return

    samples = [
        {
            "furi_text": "熱い",
            "furi_reading": "あつい",
            "category": "adjective",
            "tsukkomi_text": "風呂か！",
            "tone": "定番",
            "memo": "温度が極端なときにサッと返す",
            "is_favorite": True,
        },
        {
            "furi_text": "抗えない状況",
            "furi_reading": "あらがえないじょうきょう",
            "category": "situation",
            "tsukkomi_text": "もう重力には勝てんのよ！",
            "tone": "大げさ",
            "memo": "布団から出られない朝や誘惑に負けたとき",
            "is_favorite": True,
        },
        {
            "furi_text": "巨大すぎるパフェ",
            "furi_reading": "きょだいすぎるぱふぇ",
            "category": "noun",
            "tsukkomi_text": "工事現場のコーン持ってくんな！",
            "tone": "比喩",
            "memo": "サイズ感がバグっている食べ物全般",
            "is_favorite": False,
        },
        {
            "furi_text": "固まる",
            "furi_reading": "かたまる",
            "category": "verb",
            "tsukkomi_text": "フリーズすな！再起動かかるぞ！",
            "tone": "テンポ",
            "memo": "リアクションに困って止まったとき",
            "is_favorite": False,
        },
    ]

    for s in samples:
        create_prompt_with_tsukkomi(**s)