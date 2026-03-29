#!/usr/bin/env python3
"""
Cloud Agent — AI Employee Platinum Tier
24/7 always-on agent running on Oracle/AWS VM.

PDF Work-Zone Specialization:
  Cloud owns:
    - Email triage + draft replies (draft-only, no direct send)
    - Social post generation + scheduling (queues to Pending_Approval/)
    - CEO Briefing generation
  Local owns:
    - Approvals + final send/post
    - WhatsApp session
    - Payments/banking
    - Writing to Dashboard.md (single-writer rule)

Claim-by-Move Rule (PDF):
  First agent to move item from /Needs_Action/<domain>/ to
  /In_Progress/<agent_id>/ owns it. Other agents skip it.

Communication:
  Cloud writes to /Updates/ → Local merges into Dashboard.md
  Cloud never writes directly to Dashboard.md

Usage:
  python cloud/cloud_agent.py          # Start cloud agent
  python cloud/cloud_agent.py --test   # Test mode (no Claude calls)
"""

import os
import sys
import time
import shutil
import logging
import tempfile
import subprocess
from datetime import datetime
from pathlib import Path

# Support running both on Windows (dev) and Linux (cloud VM)
if sys.platform == "win32":
    VAULT_PATH = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
else:
    VAULT_PATH = Path(os.environ.get("VAULT_PATH", "/home/ubuntu/AI_Employee_Vault"))

AGENT_ID      = os.environ.get("AGENT_ID", "cloud-01")
CHECK_INTERVAL = int(os.environ.get("CHECK_INTERVAL", "120"))  # 2 min
TEST_MODE      = "--test" in sys.argv

LOGS_DIR           = VAULT_PATH / "Logs"
NEEDS_ACTION_DIR   = VAULT_PATH / "Needs_Action"
IN_PROGRESS_DIR    = VAULT_PATH / "In_Progress" / AGENT_ID
PLANS_DIR          = VAULT_PATH / "Plans"
PENDING_DIR        = VAULT_PATH / "Pending_Approval"
UPDATES_DIR        = VAULT_PATH / "Updates"   # cloud writes here only
DONE_DIR           = VAULT_PATH / "Done"

# Create required directories
for d in [LOGS_DIR, IN_PROGRESS_DIR, PLANS_DIR, PENDING_DIR, UPDATES_DIR, DONE_DIR]:
    d.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format=f"%(asctime)s [{AGENT_ID}] %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "cloud_agent.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("cloud_agent")


# ── Claude CLI helper ─────────────────────────────────────────────────────────

def find_claude() -> str:
    import shutil as sh
    found = sh.which("claude") or sh.which("claude.cmd")
    if found:
        return found
    for p in [
        os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
        "/usr/local/bin/claude",
        "/usr/bin/claude",
    ]:
        if os.path.exists(p):
            return p
    return "claude"


def call_claude(prompt: str, timeout: int = 90) -> str:
    """Call Claude CLI via temp file pipe."""
    if TEST_MODE:
        return f"[TEST MODE] Would call Claude with: {prompt[:100]}..."

    claude = find_claude()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt",
                                         delete=False, encoding="utf-8") as f:
            f.write(prompt)
            tmp_path = f.name

        if sys.platform == "win32":
            cmd = f'type "{tmp_path}" | "{claude}" -p'
        else:
            cmd = f'cat "{tmp_path}" | {claude} -p'

        result = subprocess.run(
            cmd, shell=True, capture_output=True, timeout=timeout,
            cwd=str(VAULT_PATH)
        )
        output = result.stdout.decode("utf-8", errors="replace").strip()
        return output if result.returncode == 0 else f"[Claude error]: {result.stderr.decode()[:200]}"
    except subprocess.TimeoutExpired:
        return "[Claude timed out]"
    except Exception as e:
        return f"[Claude error]: {e}"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


# ── Claim-by-Move ─────────────────────────────────────────────────────────────

def claim_task(task_file: Path) -> Path | None:
    """
    Claim-by-move rule: atomically move task from Needs_Action → In_Progress/<agent_id>/
    Returns new path if claimed, None if already claimed by another agent.
    """
    dest = IN_PROGRESS_DIR / task_file.name
    try:
        task_file.rename(dest)   # atomic on same filesystem
        log.info(f"Claimed: {task_file.name}")
        return dest
    except FileNotFoundError:
        # Another agent claimed it first
        return None
    except Exception as e:
        log.error(f"Could not claim {task_file.name}: {e}")
        return None


def release_task(task_file: Path, move_to: str = "done"):
    """Move claimed task to Done/ after processing."""
    if move_to == "done":
        dest = DONE_DIR / task_file.name
    else:
        dest = VAULT_PATH / move_to / task_file.name
    try:
        shutil.move(str(task_file), str(dest))
    except Exception as e:
        log.error(f"Could not release {task_file.name}: {e}")


# ── Cloud Update writer ───────────────────────────────────────────────────────

def write_update(message: str):
    """
    Write a signal to /Updates/ for Local to merge into Dashboard.md.
    Cloud NEVER writes directly to Dashboard.md (single-writer rule).
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    update_file = UPDATES_DIR / f"update_{AGENT_ID}_{timestamp}.md"
    content = f"- [{datetime.now().strftime('%Y-%m-%d %H:%M')}] [{AGENT_ID}] {message}\n"
    update_file.write_text(content, encoding="utf-8")


# ── Email triage (Cloud's job) ────────────────────────────────────────────────

def process_email_task(task_file: Path):
    """
    Cloud role: read email task, generate draft reply, queue to Pending_Approval/.
    Does NOT send — Local approves and sends.
    """
    content = task_file.read_text(encoding="utf-8")
    log.info(f"Processing email task: {task_file.name}")

    prompt = f"""You are an AI Email Assistant. Read this email task and:
1. Write a professional draft reply (3-5 sentences, polite, Pakistani business context)
2. Suggest priority: HIGH/MEDIUM/LOW
3. Note any actions needed (invoice, meeting, info request, etc.)

Email task:
{content[:2000]}

Output format:
PRIORITY: <HIGH/MEDIUM/LOW>
ACTIONS: <brief list>
DRAFT_REPLY:
<the draft reply>
"""

    analysis = call_claude(prompt)

    # Parse draft reply
    draft_reply = ""
    if "DRAFT_REPLY:" in analysis:
        draft_reply = analysis.split("DRAFT_REPLY:", 1)[1].strip()

    # Extract recipient from task file
    recipient = ""
    for line in content.splitlines():
        if line.startswith("from:"):
            recipient = line.split("from:", 1)[1].strip()
            break

    # Queue draft reply for Local approval
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    approval_file = PENDING_DIR / f"email_draft_{timestamp}.md"

    import json
    details = {
        "action":   "send_email",
        "to":       recipient,
        "subject":  f"Re: {task_file.stem}",
        "content":  draft_reply,
        "drafted_by": AGENT_ID,
    }

    approval_content = f"""---
action: send_email
platform: email
drafted_by: {AGENT_ID}
created: {datetime.now().isoformat()}
details: {json.dumps(details)}
---

# Email Draft — Pending Local Approval

**From task:** {task_file.name}
**To:** {recipient}
**Drafted by:** Cloud Agent ({AGENT_ID})

## AI Analysis
{analysis[:500]}

## Proposed Reply
{draft_reply}

---
## Actions
- Move to `Done/` to **APPROVE** and send
- Delete to **REJECT**

*Drafted by Cloud AI Employee — requires Local approval before sending*
"""
    approval_file.write_text(approval_content, encoding="utf-8")
    log.info(f"Email draft queued: {approval_file.name}")
    write_update(f"Email draft ready for approval: {approval_file.name}")


# ── Social post drafting (Cloud's job) ───────────────────────────────────────

def process_social_task(task_file: Path):
    """
    Cloud role: generate social posts, queue to Pending_Approval/.
    Does NOT post — Local approves and posts.
    """
    content   = task_file.read_text(encoding="utf-8")
    topic     = task_file.stem.replace("_", " ")
    platforms = ["linkedin", "twitter"]  # cloud handles drafts

    log.info(f"Generating social posts for: {topic}")

    for platform in platforms:
        prompt = f"""Generate a {platform} post about: {topic}
{'Under 280 characters, 2-3 hashtags.' if platform == 'twitter' else '150-200 words, 3-5 hashtags, professional tone.'}
Pakistani business context. Output ONLY the post text."""

        post_content = call_claude(prompt, timeout=60)
        if not post_content or post_content.startswith("["):
            continue

        import json
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        approval_file = PENDING_DIR / f"{platform}_cloud_{timestamp}.md"
        details = {
            "action":     f"post_{platform}",
            "platform":   platform,
            "content":    post_content,
            "topic":      topic,
            "drafted_by": AGENT_ID,
        }
        approval_content = f"""---
action: post_{platform}
platform: {platform}
topic: {topic}
drafted_by: {AGENT_ID}
created: {datetime.now().isoformat()}
details: {json.dumps(details)}
---

# {platform.title()} Draft — Pending Local Approval

**Drafted by:** Cloud Agent ({AGENT_ID})

## Proposed Post ({len(post_content)} chars)

{post_content}

---
- Move to `Done/` → **APPROVE** and auto-post
- Delete → **REJECT**
"""
        approval_file.write_text(approval_content, encoding="utf-8")
        log.info(f"{platform} draft queued: {approval_file.name}")

    write_update(f"Social drafts ready: {topic}")


# ── Main processing loop ─────────────────────────────────────────────────────

def scan_and_process():
    """Scan Needs_Action/ for tasks Cloud should handle."""
    if not NEEDS_ACTION_DIR.exists():
        return

    tasks = list(NEEDS_ACTION_DIR.glob("*.md"))
    if not tasks:
        return

    log.info(f"Found {len(tasks)} task(s) in Needs_Action/")

    for task_file in tasks:
        # Skip if already in In_Progress by any agent
        in_progress_pattern = list((VAULT_PATH / "In_Progress").glob(f"*/{task_file.name}"))
        if in_progress_pattern:
            log.debug(f"Skipping {task_file.name} — already claimed")
            continue

        # Determine task type
        name_lower = task_file.name.lower()
        content    = ""
        try:
            content = task_file.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        # Cloud handles: email triage
        if name_lower.startswith("email_") or "type: email" in content:
            claimed = claim_task(task_file)
            if claimed:
                try:
                    process_email_task(claimed)
                    release_task(claimed, "done")
                except Exception as e:
                    log.error(f"Error processing email task: {e}")
                    release_task(claimed, "done")  # move to done even on error

        # Cloud handles: social post requests
        elif name_lower.startswith("social_") or "post_request" in content:
            claimed = claim_task(task_file)
            if claimed:
                try:
                    process_social_task(claimed)
                    release_task(claimed, "done")
                except Exception as e:
                    log.error(f"Error processing social task: {e}")
                    release_task(claimed, "done")


def run():
    log.info("=" * 55)
    log.info(f"  Cloud Agent {AGENT_ID} starting...")
    log.info(f"  Vault: {VAULT_PATH}")
    log.info(f"  Check interval: {CHECK_INTERVAL}s")
    log.info(f"  Mode: {'TEST' if TEST_MODE else 'LIVE'}")
    log.info("=" * 55)

    write_update(f"Cloud Agent {AGENT_ID} online — monitoring started")

    while True:
        try:
            scan_and_process()
        except Exception as e:
            log.error(f"Main loop error: {e}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    if "--once" in sys.argv:
        scan_and_process()
    else:
        run()
