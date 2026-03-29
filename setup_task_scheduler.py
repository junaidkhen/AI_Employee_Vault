"""
Windows Task Scheduler Setup
AI Employee watchers ko login pe auto-start karta hai.

Run (as Administrator): python setup_task_scheduler.py
Options:
  python setup_task_scheduler.py install   -- tasks install karo
  python setup_task_scheduler.py remove    -- tasks remove karo
  python setup_task_scheduler.py status    -- tasks ki status dekho
"""

import sys
import subprocess
import os
from pathlib import Path

# ── Config ─────────────────────────────────────────────────────────────────
VAULT_PATH   = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
WATCHER_DIR  = VAULT_PATH / "Watcher"
PYTHON_EXE   = sys.executable   # current Python interpreter path

CEO_BRIEFING_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>AI Employee - Weekly CEO Briefing (Sunday 9PM)</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-01-04T21:00:00</StartBoundary>
      <ScheduleByWeek>
        <WeeksInterval>1</WeeksInterval>
        <DaysOfWeek><Sunday /></DaysOfWeek>
      </ScheduleByWeek>
      <Enabled>true</Enabled>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <ExecutionTimeLimit>PT30M</ExecutionTimeLimit>
    <Hidden>true</Hidden>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python}</Command>
      <Arguments>"{script}"</Arguments>
      <WorkingDirectory>{workdir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""

TASKS = [
    {
        "name":        "AI_Employee\\GmailWatcher",
        "script":      str(WATCHER_DIR / "gmail_watcher.py"),
        "delay":       "PT1M",      # 1 minute after login
        "description": "AI Employee - Gmail unread email watcher",
        "hidden":      True,        # no console window
    },
    {
        "name":        "AI_Employee\\FilesystemWatcher",
        "script":      str(WATCHER_DIR / "filesystem_watcher.py"),
        "delay":       "PT30S",     # 30 seconds after login
        "description": "AI Employee - Vault filesystem watcher + plan generator",
        "hidden":      True,
    },
    {
        "name":        "AI_Employee\\WhatsAppWatcher",
        "script":      str(WATCHER_DIR / "whatsapp_watcher.py"),
        "delay":       "PT2M",      # 2 minutes after login (needs desktop ready)
        "description": "AI Employee - WhatsApp Web watcher (Playwright)",
        "hidden":      False,       # visible — shows browser window for QR
    },
    {
        "name":        "AI_Employee\\Watchdog",
        "script":      str(VAULT_PATH / "process_monitor.py"),
        "delay":       "PT3M",      # 3 minutes after login (after watchers start)
        "description": "AI Employee - Watchdog process health monitor",
        "hidden":      True,
    },
    {
        "name":        "AI_Employee\\NotificationsMonitor",
        "script":      str(WATCHER_DIR / "notifications_monitor.py"),
        "delay":       "PT5M",      # 5 minutes after login
        "description": "AI Employee - Twitter/LinkedIn notifications monitor (reply drafts)",
        "hidden":      True,
    },
]


# ── XML template ────────────────────────────────────────────────────────────
def make_task_xml(task: dict) -> str:
    """Generate Task Scheduler XML for a watcher task."""
    python_exe  = PYTHON_EXE.replace("\\", "\\\\")
    script_path = task["script"].replace("\\", "\\\\")
    work_dir    = str(WATCHER_DIR).replace("\\", "\\\\")

    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{task['description']}</Description>
    <Author>AI Employee</Author>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Delay>{task['delay']}</Delay>
      <Enabled>true</Enabled>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>999</Count>
    </RestartOnFailure>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <Hidden>{"true" if task["hidden"] else "false"}</Hidden>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python_exe}</Command>
      <Arguments>"{script_path}"</Arguments>
      <WorkingDirectory>{work_dir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""


def run(cmd: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


# ── Install ─────────────────────────────────────────────────────────────────
def install():
    print("\n=== Installing AI Employee Task Scheduler Tasks ===\n")

    # Create task folder in Task Scheduler
    run(["schtasks", "/create", "/tn", "AI_Employee", "/f",
         "/sc", "ONCE", "/st", "00:00", "/tr", "cmd"])
    run(["schtasks", "/delete", "/tn", "AI_Employee", "/f"])

    xml_dir = VAULT_PATH / "Logs" / "task_xml"
    xml_dir.mkdir(parents=True, exist_ok=True)

    for task in TASKS:
        short_name = task["name"].split("\\")[-1]
        xml_path   = xml_dir / f"{short_name}.xml"

        # Write XML (UTF-16 as required by schtasks)
        xml_content = make_task_xml(task)
        with open(xml_path, "w", encoding="utf-16") as f:
            f.write(xml_content)

        # Import XML into Task Scheduler
        code, out, err = run([
            "schtasks", "/create",
            "/tn", task["name"],
            "/xml", str(xml_path),
            "/f",
        ])

        if code == 0:
            print(f"  ✅ {short_name:20s} installed  (delay: {task['delay']})")
        else:
            print(f"  ❌ {short_name:20s} FAILED: {err or out}")

    print("\nDone! Tasks will auto-start on next login.")
    print("Abhi test karo: python setup_task_scheduler.py status")


# ── Remove ──────────────────────────────────────────────────────────────────
def remove():
    print("\n=== Removing AI Employee Tasks ===\n")
    for task in TASKS:
        short_name = task["name"].split("\\")[-1]
        code, out, err = run(["schtasks", "/delete", "/tn", task["name"], "/f"])
        if code == 0:
            print(f"  ✅ {short_name} removed")
        else:
            print(f"  ⚠️  {short_name}: {err or out}")

    # Remove folder
    run(["schtasks", "/delete", "/tn", "AI_Employee", "/f"])
    print("\nAll tasks removed.")


# ── Status ──────────────────────────────────────────────────────────────────
def status():
    print("\n=== AI Employee Task Status ===\n")
    for task in TASKS:
        short_name = task["name"].split("\\")[-1]
        code, out, err = run([
            "schtasks", "/query", "/tn", task["name"], "/fo", "LIST"
        ])
        if code != 0:
            print(f"  ❌ {short_name:20s} NOT FOUND")
            continue

        # Parse status from output
        status_line = next(
            (l for l in out.splitlines() if "Status" in l or "Last Run" in l),
            ""
        )
        print(f"  ✅ {short_name:20s} {status_line.strip()}")

    print()


# ── Run now (manual test) ────────────────────────────────────────────────────
def run_now(task_name: str = None):
    """Trigger task immediately (for testing)."""
    targets = [t for t in TASKS if task_name is None or task_name.lower() in t["name"].lower()]
    for task in targets:
        short_name = task["name"].split("\\")[-1]
        code, out, err = run(["schtasks", "/run", "/tn", task["name"]])
        if code == 0:
            print(f"  ▶ {short_name} started")
        else:
            print(f"  ❌ {short_name}: {err or out}")


def install_ceo_briefing():
    """Install the weekly CEO Briefing scheduled task (Sunday 9PM)."""
    print("\n[CEO Briefing] Installing weekly Sunday 9PM task...")
    xml_dir = VAULT_PATH / "Logs" / "task_xml"
    xml_dir.mkdir(parents=True, exist_ok=True)
    xml_path = xml_dir / "CEOBriefing.xml"

    xml_content = CEO_BRIEFING_XML.format(
        python=PYTHON_EXE,
        script=str(VAULT_PATH / "ceo_briefing.py"),
        workdir=str(VAULT_PATH),
    )
    with open(xml_path, "w", encoding="utf-16") as f:
        f.write(xml_content)

    code, out, err = run([
        "schtasks", "/create",
        "/tn", "AI_Employee\\CEOBriefing",
        "/xml", str(xml_path),
        "/f",
    ])
    if code == 0:
        print("  ✅ CEOBriefing       installed  (trigger: every Sunday 9PM)")
    else:
        print(f"  ❌ CEOBriefing FAILED: {err or out}")


# ── Entry point ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    action = sys.argv[1].lower() if len(sys.argv) > 1 else "install"

    if action == "install":
        install()
        install_ceo_briefing()
    elif action == "remove":
        remove()
    elif action == "status":
        status()
    elif action == "run":
        task_filter = sys.argv[2] if len(sys.argv) > 2 else None
        run_now(task_filter)
    else:
        print(f"Unknown action: {action}")
        print("Usage: python setup_task_scheduler.py [install|remove|status|run]")
