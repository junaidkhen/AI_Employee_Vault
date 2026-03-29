# Watchdog Process Skill

Monitor and auto-restart all AI Employee watcher processes.

## Trigger
When user asks about watcher status, process health, or if a watcher crashed.

## Commands

```bash
# Start watchdog (starts all watchers + monitors them)
python process_monitor.py

# Check status
python process_monitor.py --status

# Stop all
python process_monitor.py --stop-all
```

## What it monitors
- `gmail_watcher.py` — critical, always restart
- `filesystem_watcher.py` — critical, always restart
- `whatsapp_watcher.py` — non-critical, disable after 10 crashes

## Recovery behavior
- Crash → exponential backoff: 5s, 10s, 20s, 40s... up to 5 min
- Alert written to Dashboard.md on each restart
- Non-critical process disabled after 10 crashes

## Logs
Check `Logs/watchdog.log` for full restart history.
