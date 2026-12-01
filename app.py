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
.stApp {background: radial-gradient(ellipse at top, #252b3b 0%, #10131c 55%, #090b11 100%);}
h1,h2,h3 {letter-spacing:.4px}
[data-testid="stMetric"] {background:rgba(255,255,255,.055); border:1px solid rgba(255,255,255,.12); padding:16px; border-radius:14px}
</style>
""", unsafe_allow_html=True)

st.title("🎮 OVERWATCH 2")
st.subheader("TTVLEOPARD · XBOX SERIES X/S")
st.caption("24-hour cloud tracking · Competitive console profile")

HISTORY_FILE = Path("history.json")
history = []
if HISTORY_FILE.exists():
    try:
        history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        st.error("Could not read history.json. Check the GitHub repository.")
else:
    st.info("Waiting for the first successful cloud poll. The scheduled tracker will create history.json.")

st_autorefresh(interval=60_000, key="dashboard_refresh")

if history:
    latest = history[-1]
    st.caption(f"BattleTag: **{latest.get('battletag', 'Ttvleopard#2433')}** · Platform: **Xbox / Console** · Mode: **Competitive**")
    a, b, c, d = st.columns(4)
    wins = latest.get("wins")
    losses = latest.get("losses")
    played = latest.get("games_played")
    rate = latest.get("win_rate")
    a.metric("WINS", f"{int(wins):,}" if wins is not None else "—")
    b.metric("LOSSES", f"{int(losses):,}" if losses is not None else "—")
    c.metric("GAMES PLAYED", f"{int(played):,}" if played is not None else "—")
    d.metric("WIN RATE", f"{float(rate):.1f}%" if rate is not None else "—")

    st.markdown("## 🏆 Competitive ranks")
    ranks = latest.get("ranks", {})
    cols = st.columns(3)
    for col, role in zip(cols, ("Tank", "Damage", "Support")):
        col.metric(role.upper(), ranks.get(role, "Not exposed by profile data"))

    st.markdown("## 📈 Recorded progress")
    df = pd.DataFrame(history)
    if len(df) > 1:
        df["checked_at"] = pd.to_datetime(df["checked_at"], errors="coerce")
        numeric = [key for key in ("wins", "losses", "games_played") if key in df and df[key].notna().any()]
        if numeric:
            chart_data = df[["checked_at"] + numeric].melt(
                id_vars="checked_at", var_name="Metric", value_name="Total"
            ).dropna()
            fig = px.line(chart_data, x="checked_at", y="Total", color="Metric", markers=True,
                          title="Competitive record over time")
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)", legend_title_text="")
            st.plotly_chart(fig, use_container_width=True)

        rank_rows = []
        for record in history:
            for role, rank in record.get("ranks", {}).items():
                rank_rows.append({"Checked at": record.get("checked_at"), "Role": role, "Rank": rank})
        if rank_rows:
            st.markdown("### Rank history")
            st.dataframe(pd.DataFrame(rank_rows).sort_values("Checked at", ascending=False),
                         use_container_width=True, hide_index=True)
    else:
        st.info("Your historical charts will appear after the next profile change is detected.")

    st.download_button(
        "Download complete history (JSON)",
        json.dumps(history, indent=2).encode("utf-8"),
        file_name="ttvleopard_overwatch_history.json",
        mime="application/json",
    )
    try:
        last_time = datetime.fromisoformat(latest["checked_at"]).astimezone()
        st.caption(f"Latest recorded check: {last_time.strftime('%d %b %Y, %H:%M:%S %Z')} · {len(history)} saved snapshots")
    except Exception:
        pass

with st.expander("Profile/API details"):
    if history:
        st.json({
            "profile_summary": latest.get("profile_summary", {}),
            "stats_summary": latest.get("stats_summary", {})
        })

st.caption(
    "Unofficial community tracker using OverFast public career-profile data. "
    "It does not connect to Xbox Live directly or see matches in progress. "
    "Public profile/API updates may be delayed. Cloud polling is scheduled approximately "
    "every 10 minutes; GitHub may delay scheduled runs. History is saved in this repository."
)
