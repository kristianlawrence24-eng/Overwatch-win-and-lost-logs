import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

API = "https://overfast-api.tekrop.fr"
BATTLETAG = os.getenv("OVERWATCH_BATTLETAG", "Ttvleopard#2433")
HISTORY_FILE = Path("history.json")
MAX_RECORDS = 5000


def get_json(path, params=None):
    response = requests.get(
        f"{API}{path}",
        params=params,
        timeout=30,
        headers={"User-Agent": "TtvleopardOverwatchTracker/1.1"},
    )
    if response.status_code == 404:
        raise RuntimeError(
            f"OverFast returned 404 for {response.url}. "
            "The player may not be indexed, the BattleTag may be mistyped, "
            "or the Overwatch Career Profile may not be Public."
        )
    response.raise_for_status()
    return response.json()


def as_candidates(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        # Tolerate common API response wrappers.
        for key in ("players", "results", "data", "items"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def find_player_id():
    # Search first: the API may return the canonical BattleTag casing / player_id.
    search_term = BATTLETAG.strip()
    candidates = as_candidates(get_json("/players", {"name": search_term, "limit": 20}))

    if not candidates:
        # Some public search indexes respond better to the name without the suffix.
        name_only = search_term.split("#", 1)[0].strip()
        if name_only and name_only != search_term:
            candidates = as_candidates(
                get_json("/players", {"name": name_only, "limit": 20})
            )

    if not candidates:
        raise RuntimeError(
            f"No player results found for {search_term!r}. "
            "Check the BattleTag spelling and make sure Career Profile Visibility is Public."
        )

    target = search_term.replace("#", "-").casefold()
    # Prefer an exact BattleTag/player_id match, ignoring case.
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        possible = [
            candidate.get("player_id"),
            candidate.get("name"),
            candidate.get("username"),
        ]
        for value in possible:
            if isinstance(value, str) and value.replace("#", "-").casefold() == target:
                return candidate.get("player_id") or value.replace("#", "-")

    # If search returns only one candidate, use its canonical ID.
    if len(candidates) == 1 and isinstance(candidates[0], dict):
        only = candidates[0]
        player_id = only.get("player_id")
        if player_id:
            return player_id

    choices = []
    for candidate in candidates[:10]:
        if isinstance(candidate, dict):
            choices.append(
                str(candidate.get("player_id") or candidate.get("name") or candidate.get("username") or candidate)
            )
    raise RuntimeError(
        "The BattleTag search returned multiple possible profiles but no exact match. "
        "Search results: " + ", ".join(choices)
        + ". Check the BattleTag in the GitHub workflow environment variable."
    )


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
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")

    walk(summary)
    return ranks


def main():
    player_id = find_player_id()
    quoted = requests.utils.quote(str(player_id), safe="-")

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

    snapshot = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "battletag": BATTLETAG,
        "player_id": player_id,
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

    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if not isinstance(history, list):
                history = []
        except (json.JSONDecodeError, OSError):
            history = []
    else:
        history = []

    comparison_keys = ("wins", "losses", "games_played", "win_rate", "ranks")
    if not history or any(history[-1].get(key) != snapshot.get(key) for key in comparison_keys):
        history.append(snapshot)
        history = history[-MAX_RECORDS:]
        HISTORY_FILE.write_text(json.dumps(history, indent=2), encoding="utf-8")
        print(f"Saved new snapshot for {player_id}. Total history records: {len(history)}")
    else:
        print(f"Profile found ({player_id}); no tracked stats changed since previous poll.")


if __name__ == "__main__":
    main()
