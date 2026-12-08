import argparse
import base64
import os
import sys
import requests
from nacl import encoding, public

GITHUB_USER = "AyushPatel9165"
PROFILE_REPO = "AyushPatel9165"
WORKFLOW_PATH = ".github/workflows/notify-profile.yml"
SECRET_NAME = "PROFILE_PAT"

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TEMPLATE_PATH = os.path.join(REPO_ROOT, "docs", "notify-profile.yml")


def encrypt_secret(public_key_b64, secret_value):
    pk = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    sealed_box = public.SealedBox(pk)
    encrypted = sealed_box.encrypt(secret_value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("utf-8")


def fetch_public_repos(headers):
    repos = []
    page = 1
    while True:
        url = f"https://api.github.com/users/{GITHUB_USER}/repos?per_page=100&page={page}&type=owner"
        resp = requests.get(url, headers=headers, timeout=20)
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for repo in batch:
            if repo.get("private") or repo.get("fork"):
                continue
            if repo.get("name", "").lower() == PROFILE_REPO.lower():
                continue
            repos.append(repo)
        if len(batch) < 100:
            break
        page += 1
    return repos


def file_exists_in_repo(repo_name, headers):
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents/{WORKFLOW_PATH}"
    resp = requests.get(url, headers=headers, timeout=15)
    return resp.status_code == 200


def put_workflow_file(repo_name, branch, content_b64, headers):
    url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/contents/{WORKFLOW_PATH}"
    resp = requests.put(
        url,
        headers=headers,
        json={
            "message": "ci: add profile notify workflow",
            "content": content_b64,
            "branch": branch,
        },
        timeout=20,
    )
    resp.raise_for_status()


def set_repo_secret(repo_name, secret_value, headers):
    pk_url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/actions/secrets/public-key"
    pk_resp = requests.get(pk_url, headers=headers, timeout=15)
    pk_resp.raise_for_status()
    pk_data = pk_resp.json()

    encrypted_value = encrypt_secret(pk_data["key"], secret_value)
    sec_url = f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/actions/secrets/{SECRET_NAME}"
    sec_resp = requests.put(
        sec_url,
        headers=headers,
        json={
            "encrypted_value": encrypted_value,
            "key_id": pk_data["key_id"],
        },
        timeout=15,
    )
    sec_resp.raise_for_status()


def main():
    parser = argparse.ArgumentParser(description="Add notify-profile.yml and PROFILE_PAT to all public non-fork repos.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned actions without making changes.")
    args = parser.parse_args()

    gh_token = os.environ.get("GH_TOKEN", "").strip()
    pat_value = os.environ.get("PROFILE_PAT_VALUE", "").strip()

    if not gh_token:
        print("Error: GH_TOKEN environment variable is required.", file=sys.stderr)
        sys.exit(1)
    if not args.dry_run and not pat_value:
        print("Error: PROFILE_PAT_VALUE environment variable is required.", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(TEMPLATE_PATH):
        print(f"Error: template not found at {TEMPLATE_PATH}", file=sys.stderr)
        sys.exit(1)

    with open(TEMPLATE_PATH, "rb") as f:
        template_b64 = base64.b64encode(f.read()).decode("utf-8")

    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
    }

    repos = fetch_public_repos(headers)
    print(f"Found {len(repos)} public non-fork repositories (excluding {PROFILE_REPO}):")
    for r in repos:
        print(f"  - {r['name']} (default_branch={r.get('default_branch', 'main')}): add {WORKFLOW_PATH} (if missing) + set {SECRET_NAME}")

    if args.dry_run:
        print("\nDry run complete. No changes were made.")
        return

    confirm = input("\nType YES to proceed: ").strip()
    if confirm != "YES":
        print("Aborted. No changes were made.")
        return

    updated, skipped_wf, failed = [], [], []
    for r in repos:
        name = r["name"]
        branch = r.get("default_branch", "main")
        try:
            if file_exists_in_repo(name, headers):
                skipped_wf.append(name)
                print(f"[{name}] Workflow already exists; skipping file creation.")
            else:
                put_workflow_file(name, branch, template_b64, headers)
                print(f"[{name}] Added {WORKFLOW_PATH}.")

            set_repo_secret(name, pat_value, headers)
            print(f"[{name}] Set secret {SECRET_NAME}.")
            updated.append(name)
        except Exception as exc:
            failed.append((name, str(exc)))
            print(f"[{name}] Error: {exc}", file=sys.stderr)

    print("\nSummary:")
    print(f"  Processed: {len(updated)} | Workflow already existed: {len(skipped_wf)} | Failed: {len(failed)}")
    if failed:
        for name, err in failed:
            print(f"  Failed [{name}]: {err}")


if __name__ == "__main__":
    main()
