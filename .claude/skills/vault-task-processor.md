---
name: vault-task-processor
description: Processes files in /Needs_Action folder of Obsidian vault. Use this skill whenever there are pending .md files in Needs_Action, or when user asks to handle incoming tasks, emails, drops. Automatically create Plan.md, check Company_Handbook.md rules, move to Done after processing. Always require approval for sensitive actions.
allowed-tools: filesystem
version: 1.0
author: Younus via Claude Code
created: 2026-02-21
source: Skills/vault-task-processor.md
---

# Vault Task Processor Skill

Refer to Skills/vault-task-processor.md for full implementation.

## Quick Reference
1. Read Company_Handbook.md for rules
2. Scan /Needs_Action for .md files
3. Classify: priority keywords + approval check
4. Create PLAN_{filename}.md in /Plans
5. Route: safe → process, sensitive → /Pending_Approval
6. Move original to /Done
7. Log to Dashboard.md
