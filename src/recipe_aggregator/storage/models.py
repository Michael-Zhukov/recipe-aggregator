from datetime import UTC, datetime

from sqlalchemy import (
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Базовий клас моделей бази даних."""


class RecipeRow(Base):
    """ORM-модель рецепта."""

    __tablename__ = "recipes"

    __table_args__ = (
        UniqueConstraint(
            "title",
            "category",
            name="uq_recipes_title_category",
        ),
        Index("ix_recipes_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    cooking_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    main_ingredient: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
