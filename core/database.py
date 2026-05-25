"""MongoDB persistence layer for roleplay sessions.

Uses motor (async MongoDB driver) to persist sessions so they survive
bot restarts. Each session document stores all data needed to reconstruct
an RPSession in memory.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from core.characters import CHARACTERS_BY_KEY, Character
from core.history import HistoryMessage, RollingHistory

logger = logging.getLogger(__name__)

COLLECTION_SESSIONS = "rp_sessions"


class Database:
    """Async MongoDB wrapper for session persistence."""

    def __init__(self, mongo_uri: str, db_name: str = "ai_roleplay") -> None:
        self._client: AsyncIOMotorClient = AsyncIOMotorClient(mongo_uri)
        self._db: AsyncIOMotorDatabase = self._client[db_name]

    @property
    def db(self) -> AsyncIOMotorDatabase:
        return self._db

    async def ping(self) -> bool:
        """Test connectivity."""
        try:
            await self._client.admin.command("ping")
            return True
        except Exception:
            logger.exception("MongoDB ping failed")
            return False

    async def close(self) -> None:
        self._client.close()

    # ---- Session CRUD -------------------------------------------------------

    async def save_session(
        self,
        *,
        channel_id: int,
        user_id: int,
        guild_id: int,
        role: str,
        character_key: str,
        user_display_name: str,
        history_maxlen: int,
        system_prompt: str,
        messages: list[dict[str, str]],
        last_ai_message_id: Optional[int] = None,
    ) -> None:
        """Upsert a session document."""
        doc: dict[str, Any] = {
            "channel_id": channel_id,
            "user_id": user_id,
            "guild_id": guild_id,
            "role": role,
            "character_key": character_key,
            "user_display_name": user_display_name,
            "history_maxlen": history_maxlen,
            "system_prompt": system_prompt,
            "messages": messages,
            "last_ai_message_id": last_ai_message_id,
        }
        await self._db[COLLECTION_SESSIONS].update_one(
            {"channel_id": channel_id},
            {"$set": doc},
            upsert=True,
        )

    async def update_history(
        self,
        channel_id: int,
        messages: list[dict[str, str]],
        last_ai_message_id: Optional[int] = None,
    ) -> None:
        """Update only the history and last_ai_message_id for a session."""
        update: dict[str, Any] = {"messages": messages}
        if last_ai_message_id is not None:
            update["last_ai_message_id"] = last_ai_message_id
        await self._db[COLLECTION_SESSIONS].update_one(
            {"channel_id": channel_id},
            {"$set": update},
        )

    async def delete_session(self, channel_id: int) -> None:
        """Remove a session from the database."""
        await self._db[COLLECTION_SESSIONS].delete_one({"channel_id": channel_id})

    async def load_all_sessions(self) -> list[dict[str, Any]]:
        """Load all persisted sessions."""
        cursor = self._db[COLLECTION_SESSIONS].find({})
        return await cursor.to_list(length=None)

    # ---- Reconstruction helpers ---------------------------------------------

    @staticmethod
    def reconstruct_history(
        doc: dict[str, Any],
    ) -> Optional[RollingHistory]:
        """Rebuild a RollingHistory from a stored document."""
        system_prompt: str = doc.get("system_prompt", "")
        maxlen: int = doc.get("history_maxlen", 50)
        raw_messages: list[dict[str, str]] = doc.get("messages", [])

        if not system_prompt:
            return None

        history = RollingHistory(system_prompt=system_prompt, maxlen=maxlen)
        for msg in raw_messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if role == "user":
                history.add_user(content)
            elif role == "assistant":
                history.add_assistant(content)
        return history

    @staticmethod
    def reconstruct_character(doc: dict[str, Any]) -> Optional[Character]:
        """Rebuild a Character from a stored document."""
        key = doc.get("character_key", "")
        return CHARACTERS_BY_KEY.get(key)
