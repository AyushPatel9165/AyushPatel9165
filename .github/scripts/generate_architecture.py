import json
import os
import re
import sys
from xml.sax.saxutils import escape
import requests

GITHUB_USER = "AyushPatel9165"
PROFILE_REPO = "AyushPatel9165"
REQUIRED_TOPIC = "portfolio"
MAX_PROJECTS = 8
MAX_BYTES_TOTAL = 30000
MAX_SOURCE_FILES = 8

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GENERATED_DIR = os.path.join(REPO_ROOT, "generated")

KEY_CONFIG_NAMES = {
    "package.json",
    "requirements.txt",
    "pyproject.toml",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "app.json",
}

SOURCE_EXTS = (".py", ".js", ".jsx", ".ts", ".tsx", ".sql", ".go", ".java")

FORBIDDEN_PATTERNS = (
    ".env",
    "secret",
    "private_key",
    "id_rsa",
    ".pem",
    ".p12",
    ".key",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "cargo.lock",
)

LAYER_ORDER = {
    "client": 0,
    "external": 1,
    "api": 1,
    "service": 2,
    "ml": 2,
    "queue": 2,
    "database": 3,
    "storage": 3,
    "infra": 3,
}


def github_headers():
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def is_forbidden(path):
    low = path.lower()
    base = os.path.basename(low)
    if base.startswith(".env") or low.endswith(".lock"):
        return True
    return any(pat in low for pat in FORBIDDEN_PATTERNS)


def is_key_config(path):
    base = os.path.basename(path).lower()
    if base in KEY_CONFIG_NAMES:
        return True
    return bool(re.match(r"^(vite|next|expo)\.config\.(js|mjs|cjs|ts)$", base))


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
        if REQUIRED_TOPIC.lower() not in topics:
            continue
        filtered.append(repo)

    filtered.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    return filtered[:MAX_PROJECTS]


def has_manual_architecture(repo_name, headers):
    raw_base = f"https://raw.githubusercontent.com/{GITHUB_USER}/{repo_name}/HEAD"
    for path in ("ARCHITECTURE.md", "docs/architecture.md", "architecture.png", "architecture.svg", "docs/architecture.png", "docs/architecture.svg"):
        try:
            resp = requests.head(f"{raw_base}/{path}", headers=headers, timeout=10)
            if resp.status_code == 200:
                return True
        except requests.RequestException:
            pass
    return False


def fetch_latest_sha(repo_name, branch, headers):
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/commits/{branch}"
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()["sha"]


def fetch_repo_context(repo_name, sha, headers):
    tree_url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/git/trees/{sha}?recursive=1"
    resp = requests.get(tree_url, headers=headers, timeout=20)
    resp.raise_for_status()
    tree = resp.json().get("tree", [])

    blobs = [item["path"] for item in tree if item.get("type") == "blob" and not is_forbidden(item["path"])]
    file_tree_preview = "\n".join(blobs[:120])

    raw_base = f"https://raw.githubusercontent.com/{GITHUB_USER}/{repo_name}/{sha}"
    selected = []
    for path in blobs:
        if os.path.basename(path).lower() == "readme.md" or is_key_config(path):
            selected.append(path)

    src_count = 0
    for path in blobs:
        if path in selected:
            continue
        if path.lower().endswith(SOURCE_EXTS):
            selected.append(path)
            src_count += 1
            if src_count >= MAX_SOURCE_FILES:
                break

    total_bytes = 0
    snippets = []
    for path in selected:
        if total_bytes >= MAX_BYTES_TOTAL:
            break
        try:
            r = requests.get(f"{raw_base}/{path}", headers=headers, timeout=12)
            if r.status_code != 200:
                continue
            text = r.text[:4500]
            total_bytes += len(text.encode("utf-8", errors="ignore"))
            snippets.append(f"--- FILE: {path} ---\n{text}")
        except requests.RequestException:
            continue

    return file_tree_preview, "\n\n".join(snippets)


def call_anthropic(repo_name, tree_preview, file_snippets):
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    model = os.environ.get("MODEL", "").strip() or "claude-3-5-haiku-latest"
    prompt = (
        f"Analyze the repository '{repo_name}' using ONLY the file tree and file contents below.\n"
        "Return ONLY valid JSON matching this exact schema (no markdown fences, no commentary):\n"
        '{"title":"string","summary":"string","nodes":[{"id":"string","label":"string","type":"client|api|service|database|queue|ml|external|storage|infra"}],"edges":[{"from":"string","to":"string","label":"string"}]}\n'
        "Rules:\n"
        "- Include ONLY components directly evidenced in the files.\n"
        "- Do NOT invent components.\n"
        "- Maximum 12 nodes. Keep node ids alphanumeric/underscore.\n\n"
        f"FILE TREE:\n{tree_preview}\n\nFILES:\n{file_snippets}"
    )

    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 1200,
            "temperature": 0,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=45,
    )
    resp.raise_for_status()
    text = resp.json()["content"][0]["text"].strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S).strip()
    data = json.loads(text)
    data["nodes"] = (data.get("nodes") or [])[:12]
    data["edges"] = data.get("edges") or []
    return data


def sanitize_id(raw_id):
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", str(raw_id))
    return cleaned or "node"


def build_mermaid(arch):
    lines = ["flowchart LR"]
    for node in arch.get("nodes", []):
        nid = sanitize_id(node["id"])
        label = str(node.get("label", nid)).replace('"', "'")
        lines.append(f'    {nid}["{label}"]')
    for edge in arch.get("edges", []):
        src = sanitize_id(edge["from"])
        dst = sanitize_id(edge["to"])
        elabel = str(edge.get("label", "")).replace('"', "'").strip()
        if elabel:
            lines.append(f'    {src} -->|"{elabel}"| {dst}')
        else:
            lines.append(f"    {src} --> {dst}")
    return "\n".join(lines) + "\n"


def build_svg(arch):
    nodes = arch.get("nodes", [])
    edges = arch.get("edges", [])

    layers = {0: [], 1: [], 2: [], 3: []}
    for n in nodes:
        layer = LAYER_ORDER.get(str(n.get("type", "service")).lower(), 2)
        layers[layer].append(n)

    active_layers = [k for k in (0, 1, 2, 3) if layers[k]]
    if not active_layers:
        active_layers = [0]

    max_rows = max(len(layers[k]) for k in active_layers)
    col_w = 210
    row_h = 84
    width = max(720, len(active_layers) * col_w + 80)
    height = max(260, max_rows * row_h + 120)

    positions = {}
    for col_idx, layer_key in enumerate(active_layers):
        group = layers[layer_key]
        x = 55 + col_idx * col_w
        total_h = len(group) * row_h
        start_y = (height - 40 - total_h) / 2 + 45
        for r_idx, node in enumerate(group):
            nid = sanitize_id(node["id"])
            positions[nid] = (x, start_y + r_idx * row_h)

    title = escape(str(arch.get("title", "Architecture")))
    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{title} Architecture Diagram">',
        "<defs>",
        '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#14b8a6"/>',
        "</marker>",
        "</defs>",
        "<style>",
        "@keyframes dashFlow { to { stroke-dashoffset: -24; } }",
        "@keyframes nodePulse { 0%, 100% { stroke-opacity: 0.65; } 50% { stroke-opacity: 1; } }",
        ".edge-line { stroke: #14b8a6; stroke-width: 2; stroke-dasharray: 6 6; fill: none; animation: dashFlow 1.6s linear infinite; }",
        ".node-box { fill: #161224; stroke: #a855f7; stroke-width: 1.8; animation: nodePulse 3s ease-in-out infinite; }",
        "</style>",
        f'<rect width="{width}" height="{height}" rx="14" fill="#0a0a0f" stroke="#a855f7" stroke-opacity="0.35"/>',
        f'<text x="{width / 2}" y="28" text-anchor="middle" fill="#f8fafc" font-family="Segoe UI, Arial, sans-serif" font-size="15" font-weight="700">{title}</text>',
    ]

    box_w, box_h = 156, 52
    for edge in edges:
        src = sanitize_id(edge["from"])
        dst = sanitize_id(edge["to"])
        if src not in positions or dst not in positions:
            continue
        x1, y1 = positions[src]
        x2, y2 = positions[dst]
        sx, sy = x1 + box_w, y1 + box_h / 2
        ex, ey = x2, y2 + box_h / 2
        if x1 >= x2:
            sx, sy = x1 + box_w / 2, y1 + box_h
            ex, ey = x2 + box_w / 2, y2
        mx = (sx + ex) / 2
        path_d = f"M {sx} {sy} C {mx} {sy}, {mx} {ey}, {ex} {ey}"
        svg_parts.append(f'<path class="edge-line" d="{path_d}" marker-end="url(#arrow)"/>')
        elabel = escape(str(edge.get("label", "")).strip())
        if elabel:
            svg_parts.append(
                f'<text x="{mx}" y="{(sy + ey) / 2 - 6}" text-anchor="middle" fill="#5eead4" font-family="Segoe UI, Arial, sans-serif" font-size="10">{elabel[:24]}</text>'
            )

    for node in nodes:
        nid = sanitize_id(node["id"])
        if nid not in positions:
            continue
        nx, ny = positions[nid]
        label = escape(str(node.get("label", nid))[:22])
        ntype = escape(str(node.get("type", "service")).upper())
        svg_parts.append(
            f'<rect class="node-box" x="{nx}" y="{ny}" width="{box_w}" height="{box_h}" rx="10"/>'
        )
        svg_parts.append(
            f'<text x="{nx + box_w / 2}" y="{ny + 22}" text-anchor="middle" fill="#f8fafc" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="600">{label}</text>'
        )
        svg_parts.append(
            f'<text x="{nx + box_w / 2}" y="{ny + 39}" text-anchor="middle" fill="#c084fc" font-family="Segoe UI, Arial, sans-serif" font-size="9" letter-spacing="1">{ntype}</text>'
        )

    svg_parts.append(
        f'<text x="{width / 2}" y="{height - 14}" text-anchor="middle" fill="#64748b" font-family="Segoe UI, Arial, sans-serif" font-size="10">Auto-generated from repo code</text>'
    )
    svg_parts.append("</svg>\n")
    return "\n".join(svg_parts)


def main():
    headers = github_headers()
    try:
        repos = fetch_portfolio_repos(headers)
    except Exception as exc:
        print(f"Warning: failed to list repos ({exc}); keeping existing generated files.", file=sys.stderr)
        return

    for repo in repos:
        name = repo["name"]
        branch = repo.get("default_branch", "main")
        out_dir = os.path.join(GENERATED_DIR, name)
        meta_path = os.path.join(out_dir, "meta.json")

        try:
            if has_manual_architecture(name, headers):
                os.makedirs(out_dir, exist_ok=True)
                with open(meta_path, "w", encoding="utf-8") as f:
                    json.dump({"source": "manual"}, f, indent=2)
                print(f"[{name}] Uses repo's own architecture file; skipped AI call.")
                continue

            sha = fetch_latest_sha(name, branch, headers)
            if os.path.exists(meta_path) and os.path.exists(os.path.join(out_dir, "architecture.svg")):
                with open(meta_path, encoding="utf-8") as f:
                    cached_meta = json.load(f)
                if cached_meta.get("sha") == sha:
                    print(f"[{name}] Cache hit ({sha[:7]}); skipped AI call.")
                    continue

            tree_preview, file_snippets = fetch_repo_context(name, sha, headers)
            arch = call_anthropic(name, tree_preview, file_snippets)

            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, "architecture.json"), "w", encoding="utf-8") as f:
                json.dump(arch, f, indent=2)
            with open(os.path.join(out_dir, "architecture.mmd"), "w", encoding="utf-8") as f:
                f.write(build_mermaid(arch))
            with open(os.path.join(out_dir, "architecture.svg"), "w", encoding="utf-8") as f:
                f.write(build_svg(arch))
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump({"sha": sha, "source": "generated"}, f, indent=2)

            print(f"[{name}] Generated architecture diagram for {sha[:7]}.")
        except Exception as exc:
            print(f"[{name}] Skipped due to error ({type(exc).__name__}): keeping existing diagram if present.", file=sys.stderr)


if __name__ == "__main__":
    main()
