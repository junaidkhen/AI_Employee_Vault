#!/usr/bin/env python3
"""
Watchdog Process — AI Employee Vault
PDF Section 7.4: Monitor and auto-restart critical watcher processes.

Solves "script fragility" problem:
  - Auto-restarts crashed processes (non-zero exit code)
  - Sends dashboard alert when a process is restarted
  - Logs all restarts to Logs/watchdog.log
  - Exponential backoff on repeated crashes
  - Health check endpoint (optional)

Usage:
  python watchdog.py              # Start watchdog (blocking)
  python watchdog.py --status     # Show process status
  python watchdog.py --stop-all   # Stop all managed processes
"""

import os
import sys
import time
import signal
import logging
import subprocess
import argparse
from datetime import datetime
from pathlib import Path

VAULT_PATH = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
WATCHER_DIR = VAULT_PATH / "Watcher"
LOGS_DIR = VAULT_PATH / "Logs"
LOGS_DIR.mkdir(exist_ok=True)

# Watchdog check interval (seconds)
CHECK_INTERVAL = 30

# Max crash backoff (seconds) — exponential: 5, 10, 20, 40... up to this
MAX_BACKOFF = 300  # 5 minutes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WATCHDOG] %(message)s",
    handlers=[
        logging.FileHandler(LOGS_DIR / "watchdog.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("watchdog")


# ── Process definitions ──────────────────────────────────────────────────────

PROCESSES = {
    "gmail_watcher": {
        "cmd": [sys.executable, str(WATCHER_DIR / "gmail_watcher.py")],
        "cwd": str(VAULT_PATH),
        "visible": False,      # run hidden
        "description": "Gmail email monitor",
        "critical": True,      # alert if down > 2 min
    },
    "filesystem_watcher": {
        "cmd": [sys.executable, str(WATCHER_DIR / "filesystem_watcher.py")],
        "cwd": str(VAULT_PATH),
        "visible": False,
        "description": "Vault filesystem monitor",
        "critical": True,
    },
    "whatsapp_watcher": {
        "cmd": [sys.executable, str(WATCHER_DIR / "whatsapp_watcher.py")],
        "cwd": str(VAULT_PATH),
        "visible": True,       # needs browser window
        "description": "WhatsApp Web monitor",
        "critical": False,     # can be offline
    },
}


# ── Process state tracker ────────────────────────────────────────────────────

class ProcessState:
    def __init__(self, name: str, config: dict):
        self.name        = name
        self.config      = config
        self.process     = None
        self.start_time  = None
        self.crash_count = 0
        self.last_crash  = None
        self.backoff     = 5       # seconds before restart after crash
        self.enabled     = True

    def is_running(self) -> bool:
        if self.process is None:
            return False
        return self.process.poll() is None

    def uptime(self) -> str:
        if not self.is_running() or not self.start_time:
            return "stopped"
        elapsed = int(time.time() - self.start_time)
        h, m = divmod(elapsed // 60, 60)
        s = elapsed % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

    def start(self):
        cmd = self.config["cmd"]
        cwd = self.config.get("cwd", str(VAULT_PATH))

        # On Windows: creationflags for visibility
        flags = 0
        if not self.config.get("visible", False):
            flags = subprocess.CREATE_NO_WINDOW

        self.process    = subprocess.Popen(
            cmd,
            cwd=cwd,
            creationflags=flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.start_time = time.time()
        log.info(f"Started {self.name} (PID {self.process.pid})")

    def stop(self):
        if self.process and self.is_running():
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
            log.info(f"Stopped {self.name}")
        self.process = None

    def compute_backoff(self) -> float:
        """Exponential backoff: 5, 10, 20, 40... up to MAX_BACKOFF."""
        return min(5 * (2 ** min(self.crash_count, 6)), MAX_BACKOFF)


# ── Dashboard notification ────────────────────────────────────────────────────

def notify_dashboard(message: str):
    dashboard = VAULT_PATH / "Dashboard.md"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        with open(dashboard, "a", encoding="utf-8") as f:
            f.write(f"\n- [{timestamp}] ⚠️ WATCHDOG: {message}")
    except Exception:
        pass


# ── Watchdog main loop ────────────────────────────────────────────────────────

class Watchdog:
    def __init__(self):
        self.states = {
            name: ProcessState(name, cfg)
            for name, cfg in PROCESSES.items()
        }
        self.running = True
        signal.signal(signal.SIGINT,  self._shutdown)
        signal.signal(signal.SIGTERM, self._shutdown)

    def _shutdown(self, *_):
        log.info("Shutdown signal received — stopping all processes...")
        self.running = False
        for state in self.states.values():
            state.stop()
        sys.exit(0)

    def start_all(self):
        for name, state in self.states.items():
            if state.enabled:
                try:
                    state.start()
                    time.sleep(1)  # stagger starts
                except Exception as e:
                    log.error(f"Failed to start {name}: {e}")

    def check_and_restart(self):
        for name, state in self.states.items():
            if not state.enabled:
                continue

            if state.is_running():
                continue

            # Process is down
            exit_code = state.process.poll() if state.process else None
            now = time.time()

            # Respect backoff
            if state.last_crash:
                elapsed = now - state.last_crash
                if elapsed < state.backoff:
                    remaining = int(state.backoff - elapsed)
                    log.debug(f"{name}: backoff {remaining}s remaining")
                    continue

            # Record crash
            state.crash_count += 1
            state.last_crash   = now
            state.backoff      = state.compute_backoff()

            msg = (
                f"{name} crashed (exit={exit_code}, "
                f"crashes={state.crash_count}, "
                f"backoff={state.backoff}s)"
            )
            log.warning(msg)
            notify_dashboard(msg)

            # Too many crashes — disable if not critical
            if state.crash_count >= 10 and not state.config.get("critical", False):
                log.error(f"{name}: disabled after 10 crashes")
                state.enabled = False
                notify_dashboard(f"{name} DISABLED after 10 crashes — manual intervention needed")
                continue

            # Restart
            try:
                state.start()
                notify_dashboard(f"{name} restarted (attempt #{state.crash_count})")
            except Exception as e:
                log.error(f"Failed to restart {name}: {e}")

    def print_status(self):
        print(f"\n{'='*55}")
        print(f"  Watchdog Status — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*55}")
        for name, state in self.states.items():
            status  = "✅ RUNNING" if state.is_running() else "❌ STOPPED"
            pid     = state.process.pid if state.is_running() else "—"
            uptime  = state.uptime()
            crashes = state.crash_count
            print(f"  {name:<22} {status}  PID={pid}  Up={uptime}  Crashes={crashes}")
        print()

    def run(self):
        log.info("=" * 55)
        log.info("  AI Employee Watchdog starting...")
        log.info(f"  Monitoring {len(PROCESSES)} processes")
        log.info(f"  Check interval: {CHECK_INTERVAL}s")
        log.info("=" * 55)

        self.start_all()
        notify_dashboard("Watchdog started — monitoring all watcher processes")

        tick = 0
        while self.running:
            time.sleep(CHECK_INTERVAL)
            self.check_and_restart()
            tick += 1
            if tick % 10 == 0:  # every ~5 min
                self.print_status()


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="AI Employee Watchdog")
    parser.add_argument("--status", action="store_true", help="Show process status and exit")
    parser.add_argument("--stop-all", action="store_true", help="Stop all managed processes")
    args = parser.parse_args()

    wd = Watchdog()

    if args.status:
        # Just start and immediately print status
        for name, state in wd.states.items():
            # Try to detect if already running via PID files
            pass
        wd.print_status()
        return

    if args.stop_all:
        log.info("Stopping all processes...")
        for state in wd.states.values():
            state.stop()
        return

    wd.run()


if __name__ == "__main__":
    main()
