import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://overfast-api.tekrop.fr"
BATTLETAG = os.getenv("OVERWATCH_BATTLETAG", "Ttvleopard#2433")
PLATFORM = "console"
GAMEMODE = "competitive"
HISTORY_FILE = Path("history.json")
MAX_RECORDS = 5000


def get_json(url, params=None):
    response = requests.get(
        url, params=params, timeout=30,
        headers={"User-Agent": "TtvleopardOverwatchTracker/1.0"}
    )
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
    # Keep the original profile fields available in the dashboard as well.
    ranks = {}
    role_aliases = {
        "tank": ("tank",),
        "damage": ("damage", "dps"),
        "support": ("support",),
    }
    tiers = ("bronze", "silver", "gold", "platinum", "diamond",
             "master", "grandmaster", "champion")
    def walk(value, path=""):
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}" if path else key
                low_path = child_path.lower()
                for role, aliases in role_aliases.items():
                    if any(alias in low_path for alias in aliases):
                        if isinstance(child, (str, int, float)):
                            text = str(child)
                            if any(tier in text.lower() for tier in tiers) or text.isdigit():
                                ranks[role.title()] = text
                walk(child, child_path)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                walk(child, f"{path}[{i}]")
    walk(summary)
    return ranks


def main():
    # OverFast expects the # in a BattleTag to be replaced with a hyphen.
    player_id = BATTLETAG.strip().replace("#", "-").replace(" ", "")
    quoted = requests.utils.quote(player_id, safe="-")
    summary = get_json(f"{API}/players/{quoted}/summary")
    stats = get_json(
        f"{API}/players/{quoted}/stats/summary",
        {"gamemode": GAMEMODE, "platform": PLATFORM}
    )

    wins = find_number(stats, ["games_won", "gamesWon", "wins"])
    played = find_number(stats, ["games_played", "gamesPlayed"])
    losses = find_number(stats, ["games_lost", "gamesLost", "losses"])
    if losses is None and wins is not None and played is not None and played >= wins:
        losses = played - wins

    win_rate = find_number(stats, ["winrate", "win_rate", "winRate"])
    if win_rate is None and wins is not None and losses is not None and wins + losses:
        win_rate = round(100 * wins / (wins + losses), 2)

    snapshot = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "battletag": BATTLETAG,
        "platform": PLATFORM,
        "gamemode": GAMEMODE,
        "wins": wins,
        "losses": losses,
        "games_played": played,
        "win_rate": win_rate,
        "ranks": extract_ranks(summary),
        "profile_summary": summary,
        "stats_summary": stats,
    }

    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if not isinstance(history, list):
                history = []
        except (json.JSONDecodeError, OSError):
            history = []
    else:
        history = []

    # Avoid writing duplicate snapshots when the public profile has not changed.
    comparison_keys = ("wins", "losses", "games_played", "win_rate", "ranks")
    if not history or any(history[-1].get(k) != snapshot.get(k) for k in comparison_keys):
        history.append(snapshot)
        history = history[-MAX_RECORDS:]
        HISTORY_FILE.write_text(json.dumps(history, indent=2), encoding="utf-8")
        print(f"Saved new snapshot. Total history records: {len(history)}")
    else:
        print("No profile changes since the previous successful poll; history unchanged.")


if __name__ == "__main__":
    main()
