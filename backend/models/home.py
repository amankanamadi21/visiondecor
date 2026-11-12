"""
homes (2026-11-11, whole-home planning): a named group of a user's design
sessions (rooms) with one total budget and an optional shared style and
colours. A room keeps its own budget and preferences; the home only offers
a split of its budget by floor area and a one-click "apply the home's style"
(backend/api/homes.py). Deleting a home never deletes its rooms: their
home_id is set NULL and they become standalone designs again.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base, TimestampMixin


class Home(Base, TimestampMixin):
    __tablename__ = "homes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    budget: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    preferred_style: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    preferred_colors: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)

    rooms: Mapped[list["DesignSession"]] = relationship(back_populates="home")  # noqa: F821
