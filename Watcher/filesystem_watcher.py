import os
import sys
import time
import logging
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import shutil
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from audit_logger import log_action, log_error, ActionType

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')


def _find_claude_path() -> str:
    """Find claude executable on Windows — tries shutil.which, common npm paths."""
    import shutil
    # Try standard PATH lookup first
    found = shutil.which("claude") or shutil.which("claude.cmd")
    if found:
        return found
    # Common Windows npm global install locations
    import os
    candidates = [
        os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
        os.path.expandvars(r"%APPDATA%\npm\claude"),
        os.path.expandvars(r"%LOCALAPPDATA%\npm\claude.cmd"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return "claude"  # fallback — shell=True will try anyway


def get_ai_analysis(task_name: str, content: str) -> dict:
    """
    Call Claude CLI to analyze task and generate draft reply if needed.
    Returns dict with keys: summary, priority, actions, reply_needed, draft_reply,
    action_type, recipient, subject, red_flags, raw.
    """
    import subprocess
    import tempfile
    import json

    prompt = f"""You are an AI Employee assistant for a Pakistani business owner named Junaid.

Analyze this task/email/message and respond in the EXACT JSON format below.

Task file: {task_name}

Content:
{content[:2000]}

Respond ONLY with valid JSON (no markdown, no explanation):
{{
  "summary": "1-2 sentence summary of what this is",
  "priority": "High|Medium|Low",
  "priority_reason": "why this priority",
  "reply_needed": true or false,
  "action_type": "email_reply|whatsapp_reply|create_invoice|schedule_meeting|none",
  "recipient": "email or phone or name of person to reply to",
  "subject": "reply subject line (for emails)",
  "draft_reply": "full professional reply text in English (or Urdu if original was Urdu). Empty string if reply_needed is false.",
  "actions": ["action 1", "action 2", "action 3"],
  "red_flags": "any payment/deadline/approval concerns, or empty string"
}}

Rules for draft_reply:
- If it is an email asking for information → write a helpful professional reply
- If it is an email asking for invoice → write reply saying invoice will be sent
- If it is a WhatsApp message → write a brief friendly reply
- If no reply needed → leave draft_reply as empty string
- Match the tone/language of the original message"""

    claude_path = _find_claude_path()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                         delete=False, encoding='utf-8') as f:
            f.write(prompt)
            tmp_path = f.name

        cmd = f'type "{tmp_path}" | "{claude_path}" -p'
        result = subprocess.run(cmd, shell=True, capture_output=True, timeout=90)
        output = result.stdout.decode('utf-8', errors='replace').strip()

        if result.returncode != 0 or not output:
            err = result.stderr.decode('utf-8', errors='replace').strip()
            logging.warning(f"claude CLI error: {err}")
            return {"summary": "AI unavailable", "priority": "Medium",
                    "reply_needed": False, "draft_reply": "", "raw": err,
                    "action_type": "none", "recipient": "", "subject": "",
                    "actions": [], "red_flags": "", "priority_reason": ""}

        # Extract JSON from output (Claude sometimes adds extra text)
        json_str = output
        if "```json" in output:
            json_str = output.split("```json")[1].split("```")[0].strip()
        elif "```" in output:
            json_str = output.split("```")[1].split("```")[0].strip()
        elif "{" in output:
            start = output.index("{")
            end   = output.rindex("}") + 1
            json_str = output[start:end]

        parsed = json.loads(json_str)
        parsed["raw"] = output
        return parsed

    except json.JSONDecodeError as e:
        logging.warning(f"Claude JSON parse error: {e} | output: {output[:200]}")
        return {"summary": output[:200], "priority": "Medium",
                "reply_needed": False, "draft_reply": "", "raw": output,
                "action_type": "none", "recipient": "", "subject": "",
                "actions": [], "red_flags": "", "priority_reason": ""}
    except subprocess.TimeoutExpired:
        logging.warning("claude CLI timed out")
        return {"summary": "AI timed out", "priority": "Medium",
                "reply_needed": False, "draft_reply": "", "raw": "",
                "action_type": "none", "recipient": "", "subject": "",
                "actions": [], "red_flags": "", "priority_reason": ""}
    except Exception as e:
        logging.warning(f"AI analysis failed: {e}")
        return {"summary": str(e), "priority": "Medium",
                "reply_needed": False, "draft_reply": "", "raw": "",
                "action_type": "none", "recipient": "", "subject": "",
                "actions": [], "red_flags": "", "priority_reason": ""}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


class ApprovalFolderHandler(FileSystemEventHandler):
    """Monitors Approved/ and Rejected/ folders for human decisions."""
    def __init__(self, vault_path: str, folder: str):
        self.vault_path = Path(vault_path)
        self.folder = folder  # 'Approved' or 'Rejected'
        self.dashboard = self.vault_path / 'Dashboard.md'
        self.logs = self.vault_path / 'Logs'

    def on_created(self, event):
        if event.is_directory:
            return
        source = Path(event.src_path)
        if not source.suffix == '.md':
            return
        time.sleep(1)
        logging.info(f'Approval decision detected [{self.folder}]: {source.name}')
        self.handle_decision(source)

    def handle_decision(self, filepath: Path):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            logging.error(f'Could not read approval file: {e}')
            return

        # Parse action type from frontmatter
        action = 'unknown'
        details = ''
        for line in content.splitlines():
            if line.startswith('action:'):
                action = line.split(':', 1)[1].strip()
            if line.startswith('details:'):
                details = line.split(':', 1)[1].strip()

        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')

        if self.folder == 'Approved':
            logging.info(f'APPROVED: {action} — executing action...')
            log_action(ActionType.APPROVAL_GRANTED, target=filepath.name,
                       parameters={"action": action, "details": details},
                       approval_status="approved", approved_by="human")
            self.execute_action(action, details, filepath, content)
            self.log_to_dashboard(f'APPROVED: {action} | File: {filepath.name}')
        else:  # Rejected
            logging.info(f'REJECTED: {action} — action cancelled.')
            log_action(ActionType.APPROVAL_REJECTED, target=filepath.name,
                       parameters={"action": action, "details": details},
                       approval_status="rejected", approved_by="human")
            self.log_to_dashboard(f'REJECTED: {action} | File: {filepath.name}')

        # Write to daily log
        log_file = self.logs / f'{datetime.now().strftime("%Y-%m-%d")}_approvals.md'
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f'\n## [{timestamp}] {self.folder}: {action}\n')
            f.write(f'File: {filepath.name}\n')
            f.write(f'Details: {details}\n')

    def execute_action(self, action: str, details: str, filepath: Path, content: str):
        """Execute the approved action based on its type."""
        if action == 'send_email':
            self._execute_send_email(details, content)
        elif action == 'payment':
            logging.info(f'[PAYMENT ACTION] Payment approved — details: {details}')
            logging.warning('Payment execution not automated. Manual action required.')
        elif action in ('post_linkedin', 'post_social'):
            logging.info(f'[SOCIAL POST ACTION] Post approved — launching LinkedIn automation...')
            self._execute_post_linkedin(filepath)
        elif action == 'post_twitter':
            logging.info(f'[TWITTER ACTION] Post approved — launching Twitter/X automation...')
            self._execute_post_twitter(filepath)
        elif action == 'post_facebook':
            logging.info(f'[FACEBOOK ACTION] Post approved — launching Facebook automation...')
            self._execute_post_facebook(filepath)
        elif action == 'post_instagram':
            logging.info(f'[INSTAGRAM ACTION] Post approved — launching Instagram automation...')
            self._execute_post_instagram(filepath)
        elif action == 'reply_twitter':
            logging.info(f'[TWITTER REPLY] Reply approved — launching Twitter reply automation...')
            self._execute_reply_twitter(filepath)
        elif action == 'reply_linkedin':
            logging.info(f'[LINKEDIN REPLY] Reply approved — launching LinkedIn reply automation...')
            self._execute_reply_linkedin(filepath)
        else:
            logging.info(f'[ACTION: {action}] Approved — details: {details}')

    def _execute_send_email(self, details: str, content: str):
        """Parse approval file and send email via Gmail API."""
        import json, sys
        sys.path.insert(0, str(self.vault_path))
        from gmail_watcher import GmailWatcher

        # Parse details JSON from frontmatter
        try:
            info = json.loads(details)
        except Exception:
            info = {}
            for line in content.splitlines():
                if '**To:**' in line:
                    info['to'] = line.split('**To:**')[1].split('(')[0].strip()
                if '**Subject:**' in line:
                    info['subject'] = line.split('**Subject:**')[1].strip()

        to      = info.get('to', '')
        subject = info.get('subject', '')

        # Body priority: 1) details JSON body, 2) "> " quoted lines, 3) "## Proposed Reply" section
        body = info.get('body', '').strip()

        if not body:
            # Try "> " quoted lines (old format)
            reply_lines = [l.strip().lstrip('> ') for l in content.splitlines()
                           if l.strip().startswith('> ')]
            body = '\n'.join(reply_lines).strip()

        if not body:
            # Try ## Proposed Reply section
            in_section = False
            lines = []
            for line in content.splitlines():
                if '## Proposed Reply' in line:
                    in_section = True
                    continue
                if in_section and line.strip().startswith('##'):
                    break
                if in_section and line.strip() != '---':
                    lines.append(line)
            body = '\n'.join(lines).strip()

        if not body:
            body = f"Please see attached details for: {subject}"

        if not to or not subject:
            logging.error(f'[EMAIL ACTION] Missing to/subject — cannot send. Details: {details}')
            return

        logging.info(f'[EMAIL ACTION] Sending to: {to} | Subject: {subject}')
        try:
            gw = GmailWatcher()
            success = gw.send_email(to=to, subject=subject, body=body)
            if success:
                logging.info(f'[EMAIL ACTION] Sent successfully to {to}')
                log_action(ActionType.EMAIL_SEND, target=to,
                           parameters={"subject": subject},
                           approval_status="approved", approved_by="human")
            else:
                logging.error(f'[EMAIL ACTION] Send failed for {to}')
                log_error(ActionType.EMAIL_SEND, error="Gmail API send failed",
                          target=to, parameters={"subject": subject})
        except Exception as e:
            logging.error(f'[EMAIL ACTION] Gmail error: {e}')
            log_error(ActionType.EMAIL_SEND, error=str(e), target=to)

    def _execute_post_linkedin(self, approval_filepath: Path):
        """Launch post_to_linkedin.py as subprocess to post on LinkedIn."""
        import subprocess
        script = self.vault_path / 'Watcher' / 'post_to_linkedin.py'
        if not script.exists():
            logging.error(f'[LINKEDIN] post_to_linkedin.py not found at {script}')
            return
        try:
            logging.info(f'[LINKEDIN] Starting Playwright automation for: {approval_filepath.name}')
            result = subprocess.run(
                [sys.executable, str(script), str(approval_filepath)],
                timeout=600,
                stdin=sys.stdin,
            )
            if result.returncode == 0:
                logging.info('[LINKEDIN] Post automation completed successfully!')
                self.log_to_dashboard(f'LinkedIn post published from: {approval_filepath.name}')
                log_action(ActionType.LINKEDIN_POST, target="linkedin.com",
                           parameters={"file": approval_filepath.name},
                           approval_status="approved", approved_by="human")
            else:
                logging.error(f'[LINKEDIN] Post automation failed (exit code {result.returncode})')
                log_error(ActionType.LINKEDIN_POST,
                          error=f"exit code {result.returncode}",
                          target="linkedin.com")
        except subprocess.TimeoutExpired:
            logging.error('[LINKEDIN] Post automation timed out after 5 minutes')
        except Exception as e:
            logging.error(f'[LINKEDIN] Failed to launch automation: {e}')

    def _execute_post_twitter(self, approval_filepath: Path):
        """Launch post_to_twitter.py as subprocess to post on Twitter/X."""
        import subprocess
        script = self.vault_path / 'Watcher' / 'post_to_twitter.py'
        if not script.exists():
            logging.error(f'[TWITTER] post_to_twitter.py not found at {script}')
            return
        try:
            logging.info(f'[TWITTER] Starting Playwright automation for: {approval_filepath.name}')
            result = subprocess.run(
                [sys.executable, str(script), str(approval_filepath)],
                timeout=600,
                stdin=sys.stdin,
            )
            if result.returncode == 0:
                logging.info('[TWITTER] Post automation completed successfully!')
                self.log_to_dashboard(f'Twitter/X post published from: {approval_filepath.name}')
                log_action(ActionType.TWITTER_POST, target="x.com",
                           parameters={"file": approval_filepath.name},
                           approval_status="approved", approved_by="human")
            else:
                logging.error(f'[TWITTER] Post automation failed (exit code {result.returncode})')
                log_error(ActionType.TWITTER_POST,
                          error=f"exit code {result.returncode}",
                          target="x.com")
        except subprocess.TimeoutExpired:
            logging.error('[TWITTER] Post automation timed out after 5 minutes')
        except Exception as e:
            logging.error(f'[TWITTER] Failed to launch automation: {e}')

    def _execute_post_facebook(self, approval_filepath: Path):
        """Launch post_to_facebook.py as subprocess."""
        import subprocess
        script = self.vault_path / 'Watcher' / 'post_to_facebook.py'
        if not script.exists():
            logging.error(f'[FACEBOOK] post_to_facebook.py not found at {script}')
            return
        try:
            result = subprocess.run(
                [sys.executable, str(script), str(approval_filepath)],
                timeout=600,
                stdin=sys.stdin,
            )
            if result.returncode == 0:
                logging.info('[FACEBOOK] Post automation completed successfully!')
                self.log_to_dashboard(f'Facebook post published from: {approval_filepath.name}')
                log_action(ActionType.FACEBOOK_POST, target="facebook.com",
                           parameters={"file": approval_filepath.name},
                           approval_status="approved", approved_by="human")
            else:
                logging.error(f'[FACEBOOK] Post automation failed (exit code {result.returncode})')
        except subprocess.TimeoutExpired:
            logging.error('[FACEBOOK] Post automation timed out after 5 minutes')
        except Exception as e:
            logging.error(f'[FACEBOOK] Failed to launch automation: {e}')

    def _execute_post_instagram(self, approval_filepath: Path):
        """Launch post_to_instagram.py as subprocess."""
        import subprocess
        script = self.vault_path / 'Watcher' / 'post_to_instagram.py'
        if not script.exists():
            logging.error(f'[INSTAGRAM] post_to_instagram.py not found at {script}')
            return
        try:
            result = subprocess.run(
                [sys.executable, str(script), str(approval_filepath)],
                timeout=600,
                stdin=sys.stdin,
            )
            if result.returncode == 0:
                logging.info('[INSTAGRAM] Post automation completed successfully!')
                self.log_to_dashboard(f'Instagram post published from: {approval_filepath.name}')
                log_action(ActionType.INSTAGRAM_POST, target="instagram.com",
                           parameters={"file": approval_filepath.name},
                           approval_status="approved", approved_by="human")
            else:
                logging.error(f'[INSTAGRAM] Post automation failed (exit code {result.returncode})')
        except subprocess.TimeoutExpired:
            logging.error('[INSTAGRAM] Post automation timed out after 5 minutes')
        except Exception as e:
            logging.error(f'[INSTAGRAM] Failed to launch automation: {e}')

    def _execute_reply_twitter(self, approval_filepath: Path):
        """Launch reply_to_twitter.py as subprocess to post a reply on Twitter/X."""
        import subprocess
        script = self.vault_path / 'Watcher' / 'reply_to_twitter.py'
        if not script.exists():
            logging.error(f'[TWITTER REPLY] reply_to_twitter.py not found at {script}')
            return
        try:
            logging.info(f'[TWITTER REPLY] Starting reply automation for: {approval_filepath.name}')
            result = subprocess.run(
                [sys.executable, str(script), str(approval_filepath)],
                timeout=300,
                stdin=sys.stdin,
            )
            if result.returncode == 0:
                logging.info('[TWITTER REPLY] Reply posted successfully!')
                self.log_to_dashboard(f'Twitter reply posted from: {approval_filepath.name}')
            else:
                logging.error(f'[TWITTER REPLY] Failed (exit code {result.returncode})')
        except subprocess.TimeoutExpired:
            logging.error('[TWITTER REPLY] Timed out after 5 minutes')
        except Exception as e:
            logging.error(f'[TWITTER REPLY] Failed to launch: {e}')

    def _execute_reply_linkedin(self, approval_filepath: Path):
        """Launch reply_to_linkedin.py as subprocess to post a reply on LinkedIn."""
        import subprocess
        script = self.vault_path / 'Watcher' / 'reply_to_linkedin.py'
        if not script.exists():
            logging.error(f'[LINKEDIN REPLY] reply_to_linkedin.py not found at {script}')
            return
        try:
            logging.info(f'[LINKEDIN REPLY] Starting reply automation for: {approval_filepath.name}')
            result = subprocess.run(
                [sys.executable, str(script), str(approval_filepath)],
                timeout=300,
                stdin=sys.stdin,
            )
            if result.returncode == 0:
                logging.info('[LINKEDIN REPLY] Reply posted successfully!')
                self.log_to_dashboard(f'LinkedIn reply posted from: {approval_filepath.name}')
            else:
                logging.error(f'[LINKEDIN REPLY] Failed (exit code {result.returncode})')
        except subprocess.TimeoutExpired:
            logging.error('[LINKEDIN REPLY] Timed out after 5 minutes')
        except Exception as e:
            logging.error(f'[LINKEDIN REPLY] Failed to launch: {e}')

    def log_to_dashboard(self, message: str):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        with open(self.dashboard, 'a', encoding='utf-8') as f:
            f.write(f'\n- [{timestamp}] {message}')


class DropFolderHandler(FileSystemEventHandler):
    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.inbox = self.vault_path / 'Inbox'
        self.needs_action = self.vault_path / 'Needs_Action'
        self.dashboard = self.vault_path / 'Dashboard.md'

    def on_created(self, event):
        if event.is_directory:
            return
        source = Path(event.src_path)
        if source.suffix == '.md':
            dest = self.needs_action / source.name
        else:
            dest = self.needs_action / f'FILE_{source.stem}.md'
        shutil.copy2(source, dest)
        logging.info(f'New file dropped: {source} -> {dest}')
        self.create_metadata(source, dest)
        self.log_to_dashboard(f'File dropped: {source.name}')

    def create_metadata(self, source: Path, dest: Path):
        meta_content = f'''---
type: file_drop
original_name: {source.name}
size: {source.stat().st_size} bytes
created: {datetime.now().isoformat()}
status: pending
---

# Task: Process {source.name}

Original file dropped into Inbox.
Awaiting AI Employee processing.
'''
        with open(dest, 'w', encoding='utf-8') as f:
            f.write(meta_content)

    def log_to_dashboard(self, message: str):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        with open(self.dashboard, 'a', encoding='utf-8') as f:
            f.write(f'\n- [{timestamp}] {message}')


class TaskFolderHandler(FileSystemEventHandler):
    """Monitors Needs_Action folder for new tasks"""
    def __init__(self, vault_path: str):
        self.vault_path = Path(vault_path)
        self.needs_action = self.vault_path / 'Needs_Action'
        self.plans = self.vault_path / 'Plans'
        self.done = self.vault_path / 'Done'
        self.dashboard = self.vault_path / 'Dashboard.md'

    def on_created(self, event):
        if event.is_directory:
            return
        source = Path(event.src_path)
        if not source.suffix == '.md':
            return
        # Wait for file to be fully written before processing
        time.sleep(2)
        logging.info(f'New task detected: {source.name}')
        self.process_task(source)

    def process_task(self, source: Path):
        import json as _json
        # Guard: skip if already moved by another thread/process
        if not source.exists():
            logging.warning(f'Skipping {source.name} — already processed')
            return

        # Read task content with retry to handle race condition
        content = None
        for attempt in range(5):
            try:
                with open(source, 'r', encoding='utf-8') as f:
                    content = f.read()
                if content:
                    break
            except (PermissionError, OSError):
                logging.warning(f'File locked, retrying ({attempt + 1}/5): {source.name}')
                time.sleep(1)
        if content is None:
            logging.error(f'Could not read file after retries: {source.name}')
            return

        # Analyze with Claude AI (returns structured dict)
        logging.info(f'Calling Claude AI to analyze: {source.name}')
        analysis = get_ai_analysis(source.name, content)

        # Save Plan file
        plan_content = self.generate_plan(source.name, content, analysis)
        plan_path = self.plans / f'Plan_{source.name}'
        with open(plan_path, 'w', encoding='utf-8') as f:
            f.write(plan_content)

        # If reply/action needed → create Pending_Approval file
        if analysis.get('reply_needed') and analysis.get('draft_reply', '').strip():
            self._create_approval_request(source.name, content, analysis)

        # Move original to Done (guard against race condition)
        done_path = self.done / source.name
        if source.exists():
            shutil.move(str(source), str(done_path))
        else:
            logging.warning(f'File already moved: {source.name}')
            return

        # Log
        reply_note = ' (reply queued for approval)' if analysis.get('reply_needed') else ''
        self.log_to_dashboard(f'Processed {source.name} → Plan_{source.name}{reply_note}')
        logging.info(f'Task processed: {source.name}{reply_note}')
        log_action(ActionType.TASK_PROCESSED, target=source.name,
                   parameters={"plan": f"Plan_{source.name}",
                                "reply_needed": analysis.get('reply_needed', False)})

    def _create_approval_request(self, task_name: str, original_content: str, analysis: dict):
        """Create a Pending_Approval file for human review before sending reply."""
        import json as _json
        pending_dir = self.vault_path / 'Pending_Approval'
        pending_dir.mkdir(exist_ok=True)

        action_type = analysis.get('action_type', 'email_reply')
        recipient   = analysis.get('recipient', '')
        subject     = analysis.get('subject', f'Re: {task_name}')
        draft       = analysis.get('draft_reply', '')
        priority    = analysis.get('priority', 'Medium')

        # Always use send_email if there's a draft reply and a recipient
        # (even for create_invoice — the reply body IS the email to send)
        if draft and recipient and '@' in recipient:
            action = 'send_email'
        elif action_type == 'whatsapp_reply':
            action = 'send_whatsapp'
        elif action_type == 'create_invoice' and not recipient:
            action = 'create_invoice'
        else:
            action = 'send_email'

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename  = f'reply_{task_name.replace(".md", "")}_{timestamp}.md'
        filepath  = pending_dir / filename

        details = _json.dumps({
            "action":  action,
            "to":      recipient,
            "subject": subject,
            "body":    draft,
        })

        file_content = f"""---
action: {action}
priority: {priority}
to: {recipient}
subject: {subject}
source_task: {task_name}
created: {datetime.now().isoformat()}
details: {details}
---

# Pending Approval — {action_type.replace('_', ' ').title()}

**Source:** {task_name}
**Priority:** {priority}
**To:** {recipient}
**Subject:** {subject}

## AI Summary
{analysis.get('summary', '')}

## Red Flags
{analysis.get('red_flags', 'None')}

## Proposed Reply
{draft}

---
## How to Approve
- Move this file to `Approved/` folder → **sends automatically**
- Delete this file → **REJECT**

*Generated by AI Employee — human approval required before sending*
"""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(file_content)

        logging.info(f'Approval request created: {filename}')
        log_action(ActionType.FILE_CREATED, target=filename,
                   parameters={"action": action, "to": recipient})

    def generate_plan(self, task_name: str, content: str, analysis: dict) -> str:
        timestamp  = datetime.now().isoformat()
        actions    = '\n'.join(f'- [ ] {a}' for a in analysis.get('actions', []))
        reply_note = ''
        if analysis.get('reply_needed'):
            reply_note = f'\n**Draft reply queued in Pending_Approval/** — review and approve to send.\n'

        return f'''---
objective: {content.strip()[:100]}
status: pending
priority: {analysis.get('priority', 'Medium')}
created: {timestamp}
source_file: {task_name}
reply_needed: {analysis.get('reply_needed', False)}
---

# Plan: {task_name.replace('.md', '')}

Processed by AI Employee on {datetime.now().strftime('%Y-%m-%d %H:%M')}
{reply_note}
## Summary
{analysis.get('summary', 'No summary available')}

**Priority:** {analysis.get('priority', 'Medium')} — {analysis.get('priority_reason', '')}

## Red Flags
{analysis.get('red_flags', 'None')}

## Recommended Actions
{actions if actions else '- [ ] Review and take appropriate action'}

## Next Steps
- [ ] Review plan above
- [ ] Check Pending_Approval/ for draft reply (if any)
- [ ] Approve or reject the draft reply
'''

    def log_to_dashboard(self, message: str):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
        with open(self.dashboard, 'a', encoding='utf-8') as f:
            f.write(f'\n- [{timestamp}] {message}')


def process_existing_tasks(vault_path: str):
    """On startup: process any existing files in Needs_Action that were missed."""
    needs_action = Path(vault_path) / 'Needs_Action'
    existing = list(needs_action.glob('*.md'))
    if not existing:
        logging.info('Startup scan: No existing tasks in Needs_Action.')
    else:
        logging.info(f'Startup scan: Found {len(existing)} existing task(s) in Needs_Action — processing...')
        handler = TaskFolderHandler(vault_path)
        for filepath in existing:
            logging.info(f'Startup scan: Processing {filepath.name}')
            handler.process_task(filepath)

    # Also process any pre-existing approved files
    approved_dir = Path(vault_path) / 'Approved'
    approved_files = list(approved_dir.glob('*.md'))
    if approved_files:
        logging.info(f'Startup scan: Found {len(approved_files)} existing approved file(s) — executing...')
        approved_handler = ApprovalFolderHandler(vault_path, 'Approved')
        for filepath in approved_files:
            logging.info(f'Startup scan: Executing approved: {filepath.name}')
            approved_handler.handle_decision(filepath)


def start_watcher(vault_path: str, watch_inbox: bool = True, watch_tasks: bool = True):
    """Start the filesystem watcher"""
    vault = Path(vault_path)
    observers = []

    # Process any files already sitting in Needs_Action before starting watchers
    if watch_tasks:
        process_existing_tasks(vault_path)

    if watch_inbox:
        inbox_observer = Observer()
        inbox_handler = DropFolderHandler(vault_path)
        inbox_observer.schedule(inbox_handler, str(vault / 'Inbox'), recursive=False)
        observers.append(inbox_observer)
        logging.info(f'Watching Inbox: {vault / "Inbox"}')

    if watch_tasks:
        task_observer = Observer()
        task_handler = TaskFolderHandler(vault_path)
        task_observer.schedule(task_handler, str(vault / 'Needs_Action'), recursive=False)
        observers.append(task_observer)
        logging.info(f'Watching Needs_Action: {vault / "Needs_Action"}')

    # Watch Approved and Rejected folders for human approval decisions
    approved_observer = Observer()
    approved_handler = ApprovalFolderHandler(vault_path, 'Approved')
    approved_observer.schedule(approved_handler, str(vault / 'Approved'), recursive=False)
    observers.append(approved_observer)
    logging.info(f'Watching Approved: {vault / "Approved"}')

    rejected_observer = Observer()
    rejected_handler = ApprovalFolderHandler(vault_path, 'Rejected')
    rejected_observer.schedule(rejected_handler, str(vault / 'Rejected'), recursive=False)
    observers.append(rejected_observer)
    logging.info(f'Watching Rejected: {vault / "Rejected"}')

    for obs in observers:
        obs.start()

    logging.info('AI Employee FileSystem Watcher started. Press Ctrl+C to stop.')

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        for obs in observers:
            obs.stop()
        logging.info('Watcher stopped.')

    for obs in observers:
        obs.join()


if __name__ == '__main__':
    VAULT_PATH = r'E:\Junaid\Hackathon-0\AI_Employee_Vault'
    start_watcher(VAULT_PATH)
