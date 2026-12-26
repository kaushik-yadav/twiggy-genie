import secrets
from datetime import timedelta

from sqlalchemy import and_, case, cast, delete, null, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.models import Chat, User, utc_now

KEEP_CHATS_FOR = timedelta(days=7)
KEPT_MESSAGES = 60
# Longer than any turn, so a crashed one only blocks its chat for a short time.
TURN_LIFETIME = timedelta(seconds=120)


def is_busy(chat: Chat) -> bool:
    return chat.busy_until is not None and chat.busy_until > utc_now()


def find_chat(db: Session, user: User, chat_id: str) -> Chat:
    chat = db.scalar(select(Chat).where(Chat.id == chat_id, Chat.user_id == user.id))
    if chat is None:
        raise TwiggyError("CHAT_NOT_FOUND", "This chat no longer exists.", 404)
    return chat


def create_chat(db: Session, user: User, text: str) -> Chat:
    """Open a new chat with its first message. Saved together with the count of the message.

    The random id keeps visitors on a shared demo account out of each other's chats.
    """
    db.execute(delete(Chat).where(Chat.updated_at < utc_now() - KEEP_CHATS_FOR))
    chat = Chat(
        id=f"chat_{secrets.token_urlsafe(18)}",
        user_id=user.id,
        messages=[{"role": "user", "text": text}],
        pending=None,
        asked_last_turn=False,
        busy_until=utc_now() + TURN_LIFETIME,
    )
    db.add(chat)
    db.flush()
    return chat


def claim_chat(db: Session, user: User, chat_id: str, ask_id: str | None, text: str) -> Chat:
    """Take a chat for one message, and add the message, so a reload still shows it.

    A second message must wait for the first. The caller saves this with the count.
    """
    is_free = or_(Chat.busy_until.is_(None), Chat.busy_until <= utc_now())
    statement = update(Chat).where(Chat.id == chat_id, Chat.user_id == user.id, is_free)
    # A page that shows an older question sends its id, so its yes must not answer a newer one.
    is_answered = Chat.pending["ask_id"].astext == (ask_id or "")
    statement = statement.values(
        messages=Chat.messages + cast([{"role": "user", "text": text}], JSONB),
        pending=case((is_answered, Chat.pending), else_=null()),
        busy_until=utc_now() + TURN_LIFETIME,
    )
    chat = db.scalar(statement.returning(Chat))
    if chat is None:
        find_chat(db, user, chat_id)
        raise TwiggyError("CHAT_BUSY", "Genie is still answering your last message.", 409)
    return chat


def drop_question(db: Session, user: User, chat_id: str) -> None:
    """After a refused message, the next yes must not answer a question from before it."""
    own_chat = and_(Chat.id == chat_id, Chat.user_id == user.id)
    db.execute(update(Chat).where(own_chat).values(pending=None))
    db.commit()


def finish_turn(db: Session, chat: Chat) -> None:
    """Save what the turn changed and let the next message in.

    A turn that comes back after its claim ran out must not overwrite a newer one.
    """
    own_claim = and_(Chat.id == chat.id, Chat.busy_until == chat.busy_until)
    values = {
        "messages": chat.messages[-KEPT_MESSAGES:],
        "pending": chat.pending,
        "asked_last_turn": chat.asked_last_turn,
        "busy_until": None,
        "updated_at": utc_now(),
    }
    db.execute(update(Chat).where(own_claim).values(**values))
    db.commit()
