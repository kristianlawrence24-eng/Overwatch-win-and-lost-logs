# Ttvleopard Overwatch 2 — 24-hour Xbox tracker

This package separates the background polling from the dashboard:

- **GitHub Actions** runs `poller.py` on a scheduled cron (about every 10 minutes).
- Each changed profile snapshot is saved in `history.json` in this repository.
- **Streamlit Community Cloud** hosts `app.py` as a phone/PC dashboard.
- Your PC does not need to be on and the browser does not need to stay open.

## Important limitations

1. This is not an official Blizzard or Xbox integration. It reads public Overwatch career-profile data through the community-maintained OverFast API.
2. Set Overwatch Career Profile Visibility to **Public**.
3. Public profile data is not live match telemetry. It can be cached or delayed and cannot show a match before Blizzard publishes the updated profile.
4. GitHub scheduled workflows are best-effort, not an exact timer. GitHub documents a minimum interval of 5 minutes; busy periods can delay runs. Public repositories with no activity for 60 days can have scheduled workflows disabled. See GitHub Actions documentation.
5. The profile needs to expose the requested fields. The poller stores the raw returned summary and stats for troubleshooting; exact win/loss/rank fields may vary by API response.
6. History begins after deployment; it cannot reconstruct earlier ranks. The workflow only commits a new snapshot when tracked stats change.
7. The repository contains public career-profile statistics. If you prefer not to make this data public, use a private repository and grant Streamlit Community Cloud access to it.

## Deploy

### 1. Create a GitHub repository

Create a repository named `ttvleopard-overwatch-tracker`. Upload all files in this folder, including the hidden `.github/workflows/poll.yml` workflow and the `history.json` file (start it as `[]`).

For scheduled actions to run, the workflow must be on the repository's default branch. In GitHub, open **Settings → Actions → General → Workflow permissions** and ensure the workflow has read/write access to repository contents if your organization settings require it. The workflow also declares `contents: write`.

### 2. Enable the background poller

In GitHub, open **Actions**. If GitHub asks you to enable workflows, enable them. Open **Poll Overwatch public profile** and click **Run workflow** once to test it. The recurring schedule is every 10 minutes.

### 3. Deploy the dashboard

1. Visit https://share.streamlit.io/ and sign in with GitHub.
2. Choose **Create app**.
3. Select your repository and branch.
4. Set the app file path to `app.py`.
5. Deploy and save the generated `streamlit.app` URL.

Streamlit's official deployment guide: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy

## Account

BattleTag prefilled: `Ttvleopard#2433`
Platform filter: `console`
Game mode filter: `competitive`

Never enter your Blizzard, Microsoft, or Xbox password into this app.
