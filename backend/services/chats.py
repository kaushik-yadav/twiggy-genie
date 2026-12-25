import secrets
from datetime import timedelta

from sqlalchemy import and_, delete, select, update
from sqlalchemy.orm import Session

from backend.errors import TwiggyError
from backend.models import Chat, User, utc_now

KEEP_CHATS_FOR = timedelta(days=7)
KEPT_MESSAGES = 60
# Longer than any turn, so a crashed one only blocks its chat for a short time.
TURN_LIFETIME = timedelta(seconds=120)


def is_busy(chat: Chat) -> bool:
    return chat.busy_until is not None and chat.busy_until > utc_now()


def find_chat(db: Session, user: User, chat_id: str, lock: bool = False) -> Chat:
    statement = select(Chat).where(Chat.id == chat_id, Chat.user_id == user.id)
    if lock:
        statement = statement.with_for_update()
    chat = db.scalar(statement)
    if chat is None:
        raise TwiggyError("CHAT_NOT_FOUND", "This chat no longer exists.", 404)
    return chat


def create_chat(db: Session, user: User) -> Chat:
    """Open a new chat for its first message.

    The random id keeps visitors on a shared demo account out of each other's chats.
    """
    db.execute(delete(Chat).where(Chat.updated_at < utc_now() - KEEP_CHATS_FOR))
    chat = Chat(
        id=f"chat_{secrets.token_urlsafe(18)}",
        user_id=user.id,
        messages=[],
        pending=None,
        asked_last_turn=False,
        busy_until=utc_now() + TURN_LIFETIME,
    )
    db.add(chat)
    db.commit()
    return chat


def claim_chat(db: Session, user: User, chat_id: str, ask_id: str | None) -> Chat:
    """Take a chat for one message. A second message must wait for the first."""
    chat = find_chat(db, user, chat_id, lock=True)
    if is_busy(chat):
        raise TwiggyError("CHAT_BUSY", "Genie is still answering your last message.", 409)
    if chat.pending and chat.pending["ask_id"] != ask_id:
        # Sent from a page that shows an older question, so its yes must not answer this one.
        chat.pending = None
    chat.busy_until = utc_now() + TURN_LIFETIME
    db.commit()
    return chat


def save_message(db: Session, chat: Chat, text: str) -> None:
    """Keep the message at once, so a reload in the middle of an answer still shows it."""
    messages = [*chat.messages, {"role": "user", "text": text}]
    # The chat object stays as it was, because the turn adds the message itself.
    statement = update(Chat).where(Chat.id == chat.id).values(messages=messages)
    db.execute(statement, execution_options={"synchronize_session": False})
    db.commit()


def release_refused_chat(db: Session, chat: Chat) -> None:
    """Let the next message in. Its yes must not answer a question from before this one."""
    chat.busy_until = None
    chat.pending = None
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
