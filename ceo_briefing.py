"""
CEO Briefing Generator — AI Employee Vault
Har Sunday raat auto-run hota hai (Task Scheduler se).
Vault data collect karta hai, Claude se analysis generate karta hai,
Briefings/ folder mein Monday Morning Briefing save karta hai.

Usage:
  python ceo_briefing.py           # generate this week's briefing
  python ceo_briefing.py --preview # show data without calling Claude
"""

import sys
import os
import json
import argparse
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent / "Watcher"))
from audit_logger import log_action, log_error, ActionType, read_last_n_days, summary

VAULT_PATH    = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
BRIEFINGS_DIR = VAULT_PATH / "Briefings"
BRIEFINGS_DIR.mkdir(exist_ok=True)


# ── Data collectors ─────────────────────────────────────────────────────────

def collect_vault_data() -> dict:
    """Gather all relevant data from the vault for briefing."""
    data = {}
    week_ago = datetime.now() - timedelta(days=7)

    # 1. Business Goals
    goals_file = VAULT_PATH / "Business_Goals.md"
    data["business_goals"] = goals_file.read_text(encoding="utf-8") if goals_file.exists() else ""

    # 2. Dashboard
    dashboard = VAULT_PATH / "Dashboard.md"
    data["dashboard"] = dashboard.read_text(encoding="utf-8") if dashboard.exists() else ""

    # 3. Completed tasks this week (Done/ folder)
    done_files = sorted((VAULT_PATH / "Done").glob("*.md"),
                        key=lambda f: f.stat().st_mtime, reverse=True)
    recent_done = []
    for f in done_files:
        if datetime.fromtimestamp(f.stat().st_mtime) > week_ago:
            recent_done.append(f.name)
    data["completed_this_week"] = recent_done

    # 4. Plans created this week (Plans/ folder)
    plan_files = sorted((VAULT_PATH / "Plans").glob("*.md"),
                        key=lambda f: f.stat().st_mtime, reverse=True)
    recent_plans = []
    for f in plan_files[:10]:
        if datetime.fromtimestamp(f.stat().st_mtime) > week_ago:
            try:
                content = f.read_text(encoding="utf-8")[:300]
                recent_plans.append({"file": f.name, "preview": content})
            except Exception:
                pass
    data["plans_this_week"] = recent_plans

    # 5. Pending approvals
    pending = list((VAULT_PATH / "Pending_Approval").glob("*.md"))
    data["pending_approvals"] = [f.name for f in pending]

    # 6. Audit log summary (last 7 days)
    data["audit_summary"] = summary(n_days=7)

    # 7. LinkedIn activity from audit log
    audit_entries = read_last_n_days(7)
    social_posts = [e for e in audit_entries
                    if e.get("action_type") in
                    ("linkedin_post", "twitter_post", "facebook_post", "instagram_post")]
    data["social_posts_count"] = len(social_posts)
    data["social_posts"] = social_posts

    # 8. Email stats
    emails_received = [e for e in audit_entries if e.get("action_type") == "email_received"]
    emails_sent     = [e for e in audit_entries if e.get("action_type") == "email_send"]
    data["emails_received"] = len(emails_received)
    data["emails_sent"]     = len(emails_sent)

    # 9. Errors this week
    failures = [e for e in audit_entries if e.get("result") == "failure"]
    data["failures"] = failures

    return data


def format_data_for_claude(data: dict) -> str:
    """Format collected data into a structured context for Claude."""
    week_str = f"{(datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')} to {datetime.now().strftime('%Y-%m-%d')}"

    completed_list = "\n".join(f"  - {f}" for f in data["completed_this_week"]) or "  (none)"
    pending_list   = "\n".join(f"  - {f}" for f in data["pending_approvals"]) or "  (none)"
    failure_list   = "\n".join(
        f"  - [{e['timestamp']}] {e['action_type']}: {e.get('error','')}"
        for e in data["failures"]
    ) or "  (none)"

    audit = data["audit_summary"]

    return f"""You are generating a Monday Morning CEO Briefing for Junaid Khan.
Analyze the data below and create a professional, concise business briefing.

=== PERIOD ===
{week_str}

=== BUSINESS GOALS ===
{data['business_goals'][:800]}

=== ACTIVITY SUMMARY (Last 7 days) ===
- Tasks completed: {len(data['completed_this_week'])}
- Plans created: {len(data['plans_this_week'])}
- Emails received: {data['emails_received']}
- Emails sent: {data['emails_sent']}
- Social media posts: {data['social_posts_count']}
- Total AI actions: {audit['total_actions']}
- Failures/errors: {audit['failure_count']}

=== COMPLETED TASKS ===
{completed_list}

=== PENDING APPROVALS ===
{pending_list}

=== ERRORS & FAILURES ===
{failure_list}

=== RECENT DASHBOARD ===
{data['dashboard'][-1500:]}

=== INSTRUCTIONS ===
Generate a Monday Morning CEO Briefing in Markdown format with:
1. ## Executive Summary (2-3 sentences, key wins + one concern)
2. ## This Week's Activity (bullet points from data above)
3. ## Pending Actions (things needing human attention)
4. ## Bottlenecks & Issues (errors, stuck tasks, delays)
5. ## Proactive Suggestions (3-5 actionable recommendations based on patterns)
6. ## Next Week Focus (top 3 priorities)

Be specific, data-driven, and actionable. Use PKR for amounts.
Keep total length under 600 words.
"""


def generate_briefing_with_claude(prompt: str) -> str:
    """Call Claude CLI to generate the briefing narrative."""
    import shutil
    claude = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude:
        for p in [os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
                  os.path.expandvars(r"%APPDATA%\npm\claude")]:
            if os.path.exists(p):
                claude = p
                break

    if not claude:
        return "⚠️ Claude CLI not found — install with: npm install -g @anthropic/claude-code"

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt",
                                         delete=False, encoding="utf-8") as f:
            f.write(prompt)
            tmp_path = f.name

        cmd = f'type "{tmp_path}" | "{claude}" -p'
        result = subprocess.run(cmd, shell=True, capture_output=True, timeout=120,
                                cwd=str(VAULT_PATH))
        output = result.stdout.decode("utf-8", errors="replace").strip()
        if result.returncode == 0 and output:
            return output
        err = result.stderr.decode("utf-8", errors="replace").strip()
        return f"⚠️ Claude error: {err}"
    except subprocess.TimeoutExpired:
        return "⚠️ Claude CLI timed out after 120s"
    except Exception as e:
        return f"⚠️ Error: {e}"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def save_briefing(content: str, data: dict) -> Path:
    """Save the briefing to Briefings/ folder."""
    today     = datetime.now()
    filename  = f"{today.strftime('%Y-%m-%d')}_Monday_Briefing.md"
    filepath  = BRIEFINGS_DIR / filename
    week_str  = f"{(today - timedelta(days=7)).strftime('%Y-%m-%d')} to {today.strftime('%Y-%m-%d')}"

    full_content = f"""---
generated: {today.isoformat()}
period: {week_str}
tasks_completed: {len(data['completed_this_week'])}
emails_received: {data['emails_received']}
emails_sent: {data['emails_sent']}
social_posts: {data['social_posts_count']}
pending_approvals: {len(data['pending_approvals'])}
---

# Monday Morning CEO Briefing
**{today.strftime('%B %d, %Y')}**

{content}

---
*Generated by AI Employee v1.0 | {today.strftime('%Y-%m-%d %H:%M')}*
"""
    filepath.write_text(full_content, encoding="utf-8")
    return filepath


def update_dashboard(briefing_path: Path):
    """Add briefing link to Dashboard.md."""
    dashboard = VAULT_PATH / "Dashboard.md"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        with open(dashboard, "a", encoding="utf-8") as f:
            f.write(f"\n- [{timestamp}] CEO Briefing generated: {briefing_path.name}")
    except Exception:
        pass


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="CEO Briefing Generator")
    parser.add_argument("--preview", action="store_true",
                        help="Show collected data without calling Claude")
    args = parser.parse_args()

    print("\n" + "="*55)
    print("  Monday Morning CEO Briefing Generator")
    print("="*55)

    print("\n[1] Vault data collect kar raha hai...")
    data = collect_vault_data()

    print(f"    Tasks completed this week : {len(data['completed_this_week'])}")
    print(f"    Pending approvals         : {len(data['pending_approvals'])}")
    print(f"    Emails received           : {data['emails_received']}")
    print(f"    Emails sent               : {data['emails_sent']}")
    print(f"    Social posts              : {data['social_posts_count']}")
    print(f"    AI actions total          : {data['audit_summary']['total_actions']}")
    print(f"    Failures                  : {data['audit_summary']['failure_count']}")

    if args.preview:
        print("\n[PREVIEW MODE] Data collected. Claude call skipped.")
        print("\nPrompt preview (first 500 chars):")
        print(format_data_for_claude(data)[:500] + "...")
        return

    print("\n[2] Claude se briefing generate kar raha hai...")
    prompt  = format_data_for_claude(data)
    content = generate_briefing_with_claude(prompt)

    print("\n[3] Briefing save kar raha hai...")
    briefing_path = save_briefing(content, data)
    update_dashboard(briefing_path)

    log_action(ActionType.BRIEFING_GENERATED,
               target=briefing_path.name,
               parameters={
                   "tasks_completed": len(data["completed_this_week"]),
                   "pending_approvals": len(data["pending_approvals"]),
               })

    print(f"\n✅ Briefing saved: {briefing_path}")
    print(f"\n{'='*55}")
    print("BRIEFING PREVIEW:")
    print("="*55)
    print(content[:800] + ("..." if len(content) > 800 else ""))
    print("="*55 + "\n")


if __name__ == "__main__":
    main()
