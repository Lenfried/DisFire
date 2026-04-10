import argparse
import asyncio
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import requests
from winsdk.windows.ui.notifications import NotificationKinds
from winsdk.windows.ui.notifications.management import (
    UserNotificationListener,
    UserNotificationListenerAccessStatus,
)


@dataclass(frozen=True)
class Config:
    discord_bot_token: str
    discord_channel_id: str
    keyphrases: list[str]
    match_mode: str
    poll_interval_seconds: float
    firefox_app_names: list[str]
    mention: str


def load_config(config_path: Path) -> Config:
    raw = json.loads(config_path.read_text(encoding="utf-8"))

    discord_bot_token = str(raw.get("discord_bot_token", "")).strip()
    discord_channel_id = str(raw.get("discord_channel_id", "")).strip()
    keyphrases = [str(k).strip() for k in raw.get("keyphrases", []) if str(k).strip()]
    match_mode = str(raw.get("match_mode", "any")).strip().lower()
    poll_interval_seconds = float(raw.get("poll_interval_seconds", 2))
    firefox_app_names = [
        str(name).strip() for name in raw.get("firefox_app_names", ["Mozilla Firefox", "Firefox"])
    ]
    mention = str(raw.get("mention", "")).strip()

    if not discord_bot_token:
        raise ValueError("config error: discord_bot_token is required")
    if not discord_channel_id:
        raise ValueError("config error: discord_channel_id is required")
    if not keyphrases:
        raise ValueError("config error: keyphrases must contain at least one phrase")
    if match_mode not in {"any", "all"}:
        raise ValueError("config error: match_mode must be 'any' or 'all'")
    if poll_interval_seconds <= 0:
        raise ValueError("config error: poll_interval_seconds must be > 0")

    return Config(
        discord_bot_token=discord_bot_token,
        discord_channel_id=discord_channel_id,
        keyphrases=keyphrases,
        match_mode=match_mode,
        poll_interval_seconds=poll_interval_seconds,
        firefox_app_names=firefox_app_names,
        mention=mention,
    )


def extract_notification_text(notification) -> str:
    chunks: list[str] = []
    visual = notification.visual
    if visual is None:
        return ""

    for binding in visual.get_bindings():
        for text_el in binding.get_text_elements():
            text = (text_el.text or "").strip()
            if text:
                chunks.append(text)

    return "\n".join(chunks)


def phrase_match(text: str, phrases: Iterable[str], mode: str) -> bool:
    lowered = text.casefold()
    lowered_phrases = [p.casefold() for p in phrases]

    if mode == "all":
        return all(p in lowered for p in lowered_phrases)
    return any(p in lowered for p in lowered_phrases)


def send_discord_message(discord_bot_token: str, discord_channel_id: str, content: str) -> None:
    url = f"https://discord.com/api/v10/channels/{discord_channel_id}/messages"
    headers = {
        "Authorization": f"Bot {discord_bot_token}",
        "Content-Type": "application/json",
    }
    response = requests.post(
        url,
        headers=headers,
        json={"content": content[:1900]},
        timeout=10,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Discord API failed: HTTP {response.status_code} - {response.text[:200]}")


def get_listener() -> UserNotificationListener:
    listener = UserNotificationListener.current
    if listener is None:
        raise RuntimeError("Windows notification listener is unavailable.")
    return listener


async def request_access(listener: UserNotificationListener) -> None:
    status = await listener.request_access_async()
    if status != UserNotificationListenerAccessStatus.ALLOWED:
        raise PermissionError(
            "Windows notification access denied. Open Settings > Privacy & security > Notifications and allow access."
        )


def make_dedup_key(user_notification) -> str:
    # Pairs notification id with app id so repeated polling does not resend duplicates.
    app_id = (user_notification.app_info.id or "").strip()
    return f"{app_id}:{user_notification.id}"


async def run(config: Config, dry_run: bool) -> None:
    listener = get_listener()  # now non-optional
    await request_access(listener)

    seen: set[str] = set()
    firefox_names_folded = [name.casefold() for name in config.firefox_app_names]

    print("watching firefox notifications...")
    print(f"keyphrases={config.keyphrases} mode={config.match_mode} poll={config.poll_interval_seconds}s")

    while True:
        notifications = await listener.get_notifications_async(NotificationKinds.TOAST)

        for item in notifications:
            dedup_key = make_dedup_key(item)
            if dedup_key in seen:
                continue

            app_name = ""
            app_info = getattr(item, "app_info", None)
            display_info = getattr(app_info, "display_info", None)
            if display_info is not None:
                app_name = display_info.display_name or ""

            if not any(name in app_name.casefold() for name in firefox_names_folded):
                continue

            text = extract_notification_text(item.notification)
            if not text:
                seen.add(dedup_key)
                continue

            if not phrase_match(text, config.keyphrases, config.match_mode):
                seen.add(dedup_key)
                continue

            message = (
                f"{config.mention}\n" if config.mention else ""
            ) + f"Firefox notification matched:\n{text}"

            if dry_run:
                print("[dry-run] matched notification:")
                print(message)
            else:
                send_discord_message(
                    config.discord_bot_token,
                    config.discord_channel_id,
                    message,
                )
                print("sent message to discord")

            seen.add(dedup_key)

        # Prevent unbounded growth for long-running sessions.
        if len(seen) > 10000:
            seen = set(list(seen)[-5000:])

        await asyncio.sleep(config.poll_interval_seconds)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Watch Windows Firefox notifications and post matches to Discord using a bot token."
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config JSON (default: config.json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print matches instead of sending to Discord",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = Path(args.config)

    if not config_path.exists():
        print(f"config not found: {config_path}")
        print("copy config.example.json to config.json and fill it in")
        return 1

    try:
        config = load_config(config_path)
    except Exception as exc:
        print(str(exc))
        return 1

    try:
        asyncio.run(run(config, dry_run=args.dry_run))
    except KeyboardInterrupt:
        print("stopped")
        return 0
    except Exception as exc:
        print(f"fatal error: {exc}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
