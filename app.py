import json
import base64
from pathlib import Path
from datetime import datetime, timezone, date

import pandas as pd
import plotly.express as px
import streamlit as st
import requests
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Ttvleopard | Overwatch Tracker", page_icon="🎮", layout="wide")

st.markdown("""
<style>
.stApp {background: radial-gradient(ellipse at top, #252b3b 0%, #10131c 58%, #090b11 100%); color:#f3f5fa;}
html, body, [data-testid="stMarkdownContainer"], [data-testid="stMetricLabel"],
[data-testid="stMetricValue"], p, label, h1, h2, h3, h4 {color:#f3f5fa !important;}
[data-testid="stMetric"] {background:rgba(255,255,255,.075);border:1px solid rgba(255,255,255,.14);padding:16px;border-radius:14px;}
[data-testid="stMetricValue"] {font-weight:800;}
</style>
""", unsafe_allow_html=True)

HISTORY_FILE = Path("history.json")


# Persistent manual-match storage in this GitHub repository.
# Configure these values in Streamlit app Settings -> Secrets.
DEFAULT_REPO = "kristianlawrence24-eng/Overwatch-win-and-lost-logs"
MATCHES_PATH = "manual_matches.json"

def github_settings():
    try:
        token = st.secrets["GITHUB_TOKEN"]
    except Exception:
        token = None
    try:
        repo = st.secrets.get("GITHUB_REPO", DEFAULT_REPO)
        branch = st.secrets.get("GITHUB_BRANCH", "main")
    except Exception:
        repo, branch = DEFAULT_REPO, "main"
    return token, repo, branch

def github_read_matches():
    token, repo, branch = github_settings()
    if not token:
        return [], None, "GitHub storage is not configured yet."
    url = f"https://api.github.com/repos/{repo}/contents/{MATCHES_PATH}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    response = requests.get(url, headers=headers, params={"ref": branch}, timeout=20)
    if response.status_code == 404:
        return [], None, None
    if not response.ok:
        return [], None, f"GitHub read failed ({response.status_code}): {response.text[:250]}"
    data = response.json()
    try:
        raw = base64.b64decode(data["content"]).decode("utf-8")
        matches = json.loads(raw)
        if not isinstance(matches, list):
            matches = []
        return matches, data.get("sha"), None
    except Exception as exc:
        return [], data.get("sha"), f"Could not parse saved match log: {exc}"

def github_save_matches(matches):
    token, repo, branch = github_settings()
    if not token:
        return False, "GitHub storage is not configured. Add GITHUB_TOKEN to Streamlit Secrets."
    url = f"https://api.github.com/repos/{repo}/contents/{MATCHES_PATH}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    current = requests.get(url, headers=headers, params={"ref": branch}, timeout=20)
    sha = current.json().get("sha") if current.status_code == 200 else None
    content = base64.b64encode(json.dumps(matches, indent=2).encode("utf-8")).decode("ascii")
    payload = {"message": "Save Overwatch manual match log", "content": content, "branch": branch}
    if sha:
        payload["sha"] = sha
    response = requests.put(url, headers=headers, json=payload, timeout=20)
    if response.ok:
        return True, "Match log saved permanently to your GitHub repository."
    return False, f"GitHub save failed ({response.status_code}): {response.text[:300]}"

def load_history():
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else []
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []

def get_console_ranks(summary):
    console = ((summary.get("competitive") or {}).get("console") or {})
    result = {}
    for role in ("tank", "damage", "support"):
        info = console.get(role)
        if not isinstance(info, dict):
            result[role.title()] = "Not available"
            continue
        division, tier = info.get("division"), info.get("tier")
        if division:
            label = str(division).replace("_", " ").title()
            if tier is not None:
                label += f" {tier}"
            result[role.title()] = label
        else:
            result[role.title()] = "Unranked / not published"
    return result

def get_general_stats(stats):
    general = stats.get("general") if isinstance(stats, dict) else None
    if not isinstance(general, dict):
        return None, None
    games = general.get("gamesPlayed", general.get("games_played"))
    rate = general.get("winrate", general.get("win_rate"))
    try:
        games = float(games) if games is not None else None
    except (ValueError, TypeError):
        games = None
    try:
        rate = float(rate) if rate is not None else None
    except (ValueError, TypeError):
        rate = None
    return games, rate

st.title("🎮 OVERWATCH 2")
st.subheader("TTVLEOPARD · XBOX SERIES X/S")
st.caption("24-hour cloud tracking · Competitive console career profile")
history = load_history()
st_autorefresh(interval=60_000, key="dashboard_refresh")

if not history:
    st.info("Waiting for the first successful cloud snapshot. Check GitHub Actions.")
    st.stop()

latest = history[-1]
summary = latest.get("profile_summary") or {}
stats = latest.get("stats_summary") or {}
games, rate = get_general_stats(stats)
ranks = get_console_ranks(summary)

est_wins = round(games * rate / 100) if games is not None and rate is not None else None
est_losses = max(0, round(games) - est_wins) if games is not None and est_wins is not None else None

st.markdown(f"### {summary.get('username') or latest.get('battletag', 'ttvleopard#2433')}")
st.caption("Platform: Console · Mode: Competitive")

a,b,c,d = st.columns(4)
a.metric("GAMES PLAYED", f"{int(games):,}" if games is not None else "—")
b.metric("WIN RATE", f"{rate:.1f}%" if rate is not None else "—")
c.metric("ESTIMATED WINS", f"≈ {est_wins:,}" if est_wins is not None else "—")
d.metric("ESTIMATED LOSSES", f"≈ {est_losses:,}" if est_losses is not None else "—")
st.caption("Win/loss totals are estimates from the published total games and rounded win rate, not exact match counts.")

st.markdown("## 🏆 Competitive ranks")
cols = st.columns(3)
for col, role in zip(cols, ("Tank", "Damage", "Support")):
    col.metric(role.upper(), ranks[role])

st.markdown("## 📈 Automatic progress")
progress = []
for item in history:
    item_games, item_rate = get_general_stats(item.get("stats_summary") or {})
    try:
        checked = pd.to_datetime(item.get("checked_at"), utc=True)
    except Exception:
        checked = pd.NaT
    if pd.notna(checked):
        progress.append({"Checked": checked, "Games played": item_games, "Win rate (%)": item_rate})
if len(progress) > 1:
    df = pd.DataFrame(progress).sort_values("Checked")
    chart = df.melt(id_vars="Checked", var_name="Measure", value_name="Value").dropna()
    if not chart.empty:
        fig = px.line(chart, x="Checked", y="Value", color="Measure", markers=True,
                      title="Career stats recorded by cloud checks")
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)", font_color="#f3f5fa", legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Your progress chart will grow as GitHub records further changed profile snapshots.")

# Derive aggregate activity windows from adjacent snapshots; never pretend these are individual match records.
activity = []
for previous, current in zip(history, history[1:]):
    old_games, old_rate = get_general_stats(previous.get("stats_summary") or {})
    new_games, new_rate = get_general_stats(current.get("stats_summary") or {})
    if old_games is None or new_games is None:
        continue
    delta = round(new_games - old_games)
    if delta <= 0:
        continue
    old_wins = round(old_games * old_rate / 100) if old_rate is not None else None
    new_wins = round(new_games * new_rate / 100) if new_rate is not None else None
    win_delta = max(0, new_wins - old_wins) if old_wins is not None and new_wins is not None else None
    loss_delta = max(0, delta - win_delta) if win_delta is not None else None
    activity.append({
        "From": previous.get("checked_at", ""),
        "To": current.get("checked_at", ""),
        "Games added": delta,
        "Estimated wins": win_delta,
        "Estimated losses": loss_delta,
        "Note": "Aggregate change between profile checks; not an individual match feed",
    })

st.markdown("## 🕒 Automatically detected activity")
if activity:
    st.dataframe(pd.DataFrame(activity).sort_values("To", ascending=False),
                 use_container_width=True, hide_index=True)
else:
    st.info("No increase in the published games-played total has been detected between saved snapshots yet.")

st.markdown("## 📝 Match-by-match log")
st.write("The public OverFast profile API does not provide a recent individual-match feed. You can record match details here manually; automatic profile changes are shown separately above.")

saved_matches, matches_sha, matches_error = github_read_matches()
if matches_error:
    st.warning(matches_error)
token_configured, _, _ = github_settings()
if not token_configured:
    st.info("Permanent match saving needs a GitHub token. Your existing automatic rank/stat tracking continues without it.")

with st.form("add_match", clear_on_submit=True):
    left, right = st.columns(2)
    match_date = left.date_input("Match date", value=date.today())
    result = right.selectbox("Result", ["Win", "Loss", "Draw"])
    left2, right2 = st.columns(2)
    map_name = left2.text_input("Map (optional)", placeholder="e.g. King's Row")
    hero_name = right2.text_input("Hero (optional)", placeholder="e.g. D.Va")
    notes = st.text_input("Notes (optional)", placeholder="Role, rank change, or anything to remember")
    submitted = st.form_submit_button("Save match permanently")
    if submitted:
        new_entry = {
            "Date": match_date.isoformat(),
            "Result": result,
            "Map": map_name,
            "Hero": hero_name,
            "Notes": notes,
            "Saved at UTC": datetime.now(timezone.utc).isoformat(),
        }
        updated_matches = saved_matches + [new_entry]
        with st.spinner("Saving match to GitHub…"):
            ok, message = github_save_matches(updated_matches)
        if ok:
            st.success(message)
            st.rerun()
        else:
            st.error(message)

if saved_matches:
    matches_df = pd.DataFrame(saved_matches)
    wins_count = int((matches_df["Result"] == "Win").sum()) if "Result" in matches_df else 0
    losses_count = int((matches_df["Result"] == "Loss").sum()) if "Result" in matches_df else 0
    played_count = len(matches_df)
    match_rate = (wins_count / (wins_count + losses_count) * 100) if wins_count + losses_count else 0
    x,y,z = st.columns(3)
    x.metric("LOGGED MATCHES", played_count)
    y.metric("LOGGED WINS / LOSSES", f"{wins_count} / {losses_count}")
    z.metric("LOGGED WIN RATE", f"{match_rate:.1f}%")
    st.dataframe(matches_df.iloc[::-1], use_container_width=True, hide_index=True)
    st.download_button("Download match log (CSV)", matches_df.to_csv(index=False).encode("utf-8"),
                       file_name="ttvleopard_match_log.csv", mime="text/csv")
else:
    st.caption("No matches saved yet. Entries will be stored in your GitHub repository and survive app restarts.")

st.download_button("Download automatic profile history (JSON)",
                   json.dumps(history, indent=2).encode("utf-8"),
                   file_name="ttvleopard_overwatch_history.json", mime="application/json")

try:
    last_time = datetime.fromisoformat(latest["checked_at"]).astimezone()
    st.caption(f"Last saved profile snapshot: {last_time.strftime('%d %b %Y, %H:%M:%S %Z')} · {len(history)} snapshots")
except Exception:
    pass

with st.expander("Profile/API details"):
    st.json({"competitive": summary.get("competitive", {}), "general_stats": stats.get("general", {})})

st.caption("Unofficial tracker using public OverFast career-profile data. It does not connect directly to Xbox Live or observe matches in progress. Profile data may be delayed or cached; GitHub scheduled runs are best-effort.")


with st.expander("Set up permanent match storage (one-time setup)"):
    st.markdown("""
    1. In GitHub, create a **fine-grained personal access token** for only this repository.
    2. Give it **Contents: Read and write** permission.
    3. In Streamlit, open **Manage app → Settings → Secrets**.
    4. Add the following, replacing the token with your own secret. Never paste the token into chat or into your Python file.

    ```toml
    GITHUB_TOKEN = "paste_your_token_here"
    GITHUB_REPO = "kristianlawrence24-eng/Overwatch-win-and-lost-logs"
    GITHUB_BRANCH = "main"
    ```

    5. Save the secrets and reboot the Streamlit app.
    """)
