# Skill: Email Sender (via MCP)

Use this skill to send emails, create drafts, or search Gmail using the email MCP server.

## Available Tools (via `email` MCP)

| Tool | Purpose |
|------|---------|
| `send_email` | Send email immediately (use ONLY after human approval) |
| `create_draft` | Save draft in Gmail for human review |
| `search_emails` | Search with Gmail query syntax |
| `list_unread` | List recent unread emails |
| `get_email` | Get full content of a specific email by ID |

## Usage Rules

1. **NEVER send an email directly without checking for an approval file in `/Approved/`**
2. For new contacts or amounts > $100 → always use `create_draft` first
3. For routine replies to known contacts → `send_email` is allowed after plan approval
4. Always log the action to `Logs/` after sending

## Workflow: Send Email After Approval

```
1. Check /Approved/ for pending email approval files
2. Read the approval file to extract: to, subject, body
3. Call email MCP tool: send_email(to=..., subject=..., body=...)
4. Move approval file to /Done/
5. Update Dashboard.md with: "Email sent to <to> at <timestamp>"
6. Write to Logs/YYYY-MM-DD_actions.md
```

## Workflow: Draft Email for Review

```
1. Compose the email based on context
2. Call email MCP tool: create_draft(to=..., subject=..., body=...)
3. Create approval file in /Pending_Approval/:
   APPROVAL_EMAIL_<recipient>_<date>.md
4. Update Dashboard.md: "Draft created, awaiting approval"
```

## Approval File Format

```markdown
---
type: approval_request
action: send_email
details: {"to": "client@example.com", "subject": "Invoice #123"}
created: 2026-01-07T10:30:00Z
status: pending
---

## Email to Send

**To:** client@example.com
**Subject:** Invoice #123

> Dear Client,
> Please find attached your January invoice.
> Best regards

## To Approve
Move this file to /Approved folder.

## To Reject
Move this file to /Rejected folder.
```

## Example Prompts

- "Check my unread emails and summarize them"
- "Draft a reply to the latest email from John about the invoice"
- "Send the approved email from /Approved/APPROVAL_EMAIL_john_2026-01-07.md"
- "Search for emails from client@example.com in the last week"
