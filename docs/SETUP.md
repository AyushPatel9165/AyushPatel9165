# Auto-Generated Architecture & README Setup

This repository automatically syncs your public repositories into `README.md` (skipping forks, archived repos, this profile repo, and any repo with the `no-portfolio` topic) and generates animated SVG + Mermaid architecture diagrams under `generated/<repo>/`.

## 1. Create a Fine-Grained PAT for `PROFILE_PAT`

1. On GitHub, open **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Set **Repository access** to **Only select repositories** and select **ONLY** `AyushPatel9165/AyushPatel9165`.
3. Under **Permissions → Repository permissions**, set **Contents** to **Read and write** (required to trigger `repository_dispatch`).
4. Generate and copy the token (never commit or print it).

## 2. Add `PROFILE_PAT` to Project Repositories

### Option A: Manual Setup
1. Copy [`docs/notify-profile.yml`](notify-profile.yml) into `.github/workflows/notify-profile.yml` in a project repository.
2. In that project repository, go to **Settings → Secrets and variables → Actions → New repository secret**:
   - **Name:** `PROFILE_PAT`
   - **Secret:** the fine-grained PAT created in Step 1.

### Option B: Bulk Setup Script
1. Install dependencies locally:
   ```bash
   pip install requests pynacl
   ```
2. Set your GitHub token (with `repo` scope to write workflows/secrets) and the fine-grained PAT in environment variables:
   ```powershell
   $env:GH_TOKEN = "your_admin_pat"
   $env:PROFILE_PAT_VALUE = "your_profile_pat"
   python scripts/add_notify_to_all_repos.py --dry-run
   python scripts/add_notify_to_all_repos.py
   ```
3. Review the printed plan and type `YES` to apply.

## 3. Add `ANTHROPIC_API_KEY` to the Profile Repository

1. Open `AyushPatel9165/AyushPatel9165` on GitHub.
2. Go to **Settings → Secrets and variables → Actions → New repository secret**:
   - **Name:** `ANTHROPIC_API_KEY`
   - **Secret:** your Anthropic API key from `console.anthropic.com`.
3. *(Optional)* Under **Variables**, add `ANTHROPIC_MODEL` (defaults to `claude-3-5-haiku-latest`).

## 4. Set Actions Workflow Permissions

1. In `AyushPatel9165/AyushPatel9165`, open **Settings → Actions → General**.
2. Under **Workflow permissions**, select **Read and write permissions** and click **Save**.

## 5. Hide Practice Repos & Create a Template Repository

- **Hide a repo from the portfolio:** Open the repository on GitHub → click the gear icon next to **About** → add the topic **`no-portfolio`**.
- **Template repository for new projects:** Create a GitHub repository, check **Template repository** in its Settings, and include `.github/workflows/notify-profile.yml` so every new project created from it already notifies your profile on push.

## 6. Cost & Security Notes

- Context is capped at ~30 KB per repository and cached by commit SHA in `generated/<repo>/meta.json`, so unchanged repos make **0** Anthropic API calls.
- `.env`, keys, secrets, and lock files are never read, and private repositories are skipped.
