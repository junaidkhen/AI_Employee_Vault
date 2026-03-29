# Skill: WhatsApp Watcher

WhatsApp Web se unread messages monitor karo aur urgent ones ko Needs_Action mein save karo.

## How It Works

1. Playwright se persistent Chrome session use karta hai (`whatsapp_session/` folder)
2. First run: QR code scan karna hoga (browser window khulega)
3. Baad ke runs: auto-login via saved session
4. Har 30 seconds mein WhatsApp Web check karta hai
5. Unread messages → `Needs_Action/WA_<sender>_<timestamp>.md`
6. High-priority keywords match hon to `priority: high` set hota hai

## High Priority Keywords
`urgent, asap, invoice, payment, help, price, quote, deal, problem, issue, deadline, contract, money, bank, transfer`

## File Created in Needs_Action

```markdown
---
type: whatsapp_message
from: John Doe
chat_id: John Doe::Hey I need an invoice...
received: 2026-01-07T10:30:00
priority: high
status: pending
---

## WhatsApp Message from: John Doe

**John Doe** [10:30]: Hey I need an invoice for January...

## Keywords Detected
invoice, payment

## Suggested Actions
- [ ] Reply to John Doe
- [ ] Create approval file if payment/invoice needed
- [ ] Archive after processing
```

## How to Start

```bash
python Watcher/whatsapp_watcher.py
```

**First run:** Browser window mein QR code scan karo, session automatically save ho jaega.

## Dependencies
```
pip install playwright
playwright install chromium
```

## Integration with filesystem_watcher
WhatsApp ke `WA_*.md` files automatically `filesystem_watcher.py` pick kar leta hai
aur `Plans/` mein AI plan generate karta hai — koi extra setup nahi chahiye.

## Troubleshooting
- **QR code scan nahi ho raha**: Browser window visible hai? `headless=False` check karo
- **Session expire ho gaya**: `whatsapp_session/` folder delete karo aur dobara QR scan karo
- **Selectors kaam nahi kar rahe**: WhatsApp Web ka UI update ho sakta hai — `whatsapp_watcher.py` mein selectors update karo
