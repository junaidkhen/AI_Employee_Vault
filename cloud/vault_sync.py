#!/usr/bin/env python3
"""
Vault Git Sync — AI Employee Platinum Tier
Local ↔ Cloud communication via Git (PDF Phase 1 Delegation)

Protocol:
  - Agents communicate by writing files to shared folders
  - /Needs_Action/<domain>/   — tasks for any agent
  - /Plans/<domain>/          — AI plans
  - /Pending_Approval/<domain>/ — approvals needed
  - /Updates/                 — Cloud writes signals, Local merges to Dashboard
  - /In_Progress/<agent>/     — claim-by-move (ownership)

Security Rule (PDF):
  - ONLY markdown/state files sync
  - NEVER sync: secrets/, *.env, *.json (tokens), *_session/ (browser)

Usage:
  python cloud/vault_sync.py push    # commit + push local changes
  python cloud/vault_sync.py pull    # pull cloud changes
  python cloud/vault_sync.py sync    # pull then push (full sync)
  python cloud/vault_sync.py watch   # auto-sync every 60s (daemon mode)
  python cloud/vault_sync.py status  # show sync status
"""

import os
import sys
import time
import subprocess
import logging
from datetime import datetime
from pathlib import Path

VAULT_PATH   = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
SYNC_INTERVAL = 60   # seconds between auto-syncs
AGENT_ID      = os.environ.get("AGENT_ID", "local")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [SYNC] %(message)s")
log = logging.getLogger("vault_sync")


# ── .gitignore for security ───────────────────────────────────────────────────

GITIGNORE_CONTENT = """
# AI Employee Vault — Security-first .gitignore
# NEVER sync credentials or sessions

# Secrets
secrets/
*.env
*.json
!Dashboard.md
!Business_Goals.md

# Browser sessions
*_session/
whatsapp_session/

# Python cache
__pycache__/
*.pyc
*.pyo
*.pyd
.Python

# Logs (optional — comment out if you want cloud to see logs)
# Logs/

# Temp files
*.tmp
diagnose_*.py
ralph_task_*.json

# OS files
.DS_Store
Thumbs.db
desktop.ini
"""


def ensure_gitignore():
    """Create/update .gitignore to prevent secrets from syncing."""
    gitignore = VAULT_PATH / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE_CONTENT.strip(), encoding="utf-8")
        log.info(".gitignore created")
    else:
        content = gitignore.read_text(encoding="utf-8")
        if "secrets/" not in content:
            with open(gitignore, "a", encoding="utf-8") as f:
                f.write("\n# Auto-added by vault_sync.py\nsecrets/\n*_session/\n*.env\n")
            log.info(".gitignore updated with security rules")


def run_git(args: list, cwd: str = None) -> tuple[int, str, str]:
    """Run a git command, return (returncode, stdout, stderr)."""
    result = subprocess.run(
        ["git"] + args,
        cwd=cwd or str(VAULT_PATH),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def git_init():
    """Initialize git repo if not already done."""
    git_dir = VAULT_PATH / ".git"
    if not git_dir.exists():
        code, _, err = run_git(["init"])
        if code != 0:
            log.error(f"git init failed: {err}")
            return False
        log.info("Git repo initialized")

    # Check remote
    code, out, _ = run_git(["remote", "get-url", "origin"])
    if code != 0:
        log.warning("No git remote 'origin' configured.")
        log.warning("Add remote: git remote add origin https://github.com/<user>/AI_Employee_Vault.git")
        return False
    log.info(f"Git remote: {out}")
    return True


def push(message: str = None) -> bool:
    """Commit all markdown/state changes and push."""
    ensure_gitignore()

    # Stage only safe files
    safe_patterns = [
        "*.md", "Logs/*.json", "Needs_Action/", "Plans/", "Done/",
        "Pending_Approval/", "Approved/", "Rejected/", "Updates/",
        "In_Progress/", "Briefings/", ".gitignore",
    ]
    for pattern in safe_patterns:
        run_git(["add", pattern])

    # Check if anything to commit
    code, out, _ = run_git(["status", "--porcelain"])
    if not out:
        log.info("Nothing to commit — vault is up to date")
        return True

    # Commit
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    msg = message or f"[{AGENT_ID}] vault sync {ts}"
    code, _, err = run_git(["commit", "-m", msg])
    if code != 0:
        log.error(f"git commit failed: {err}")
        return False

    # Push
    code, _, err = run_git(["push", "origin", "main"])
    if code != 0:
        # Try master branch
        code, _, err = run_git(["push", "origin", "master"])
    if code != 0:
        log.error(f"git push failed: {err}")
        return False

    log.info(f"Pushed to remote — {msg}")
    return True


def pull() -> bool:
    """Pull latest changes from remote."""
    code, out, err = run_git(["pull", "--rebase", "origin", "main"])
    if code != 0:
        code, out, err = run_git(["pull", "--rebase", "origin", "master"])
    if code != 0:
        log.error(f"git pull failed: {err}")
        return False
    if "Already up to date" in out:
        log.debug("Already up to date")
    else:
        log.info(f"Pulled changes: {out[:100]}")

    # Process any new Updates/ signals from cloud
    process_cloud_updates()
    return True


def sync() -> bool:
    """Full sync: pull first, then push."""
    ok = pull()
    if ok:
        ok = push()
    return ok


def process_cloud_updates():
    """
    Merge cloud /Updates/ signals into local Dashboard.md.
    Cloud agent writes to Updates/, Local reads + merges + deletes.
    Single-writer rule: only Local writes to Dashboard.md.
    """
    updates_dir = VAULT_PATH / "Updates"
    if not updates_dir.exists():
        return

    update_files = list(updates_dir.glob("*.md"))
    if not update_files:
        return

    dashboard = VAULT_PATH / "Dashboard.md"
    merged = []

    for update_file in sorted(update_files):
        try:
            content = update_file.read_text(encoding="utf-8")
            # Extract signal lines (lines starting with "- [")
            for line in content.splitlines():
                if line.strip().startswith("- ["):
                    merged.append(line)
            update_file.unlink()  # delete after processing
        except Exception as e:
            log.error(f"Could not process update file {update_file.name}: {e}")

    if merged:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        with open(dashboard, "a", encoding="utf-8") as f:
            f.write(f"\n\n### Cloud Updates — {timestamp}\n")
            f.write("\n".join(merged))
        log.info(f"Merged {len(merged)} cloud updates into Dashboard.md")


def status():
    """Show git sync status."""
    code, out, _ = run_git(["status", "--short"])
    code2, log_out, _ = run_git(["log", "--oneline", "-5"])
    code3, remote, _ = run_git(["remote", "get-url", "origin"])

    print(f"\n{'='*50}")
    print("  Vault Git Sync Status")
    print(f"{'='*50}")
    print(f"  Remote : {remote or 'NOT SET'}")
    print(f"  Agent  : {AGENT_ID}")
    print()
    print("  Recent commits:")
    for line in log_out.splitlines():
        print(f"    {line}")
    print()
    if out:
        print("  Uncommitted changes:")
        for line in out.splitlines():
            print(f"    {line}")
    else:
        print("  Working tree clean ✅")
    print()


def watch():
    """Auto-sync daemon — pull+push every SYNC_INTERVAL seconds."""
    log.info(f"Auto-sync daemon started (interval: {SYNC_INTERVAL}s)")
    while True:
        try:
            sync()
        except Exception as e:
            log.error(f"Sync error: {e}")
        time.sleep(SYNC_INTERVAL)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"

    if cmd == "push":
        push(sys.argv[2] if len(sys.argv) > 2 else None)
    elif cmd == "pull":
        pull()
    elif cmd == "sync":
        sync()
    elif cmd == "watch":
        watch()
    elif cmd == "status":
        status()
    elif cmd == "init":
        git_init()
        ensure_gitignore()
    else:
        print(f"Unknown command: {cmd}")
        print("Usage: python cloud/vault_sync.py [push|pull|sync|watch|status|init]")
