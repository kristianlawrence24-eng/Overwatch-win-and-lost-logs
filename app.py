import json
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Ttvleopard | Overwatch Tracker", page_icon="🎮", layout="wide")

st.markdown("""
<style>
.stApp {
  background: radial-gradient(ellipse at top, #252b3b 0%, #10131c 58%, #090b11 100%);
  color: #f3f5fa;
}
html, body, [class*="css"], [data-testid="stMarkdownContainer"],
[data-testid="stMetricLabel"], [data-testid="stMetricValue"], p, label, h1, h2, h3, h4 {
  color: #f3f5fa !important;
}
[data-testid="stMetric"] {
  background: rgba(255,255,255,.075);
  border: 1px solid rgba(255,255,255,.14);
  padding: 16px;
  border-radius: 14px;
}
[data-testid="stMetricValue"] {font-weight: 800;}
div[data-testid="stAlert"] p {color: inherit !important;}
</style>
""", unsafe_allow_html=True)

HISTORY_FILE = Path("history.json")

def load_history():
    if not HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []

def get_console_ranks(summary):
    """Read rank divisions/tiers from the documented competitive.console object."""
    competitive = summary.get("competitive") or {}
    console = competitive.get("console") or {}
    result = {}
    for role in ("tank", "damage", "support"):
        info = console.get(role)
        if not isinstance(info, dict):
            result[role.title()] = "Not available"
            continue
        division = info.get("division")
        tier = info.get("tier")
        if division:
            label = str(division).replace("_", " ").title()
            if tier is not None:
                label += f" {tier}"
            result[role.title()] = label
        else:
            result[role.title()] = "Unranked / not published"
    return result

def get_general_stats(stats):
    """Use exact documented stats-summary fields; never recursively grab arbitrary numbers."""
    general = stats.get("general") if isinstance(stats, dict) else None
    if not isinstance(general, dict):
        return None, None
    games = general.get("gamesPlayed")
    if games is None:
        games = general.get("games_played")
    winrate = general.get("winrate")
    if winrate is None:
        winrate = general.get("win_rate")
    try:
        games = float(games) if games is not None else None
    except (TypeError, ValueError):
        games = None
    try:
        winrate = float(winrate) if winrate is not None else None
    except (TypeError, ValueError):
        winrate = None
    return games, winrate

st.title("🎮 OVERWATCH 2")
st.subheader("TTVLEOPARD · XBOX SERIES X/S")
st.caption("24-hour cloud tracking · Competitive console career profile")

history = load_history()
st_autorefresh(interval=60_000, key="dashboard_refresh")

if not history:
    st.info("Waiting for the first successful cloud snapshot. Check the GitHub Actions workflow.")
    st.stop()

latest = history[-1]
summary = latest.get("profile_summary") or {}
stats = latest.get("stats_summary") or {}
games, winrate = get_general_stats(stats)
ranks = get_console_ranks(summary)

wins_est = losses_est = None
if games is not None and winrate is not None:
    wins_est = round(games * winrate / 100)
    losses_est = max(0, round(games) - wins_est)

st.markdown(f"### {summary.get('username') or latest.get('battletag', 'Ttvleopard#2433')}")
st.caption("Platform: Console · Mode: Competitive")

c1, c2, c3, c4 = st.columns(4)
c1.metric("GAMES PLAYED", f"{int(games):,}" if games is not None else "—")
c2.metric("WIN RATE", f"{winrate:.1f}%" if winrate is not None else "—")
c3.metric("ESTIMATED WINS", f"≈ {wins_est:,}" if wins_est is not None else "—")
c4.metric("ESTIMATED LOSSES", f"≈ {losses_est:,}" if losses_est is not None else "—")

if wins_est is not None:
    st.caption("Win/loss totals are estimates calculated from the published games-played total and rounded win rate, not exact match counts.")

st.markdown("## 🏆 Competitive ranks")
cols = st.columns(3)
for col, role in zip(cols, ("Tank", "Damage", "Support")):
    with col:
        col.metric(role.upper(), ranks[role])

st.markdown("## 📈 Recorded progress")
rows = []
for record in history:
    record_stats = record.get("stats_summary") or {}
    record_games, record_rate = get_general_stats(record_stats)
    if record_games is None and record_rate is None:
        continue
    try:
        checked = pd.to_datetime(record.get("checked_at"), utc=True)
    except Exception:
        checked = pd.NaT
    rows.append({
        "Checked": checked,
        "Games played": record_games,
        "Win rate (%)": record_rate,
    })

if len(rows) >= 2:
    df = pd.DataFrame(rows).dropna(subset=["Checked"]).sort_values("Checked")
    if not df.empty:
        chart = df.melt(id_vars="Checked", var_name="Measure", value_name="Value").dropna()
        fig = px.line(chart, x="Checked", y="Value", color="Measure", markers=True,
                      title="Competitive stats recorded over time")
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="#f3f5fa",
            legend_title_text="",
        )
        st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Your history will build as the background checker records profile changes. The public profile may be cached, so updates can be delayed.")

rank_history = []
for record in history:
    record_summary = record.get("profile_summary") or {}
    record_ranks = get_console_ranks(record_summary)
    for role, rank in record_ranks.items():
        if rank not in ("Not available", "Unranked / not published"):
            rank_history.append({"Checked": record.get("checked_at"), "Role": role, "Rank": rank})
if rank_history:
    with st.expander("View rank snapshots"):
        st.dataframe(pd.DataFrame(rank_history).sort_values("Checked", ascending=False),
                     use_container_width=True, hide_index=True)

st.download_button(
    "Download complete history (JSON)",
    json.dumps(history, indent=2).encode("utf-8"),
    file_name="ttvleopard_overwatch_history.json",
    mime="application/json",
)

try:
    last_time = datetime.fromisoformat(latest["checked_at"]).astimezone()
    st.caption(f"Last saved profile snapshot: {last_time.strftime('%d %b %Y, %H:%M:%S %Z')} · {len(history)} saved snapshots")
except Exception:
    pass

with st.expander("Profile/API details"):
    st.json({"competitive": summary.get("competitive", {}), "general_stats": stats.get("general", {})})

st.caption(
    "Unofficial tracker using OverFast public career-profile data. It does not connect directly "
    "to Xbox Live or observe matches in progress. Profile data can be cached or delayed. "
    "GitHub Actions runs on a best-effort schedule, not an exact 10-minute timer."
)
