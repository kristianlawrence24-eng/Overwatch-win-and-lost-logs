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
    st.caption(f"Last statistics change: {last_time.strftime('%d %b %Y, %H:%M:%S %Z')} · {len(history)} saved change snapshots")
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
    GITHUB_TOKEN = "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"
    GITHUB_REPO = "kristianlawrence24-eng/Overwatch-win-and-lost-logs"
    GITHUB_BRANCH = "main"
    ```

    5. Save the secrets and reboot the Streamlit app.
    """)
