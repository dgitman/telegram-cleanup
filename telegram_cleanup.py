#!/usr/bin/env python3
"""
telegram_cleanup.py — Delete Telegram messages older than 90 days.

Skips chat ID 486059913 (https://web.telegram.org/k/#486059913).

Setup:
    pip install telethon
    python telegram_cleanup.py

API credentials: https://my.telegram.org → API development tools
"""

import asyncio
import sys
from datetime import datetime, timezone, timedelta

try:
    from telethon import TelegramClient
    from telethon.tl.types import (
        User, Chat, Channel,
        InputPeerUser, InputPeerChat, InputPeerChannel,
    )
    from telethon.errors import (
        ChatAdminRequiredError, MessageDeleteForbiddenError,
        FloodWaitError,
    )
except ImportError:
    sys.exit("Telethon not found. Run: pip install telethon")

# ── Config ────────────────────────────────────────────────────────────────────
EXCLUDE_CHAT_IDS = {486059913}          # chats to leave untouched
DAYS = 90                               # delete messages older than this
BATCH_SIZE = 100                        # Telegram API limit per delete call
DRY_RUN = False                         # set True to preview without deleting
SESSION_NAME = "tg_cleanup"             # local session file name
# ─────────────────────────────────────────────────────────────────────────────


def cutoff_date() -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=DAYS)


async def delete_old_messages(client, dialog, cutoff: datetime) -> int:
    """Delete messages older than cutoff in one dialog. Returns count deleted."""
    entity = dialog.entity
    chat_id = getattr(entity, "id", None)
    name = dialog.name or f"ID:{chat_id}"

    if chat_id in EXCLUDE_CHAT_IDS:
        print(f"  ⏭  Skipping excluded chat: {name}")
        return 0

    print(f"\n📁  {name}  (ID: {chat_id})")

    # Collect IDs of messages older than cutoff
    old_ids = []
    try:
        async for msg in client.iter_messages(entity, offset_date=cutoff):
            # iter_messages with offset_date returns messages BEFORE cutoff
            old_ids.append(msg.id)
    except Exception as exc:
        print(f"     ⚠  Could not read messages: {exc}")
        return 0

    if not old_ids:
        print("     ✓  Nothing to delete.")
        return 0

    print(f"     Found {len(old_ids)} messages before {cutoff.date()}")

    if DRY_RUN:
        print("     [DRY RUN] Would delete these messages.")
        return len(old_ids)

    deleted = 0
    for i in range(0, len(old_ids), BATCH_SIZE):
        batch = old_ids[i : i + BATCH_SIZE]
        try:
            # revoke=True deletes for both sides in private chats
            await client.delete_messages(entity, batch, revoke=True)
            deleted += len(batch)
            print(f"     Deleted {deleted}/{len(old_ids)}…", end="\r")
        except ChatAdminRequiredError:
            print(f"\n     ⚠  Need admin rights to delete in {name}. Skipping rest.")
            break
        except MessageDeleteForbiddenError:
            print(f"\n     ⚠  Some messages can't be deleted (not yours or channel). Skipping rest.")
            break
        except FloodWaitError as e:
            print(f"\n     ⏳ Rate limited — waiting {e.seconds}s…")
            await asyncio.sleep(e.seconds + 1)
            # Retry this batch
            try:
                await client.delete_messages(entity, batch, revoke=True)
                deleted += len(batch)
            except Exception:
                pass
        except Exception as exc:
            print(f"\n     ⚠  Error on batch: {exc}")
            break
        await asyncio.sleep(0.3)  # gentle rate limiting

    print(f"     ✓  Deleted {deleted} messages.       ")
    return deleted


async def main():
    print("=" * 60)
    print("  Telegram Cleanup — messages older than 90 days")
    print("=" * 60)
    if DRY_RUN:
        print("  *** DRY RUN MODE — nothing will be deleted ***")
    print(f"  Cutoff: {cutoff_date().date()}  (90 days ago)")
    print(f"  Excluded chat IDs: {EXCLUDE_CHAT_IDS}")
    print("=" * 60)

    api_id   = input("\nEnter your API ID  (from my.telegram.org): ").strip()
    api_hash = input("Enter your API Hash (from my.telegram.org): ").strip()

    if not api_id.isdigit():
        sys.exit("API ID must be a number.")

    async with TelegramClient(SESSION_NAME, int(api_id), api_hash) as client:
        await client.start()
        me = await client.get_me()
        print(f"\nLogged in as: {me.first_name} (@{me.username})\n")

        cutoff = cutoff_date()
        dialogs = await client.get_dialogs()
        print(f"Found {len(dialogs)} dialogs.\n")

        total_deleted = 0
        for dialog in dialogs:
            total_deleted += await delete_old_messages(client, dialog, cutoff)

        print("\n" + "=" * 60)
        action = "Would delete" if DRY_RUN else "Deleted"
        print(f"  Done! {action} {total_deleted} messages total.")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())