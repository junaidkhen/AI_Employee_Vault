# Skill: Audit Log Reader

AI Employee ke sab actions ka JSON audit log read karo.

## Log Location
`Logs/YYYY-MM-DD.json` — one file per day, JSONL format (one JSON per line)
Retention: 90 days (auto-cleanup)

## Quick Commands

```bash
# Aaj ke actions dekho
python Watcher/audit_logger.py today

# Last 7 days ka summary
python Watcher/audit_logger.py summary 7

# Test entry likho
python Watcher/audit_logger.py test
```

## Action Types Reference

| Type | Description |
|------|-------------|
| `email_received` | Gmail se naya email aya |
| `email_send` | Email bheja (approved) |
| `email_draft` | Draft create kiya |
| `whatsapp_received` | WhatsApp message aya |
| `linkedin_post` | LinkedIn pe post kiya |
| `task_processed` | Needs_Action file process hui |
| `plan_created` | Plans/ mein plan bana |
| `approval_granted` | Human ne approve kiya |
| `approval_rejected` | Human ne reject kiya |
| `watcher_started` | Watcher process start hua |
| `briefing_generated` | CEO Briefing generate hui |

## Log Entry Format

```json
{
  "timestamp": "2026-03-14T10:30:00Z",
  "action_type": "email_send",
  "actor": "ai_employee",
  "target": "client@example.com",
  "parameters": {"subject": "Invoice #123"},
  "approval_status": "approved",
  "approved_by": "human",
  "result": "success"
}
```

## Use in Python

```python
from audit_logger import log_action, ActionType, read_today, summary

# Log karo
log_action(ActionType.EMAIL_SEND, target="client@co.com",
           parameters={"subject": "Invoice"}, approval_status="approved")

# Read karo
entries = read_today()
weekly = summary(n_days=7)
```
