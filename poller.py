import json
import os
import requests

from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import json
import os
import requests

from datetime import datetime, timezone
from pathlib import Path

API = "https://overfast-api.tekrop.fr"
BATTLETAG = os.getenv("OVERWATCH_BATTLETAG", "ttvleopard#2433")
PLAYER_ID = BATTLETAG.strip().replace("#", "-")
HISTORY_FILE = Path("history.json")
HEALTH_FILE = Path("health.json")
DAILY_STATS_FILE = Path("daily_stats.json")
DAILY_TIMEZONE = ZoneInfo("Europe/London")


def get_json(path, params=None):
    response = requests.get(
        f"{API}{path}",
        params=params,
        timeout=30,
        headers={"User-Agent": "TtvleopardOverwatchTracker/1.2"},
    )
    if response.status_code == 404:
        raise RuntimeError("Player not found. Check BattleTag and public profile visibility.")
    response.raise_for_status()
    return response.json()

def find_number(obj, names):
    wanted = {x.lower().replace("_", "").replace(" ", "") for x in names}
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key.lower().replace("_", "").replace(" ", "") in wanted and isinstance(value, (int, float)):
                return value
        for value in obj.values():
            found = find_number(value, names)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for value in obj:
            found = find_number(value, names)
            if found is not None:
                return found
    return None


def extract_ranks(summary):
    ranks = {}
    role_aliases = {"tank": ("tank",), "damage": ("damage", "dps"), "support": ("support",)}
    tiers = ("bronze", "silver", "gold", "platinum", "diamond", "master", "grandmaster", "champion")

    def walk(value, path=""):
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}" if path else key
                low_path = child_path.lower()
                for role, aliases in role_aliases.items():
                    if any(alias in low_path for alias in aliases) and isinstance(child, (str, int, float)):
                        text = str(child)
                        if any(tier in text.lower() for tier in tiers) or text.isdigit():
                            ranks[role.title()] = text
                walk(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")
    walk(summary)
    return ranks


def write_health(status, message, checked_at=None):
    payload = {
        "status": status,
        "checked_at": checked_at or datetime.now(timezone.utc).isoformat(),
        "message": message,
        "battletag": BATTLETAG,
    }
    HEALTH_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def update_daily_stats(wins, losses, checked_at):
    if wins is None or losses is None:
        return

    today = datetime.now(DAILY_TIMEZONE).date().isoformat()
    try:
        previous = json.loads(DAILY_STATS_FILE.read_text(encoding="utf-8"))
        if not isinstance(previous, dict):
            previous = {}
    except (json.JSONDecodeError, OSError):
        previous = {}

    if previous.get("date") != today:
        baseline_wins = wins
        baseline_losses = losses
    else:
        baseline_wins = previous.get("baseline_wins", wins)
        baseline_losses = previous.get("baseline_losses", losses)
        if wins < baseline_wins:
            baseline_wins = wins
        if losses < baseline_losses:
            baseline_losses = losses

    payload = {
        "date": today,
        "timezone": "Europe/London",
        "wins": max(0, wins - baseline_wins),
        "losses": max(0, losses - baseline_losses),
        "profile_wins": wins,
        "profile_losses": losses,
        "baseline_wins": baseline_wins,
        "baseline_losses": baseline_losses,
        "checked_at": checked_at,
    }
    DAILY_STATS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main():
    quoted = requests.utils.quote(PLAYER_ID, safe="-")
    summary = get_json(f"/players/{quoted}/summary")
    stats = get_json(
        f"/players/{quoted}/stats/summary",
        {"gamemode": "competitive", "platform": "console"},
    )

    wins = find_number(stats, ["games_won", "gamesWon", "wins"])
    played = find_number(stats, ["games_played", "gamesPlayed"])
    losses = find_number(stats, ["games_lost", "gamesLost", "losses"])
    if losses is None and wins is not None and played is not None and played >= wins:
        losses = played - wins

    win_rate = find_number(stats, ["winrate", "win_rate", "winRate"])
    if win_rate is None and wins is not None and losses is not None and wins + losses:
        win_rate = round(100 * wins / (wins + losses), 2)

    checked_at = datetime.now(timezone.utc).isoformat()
    snapshot = {
        "checked_at": checked_at,
        "battletag": BATTLETAG,
        "player_id": PLAYER_ID,
        "platform": "console",
        "gamemode": "competitive",
        "wins": wins,
        "losses": losses,
        "games_played": played,
        "win_rate": win_rate,
        "ranks": extract_ranks(summary),
        "profile_summary": summary,
        "stats_summary": stats,
    }

    try:
        history = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else []
        if not isinstance(history, list):
            history = []
    except (json.JSONDecodeError, OSError):
        history = []

    compare = ("wins", "losses", "games_played", "win_rate", "ranks")
    if not history or any(history[-1].get(key) != snapshot.get(key) for key in compare):
        history.append(snapshot)
        HISTORY_FILE.write_text(json.dumps(history[-5000:], indent=2), encoding="utf-8")
        print(f"Saved updated profile for {PLAYER_ID}.")
    else:
        print(f"Profile found for {PLAYER_ID}; no tracked values changed.")

    # This timestamp advances on every successful poll, even when stats are unchanged.
    update_daily_stats(wins, losses, checked_at)
    write_health("success", "Profile check completed successfully.", checked_at)
    print(f"Health status updated at {checked_at}.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Preserve the failure signal for the dashboard and overlay, then fail the job.
        try:
            write_health("error", f"{type(exc).__name__}: {exc}")
        except Exception as health_exc:
            print(f"Could not write health status: {health_exc}")
        raise
