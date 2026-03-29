#!/usr/bin/env python3
"""
LinkedIn Post Generator + Approval Workflow
Generates compelling LinkedIn post content using Claude CLI,
then queues it for human approval before posting.

Usage:
  python linkedin_poster.py "topic of your post"
  python linkedin_poster.py "topic" --context "extra info" --draft
  python linkedin_poster.py --content "exact post text you wrote"
"""
import os
import sys
import json
import argparse
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime

VAULT_PATH = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')


def find_claude_path() -> str:
    import shutil
    found = shutil.which("claude") or shutil.which("claude.cmd")
    if found:
        return found
    candidates = [
        os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
        os.path.expandvars(r"%APPDATA%\npm\claude"),
        os.path.expandvars(r"%LOCALAPPDATA%\npm\claude.cmd"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return "claude"


def generate_post_content(topic: str, context: str = "") -> str:
    """Use Claude CLI to generate a professional LinkedIn post."""
    handbook_path = VAULT_PATH / 'Company_Handbook.md'
    handbook = handbook_path.read_text(encoding='utf-8') if handbook_path.exists() else ""

    prompt = f"""You are a professional LinkedIn content writer for Junaid Khan, a business owner based in Pakistan.

Company context:
{handbook}

{f'Additional context: {context}' if context else ''}

Write a compelling LinkedIn post about: {topic}

Requirements:
- Professional but personable, authentic tone
- 150-300 words
- Include 3-5 relevant hashtags at the end (on a separate line)
- Start with a strong hook (first line grabs attention)
- Focus on business value, insights, or thought leadership
- No generic corporate fluff — make it real and specific
- End with a soft call-to-action (question, comment invite, or connection prompt)

Output ONLY the post content. No preamble, no explanation."""

    claude_path = find_claude_path()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                         delete=False, encoding='utf-8') as f:
            f.write(prompt)
            tmp_path = f.name

        cmd = f'type "{tmp_path}" | "{claude_path}" -p'
        print("  Calling Claude CLI to generate post...", flush=True)
        result = subprocess.run(cmd, shell=True, capture_output=True, timeout=90)
        output = result.stdout.decode('utf-8', errors='replace').strip()

        if result.returncode == 0 and output:
            return output
        err = result.stderr.decode('utf-8', errors='replace').strip()
        print(f"  Claude CLI error: {err}")
        return f"[Draft post about: {topic}]\n\n#Business #Pakistan #AI"

    except subprocess.TimeoutExpired:
        print("  Claude CLI timed out after 90s")
        return f"[Draft post about: {topic}]\n\n#Business #Pakistan #AI"
    except Exception as e:
        print(f"  Error generating post: {e}")
        return f"[Draft post about: {topic}]"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def create_approval_request(topic: str, post_content: str, post_type: str = "post") -> Path:
    """Create approval request file in Pending_Approval/."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"APPROVAL_linkedin_{timestamp}.md"
    filepath = VAULT_PATH / 'Pending_Approval' / filename

    # Store full details in frontmatter as JSON
    details = json.dumps({
        "topic": topic,
        "post_type": post_type,
        "content": post_content
    }, ensure_ascii=False)

    action_label = "DRAFT on LinkedIn" if post_type == "draft" else "POST on LinkedIn"

    content = f"""---
action: post_linkedin
details: {details}
created: {datetime.now().isoformat()}
status: pending_approval
---

# LinkedIn {post_type.upper()} Approval Request

**Action:** {action_label}
**Topic:** {topic}
**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M')}

---

## Proposed LinkedIn Post

{post_content}

---

## Instructions

- **Approve:** Move this file to `/Approved/` to {post_type} on LinkedIn
- **Reject:** Move this file to `/Rejected/` to cancel
- **Edit:** You can edit the post content above before approving

> *Approval required per Company Handbook: "Posting on social media (LinkedIn, X, etc.)"*
"""

    filepath.write_text(content, encoding='utf-8')
    return filepath


def main():
    parser = argparse.ArgumentParser(
        description='Generate and queue LinkedIn posts for human approval'
    )
    parser.add_argument('topic', nargs='?',
                        help='Topic or description for the LinkedIn post')
    parser.add_argument('--context', '-c', default='',
                        help='Additional context or details for post generation')
    parser.add_argument('--draft', action='store_true',
                        help='Save as LinkedIn draft instead of publishing')
    parser.add_argument('--content',
                        help='Use this exact content — skip AI generation')
    args = parser.parse_args()

    if not args.topic and not args.content:
        print("LinkedIn Post Generator — AI Employee Vault")
        print()
        print("Usage:")
        print("  python linkedin_poster.py 'your post topic'")
        print("  python linkedin_poster.py 'topic' --context 'extra context'")
        print("  python linkedin_poster.py 'topic' --draft")
        print("  python linkedin_poster.py --content 'your exact post text'")
        sys.exit(1)

    post_type = "draft" if args.draft else "post"

    print(f"\nLinkedIn Post Generator")
    print(f"{'='*40}")
    print(f"Type     : {post_type.upper()}")

    if args.content:
        post_content = args.content
        topic = args.topic or "Custom post"
        print(f"Topic    : {topic}")
        print(f"Mode     : Using provided content (no AI generation)")
    else:
        topic = args.topic
        print(f"Topic    : {topic}")
        if args.context:
            print(f"Context  : {args.context}")
        print()
        post_content = generate_post_content(topic, args.context)

    print(f"\n{'─'*40}")
    print("Generated Post Preview:")
    print(f"{'─'*40}")
    print(post_content)
    print(f"{'─'*40}\n")

    filepath = create_approval_request(topic, post_content, post_type)

    print(f"✓ Approval request created!")
    print(f"  File    : Pending_Approval/{filepath.name}")
    print(f"  Action  : Move to /Approved/ to {post_type}, /Rejected/ to cancel")
    print()
    print("Waiting for your approval in the Pending_Approval folder...")


if __name__ == '__main__':
    main()
