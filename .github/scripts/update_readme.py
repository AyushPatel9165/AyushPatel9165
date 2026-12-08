import argparse
import os
import re
import sys
import requests

GITHUB_USER = "AyushPatel9165"
PROFILE_REPO = "AyushPatel9165"
EXCLUDED_TOPIC = "no-portfolio"
MAX_PROJECTS = 8

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
README_PATH = os.path.join(REPO_ROOT, "README.md")
MANUAL_PATH = os.path.join(REPO_ROOT, ".github", "manual_projects.md")


def get_headers():
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_portfolio_repos(headers):
    url = f"https://api.github.com/users/{GITHUB_USER}/repos?per_page=100&sort=pushed"
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    repos = resp.json()

    filtered = []
    for repo in repos:
        if repo.get("private") or repo.get("fork") or repo.get("archived"):
            continue
        if repo.get("name", "").lower() == PROFILE_REPO.lower():
            continue
        topics = [t.lower() for t in (repo.get("topics") or [])]
        if EXCLUDED_TOPIC in topics:
            continue
        filtered.append(repo)

    filtered.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    return filtered


def format_title(name):
    return re.sub(r"[-_]+", " ", name).strip().title()


def build_stack(repo):
    items = []
    if repo.get("language"):
        items.append(repo["language"])
    for topic in repo.get("topics") or []:
        if topic.lower() != EXCLUDED_TOPIC:
            items.append(topic)

    seen = set()
    unique = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return ", ".join(unique) if unique else "-"


def build_auto_row(repo):
    name = repo["name"]
    desc = (repo.get("description") or "-").replace("|", "\\|").strip()
    stack = build_stack(repo).replace("|", "\\|")
    homepage = (repo.get("homepage") or "").strip()
    html_url = repo["html_url"]

    links = (
        f"[Live Demo]({homepage}) · [Repository]({html_url})"
        if homepage
        else f"[Repository]({html_url})"
    )
    row = f"| **{name}** | {desc} | {stack} | {links} |"
    return name.lower(), row


def read_manual_rows():
    if not os.path.exists(MANUAL_PATH):
        return []
    rows = []
    with open(MANUAL_PATH, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped.startswith("|") or stripped.startswith("|---") or stripped.startswith("| Project "):
                continue
            cols = [c.strip() for c in stripped.strip("|").split("|")]
            if len(cols) < 4:
                continue
            title_clean = re.sub(r"[*_`]", "", cols[0]).strip().lower()
            repo_match = re.search(r"github\.com/[^/]+/([^)/\s?#]+)", cols[3], re.I)
            key = repo_match.group(1).lower() if repo_match else title_clean
            rows.append((key, title_clean, stripped))
    return rows


def adjust_headings(markdown_text):
    out = []
    in_fence = False
    for line in markdown_text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence:
            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            if m:
                new_level = min(6, max(4, len(m.group(1)) + 3))
                out.append(f"{'#' * new_level} {m.group(2)}")
                continue
        out.append(line)
    return "\n".join(out).strip()


def fetch_repo_architecture(repo_name, headers):
    raw_base = f"https://raw.githubusercontent.com/{GITHUB_USER}/{repo_name}/HEAD"

    for md_path in ("ARCHITECTURE.md", "docs/architecture.md"):
        resp = requests.get(f"{raw_base}/{md_path}", headers=headers, timeout=15)
        if resp.status_code == 200 and resp.text.strip():
            body = adjust_headings(resp.text.strip())
            return f"### {repo_name} Architecture\n\n{body}"

    for img_path in ("architecture.png", "architecture.svg", "docs/architecture.png", "docs/architecture.svg"):
        img_url = f"{raw_base}/{img_path}"
        resp = requests.head(img_url, headers=headers, timeout=15)
        if resp.status_code == 200:
            return f"### {repo_name} Architecture\n\n![{repo_name} Architecture]({img_url})"

    gen_dir = os.path.join(REPO_ROOT, "generated", repo_name)
    svg_path = os.path.join(gen_dir, "architecture.svg")
    mmd_path = os.path.join(gen_dir, "architecture.mmd")
    json_path = os.path.join(gen_dir, "architecture.json")

    if os.path.exists(svg_path):
        parts = [f"### {repo_name} Architecture"]
        if os.path.exists(json_path):
            try:
                import json
                with open(json_path, encoding="utf-8") as f:
                    summary = (json.load(f).get("summary") or "").strip()
                if summary:
                    parts.append(summary)
            except Exception:
                pass

        parts.append(
            f'<img src="generated/{repo_name}/architecture.svg" alt="{repo_name} Architecture" width="100%" />'
        )
        if os.path.exists(mmd_path):
            with open(mmd_path, encoding="utf-8") as f:
                mmd_code = f.read().strip()
            if mmd_code:
                parts.append(
                    f"<details>\n<summary>Mermaid Diagram</summary>\n\n```mermaid\n{mmd_code}\n```\n\n</details>"
                )
        return "\n\n".join(parts)

    return None


def replace_marker_block(text, marker_name, new_content):
    pattern = re.compile(
        rf"(<!--\s*{marker_name}:START\s*-->)[\s\S]*?(<!--\s*{marker_name}:END\s*-->)"
    )
    replacement = f"\\1\n{new_content}\n\\2" if new_content else "\\1\n\\2"
    updated, count = pattern.subn(replacement, text, count=1)
    if count == 0:
        raise ValueError(f"Markers <!-- {marker_name}:START --> / <!-- {marker_name}:END --> not found in README.md")
    return updated


def main():
    parser = argparse.ArgumentParser(description="Update README.md projects and architecture sections from GitHub.")
    parser.add_argument("--dry-run", action="store_true", help="Print generated markdown without modifying README.md.")
    args = parser.parse_args()

    headers = get_headers()
    repos = fetch_portfolio_repos(headers)

    auto_entries = [build_auto_row(r) for r in repos]
    auto_keys = {k for k, _ in auto_entries}

    merged_rows = [row for _, row in auto_entries]
    for manual_key, title_clean, row in read_manual_rows():
        if manual_key in auto_keys or title_clean in auto_keys:
            continue
        merged_rows.append(row)

    merged_rows = merged_rows[:MAX_PROJECTS]

    table_lines = [
        "| Project | What it is | Stack | Links |",
        "|---|---|---|---|",
        *merged_rows,
    ]
    projects_md = "\n".join(table_lines)

    arch_sections = []
    for repo in repos[:MAX_PROJECTS]:
        sec = fetch_repo_architecture(repo["name"], headers)
        if sec:
            arch_sections.append(sec)
    arch_md = "\n\n".join(arch_sections)

    if args.dry_run:
        print("=== PROJECTS BLOCK ===")
        print(projects_md)
        print("\n=== ARCHITECTURE BLOCK ===")
        print(arch_md if arch_md else "(no repo architecture files found)")
        return

    with open(README_PATH, encoding="utf-8") as f:
        readme_text = f.read()

    updated = replace_marker_block(readme_text, "PROJECTS", projects_md)
    updated = replace_marker_block(updated, "ARCHITECTURE", arch_md)

    if updated != readme_text:
        with open(README_PATH, "w", encoding="utf-8") as f:
            f.write(updated)
        print("README.md updated.")
    else:
        print("README.md already up to date.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
