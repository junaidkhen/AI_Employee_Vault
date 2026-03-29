"""
Audit Logger - AI Employee Vault
Centralized JSON audit logging for all AI actions.

PDF requirement: Store logs in /Vault/Logs/YYYY-MM-DD.json
Retain for minimum 90 days. Every action logged with full context.

Usage:
    from audit_logger import log_action, ActionType

    log_action(
        action_type=ActionType.EMAIL_SEND,
        target="client@example.com",
        parameters={"subject": "Invoice #123"},
        result="success",
        approval_status="approved",
    )
"""

import json
import threading
from datetime import datetime, timedelta, timezone
UTC = timezone.utc
from pathlib import Path
from enum import Enum

# ── Config ─────────────────────────────────────────────────────────────────
VAULT_PATH      = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
LOGS_PATH       = VAULT_PATH / "Logs"
RETENTION_DAYS  = 90
ACTOR           = "ai_employee"

# Thread lock for concurrent writes (multiple watchers running)
_lock = threading.Lock()


# ── Action types ────────────────────────────────────────────────────────────
class ActionType:
    # Email
    EMAIL_SEND          = "email_send"
    EMAIL_DRAFT         = "email_draft"
    EMAIL_RECEIVED      = "email_received"

    # WhatsApp
    WHATSAPP_RECEIVED   = "whatsapp_received"
    WHATSAPP_SEND       = "whatsapp_send"

    # Social Media
    LINKEDIN_POST       = "linkedin_post"
    LINKEDIN_DRAFT      = "linkedin_draft"
    TWITTER_POST        = "twitter_post"
    FACEBOOK_POST       = "facebook_post"
    INSTAGRAM_POST      = "instagram_post"

    # Files / Vault
    FILE_CREATED        = "file_created"
    FILE_MOVED          = "file_moved"
    PLAN_CREATED        = "plan_created"
    TASK_PROCESSED      = "task_processed"

    # Approvals
    APPROVAL_REQUESTED  = "approval_requested"
    APPROVAL_GRANTED    = "approval_granted"
    APPROVAL_REJECTED   = "approval_rejected"

    # System
    WATCHER_STARTED     = "watcher_started"
    WATCHER_ERROR       = "watcher_error"
    WATCHER_RESTARTED   = "watcher_restarted"

    # Finance
    PAYMENT_FLAGGED     = "payment_flagged"
    PAYMENT_APPROVED    = "payment_approved"

    # CEO Briefing
    BRIEFING_GENERATED  = "briefing_generated"
    AUDIT_RUN           = "audit_run"


# ── Core logging function ───────────────────────────────────────────────────
def log_action(
    action_type: str,
    target: str = "",
    parameters: dict = None,
    result: str = "success",
    approval_status: str = "auto",
    approved_by: str = "system",
    actor: str = ACTOR,
    error: str = "",
) -> dict:
    """
    Write one audit entry to today's JSON log file.
    Returns the entry dict.
    Thread-safe — safe to call from multiple watcher processes.
    """
    LOGS_PATH.mkdir(exist_ok=True)

    entry = {
        "timestamp":       datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "action_type":     action_type,
        "actor":           actor,
        "target":          target,
        "parameters":      parameters or {},
        "approval_status": approval_status,
        "approved_by":     approved_by,
        "result":          result,
    }
    if error:
        entry["error"] = error

    log_file = LOGS_PATH / f"{datetime.now().strftime('%Y-%m-%d')}.json"

    with _lock:
        # Append to today's JSONL file (one JSON object per line)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    _cleanup_old_logs()
    return entry


def log_error(action_type: str, error: str, target: str = "", parameters: dict = None) -> dict:
    """Convenience wrapper for logging failures."""
    return log_action(
        action_type=action_type,
        target=target,
        parameters=parameters,
        result="failure",
        error=error,
    )


# ── Auto-cleanup old logs ───────────────────────────────────────────────────
_last_cleanup_date = None

def _cleanup_old_logs():
    """Delete log files older than RETENTION_DAYS. Runs once per day."""
    global _last_cleanup_date
    today = datetime.now().date()
    if _last_cleanup_date == today:
        return
    _last_cleanup_date = today

    cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
    for log_file in LOGS_PATH.glob("20??-??-??.json"):
        try:
            file_date = datetime.strptime(log_file.stem, "%Y-%m-%d")
            if file_date < cutoff:
                log_file.unlink()
        except (ValueError, OSError):
            continue


# ── Query helpers ───────────────────────────────────────────────────────────
def read_today() -> list[dict]:
    """Return all log entries from today."""
    return read_date(datetime.now().strftime("%Y-%m-%d"))


def read_date(date_str: str) -> list[dict]:
    """Return all log entries for a given date (YYYY-MM-DD)."""
    log_file = LOGS_PATH / f"{date_str}.json"
    if not log_file.exists():
        return []
    entries = []
    with open(log_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return entries


def read_last_n_days(n: int = 7) -> list[dict]:
    """Return all log entries from the last N days."""
    entries = []
    for i in range(n):
        date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        entries.extend(read_date(date))
    return sorted(entries, key=lambda e: e.get("timestamp", ""))


def summary(n_days: int = 7) -> dict:
    """
    Return action count summary for the last N days.
    Used by CEO Briefing generator.
    """
    entries = read_last_n_days(n_days)
    counts = {}
    failures = []
    for e in entries:
        at = e.get("action_type", "unknown")
        counts[at] = counts.get(at, 0) + 1
        if e.get("result") == "failure":
            failures.append(e)
    return {
        "period_days":   n_days,
        "total_actions": len(entries),
        "by_type":       counts,
        "failures":      failures,
        "failure_count": len(failures),
    }


# ── CLI for quick viewing ───────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "today"

    if cmd == "today":
        entries = read_today()
        print(f"\n=== Today's Audit Log ({len(entries)} entries) ===\n")
        for e in entries:
            status = "✅" if e["result"] == "success" else "❌"
            print(f"  {status} [{e['timestamp']}] {e['action_type']:25s} → {e['target']}")
            if e.get("error"):
                print(f"     ERROR: {e['error']}")

    elif cmd == "summary":
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
        s = summary(days)
        print(f"\n=== Audit Summary (last {days} days) ===")
        print(f"  Total actions : {s['total_actions']}")
        print(f"  Failures      : {s['failure_count']}")
        print(f"\n  By type:")
        for action, count in sorted(s["by_type"].items(), key=lambda x: -x[1]):
            print(f"    {action:30s} {count}")
        if s["failures"]:
            print(f"\n  Recent failures:")
            for f in s["failures"][-5:]:
                print(f"    [{f['timestamp']}] {f['action_type']} → {f.get('error','')}")

    elif cmd == "test":
        print("Writing test log entry...")
        entry = log_action(
            action_type=ActionType.EMAIL_SEND,
            target="test@example.com",
            parameters={"subject": "Test email"},
            result="success",
            approval_status="approved",
            approved_by="human",
        )
        print(f"Written: {entry}")
        print(f"File: {LOGS_PATH}/{datetime.now().strftime('%Y-%m-%d')}.json")

    else:
        print("Usage: python audit_logger.py [today|summary [days]|test]")
