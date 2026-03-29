"""
Ralph Wiggum Loop — Autonomous Task Orchestrator
Claude ko ek task deta hai aur tab tak chalata hai jab tak complete na ho.

PDF reference (Section 2D):
  Stop hook intercepts Claude's exit → checks completion → re-injects prompt if needed.

Usage:
  python ralph_loop.py "Process all files in Needs_Action"
  python ralph_loop.py "Needs_Action process karo" --max-iter 15
  python ralph_loop.py "Weekly audit generate karo" --done-file "Briefings/weekly.md"
  python ralph_loop.py --status          # active task dekho
  python ralph_loop.py --stop            # active task cancel karo
"""

import sys
import json
import uuid
import subprocess
import os
import time
import argparse
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent / "Watcher"))
from audit_logger import log_action, ActionType

VAULT_PATH  = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
CLAUDE_CMD  = None   # auto-detected below


def find_claude() -> str:
    import shutil
    found = shutil.which("claude") or shutil.which("claude.cmd")
    if found:
        return found
    for path in [
        os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
        os.path.expandvars(r"%APPDATA%\npm\claude"),
    ]:
        if os.path.exists(path):
            return path
    return "claude"


def create_task(prompt: str, max_iterations: int = 10,
                done_file: str = "", promise: str = "TASK_COMPLETE") -> Path:
    """Create ralph_task_*.json file in vault root."""
    task_id   = uuid.uuid4().hex[:8]
    task_file = VAULT_PATH / f"ralph_task_{task_id}.json"
    task = {
        "task_id":            task_id,
        "prompt":             prompt,
        "completion_promise": promise,
        "done_file":          done_file,
        "max_iterations":     max_iterations,
        "iteration":          0,
        "status":             "running",
        "created":            datetime.now().isoformat(),
    }
    task_file.write_text(json.dumps(task, indent=2), encoding="utf-8")
    return task_file


def run_loop(prompt: str, max_iterations: int = 10,
             done_file: str = "", promise: str = "TASK_COMPLETE"):
    """Start a Ralph Wiggum loop for the given prompt."""

    # Check no other loop is running
    existing = list(VAULT_PATH.glob("ralph_task_*.json"))
    for f in existing:
        try:
            t = json.loads(f.read_text())
            if t.get("status") == "running":
                print(f"⚠️  Active task already running: {t['task_id']}")
                print(f"   Use --stop to cancel it first.")
                return
        except Exception:
            pass

    task_file = create_task(prompt, max_iterations, done_file, promise)
    task_id   = json.loads(task_file.read_text())["task_id"]

    print(f"\n{'='*55}")
    print(f"  Ralph Wiggum Loop Started")
    print(f"{'='*55}")
    print(f"  Task ID     : {task_id}")
    print(f"  Prompt      : {prompt[:70]}{'...' if len(prompt)>70 else ''}")
    print(f"  Max iters   : {max_iterations}")
    print(f"  Promise     : {promise}")
    if done_file:
        print(f"  Done file   : {done_file}")
    print(f"{'='*55}\n")

    log_action(ActionType.WATCHER_STARTED, target=f"ralph_task_{task_id}",
               parameters={"prompt": prompt[:100], "max_iterations": max_iterations})

    claude_path = find_claude()

    # Initial prompt instructs Claude about the loop
    full_prompt = (
        f"{prompt}\n\n"
        f"---\n"
        f"You are running in a Ralph Wiggum autonomous loop (task ID: {task_id}).\n"
        f"Work through this task completely, step by step.\n"
        f"Check /Needs_Action, /Plans, /Done folders as needed.\n"
        f"When fully complete, output exactly: <promise>{promise}</promise>\n"
        f"Max iterations remaining: {max_iterations}"
    )

    import tempfile
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt",
                                         delete=False, encoding="utf-8") as f:
            f.write(full_prompt)
            tmp = f.name

        print(f"Starting Claude (cwd: {VAULT_PATH})...\n")
        cmd = f'type "{tmp}" | "{claude_path}" -p'
        result = subprocess.run(cmd, shell=True, cwd=str(VAULT_PATH))

        # Read final task status
        task = json.loads(task_file.read_text())
        final_status = task.get("status", "unknown")
        iterations   = task.get("iteration", 0)
        reason       = task.get("completed_reason", "")

        print(f"\n{'='*55}")
        print(f"  Ralph Loop Finished")
        print(f"  Status     : {final_status}")
        print(f"  Iterations : {iterations}")
        if reason:
            print(f"  Reason     : {reason}")
        print(f"{'='*55}\n")

        log_action(ActionType.TASK_PROCESSED,
                   target=f"ralph_task_{task_id}",
                   parameters={"iterations": iterations, "status": final_status})

    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


def show_status():
    """Show all ralph task files and their status."""
    tasks = list(VAULT_PATH.glob("ralph_task_*.json"))
    if not tasks:
        print("No Ralph loop tasks found.")
        return
    print(f"\n{'='*55}")
    print(f"  Ralph Loop Tasks")
    print(f"{'='*55}")
    for f in tasks:
        try:
            t = json.loads(f.read_text())
            icon = "▶" if t.get("status") == "running" else "✅"
            print(f"  {icon} [{t['task_id']}] iter:{t.get('iteration',0)}/{t.get('max_iterations',10)}"
                  f" | {t.get('status','?')} | {t.get('prompt','')[:50]}")
        except Exception:
            print(f"  ? {f.name}")
    print()


def stop_task():
    """Cancel the active ralph loop task."""
    tasks = list(VAULT_PATH.glob("ralph_task_*.json"))
    stopped = 0
    for f in tasks:
        try:
            t = json.loads(f.read_text())
            if t.get("status") == "running":
                t["status"] = "cancelled"
                f.write_text(json.dumps(t, indent=2))
                print(f"  Cancelled: {t['task_id']}")
                stopped += 1
        except Exception:
            pass
    if stopped == 0:
        print("No running tasks found.")


# ── Entry point ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ralph Wiggum Loop Orchestrator")
    parser.add_argument("prompt", nargs="?", help="Task prompt for Claude")
    parser.add_argument("--max-iter", type=int, default=10,
                        help="Max loop iterations (default: 10)")
    parser.add_argument("--done-file", default="",
                        help="File path that signals completion when it appears in /Done")
    parser.add_argument("--promise", default="TASK_COMPLETE",
                        help="Promise string Claude outputs when done")
    parser.add_argument("--status", action="store_true", help="Show task status")
    parser.add_argument("--stop",   action="store_true", help="Cancel active task")
    args = parser.parse_args()

    if args.status:
        show_status()
    elif args.stop:
        stop_task()
    elif args.prompt:
        run_loop(
            prompt=args.prompt,
            max_iterations=args.max_iter,
            done_file=args.done_file,
            promise=args.promise,
        )
    else:
        parser.print_help()
