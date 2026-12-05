from __future__ import annotations

import os
import random
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    func,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from kana_utils import SOUND_MASTER_ITEMS, detect_sound_code, normalize_reading

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SQLITE_URL = f"sqlite:///{(DATA_DIR / 'tsukkomi.db').as_posix()}"
DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_SQLITE_URL)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

DEFAULT_USER_ID = "local_user"


class Base(DeclarativeBase):
    pass


class SoundMaster(Base):
    __tablename__ = "sound_masters"

    sound_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    kana: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    sound_group: Mapped[str] = mapped_column(String(30), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)

    prompts: Mapped[list[Prompt]] = relationship("Prompt", back_populates="sound_master")


class Prompt(Base):
    __tablename__ = "prompts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), default=DEFAULT_USER_ID, index=True)
    furi_text: Mapped[str] = mapped_column(String(200), nullable=False)
    furi_reading: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    sound_code: Mapped[str] = mapped_column(
        String(20), ForeignKey("sound_masters.sound_code"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="other", index=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="published", nullable=False, index=True)
    visibility: Mapped[str] = mapped_column(String(20), default="private", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    sound_master: Mapped[SoundMaster] = relationship("SoundMaster", back_populates="prompts")
    tsukkomis: Mapped[list[Tsukkomi]] = relationship(
        "Tsukkomi", back_populates="prompt", cascade="all, delete-orphan"
    )


class Tsukkomi(Base):
    __tablename__ = "tsukkomis"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prompt_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(64), default=DEFAULT_USER_ID, index=True)
    tsukkomi_text: Mapped[str] = mapped_column(Text, nullable=False)
    tone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    memo: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mastery: Mapped[str] = mapped_column(String(20), default="unlearned", nullable=False, index=True)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    like_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    visibility: Mapped[str] = mapped_column(String(20), default="private", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    prompt: Mapped[Prompt] = relationship("Prompt", back_populates="tsukkomis")


def init_db() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        existing_codes = set(session.scalars(select(SoundMaster.sound_code)).all())
        added = False
        for item in SOUND_MASTER_ITEMS:
            if item.sound_code not in existing_codes:
                session.add(
                    SoundMaster(
                        sound_code=item.sound_code,
                        kana=item.kana,
                        sound_group=item.sound_group,
                        sort_order=item.sort_order,
                    )
                )
                added = True
        if added:
            session.commit()


def create_prompt_with_tsukkomi(
    *,
    furi_text: str,
    furi_reading: str,
    category: str,
    tsukkomi_text: str = "",
    tone: str | None = None,
    memo: str | None = None,
    is_favorite: bool = False,
    status: str = "published",
    visibility: str = "private",
    sound_code_override: str | None = None,
    user_id: str = DEFAULT_USER_ID,
) -> int:
    clean_reading = normalize_reading(furi_reading) or normalize_reading(furi_text) or "その他"
    sound_code = sound_code_override or detect_sound_code(clean_reading)
    if sound_code not in {s.sound_code for s in SOUND_MASTER_ITEMS}:
        sound_code = "other"

    with SessionLocal() as session:
        prompt = Prompt(
            user_id=user_id,
            furi_text=furi_text.strip(),
            furi_reading=clean_reading,
            sound_code=sound_code,
            category=category,
            is_favorite=is_favorite,
            status=status,
            visibility=visibility,
        )
        session.add(prompt)
        session.flush()

        if tsukkomi_text and tsukkomi_text.strip():
            session.add(
                Tsukkomi(
                    prompt_id=prompt.id,
                    user_id=user_id,
                    tsukkomi_text=tsukkomi_text.strip(),
                    tone=(tone or "").strip() or None,
                    memo=(memo or "").strip() or None,
                    visibility=visibility,
                )
            )

        session.commit()
        return prompt.id


def add_tsukkomi(
    *,
    prompt_id: int,
    tsukkomi_text: str,
    tone: str | None = None,
    memo: str | None = None,
    is_favorite: bool = False,
    visibility: str = "private",
    user_id: str = DEFAULT_USER_ID,
) -> int:
    with SessionLocal() as session:
        t = Tsukkomi(
            prompt_id=prompt_id,
            user_id=user_id,
            tsukkomi_text=tsukkomi_text.strip(),
            tone=(tone or "").strip() or None,
            memo=(memo or "").strip() or None,
            is_favorite=is_favorite,
            visibility=visibility,
        )
        session.add(t)
        session.commit()
        return t.id


def update_prompt(
    *,
    prompt_id: int,
    furi_text: str,
    furi_reading: str,
    category: str,
    is_favorite: bool,
    status: str = "published",
    sound_code_override: str | None = None,
) -> None:
    clean_reading = normalize_reading(furi_reading) or normalize_reading(furi_text) or "その他"
    sound_code = sound_code_override or detect_sound_code(clean_reading)
    with SessionLocal() as session:
        prompt = session.get(Prompt, prompt_id)
        if not prompt:
            return
        prompt.furi_text = furi_text.strip()
        prompt.furi_reading = clean_reading
        prompt.sound_code = sound_code
        prompt.category = category
        prompt.is_favorite = is_favorite
        prompt.status = status
        prompt.updated_at = datetime.utcnow()
        session.commit()


def delete_prompt(prompt_id: int) -> None:
    with SessionLocal() as session:
        prompt = session.get(Prompt, prompt_id)
        if prompt:
            session.delete(prompt)
            session.commit()


def update_tsukkomi(
    *,
    tsukkomi_id: int,
    tsukkomi_text: str,
    tone: str | None = None,
    memo: str | None = None,
    is_favorite: bool = False,
) -> None:
    with SessionLocal() as session:
        t = session.get(Tsukkomi, tsukkomi_id)
        if not t:
            return
        t.tsukkomi_text = tsukkomi_text.strip()
        t.tone = (tone or "").strip() or None
        t.memo = (memo or "").strip() or None
        t.is_favorite = is_favorite
        t.updated_at = datetime.utcnow()
        session.commit()


def delete_tsukkomi(tsukkomi_id: int) -> None:
    with SessionLocal() as session:
        t = session.get(Tsukkomi, tsukkomi_id)
        if t:
            session.delete(t)
            session.commit()


def get_sound_counts(status: str = "published") -> dict[str, int]:
    with SessionLocal() as session:
        rows = session.execute(
            select(Prompt.sound_code, func.count(Prompt.id))
            .where(Prompt.status == status)
            .group_by(Prompt.sound_code)
        ).all()
        return {code: cnt for code, cnt in rows}


def list_prompts(
    *,
    sound_code: str | None = None,
    category: str | None = None,
    status: str = "published",
    keyword: str | None = None,
    favorite_only: bool = False,
    sort_by: str = "50on",
) -> list[dict[str, Any]]:
    with SessionLocal() as session:
        stmt = (
            select(Prompt, SoundMaster, func.count(Tsukkomi.id).label("tsukkomi_count"))
            .join(SoundMaster, Prompt.sound_code == SoundMaster.sound_code)
            .outerjoin(Tsukkomi, Tsukkomi.prompt_id == Prompt.id)
            .where(Prompt.status == status)
            .group_by(Prompt.id, SoundMaster.sound_code)
        )

        if sound_code:
            stmt = stmt.where(Prompt.sound_code == sound_code)
        if category and category != "all":
            stmt = stmt.where(Prompt.category == category)
        if favorite_only:
            stmt = stmt.where(Prompt.is_favorite.is_(True))
        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            stmt = stmt.where(
                (Prompt.furi_text.like(kw))
                | (Prompt.furi_reading.like(kw))
                | (Tsukkomi.tsukkomi_text.like(kw))
            )

        if sort_by == "new":
            stmt = stmt.order_by(Prompt.created_at.desc(), Prompt.id.desc())
        elif sort_by == "favorite":
            stmt = stmt.order_by(
                Prompt.is_favorite.desc(),
                SoundMaster.sort_order.asc(),
                Prompt.furi_reading.asc(),
                Prompt.id.asc(),
            )
        else:
            stmt = stmt.order_by(
                SoundMaster.sort_order.asc(),
                Prompt.furi_reading.asc(),
                Prompt.id.asc(),
            )

        rows = session.execute(stmt).all()
        result: list[dict[str, Any]] = []
        for prompt, sm, t_count in rows:
            result.append(
                {
                    "id": prompt.id,
                    "furi_text": prompt.furi_text,
                    "furi_reading": prompt.furi_reading,
                    "sound_code": prompt.sound_code,
                    "kana": sm.kana,
                    "sound_group": sm.sound_group,
                    "category": prompt.category,
                    "is_favorite": prompt.is_favorite,
                    "status": prompt.status,
                    "tsukkomi_count": int(t_count),
                }
            )
        return result


def get_prompt_detail(prompt_id: int) -> dict[str, Any] | None:
    with SessionLocal() as session:
        row = session.execute(
            select(Prompt, SoundMaster)
            .join(SoundMaster, Prompt.sound_code == SoundMaster.sound_code)
            .where(Prompt.id == prompt_id)
        ).first()
        if not row:
            return None
        prompt, sm = row

        tsukkomis = session.scalars(
            select(Tsukkomi)
            .where(Tsukkomi.prompt_id == prompt_id)
            .order_by(Tsukkomi.is_favorite.desc(), Tsukkomi.id.asc())
        ).all()

        return {
            "id": prompt.id,
            "furi_text": prompt.furi_text,
            "furi_reading": prompt.furi_reading,
            "sound_code": prompt.sound_code,
            "kana": sm.kana,
            "sound_group": sm.sound_group,
            "category": prompt.category,
            "is_favorite": prompt.is_favorite,
            "status": prompt.status,
            "tsukkomis": [
                {
                    "id": t.id,
                    "tsukkomi_text": t.tsukkomi_text,
                    "tone": t.tone,
                    "memo": t.memo,
                    "is_favorite": t.is_favorite,
                    "mastery": t.mastery,
                    "review_count": t.review_count,
                }
                for t in tsukkomis
            ],
        }


def get_quiz_queue(
    *,
    sound_group: str | None = None,
    sound_code: str | None = None,
    category: str | None = None,
    priority_mode: str = "weak_first",
    limit: int = 10,
    only_prompt_ids: list[int] | None = None,
) -> list[int]:
    with SessionLocal() as session:
        stmt = select(Prompt).where(Prompt.status == "published")
        if only_prompt_ids is not None:
            if not only_prompt_ids:
                return []
            stmt = stmt.where(Prompt.id.in_(only_prompt_ids))
        if sound_group and sound_group != "all":
            stmt = stmt.join(SoundMaster, Prompt.sound_code == SoundMaster.sound_code).where(
                SoundMaster.sound_group == sound_group
            )
        if sound_code and sound_code != "all":
            stmt = stmt.where(Prompt.sound_code == sound_code)
        if category and category != "all":
            stmt = stmt.where(Prompt.category == category)

        prompts = session.scalars(stmt).all()
        if not prompts:
            return []

        # 各フリに紐づくツッコミの定着度と最終学習日時を取得
        prompt_ids = [p.id for p in prompts]
        all_t = session.scalars(
            select(Tsukkomi).where(Tsukkomi.prompt_id.in_(prompt_ids))
        ).all()

        t_by_prompt: dict[int, list[Tsukkomi]] = {pid: [] for pid in prompt_ids}
        for t in all_t:
            t_by_prompt[t.prompt_id].append(t)

        mastery_rank = {"low": 1, "unlearned": 2, "mid": 3, "high": 4}

        scored: list[tuple[int, float, int]] = []
        for p in prompts:
            ts = t_by_prompt.get(p.id, [])
            if ts:
                worst_rank = min(mastery_rank.get(t.mastery, 2) for t in ts)
                oldest_ts = min(
                    (t.last_reviewed_at.timestamp() if t.last_reviewed_at else 0.0) for t in ts
                )
            else:
                worst_rank = 2
                oldest_ts = 0.0

            if priority_mode == "random":
                scored.append((0, random.random(), p.id))
            elif priority_mode == "oldest_first":
                scored.append((0, oldest_ts + random.random() * 0.01, p.id))
            else:  # weak_first
                scored.append((worst_rank, random.random(), p.id))

        scored.sort(key=lambda x: (x[0], x[1]))
        return [pid for _, _, pid in scored[:limit]]


def record_review_result(tsukkomi_id: int, mastery: str) -> None:
    with SessionLocal() as session:
        t = session.get(Tsukkomi, tsukkomi_id)
        if not t:
            return
        t.mastery = mastery
        t.review_count = (t.review_count or 0) + 1
        t.last_reviewed_at = datetime.utcnow()
        session.commit()