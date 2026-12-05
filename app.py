from __future__ import annotations

import json
import streamlit as st

from category_utils import CATEGORY_KEYS, CATEGORY_LABELS, guess_category, parse_quick_memo
from db import (
    add_tsukkomi,
    create_prompt_with_tsukkomi,
    delete_prompt,
    delete_tsukkomi,
    get_prompt_detail,
    get_quiz_queue,
    get_sound_counts,
    init_db,
    list_prompts,
    record_review_result,
    update_prompt,
    update_tsukkomi,
)
from kana_utils import GROUP_LABELS, SOUND_MASTER_ITEMS, detect_sound_code, extract_kana_only
from seed_data import seed_if_empty

st.set_page_config(page_title="ツッコミ単語帳", page_icon="🎤", layout="centered")

# スマホ表示で押しやすくするための軽微な調整
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 2.6rem;
        padding-bottom: 4rem;
        max-width: 680px;
    }
    div.stButton > button {
        width: 100%;
        border-radius: 10px;
        min-height: 2.6rem;
        padding: 0.35rem 0.5rem;
        font-size: 0.85rem;
        line-height: 1.25;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def init_state() -> None:
    defaults = {
        "nav_mode": "search",  # "search" | "register" | "learn"
        "search_step": "sounds",  # "sounds" | "prompts" | "detail"
        "sound_group": "hiragana",
        "selected_sound_code": None,
        "selected_category": "all",
        "sort_by": "50on",
        "search_keyword": "",
        "favorite_only": False,
        "selected_prompt_id": None,
        "confirm_delete_prompt": False,
        # 登録フォームの初期値
        "reg_furi": "",
        "reg_reading": "",
        "reg_category": "situation",
        "reg_tsukkomi": "",
        "reg_tone": "",
        "reg_memo": "",
        "reg_status": "published",
        "reg_sound_override": "auto",
        # 学習状態
        "quiz_queue": [],
        "quiz_index": 0,
        "show_answer": False,
        "quiz_weak_ids": [],
        "quiz_stats": {"low": 0, "mid": 0, "high": 0},
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def render_sound_selector() -> None:
    st.subheader("① ツッコミを探す（音を選択）")

    # キーワード検索
    kw = st.text_input(
        "キーワード検索（フリ・読み・ツッコミ）",
        value=st.session_state.search_keyword,
        placeholder="例：熱い、風呂、状況",
    )
    col_s1, col_s2, col_s3 = st.columns([2, 1, 1])
    with col_s1:
        if st.button("検索する"):
            st.session_state.search_keyword = kw.strip()
            st.session_state.selected_sound_code = None
            st.session_state.search_step = "prompts"
            st.rerun()
    with col_s2:
        fav_label = "★一軍ON" if st.session_state.favorite_only else "★一軍"
        if st.button(fav_label):
            st.session_state.favorite_only = not st.session_state.favorite_only
            st.session_state.selected_sound_code = None
            st.session_state.search_step = "prompts"
            st.rerun()
    with col_s3:
        draft_count = len(list_prompts(status="draft"))
        if st.button(f"メモ箱({draft_count})"):
            st.session_state.nav_mode = "register"
            st.rerun()

    st.divider()

    # 音グループ切替（ひらがな46 / 濁音半濁音23 / 拗音33）
    group_options = ["hiragana", "dakuon_handakuon", "youon"]
    selected_group = st.radio(
        "音グループ",
        options=group_options,
        index=group_options.index(st.session_state.sound_group),
        format_func=lambda g: GROUP_LABELS[g],
        horizontal=True,
        label_visibility="collapsed",
    )
    st.session_state.sound_group = selected_group

    counts = get_sound_counts(status="published")
    sounds = [s for s in SOUND_MASTER_ITEMS if s.sound_group == selected_group]

    # 5列グリッドで配置
    cols_per_row = 5
    for i in range(0, len(sounds), cols_per_row):
        row_items = sounds[i : i + cols_per_row]
        cols = st.columns(cols_per_row)
        for idx, s_item in enumerate(row_items):
            cnt = counts.get(s_item.sound_code, 0)
            btn_label = f"{s_item.kana}\n({cnt})"
            with cols[idx]:
                if st.button(btn_label, key=f"sound_btn_{s_item.sound_code}"):
                    st.session_state.selected_sound_code = s_item.sound_code
                    st.session_state.selected_category = "all"
                    st.session_state.search_keyword = ""
                    st.session_state.favorite_only = False
                    st.session_state.search_step = "prompts"
                    st.rerun()


def render_prompt_list() -> None:
    sound_code = st.session_state.selected_sound_code
    sound_item = next((s for s in SOUND_MASTER_ITEMS if s.sound_code == sound_code), None)

    top_c1, top_c2 = st.columns([1, 2])
    with top_c1:
        if st.button("← 音一覧へ"):
            st.session_state.search_step = "sounds"
            st.rerun()
    with top_c2:
        if sound_item:
            title_text = f"「{sound_item.kana}」のフリ一覧"
        elif st.session_state.favorite_only:
            title_text = "★ お気に入りフリ一覧"
        else:
            title_text = f"検索: {st.session_state.search_keyword or 'すべて'}"
        st.markdown(f"### {title_text}")

    # カテゴリー抽出ボタン（すべて / 状況 / 名詞 / 形容詞 / 動詞 / その他）
    cat_cols = st.columns(3)
    all_cat_options = ["all"] + CATEGORY_KEYS
    for idx, cat_key in enumerate(all_cat_options):
        label = "すべて" if cat_key == "all" else CATEGORY_LABELS[cat_key]
        active_mark = "【" if st.session_state.selected_category == cat_key else ""
        end_mark = "】" if st.session_state.selected_category == cat_key else ""
        with cat_cols[idx % 3]:
            if st.button(f"{active_mark}{label}{end_mark}", key=f"cat_filter_{cat_key}"):
                st.session_state.selected_category = cat_key
                st.rerun()

    sort_options = {"50on": "50音順", "new": "新着順", "favorite": "お気に入り優先"}
    st.session_state.sort_by = st.selectbox(
        "並び順",
        options=list(sort_options.keys()),
        index=list(sort_options.keys()).index(st.session_state.sort_by),
        format_func=lambda k: sort_options[k],
    )

    prompts = list_prompts(
        sound_code=sound_code,
        category=st.session_state.selected_category,
        status="published",
        keyword=st.session_state.search_keyword or None,
        favorite_only=st.session_state.favorite_only,
        sort_by=st.session_state.sort_by,
    )

    st.caption(f"該当件数: {len(prompts)}件")

    if not prompts:
        st.info("該当するフリはまだありません。")
    else:
        for p in prompts:
            fav_icon = "★ " if p["is_favorite"] else ""
            cat_name = CATEGORY_LABELS.get(p["category"], p["category"])
            card_label = f"{fav_icon}{p['furi_text']}  [{cat_name}]  （ツッコミ {p['tsukkomi_count']}件 / 読み: {p['furi_reading']}）"
            if st.button(card_label, key=f"prompt_item_{p['id']}"):
                st.session_state.selected_prompt_id = p["id"]
                st.session_state.confirm_delete_prompt = False
                st.session_state.search_step = "detail"
                st.rerun()

    st.divider()
    if st.button("＋ この条件で新しいフリを登録"):
        st.session_state.reg_furi = ""
        st.session_state.reg_reading = sound_item.kana if sound_item else ""
        st.session_state.reg_category = (
            st.session_state.selected_category
            if st.session_state.selected_category in CATEGORY_KEYS
            else "situation"
        )
        st.session_state.reg_tsukkomi = ""
        st.session_state.reg_tone = ""
        st.session_state.reg_memo = ""
        st.session_state.reg_status = "published"
        st.session_state.nav_mode = "register"
        st.rerun()


def render_prompt_detail() -> None:
    prompt_id = st.session_state.selected_prompt_id
    detail = get_prompt_detail(prompt_id) if prompt_id else None

    if st.button("← フリ一覧へ"):
        st.session_state.search_step = "prompts"
        st.session_state.confirm_delete_prompt = False
        st.rerun()

    if not detail:
        st.warning("フリが見つかりませんでした。")
        return

    cat_label = CATEGORY_LABELS.get(detail["category"], detail["category"])
    fav_str = "★ " if detail["is_favorite"] else ""
    st.markdown(f"## {fav_str}{detail['furi_text']}")
    st.caption(
        f"カテゴリー: **{cat_label}** ｜ 読み: `{detail['furi_reading']}` ｜ 頭文字: `{detail['kana']}`"
    )

    # フリ編集・削除
    with st.expander("フリを編集・削除"):
        with st.form("edit_prompt_form"):
            new_furi = st.text_input("フリ", value=detail["furi_text"])
            new_reading = st.text_input("読み（ひらがな）", value=detail["furi_reading"])
            new_cat = st.selectbox(
                "カテゴリー",
                options=CATEGORY_KEYS,
                index=CATEGORY_KEYS.index(detail["category"]) if detail["category"] in CATEGORY_KEYS else 4,
                format_func=lambda k: CATEGORY_LABELS[k],
            )
            new_fav = st.checkbox("★ お気に入り", value=detail["is_favorite"])
            if st.form_submit_button("フリを更新"):
                update_prompt(
                    prompt_id=detail["id"],
                    furi_text=new_furi,
                    furi_reading=new_reading,
                    category=new_cat,
                    is_favorite=new_fav,
                    status=detail["status"],
                )
                st.success("フリを更新しました！")
                st.rerun()

        if not st.session_state.confirm_delete_prompt:
            if st.button("このフリを削除する"):
                st.session_state.confirm_delete_prompt = True
                st.rerun()
        else:
            st.warning("紐づくツッコミも一緒に削除されます。本当に削除しますか？")
            c_del1, c_del2 = st.columns(2)
            with c_del1:
                if st.button("はい、削除します"):
                    delete_prompt(detail["id"])
                    st.session_state.confirm_delete_prompt = False
                    st.session_state.search_step = "prompts"
                    st.rerun()
            with c_del2:
                if st.button("キャンセル"):
                    st.session_state.confirm_delete_prompt = False
                    st.rerun()

    st.divider()
    st.markdown(f"### ツッコミ一覧（{len(detail['tsukkomis'])}件）")

    mastery_badge = {
        "unlearned": "未学習",
        "low": "△ 詰まった",
        "mid": "○ まあまあ",
        "high": "◎ 即答",
    }

    for t in detail["tsukkomis"]:
        with st.container(border=True):
            t_fav = "★ " if t["is_favorite"] else ""
            tone_str = f"  `{t['tone']}`" if t["tone"] else ""
            st.markdown(f"**{t_fav}{t['tsukkomi_text']}**{tone_str}")
            st.caption(f"定着度: {mastery_badge.get(t['mastery'], t['mastery'])}（学習 {t['review_count']}回）")
            if t["memo"]:
                st.write(f"メモ: {t['memo']}")

            # コピー用テキスト表示＆編集・削除
            st.code(t["tsukkomi_text"], language=None)
            with st.expander("編集・削除"):
                with st.form(f"edit_t_form_{t['id']}"):
                    et_text = st.text_input("ツッコミ", value=t["tsukkomi_text"])
                    et_tone = st.text_input("トーン（任意）", value=t["tone"] or "")
                    et_memo = st.text_input("メモ（任意）", value=t["memo"] or "")
                    et_fav = st.checkbox("★ お気に入り", value=t["is_favorite"])
                    if st.form_submit_button("保存"):
                        update_tsukkomi(
                            tsukkomi_id=t["id"],
                            tsukkomi_text=et_text,
                            tone=et_tone,
                            memo=et_memo,
                            is_favorite=et_fav,
                        )
                        st.rerun()
                if st.button("このツッコミを削除", key=f"del_t_{t['id']}"):
                    delete_tsukkomi(t["id"])
                    st.rerun()

    st.divider()
    st.markdown("### ＋ このフリにツッコミを追加")
    with st.form("add_tsukkomi_form", clear_on_submit=True):
        new_t_text = st.text_input("新しいツッコミ", placeholder="例：鉄板焼いてんの？")
        c_a1, c_a2 = st.columns(2)
        with c_a1:
            new_t_tone = st.text_input("トーン（任意）", placeholder="例：比喩、強め")
        with c_a2:
            new_t_memo = st.text_input("メモ（任意）", placeholder="例：間を置いて言う")
        if st.form_submit_button("ツッコミを追加"):
            if new_t_text.strip():
                add_tsukkomi(
                    prompt_id=detail["id"],
                    tsukkomi_text=new_t_text,
                    tone=new_t_tone,
                    memo=new_t_memo,
                )
                st.success("追加しました！")
                st.rerun()
            else:
                st.error("ツッコミを入力してください。")


def render_register_and_memo() -> None:
    st.subheader("② 新規登録・メモ箱")

    tab_reg, tab_memo = st.tabs(["新規登録（フリ＋ツッコミ）", "クイックメモ箱（1行分解・昇格）"])

    with tab_reg:
        furi_input = st.text_input(
            "フリ（お題・状況・言葉）",
            value=st.session_state.reg_furi,
            placeholder="例：抗えない状況、熱い",
        )
        # 入力から読みとカテゴリーの初期推測を補助
        auto_reading_hint = extract_kana_only(furi_input)
        reading_default = st.session_state.reg_reading or auto_reading_hint
        reading_input = st.text_input(
            "読み（ひらがな・50音順用）",
            value=reading_default,
            placeholder="例：あらがえないじょうきょう",
        )

        detected_code = detect_sound_code(reading_input or furi_input)
        detected_item = next((s for s in SOUND_MASTER_ITEMS if s.sound_code == detected_code), None)
        st.caption(
            f"頭文字自動判定: **{detected_item.kana if detected_item else '他'}** "
            f"（{GROUP_LABELS.get(detected_item.sound_group if detected_item else 'other', 'その他')}）"
        )

        guessed_cat = guess_category(furi_input) if furi_input.strip() else st.session_state.reg_category
        cat_index = CATEGORY_KEYS.index(guessed_cat) if guessed_cat in CATEGORY_KEYS else 4

        with st.form("create_prompt_form", clear_on_submit=True):
            category_choice = st.selectbox(
                "フリのカテゴリー（自動推測の初期値あり）",
                options=CATEGORY_KEYS,
                index=cat_index,
                format_func=lambda k: CATEGORY_LABELS[k],
            )
            tsukkomi_input = st.text_input(
                "ツッコミ",
                value=st.session_state.reg_tsukkomi,
                placeholder="例：もう重力には勝てんのよ！",
            )
            c_r1, c_r2 = st.columns(2)
            with c_r1:
                tone_input = st.text_input("トーン（任意）", value=st.session_state.reg_tone, placeholder="例：大げさ、呆れ")
            with c_r2:
                memo_input = st.text_input("メモ（任意）", value=st.session_state.reg_memo, placeholder="例：使う場面のコツ")

            fav_input = st.checkbox("★ お気に入りに登録")
            save_as_draft = st.checkbox("下書きメモ箱に保存する（あとで整理）")

            if st.form_submit_button("保存する"):
                if not furi_input.strip():
                    st.error("フリを入力してください。")
                else:
                    saved_id = create_prompt_with_tsukkomi(
                        furi_text=furi_input,
                        furi_reading=reading_input or furi_input,
                        category=category_choice,
                        tsukkomi_text=tsukkomi_input,
                        tone=tone_input,
                        memo=memo_input,
                        is_favorite=fav_input,
                        status="draft" if save_as_draft else "published",
                    )
                    st.session_state.reg_furi = ""
                    st.session_state.reg_reading = ""
                    st.session_state.reg_tsukkomi = ""
                    st.session_state.reg_tone = ""
                    st.session_state.reg_memo = ""
                    if save_as_draft:
                        st.success("メモ箱に保存しました！")
                    else:
                        st.success("単語帳に登録しました！")
                        st.session_state.nav_mode = "search"
                        st.session_state.search_step = "detail"
                        st.session_state.selected_prompt_id = saved_id
                        st.rerun()

    with tab_memo:
        st.markdown("会話や移動中に思いついたことを、1行でサッと放り込めます。")
        raw_memo = st.text_area(
            "クイック入力（例：`熱い / 風呂か！` または `レジで財布忘れた → 空気買いに来ただけか！`）",
            height=90,
            placeholder="区切り記号（/ や → や改行）を入れると自動でフリとツッコミに分けます",
        )
        if st.button("メモ箱へ放り込む"):
            if raw_memo.strip():
                f_part, t_part, m_part = parse_quick_memo(raw_memo)
                f_text = f_part or f"（未整理）{raw_memo.strip()[:20]}"
                t_text = t_part or ("" if f_part else raw_memo.strip())
                extra_memo = f"元メモ: {raw_memo.strip()}" + (f" / {m_part}" if m_part else "")
                create_prompt_with_tsukkomi(
                    furi_text=f_text,
                    furi_reading=extract_kana_only(f_text) or "その他",
                    category=guess_category(f_text),
                    tsukkomi_text=t_text,
                    memo=extra_memo,
                    status="draft",
                )
                st.success("メモ箱に追加しました！")
                st.rerun()
            else:
                st.error("メモを入力してください。")

        st.divider()
        drafts = list_prompts(status="draft")
        st.markdown(f"### 未整理メモ箱（{len(drafts)}件）")
        for d in drafts:
            d_detail = get_prompt_detail(d["id"])
            if not d_detail:
                continue
            first_t = d_detail["tsukkomis"][0]["tsukkomi_text"] if d_detail["tsukkomis"] else ""
            first_t_id = d_detail["tsukkomis"][0]["id"] if d_detail["tsukkomis"] else None
            first_memo = d_detail["tsukkomis"][0]["memo"] if d_detail["tsukkomis"] else ""

            with st.container(border=True):
                st.markdown(f"**下書き:** {d_detail['furi_text']}  →  **{first_t or '（ツッコミ未入力）'}**")
                if first_memo:
                    st.caption(first_memo)

                with st.form(f"promote_draft_{d['id']}"):
                    pf = st.text_input("フリ", value=d_detail["furi_text"])
                    pr = st.text_input("読み（ひらがな）", value=d_detail["furi_reading"])
                    pc = st.selectbox(
                        "カテゴリー",
                        options=CATEGORY_KEYS,
                        index=CATEGORY_KEYS.index(guess_category(pf)) if guess_category(pf) in CATEGORY_KEYS else 4,
                        format_func=lambda k: CATEGORY_LABELS[k],
                    )
                    pt = st.text_input("ツッコミ", value=first_t)
                    c_p1, c_p2 = st.columns(2)
                    with c_p1:
                        promote_btn = st.form_submit_button("本番単語帳へ昇格")
                    with c_p2:
                        discard_btn = st.form_submit_button("削除")

                    if promote_btn:
                        if pf.strip():
                            update_prompt(
                                prompt_id=d["id"],
                                furi_text=pf,
                                furi_reading=pr or pf,
                                category=pc,
                                is_favorite=False,
                                status="published",
                            )
                            if first_t_id and pt.strip():
                                update_tsukkomi(tsukkomi_id=first_t_id, tsukkomi_text=pt)
                            elif pt.strip():
                                add_tsukkomi(prompt_id=d["id"], tsukkomi_text=pt)
                            st.success("本番単語帳に昇格しました！")
                            st.rerun()
                    if discard_btn:
                        delete_prompt(d["id"])
                        st.rerun()


def render_learning() -> None:
    st.subheader("③ ツッコミ学習（フラッシュカード）")

    # 出題設定
    with st.expander("出題条件を設定する", expanded=not bool(st.session_state.quiz_queue)):
        g_opts = ["all", "hiragana", "dakuon_handakuon", "youon"]
        g_labels = {"all": "すべての音", **GROUP_LABELS}
        sel_group = st.selectbox("音グループ", options=g_opts, format_func=lambda x: g_labels[x])

        c_opts = ["all"] + CATEGORY_KEYS
        c_labels = {"all": "すべてのカテゴリー", **CATEGORY_LABELS}
        sel_cat = st.selectbox("カテゴリー", options=c_opts, format_func=lambda x: c_labels[x])

        p_opts = ["weak_first", "random", "oldest_first"]
        p_labels = {
            "weak_first": "△苦手・未学習 優先",
            "random": "完全ランダム",
            "oldest_first": "前回学習が古い順",
        }
        sel_prio = st.selectbox("出題順", options=p_opts, format_func=lambda x: p_labels[x])
        q_limit = st.slider("問題数", min_value=3, max_value=30, value=10, step=1)

        if st.button("学習スタート"):
            queue = get_quiz_queue(
                sound_group=sel_group,
                category=sel_cat,
                priority_mode=sel_prio,
                limit=q_limit,
            )
            st.session_state.quiz_queue = queue
            st.session_state.quiz_index = 0
            st.session_state.show_answer = False
            st.session_state.quiz_weak_ids = []
            st.session_state.quiz_stats = {"low": 0, "mid": 0, "high": 0}
            st.rerun()

    queue: list[int] = st.session_state.quiz_queue
    idx: int = st.session_state.quiz_index

    if not queue:
        st.info("「出題条件を設定する」から「学習スタート」を押してください。")
        return

    if idx >= len(queue):
        st.success("今回の学習セットが完了しました！")
        stats = st.session_state.quiz_stats
        st.write(f"**結果:** ◎ 即答 {stats['high']}件 ／ ○ まあまあ {stats['mid']}件 ／ △ 詰まった {stats['low']}件")
        if st.session_state.quiz_weak_ids:
            if st.button(f"△ だった {len(st.session_state.quiz_weak_ids)}問をもう一度復習する"):
                retry_q = get_quiz_queue(
                    priority_mode="random",
                    limit=len(st.session_state.quiz_weak_ids),
                    only_prompt_ids=st.session_state.quiz_weak_ids,
                )
                st.session_state.quiz_queue = retry_q
                st.session_state.quiz_index = 0
                st.session_state.show_answer = False
                st.session_state.quiz_weak_ids = []
                st.session_state.quiz_stats = {"low": 0, "mid": 0, "high": 0}
                st.rerun()
        return

    current_pid = queue[idx]
    detail = get_prompt_detail(current_pid)
    if not detail:
        st.session_state.quiz_index += 1
        st.rerun()
        return

    st.caption(f"問題 {idx + 1} / {len(queue)}")
    cat_name = CATEGORY_LABELS.get(detail["category"], detail["category"])

    with st.container(border=True):
        st.markdown(f"**カテゴリー: {cat_name}**")
        st.markdown(f"## {detail['furi_text']}")
        st.caption(f"読み: {detail['furi_reading']}")

    if not st.session_state.show_answer:
        if st.button("ツッコミを見る（解答）"):
            st.session_state.show_answer = True
            st.rerun()
    else:
        st.markdown("#### 登録済みのツッコミ")
        if detail["tsukkomis"]:
            for t in detail["tsukkomis"]:
                tone_txt = f" （{t['tone']}）" if t["tone"] else ""
                st.markdown(f"- **{t['tsukkomi_text']}**{tone_txt}")
                if t["memo"]:
                    st.caption(f"  メモ: {t['memo']}")
        else:
            st.caption("このフリにはまだツッコミが登録されていません。")

        st.markdown("#### 今回の手応えを記録")
        c1, c2, c3 = st.columns(3)

        def advance(mastery_key: str) -> None:
            for t in detail["tsukkomis"]:
                record_review_result(t["id"], mastery_key)
            st.session_state.quiz_stats[mastery_key] = st.session_state.quiz_stats.get(mastery_key, 0) + 1
            if mastery_key == "low":
                st.session_state.quiz_weak_ids.append(current_pid)
            st.session_state.quiz_index += 1
            st.session_state.show_answer = False
            st.rerun()

        with c1:
            if st.button("△ 詰まった"):
                advance("low")
        with c2:
            if st.button("○ まあまあ"):
                advance("mid")
        with c3:
            if st.button("◎ 即答！"):
                advance("high")


def main() -> None:
    init_state()
    seed_if_empty()

    # 上部ナビゲーション（①探す / ②登録 / ③学習）
    nav_cols = st.columns(3)
    with nav_cols[0]:
        if st.button("🔍 探す"):
            st.session_state.nav_mode = "search"
            st.rerun()
    with nav_cols[1]:
        if st.button("✏️ 登録・メモ"):
            st.session_state.nav_mode = "register"
            st.rerun()
    with nav_cols[2]:
        if st.button("🧠 学習"):
            st.session_state.nav_mode = "learn"
            st.rerun()

    st.divider()

    if st.session_state.nav_mode == "search":
        if st.session_state.search_step == "sounds":
            render_sound_selector()
        elif st.session_state.search_step == "prompts":
            render_prompt_list()
        else:
            render_prompt_detail()
    elif st.session_state.nav_mode == "register":
        render_register_and_memo()
    else:
        render_learning()


if __name__ == "__main__":
    main()