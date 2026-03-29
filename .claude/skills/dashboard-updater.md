---
name: dashboard-updater
description: Maintains and updates Dashboard.md as the central status hub. Aggregates activity from all folders, generates summaries, cleans up duplicate entries, and provides a real-time overview of vault status. Use whenever Dashboard needs refreshing or after any processing activity.
allowed-tools: filesystem
version: 1.0
author: Younus via Claude Code
created: 2026-02-21
---

# Dashboard Updater Skill

## When To Use
- After any skill processes files (auto-called by other skills)
- User says: "update dashboard", "refresh status", "show summary"
- Dashboard.md has stale or duplicate entries
- Daily summary generation needed

## Core Workflow

### Step 1: Scan All Folders
```
Count files in each folder:
  /Inbox          → pending_drops
  /Needs_Action   → pending_tasks
  /Plans          → active_plans
  /Pending_Approval → awaiting_approval
  /Approved       → approved_count
  /Rejected       → rejected_count
  /Done           → completed_count
  /Logs           → log_entries
```

### Step 2: Read Current Dashboard
```
Read Dashboard.md
Parse existing sections:
  - ## Activity Log (historical)
  - ## Recent Activity (current session)
  - ## Test Logs (testing entries)
Detect duplicates and stale entries
```

### Step 3: Generate Updated Dashboard
```
Write Dashboard.md with:

# AI Employee Dashboard

## Status Overview
| Folder | Count | Status |
|--------|-------|--------|
| Inbox | {n} | {empty/has items} |
| Needs_Action | {n} | {empty/has items} |
| Pending_Approval | {n} | {empty/awaiting review} |
| Plans | {n} | active |
| Done | {n} | completed |

## Alerts
- {any URGENT items}
- {any items awaiting approval}
- {any overdue items}

## Recent Activity
- {latest entries, deduplicated, sorted by date}

## Activity Log
- {historical entries}
```

### Step 4: Clean Up
```
Remove duplicate log entries (same timestamp + same message)
Sort entries by date (newest first)
Archive entries older than 7 days to /Logs/archive_{date}.md
```

### Step 5: Output
```
"Dashboard updated. {summary_counts}"
```

## Sections Managed

| Section | Purpose | Update Frequency |
|---------|---------|-----------------|
| Status Overview | Folder counts table | Every refresh |
| Alerts | Urgent + pending items | Every refresh |
| Recent Activity | Current session logs | After each action |
| Activity Log | Historical record | Append only |
| Test Logs | Testing entries | Manual only |

## Deduplication Rules
```
IF same timestamp AND same message → keep one, remove duplicates
IF same file processed multiple times → keep latest entry only
IF entry older than 7 days → move to archive log
```

## Example Output

```markdown
# AI Employee Dashboard

## Status Overview
| Folder | Count | Status |
|--------|-------|--------|
| Inbox | 0 | Empty |
| Needs_Action | 0 | Empty |
| Pending_Approval | 1 | Awaiting review |
| Plans | 4 | Active |
| Done | 5 | Completed |

## Alerts
- APPROVAL NEEDED: Send report to TechVentures client

## Recent Activity
- [2026-02-21] Processed client_meeting_notes.md (URGENT)
- [2026-02-21] Approval request created for client communication
```

## Integration Points
- **vault-task-processor**: Calls this after processing files
- **approval-handler**: Calls this after approval decisions
- **watcher-trigger**: Calls this after each polling cycle
- **All skills**: Should call dashboard-updater as final step
