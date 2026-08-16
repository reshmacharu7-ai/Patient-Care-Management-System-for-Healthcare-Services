"""
services/chat_service.py
---------------------------
Persists AI Assistant conversations to the chat_messages table so a
patient's or doctor's chat history survives a page refresh / re-login.
Scoped strictly by user_id -- one person never sees another's history.

Milestone 4 (Part 3 of the brief): a user message can now carry an
`attachment_name` / `attachment_path` / `attachment_type` triple so an
uploaded image/PDF stays visually attached to the exact turn it was
sent on -- it no longer vanishes on rerun, and it survives history
reload after a refresh or re-login.
"""

from __future__ import annotations

from database.db import get_session
from database.models import ChatMessage


def save_message(
    user_id: int,
    role: str,
    content: str,
    attachment_name: "str | None" = None,
    attachment_path: "str | None" = None,
    attachment_type: "str | None" = None,
) -> None:
    with get_session() as session:
        session.add(
            ChatMessage(
                user_id=user_id,
                role=role,
                content=content,
                attachment_name=attachment_name,
                attachment_path=attachment_path,
                attachment_type=attachment_type,
            )
        )
        session.commit()


def get_history(user_id: int, limit: int = 50) -> list[dict]:
    with get_session() as session:
        rows = (
            session.query(ChatMessage)
            .filter(ChatMessage.user_id == user_id)
            .order_by(ChatMessage.created_at.asc())
            .limit(limit)
            .all()
        )
        return [
            {
                "role": r.role,
                "content": r.content,
                "attachment_name": r.attachment_name,
                "attachment_path": r.attachment_path,
                "attachment_type": r.attachment_type,
            }
            for r in rows
        ]


def clear_history(user_id: int) -> None:
    with get_session() as session:
        session.query(ChatMessage).filter(ChatMessage.user_id == user_id).delete()
        session.commit()
