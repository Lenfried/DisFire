# Firefox Notification -> Discord Bot

Watches **Windows notifications** from Firefox and sends a Discord message when notification text contains user-defined keyphrases. Work in progress.

## How it works

- Polls Windows toast notifications using `winsdk`
- Filters notifications where app name matches Firefox (`Mozilla Firefox` by default)
- Checks text against your `keyphrases` (`any` or `all` match mode)
- Sends a message to a Discord channel using a bot token + channel ID

## Requirements

- Windows 10/11
- Python 3.10+
- Firefox notifications enabled in Windows Action Center
- A Discord bot token and target channel ID
- Bot must have permission to send messages in that channel

## Setup

1. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies:

```powershell
pip install -r requirements.txt
```

3. Create your config file:

```powershell
Copy-Item config.example.json config.json
```

4. Edit `config.json`:

```json
{
  "discord_bot_token": "YOUR_DISCORD_BOT_TOKEN",
  "discord_channel_id": "123456789012345678",
  "keyphrases": ["urgent", "build failed"],
  "match_mode": "any",
  "poll_interval_seconds": 2,
  "firefox_app_names": ["Mozilla Firefox", "Firefox"],
  "mention": ""
}
```

### Config fields

- `discord_bot_token`: Discord bot token (keep this secret)
- `discord_channel_id`: target Discord text channel ID
- `keyphrases`: phrases to search in notification text
- `match_mode`: `any` (at least one phrase) or `all` (all phrases)
- `poll_interval_seconds`: scan interval
- `firefox_app_names`: accepted app display names (case-insensitive)
- `mention`: optional text prefix (for example `@here`)

## Run

Dry run (no Discord sends):

```powershell
python bot.py --dry-run
```

Normal mode:

```powershell
python bot.py
```

Optional config path:

```powershell
python bot.py --config my-config.json
```

## Notes

- First run may prompt for notification access permissions.
- If access is denied, allow notification access in Windows Privacy settings and rerun.
- Discord messages are capped to avoid payload errors.
- Do not commit `config.json`; it contains your bot token.
