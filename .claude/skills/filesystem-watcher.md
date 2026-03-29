---
name: filesystem-watcher
description: Monitors Inbox and Needs_Action folders for new files using watchdog. Auto-processes drops.
allowed-tools: filesystem
version: 1.0
source: Skills/FileSystemWatcher.json
---

# FileSystem Watcher Skill

Handlers: DropFolderHandler (Inbox), TaskFolderHandler (Needs_Action)
Run: python filesystem_watcher.py
