"""AI Roleplay Discord bot entrypoint.

Run with: ``python bot.py``

Requires environment variables:
    DISCORD_TOKEN, OPENROUTER_API_KEY, MONGO_URI  (see .env.example).
"""

from __future__ import annotations

import logging
import sys

import disnake
from disnake.ext import commands

from config import Settings, load_settings
from core.database import Database
from core.groq_client import GroqClient
from core.sessions import RPSession, SessionStore


logger = logging.getLogger("ai_roleplay")


class RoleplayBot(commands.InteractionBot):
    def __init__(self, *, settings: Settings) -> None:
        intents = disnake.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.guilds = True

        kwargs: dict[str, object] = {"intents": intents}
        if settings.dev_guild_ids:
            kwargs["test_guilds"] = settings.dev_guild_ids
        super().__init__(**kwargs)  # type: ignore[arg-type]

        self.settings = settings
        self.sessions = SessionStore()
        self.db = Database(settings.mongo_uri)
        self.groq = GroqClient(
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            timeout_seconds=settings.openrouter_timeout_seconds,
        )

    async def on_ready(self) -> None:
        if self.user is None:
            return
        logger.info("Logged in as %s (id=%s).", self.user, self.user.id)
        logger.info("Using OpenRouter model: %s", self.settings.openrouter_model)

        # Restore persisted sessions from MongoDB
        await self._restore_sessions()

    async def _restore_sessions(self) -> None:
        """Load all sessions from MongoDB and rebuild in-memory state."""
        try:
            docs = await self.db.load_all_sessions()
        except Exception:
            logger.exception("Failed to load sessions from MongoDB")
            return

        restored = 0
        for doc in docs:
            character = Database.reconstruct_character(doc)
            if character is None:
                logger.warning(
                    "Skipping session for channel %s: unknown character key %r",
                    doc.get("channel_id"),
                    doc.get("character_key"),
                )
                continue

            history = Database.reconstruct_history(doc)
            if history is None:
                logger.warning(
                    "Skipping session for channel %s: could not rebuild history",
                    doc.get("channel_id"),
                )
                continue

            session = RPSession(
                channel_id=doc["channel_id"],
                user_id=doc["user_id"],
                guild_id=doc["guild_id"],
                role=doc["role"],
                character=character,
                history=history,
                user_display_name=doc.get("user_display_name", "Trainer"),
                last_ai_message_id=doc.get("last_ai_message_id"),
            )
            self.sessions.add(session)
            restored += 1

        logger.info("Restored %d session(s) from MongoDB.", restored)

    async def close(self) -> None:
        try:
            await self.db.close()
        except Exception:
            logger.exception("Failed to close MongoDB connection")
        try:
            await self.groq.aclose()
        finally:
            await super().close()


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    # disnake is noisy at DEBUG; keep it at INFO.
    logging.getLogger("disnake").setLevel(logging.INFO)


def main() -> None:
    _configure_logging()
    try:
        settings = load_settings()
    except RuntimeError as exc:
        logger.error("%s", exc)
        sys.exit(1)

    bot = RoleplayBot(settings=settings)
    bot.load_extension("cogs.setup_rp")
    bot.load_extension("cogs.roleplay")

    try:
        bot.run(settings.discord_token)
    except disnake.LoginFailure:
        logger.error("Invalid DISCORD_TOKEN — check your .env file.")
        sys.exit(2)
    except disnake.PrivilegedIntentsRequired:
        logger.error(
            "This bot requires the SERVER MEMBERS and MESSAGE CONTENT privileged intents. "
            "Enable them at https://discord.com/developers/applications under your bot's "
            "'Bot' tab → Privileged Gateway Intents."
        )
        sys.exit(3)


if __name__ == "__main__":
    main()
