---
name: approval-handler
description: Manages the approval workflow for sensitive actions. Scans /Pending_Approval for requests, presents them for human review, and routes approved items to /Approved or rejected items to /Rejected. Follows Company_Handbook.md rules strictly.
allowed-tools: filesystem
version: 1.0
author: Younus via Claude Code
created: 2026-02-21
---

# Approval Handler Skill

## When To Use
- New files appear in /Pending_Approval
- User says: "check approvals", "approve tasks", "review pending"
- After vault-task-processor routes a sensitive action here
- User wants to bulk approve/reject pending items

## Core Workflow

### Step 1: Read Handbook
```
Read /Company_Handbook.md
Extract approval rules:
  - payment or financial transaction → MUST approve
  - social media posting → MUST approve
  - sending invoices or contracts → MUST approve
  - new contact + amount > PKR 500 → MUST approve
```

### Step 2: Scan Pending_Approval
```
Scan /Pending_Approval for *.md files
If empty:
  - Log: "[DATE] No pending approvals."
  - Exit skill
If files found:
  - List all with summary for human review
```

### Step 3: Present for Review
```
For each APPROVAL_{filename}.md:

  3a. READ content and extract:
      - What action is requested
      - Why approval is needed (which Handbook rule)
      - Source file and plan reference

  3b. PRESENT to user:
      File: APPROVAL_{filename}.md
      Action: {what needs to happen}
      Reason: {handbook rule triggered}
      Risk Level: [low|medium|high]
      Options: [Approve] [Reject] [Hold]
```

### Step 4: Execute Decision
```
IF user says APPROVE:
  - Move APPROVAL_{filename}.md to /Approved/
  - Update linked PLAN_{filename}.md status → "approved"
  - Execute the approved action
  - Log to Dashboard.md: "[DATE] APPROVED: {action summary}"

IF user says REJECT:
  - Move APPROVAL_{filename}.md to /Rejected/
  - Update linked PLAN_{filename}.md status → "rejected"
  - Add rejection reason to file
  - Log to Dashboard.md: "[DATE] REJECTED: {action summary} - Reason: {reason}"

IF user says HOLD:
  - Keep in /Pending_Approval
  - Add note: "On hold since [DATE]"
  - Log to Dashboard.md: "[DATE] ON HOLD: {action summary}"
```

### Step 5: Log Everything
```
Update Dashboard.md under "## Recent Activity"
Write detailed log to /Logs/{date}_approvals.md
```

## Decision Matrix

| Action Type | Risk | Auto-Approve? | Handler |
|-------------|------|---------------|---------|
| Payment > PKR 500 | HIGH | NO | Present to user |
| Send invoice | HIGH | NO | Present to user |
| Post on social media | MEDIUM | NO | Present to user |
| Email to new contact | MEDIUM | NO | Present to user |
| Email to known contact | LOW | YES (if template) | Auto-execute |
| Internal file move | NONE | YES | Skip approval |

## Example Usage

### Input: /Pending_Approval/APPROVAL_client_invoice.md
```
Action: Send PKR 25,000 invoice to TechVentures
Rule: "Any payment or financial transaction" requires approval
```

### Output (if approved):
```
→ /Approved/APPROVAL_client_invoice.md (moved)
→ PLAN_client_invoice.md status: approved
→ Dashboard.md: "[2026-02-21] APPROVED: Send invoice PKR 25,000 to TechVentures"
→ Action executed
```

## Integration Points
- **vault-task-processor**: Routes sensitive items here
- **dashboard-updater**: Logs all approval decisions
- **Company_Handbook.md**: Source of all approval rules
