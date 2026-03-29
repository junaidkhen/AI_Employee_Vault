"""
Ralph Wiggum Stop Hook
Claude jab exit karne ki koshish kare, ye hook check karta hai:
- Koi active ralph_task_*.json file hai?
- Task /Done mein hai ya TASK_COMPLETE promise output mein hai?
- Agar nahi → exit block karo, prompt re-inject karo

Claude Code hooks docs:
https://docs.anthropic.com/en/docs/claude-code/hooks

Hook input (stdin): JSON with keys:
  - transcript: list of messages
  - cwd: current working directory

Hook output (stdout): JSON
  - {"action": "block", "reason": "...", "continue_prompt": "..."}  → block exit
  - {"action": "allow"}                                              → allow exit
"""

import json
import sys
from pathlib import Path

VAULT_PATH  = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
DONE_PATH   = VAULT_PATH / "Done"
TASK_GLOB   = "ralph_task_*.json"
MAX_ITER    = 10   # safety cap — prevent infinite loops


def main():
    # Read hook input from stdin
    try:
        hook_input = json.loads(sys.stdin.read())
    except Exception:
        # If we can't read input, allow exit safely
        print(json.dumps({"action": "allow"}))
        return

    # Find active ralph task files
    active_tasks = list(VAULT_PATH.glob(TASK_GLOB))
    if not active_tasks:
        # No ralph loop running — allow exit normally
        print(json.dumps({"action": "allow"}))
        return

    task_file = active_tasks[0]   # one task at a time

    try:
        task = json.loads(task_file.read_text(encoding="utf-8"))
    except Exception:
        print(json.dumps({"action": "allow"}))
        return

    task_id      = task.get("task_id", "unknown")
    prompt       = task.get("prompt", "")
    promise      = task.get("completion_promise", "TASK_COMPLETE")
    iteration    = task.get("iteration", 0)
    max_iter     = task.get("max_iterations", MAX_ITER)
    done_file    = task.get("done_file", "")
    status       = task.get("status", "running")

    # ── Check completion ──────────────────────────────────────────────────

    # 1. Status already marked complete
    if status == "complete":
        _cleanup(task_file, task_id, "status=complete")
        print(json.dumps({"action": "allow"}))
        return

    # 2. Done file moved to /Done folder
    if done_file and (DONE_PATH / Path(done_file).name).exists():
        _cleanup(task_file, task_id, f"done_file found in /Done")
        print(json.dumps({"action": "allow"}))
        return

    # 3. Claude output contains promise keyword
    transcript = hook_input.get("transcript", [])
    last_output = ""
    for msg in reversed(transcript):
        if msg.get("role") == "assistant":
            for block in msg.get("content", []):
                if isinstance(block, dict) and block.get("type") == "text":
                    last_output = block.get("text", "")
                    break
            if last_output:
                break

    if promise in last_output:
        _cleanup(task_file, task_id, f"promise '{promise}' found in output")
        print(json.dumps({"action": "allow"}))
        return

    # ── Max iterations reached ────────────────────────────────────────────
    if iteration >= max_iter:
        _cleanup(task_file, task_id, f"max_iterations ({max_iter}) reached")
        print(json.dumps({
            "action": "allow",
        }))
        return

    # ── Block exit and re-inject prompt ──────────────────────────────────
    iteration += 1
    task["iteration"] = iteration
    task_file.write_text(json.dumps(task, indent=2), encoding="utf-8")

    continue_prompt = (
        f"[Ralph Wiggum Loop — iteration {iteration}/{max_iter}]\n\n"
        f"Task is NOT complete yet. Continue working on:\n\n"
        f"{prompt}\n\n"
        f"When done, output: <promise>{promise}</promise>"
    )

    print(json.dumps({
        "action": "block",
        "reason": f"Ralph loop active: task '{task_id}' iteration {iteration}/{max_iter}",
        "continue_prompt": continue_prompt,
    }))


def _cleanup(task_file: Path, task_id: str, reason: str):
    """Mark task complete and optionally remove task file."""
    try:
        task = json.loads(task_file.read_text(encoding="utf-8"))
        task["status"] = "complete"
        task["completed_reason"] = reason
        task_file.write_text(json.dumps(task, indent=2), encoding="utf-8")
    except Exception:
        pass


if __name__ == "__main__":
    main()
