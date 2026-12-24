
import json
import base64
from pathlib import Path
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import requests
from streamlit_autorefresh import st_autorefresh


# --------------------------------------------------
# PAGE SETTINGS
# --------------------------------------------------

st.set_page_config(
    page_title="Ttvleopard | Overwatch Tracker",
    page_icon="🎮",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background: radial-gradient(
        ellipse at top,
        #252b3b 0%,
        #10131c 58%,
        #090b11 100%
    );
    color: #f3f5fa;
}

html, body,
[data-testid="stMarkdownContainer"],
[data-testid="stMetricLabel"],
[data-testid="stMetricValue"],
p, label, h1, h2, h3, h4 {
    color: #f3f5fa !important;
}

[data-testid="stMetric"] {
    background: rgba(255,255,255,.075);
    border: 1px solid rgba(255,255,255,.14);
    padding: 16px;
    border-radius: 14px;
}

[data-testid="stMetricValue"] {
    font-weight: 800;
}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# FILES AND GITHUB SETTINGS
# --------------------------------------------------

HISTORY_FILE = Path("history.json")
DAILY_STATS_FILE = Path("daily_stats.json")

DEFAULT_REPO = "kristianlawrence24-eng/Overwatch-win-and-lost-logs"
MATCHES_PATH = "manual_matches.json"

HEALTH_URL = (
    "https://raw.githubusercontent.com/"
    "kristianlawrence24-eng/Overwatch-win-and-lost-logs/"
    "main/health.json"
)


def github_settings():
    try:
        token = st.secrets["GITHUB_TOKEN"]
    except Exception:
        token = None

    try:
        repo = st.secrets.get("GITHUB_REPO", DEFAULT_REPO)
        branch = st.secrets.get("GITHUB_BRANCH", "main")
    except Exception:
        repo = DEFAULT_REPO
        branch = "main"

    return token, repo, branch


def github_read_matches():
    token, repo, branch = github_settings()

    if not token:
        return [], None, "GitHub storage is not configured yet."

    url = f"https://api.github.com/repos/{repo}/contents/{MATCHES_PATH}"

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            params={"ref": branch},
            timeout=20
        )

        if response.status_code == 404:
            return [], None, None

        if not response.ok:
            return (
                [],
                None,
                f"GitHub read failed ({response.status_code}): "
                f"{response.text[:250]}"
            )

        data = response.json()
        raw = base64.b64decode(data["content"]).decode("utf-8")
        matches = json.loads(raw)

        if not isinstance(matches, list):
            matches = []

        return matches, data.get("sha"), None

    except Exception as exc:
        return [], None, f"Could not read GitHub match log: {exc}"


def github_save_matches(matches):
    token, repo, branch = github_settings()

    if not token:
        return False, (
            "GitHub storage is not configured. "
            "Add GITHUB_TOKEN to Streamlit Secrets."
        )

    url = f"https://api.github.com/repos/{repo}/contents/{MATCHES_PATH}"

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    try:
        current = requests.get(
            url,
            headers=headers,
            params={"ref": branch},
            timeout=20
        )

        if current.status_code not in (200, 404):
            return False, (
                f"GitHub check failed ({current.status_code}): "
                f"{current.text[:250]}"
            )

        sha = current.json().get("sha") if current.status_code == 200 else None

        content = base64.b64encode(
            json.dumps(matches, indent=2).encode("utf-8")
        ).decode("ascii")

        payload = {
            "message": "Update Overwatch manual match log",
            "content": content,
            "branch": branch
        }

        if sha:
            payload["sha"] = sha

        response = requests.put(
            url,
            headers=headers,
            json=payload,
            timeout=20
        )

        if response.ok:
            return True, "Match log saved permanently to GitHub."

        return False, (
            f"GitHub save failed ({response.status_code}): "
            f"{response.text[:300]}"
        )

    except Exception as exc:
        return False, f"GitHub save error: {exc}"


# --------------------------------------------------
# DATA LOADING
# --------------------------------------------------

def load_health():
    try:
        response = requests.get(
            HEALTH_URL,
            params={"t": datetime.now(timezone.utc).timestamp()},
            timeout=10,
            headers={"Cache-Control": "no-cache"}
        )

        response.raise_for_status()
        data = response.json()

        return data if isinstance(data, dict) else None

    except Exception:
        return None


def load_history():
    try:
        data = (
            json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if HISTORY_FILE.exists()
            else []
        )

        return data if isinstance(data, list) else []

    except (OSError, json.JSONDecodeError):
        return []


def load_daily_stats():
    try:
        data = json.loads(
            DAILY_STATS_FILE.read_text(encoding="utf-8")
        )

        return data if isinstance(data, dict) else {}

    except (OSError, json.JSONDecodeError):
        return {}


def get_general_stats(stats):
    if not isinstance(stats, dict):
        return None, None

    general = stats.get("general") or {}

    if not isinstance(general, dict):
        return None, None

    games = general.get(
        "games_played",
        general.get("gamesPlayed")
    )

    rate = general.get(
        "winrate",
        general.get("win_rate", general.get("winRate"))
    )

    return games, rate


# --------------------------------------------------
# LOAD DASHBOARD DATA
# --------------------------------------------------

history = load_history()
health = load_health()

st_autorefresh(
    interval=60_000,
    key="dashboard_refresh"
)

if not history:
    st.info(
        "Waiting for the first successful cloud snapshot. "
        "Check GitHub Actions."
    )
    st.stop()


latest = history[-1]

summary = latest.get("profile_summary") or {}
stats = latest.get("stats_summary") or {}

daily_stats = load_daily_stats()

today_uk = datetime.now(
    ZoneInfo("Europe/London")
).date().isoformat()

daily_is_current = daily_stats.get("date") == today_uk

saved_matches, matches_sha, matches_error = github_read_matches()

if matches_error:
    st.warning(matches_error)

token, _, _ = github_settings()
token_configured = bool(token)


# --------------------------------------------------
# AUTOMATIC DAILY RESULTS
# --------------------------------------------------

st.markdown("## Today's automatic profile results")

total_wins, total_losses, total_games = st.columns(3)

total_wins.metric(
    "WINS TODAY",
    daily_stats.get("wins", 0) if daily_is_current else 0
)

total_losses.metric(
    "LOSSES TODAY",
    daily_stats.get("losses", 0) if daily_is_current else 0
)

total_games.metric(
    "PROFILE GAMES PLAYED",
    latest.get("games_played")
    if latest.get("games_played") is not None
    else "—"
)

st.caption(
    "Daily results are calculated from changes in the public profile "
    "and reset at midnight UK time. Profile updates can lag behind matches."
)


# --------------------------------------------------
# QUICK LOG BUTTONS
# --------------------------------------------------

st.markdown("### Quick log a result")

quick_win, quick_loss = st.columns(2)

if quick_win.button(
    "Record Win",
    use_container_width=True,
    disabled=not token_configured
):
    entry = {
        "Date": today_uk,
        "Result": "Win",
        "Map": "",
        "Hero": "",
        "Notes": "",
        "Saved at UTC": datetime.now(timezone.utc).isoformat()
    }

    ok, message = github_save_matches(saved_matches + [entry])

    if ok:
        st.success("Win recorded.")
        st.rerun()
    else:
        st.error(message)


if quick_loss.button(
    "Record Loss",
    use_container_width=True,
    disabled=not token_configured
):
    entry = {
        "Date": today_uk,
        "Result": "Loss",
        "Map": "",
        "Hero": "",
        "Notes": "",
        "Saved at UTC": datetime.now(timezone.utc).isoformat()
    }

    ok, message = github_save_matches(saved_matches + [entry])

    if ok:
        st.success("Loss recorded.")
        st.rerun()
    else:
        st.error(message)


if not token_configured:
    st.caption(
        "Add GITHUB_TOKEN to Streamlit Secrets "
        "to enable permanent match logging."
    )


# --------------------------------------------------
# AUTOMATICALLY DETECTED ACTIVITY
# --------------------------------------------------

activity = []

for previous, current in zip(history, history[1:]):

    old_games, old_rate = get_general_stats(
        previous.get("stats_summary") or {}
    )

    new_games, new_rate = get_general_stats(
        current.get("stats_summary") or {}
    )

    if old_games is None or new_games is None:
        continue

    delta = round(new_games - old_games)

    if delta <= 0:
        continue

    old_wins = (
        round(old_games * old_rate / 100)
        if old_rate is not None
        else None
    )

    new_wins = (
        round(new_games * new_rate / 100)
        if new_rate is not None
        else None
    )

    win_delta = (
        max(0, new_wins - old_wins)
        if old_wins is not None and new_wins is not None
        else None
    )

    loss_delta = (
        max(0, delta - win_delta)
        if win_delta is not None
        else None
    )

    activity.append({
        "From": previous.get("checked_at", ""),
        "To": current.get("checked_at", ""),
        "Games added": delta,
        "Estimated wins": win_delta,
        "Estimated losses": loss_delta,
        "Note": (
            "Aggregate change between profile checks; "
            "not an individual match feed"
        )
    })


st.markdown("## 🕒 Automatically detected activity")

if activity:
    st.dataframe(
        pd.DataFrame(activity).sort_values(
            "To",
            ascending=False
        ),
        use_container_width=True,
        hide_index=True
    )
else:
    st.info(
        "No increase in the published games-played total "
        "has been detected between saved snapshots yet."
    )


# --------------------------------------------------
# MANUAL MATCH ENTRY
# --------------------------------------------------

st.markdown("## 📝 Match-by-match log")

st.write(
    "Record your matches manually here. "
    "Automatic profile changes are shown separately above."
)

with st.form("add_match", clear_on_submit=True):

    left, right = st.columns(2)

    match_date = left.date_input(
        "Match date",
        value=date.fromisoformat(today_uk)
    )

    result = right.selectbox(
        "Result",
        ["Win", "Loss", "Draw"]
    )

    left2, right2 = st.columns(2)

    map_name = left2.text_input(
        "Map (optional)",
        placeholder="e.g. King's Row"
    )

    hero_name = right2.text_input(
        "Hero (optional)",
        placeholder="e.g. D.Va"
    )

    notes = st.text_input(
        "Notes (optional)",
        placeholder="Role, rank change, or anything to remember"
    )

    submitted = st.form_submit_button(
        "Save match permanently",
        disabled=not token_configured
    )

    if submitted:

        new_entry = {
            "Date": match_date.isoformat(),
            "Result": result,
            "Map": map_name,
            "Hero": hero_name,
            "Notes": notes,
            "Saved at UTC": datetime.now(timezone.utc).isoformat()
        }

        updated_matches = saved_matches + [new_entry]

        with st.spinner("Saving match to GitHub..."):
            ok, message = github_save_matches(updated_matches)

        if ok:
            st.success(message)
            st.rerun()
        else:
            st.error(message)


# --------------------------------------------------
# MATCH STATISTICS AND MATCH TABLE
# --------------------------------------------------

if saved_matches:

    matches_df = pd.DataFrame(saved_matches)

    wins_count = (
        int((matches_df["Result"] == "Win").sum())
        if "Result" in matches_df
        else 0
    )

    losses_count = (
        int((matches_df["Result"] == "Loss").sum())
        if "Result" in matches_df
        else 0
    )

    played_count = len(matches_df)

    match_rate = (
        wins_count / (wins_count + losses_count) * 100
        if wins_count + losses_count
        else 0
    )

    x, y, z = st.columns(3)

    x.metric("LOGGED MATCHES", played_count)

    y.metric(
        "LOGGED WINS / LOSSES",
        f"{wins_count} / {losses_count}"
    )

    z.metric(
        "LOGGED WIN RATE",
        f"{match_rate:.1f}%"
    )

    st.dataframe(
        matches_df.iloc[::-1],
        use_container_width=True,
        hide_index=True
    )

    st.download_button(
        "Download match log (CSV)",
        matches_df.to_csv(index=False).encode("utf-8"),
        file_name="ttvleopard_match_log.csv",
        mime="text/csv"
    )


    # ----------------------------------------------
    # DELETE INCORRECT MATCHES
    # ----------------------------------------------

    st.markdown("### 🗑️ Remove an incorrect match")

    delete_options = {}

    for i, match in enumerate(saved_matches):

        label = (
            f"Entry {i + 1} | "
            f"{match.get('Date', 'Unknown date')} | "
            f"{match.get('Result', 'Unknown')} | "
            f"{match.get('Map', '')} | "
            f"{match.get('Hero', '')}"
        )

        delete_options[label] = i

    selected_entries = st.multiselect(
        "Select the match entries you want to remove",
        options=list(delete_options.keys()),
        help="You can select more than one match."
    )

    if st.button(
        "🗑️ Delete selected matches permanently",
        disabled=not selected_entries or not token_configured,
        type="primary"
    ):

        indexes_to_delete = {
            delete_options[label]
            for label in selected_entries
        }

        updated_matches = [
            match
            for i, match in enumerate(saved_matches)
            if i not in indexes_to_delete
        ]

        with st.spinner("Updating GitHub match log..."):

            ok, message = github_save_matches(updated_matches)

        if ok:
            st.success(
                f"Successfully deleted {len(indexes_to_delete)} match(es)."
            )
            st.rerun()
        else:
            st.error(message)

else:

    st.caption(
        "No matches saved yet. Entries will be stored in your GitHub "
        "repository and survive app restarts."
    )


# --------------------------------------------------
# DOWNLOAD AUTOMATIC PROFILE HISTORY
# --------------------------------------------------

st.download_button(
    "Download automatic profile history (JSON)",
    json.dumps(history, indent=2).encode("utf-8"),
    file_name="ttvleopard_overwatch_history.json",
    mime="application/json"
)


# --------------------------------------------------
# LAST UPDATE
# --------------------------------------------------

try:

    last_time = datetime.fromisoformat(
        latest["checked_at"]
    ).astimezone()

    st.caption(
        f"Last statistics change: "
        f"{last_time.strftime('%d %b %Y, %H:%M:%S %Z')} "
        f"· {len(history)} saved change snapshots"
    )

except Exception:
    pass


# --------------------------------------------------
# PROFILE AND API DETAILS
# --------------------------------------------------

with st.expander("Profile/API details"):

    st.json({
        "competitive": summary.get("competitive", {}),
        "general_stats": stats.get("general", {})
    })


st.caption(
    "Unofficial tracker using public OverFast career-profile data. "
    "It does not connect directly to Xbox Live or observe matches "
    "in progress. Profile data may be delayed or cached; "
    "GitHub scheduled runs are best-effort."
)


# --------------------------------------------------
# PERMANENT STORAGE SETUP
# --------------------------------------------------

with st.expander("Set up permanent match storage (one-time setup)"):

    st.markdown("""
    1. In GitHub, create a fine-grained personal access token
       for this repository.
    2. Give it **Contents: Read and write** permission.
    3. In Streamlit, open **Manage app → Settings → Secrets**.
    4. Add your settings below. Keep your token private.

    ```toml
    GITHUB_TOKEN = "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"
    GITHUB_REPO = "kristianlawrence24-eng/Overwatch-win-and-lost-logs"
    GITHUB_BRANCH = "main"
    ```

    5. Save your secrets and reboot the Streamlit app.
    """)
