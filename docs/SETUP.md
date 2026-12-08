# Auto-Generated Architecture & README Setup

This repository automatically syncs your `portfolio`-tagged GitHub repositories into `README.md` and generates animated SVG + Mermaid architecture diagrams under `generated/<repo>/`.

## 1. Add the `ANTHROPIC_API_KEY` Secret

1. Open your `AyushPatel9165/AyushPatel9165` repository on GitHub.
2. Go to **Settings → Secrets and variables → Actions**.
3. Under **Repository secrets**, click **New repository secret**:
   - **Name:** `ANTHROPIC_API_KEY`
   - **Secret:** your Anthropic API key from `console.anthropic.com`
4. *(Optional)* Under **Variables**, add `ANTHROPIC_MODEL` (defaults to `claude-3-5-haiku-latest`).
5. Under **Settings → Actions → General → Workflow permissions**, select **Read and write permissions** and save.

## 2. Tag Repositories & Trigger Updates

- Add the **`portfolio`** topic to any public repository you want shown in `README.md`.
- Repositories that already contain `ARCHITECTURE.md`, `docs/architecture.md`, or `architecture.png`/`svg` skip the AI call automatically.
- Updates run:
  - Every **15 minutes** (`schedule`)
  - On **`repository_dispatch`** (`repo-pushed`) if another repo notifies this profile repo on push
  - Manually via **Actions → Update README Projects → Run workflow**

## 3. Cost Estimation

- Each repository's context is capped at ~30 KB (key configs + up to 8 source files), and responses are capped at 1,200 output tokens.
- Results are **cached by the latest commit SHA** in `generated/<repo>/meta.json`, so unchanged repositories make **0** Anthropic API calls on scheduled runs.
- Using `claude-3-5-haiku-latest`, generating or refreshing a single changed repository typically costs well under **$0.01–$0.03**.

## 4. Security Notes

- `.env`, keys, secrets, and lock files are never read by `generate_architecture.py`, and private repositories are skipped.
- Never commit API keys or paste them into workflow logs.
