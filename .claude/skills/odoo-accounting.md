# Odoo Accounting Skill

Query and manage Odoo ERP accounting data — invoices, expenses, customers, cash flow.

## Trigger
When user asks about invoices, bills, expenses, customers, balance sheet, or cash flow from Odoo.

## Available MCP Tools (use directly)

| Tool | What it does |
|------|-------------|
| `odoo_list_invoices` | List invoices — filter by open/paid/draft/all |
| `odoo_get_invoice` | Full details of one invoice (INV/2026/00001) |
| `odoo_create_invoice` | Create a draft invoice for a customer |
| `odoo_list_expenses` | Expenses from last N days |
| `odoo_get_balance_sheet` | Assets / liabilities / equity summary |
| `odoo_list_customers` | Customers with outstanding balances |
| `odoo_get_cashflow` | Payments in/out for last N days |

## Setup (first time)

1. Edit `secrets/odoo.env`:
   ```
   ODOO_URL=http://localhost:8069
   ODOO_DB=your_database
   ODOO_USER=admin
   ODOO_PASSWORD=your_password
   ```

2. Install MCP: `pip install mcp`

3. Restart Claude Code — Odoo tools will appear

4. Test: `python mcp_servers/odoo_mcp/odoo_server.py --test`

## Common Questions & Responses

**"Outstanding invoices dikho"**
→ Call `odoo_list_invoices` with state="open"

**"INV/2026/00001 ki details"**
→ Call `odoo_get_invoice` with invoice_name="INV/2026/00001"

**"Client ABC ke liye invoice banao PKR 50,000"**
→ Ask: description kya? Due date kitne din?
→ Call `odoo_create_invoice`

**"Is mahine expenses kitne hue?"**
→ Call `odoo_list_expenses` with days=30

**"Cash flow summary"**
→ Call `odoo_get_cashflow` with days=30

## Business Rules
- Invoices > PKR 50,000: log and notify Junaid before creating
- Payment confirmations: always show details for human review
- Never delete records via MCP — only read/create
