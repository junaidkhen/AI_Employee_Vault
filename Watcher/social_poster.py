#!/usr/bin/env python3
"""
Social Media Post Generator — AI Employee
Claude se social posts generate karta hai, approval queue mein dalta hai.

Supports: LinkedIn, Twitter/X, Facebook, Instagram

Usage:
  python social_poster.py linkedin "product launch announcement"
  python social_poster.py twitter "AI automation tips"
  python social_poster.py facebook "company update"
  python social_poster.py instagram "caption idea" --image /path/to/img.jpg
  python social_poster.py all "weekly business update"   # all platforms
  python social_poster.py --list                          # pending posts
"""
import sys
import os
import json
import subprocess
import tempfile
import argparse
import shutil
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audit_logger import log_action, ActionType

VAULT_PATH  = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')
PENDING_DIR = VAULT_PATH / 'Pending_Approval'
PENDING_DIR.mkdir(exist_ok=True)

PLATFORMS = ["linkedin", "twitter", "facebook", "instagram"]


def find_claude() -> str:
    found = shutil.which("claude") or shutil.which("claude.cmd")
    if found:
        return found
    for p in [
        os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
        os.path.expandvars(r"%APPDATA%\npm\claude"),
    ]:
        if os.path.exists(p):
            return p
    return "claude"


PLATFORM_INSTRUCTIONS = {
    "linkedin": """Generate a professional LinkedIn post about this topic.
- Length: 150-300 words
- Format: Hook (first line) + value content + CTA
- Use 3-5 relevant hashtags at the end
- Tone: Professional, thought-leader, Pakistani business context
- Include emojis sparingly (1-2 max)
- Output ONLY the post text, nothing else.""",

    "twitter": """Generate a single tweet for Twitter/X about this topic.
- STRICT: Under 280 characters total (including hashtags)
- Format: Hook + value + CTA in one message
- Use 2-3 relevant hashtags at the end
- Tone: Punchy, conversational, professional
- Output ONLY the tweet text, nothing else.""",

    "facebook": """Generate a Facebook post about this topic.
- Length: 100-200 words
- Tone: Friendly, engaging, slightly casual
- Ask a question to encourage comments
- Use 2-3 relevant hashtags at the end
- Output ONLY the post text, nothing else.""",

    "instagram": """Generate an Instagram caption about this topic.
- Length: 50-150 words
- Tone: Inspirational, visual storytelling
- Start with an eye-catching first line
- Use 10-15 relevant hashtags at the end (on new lines)
- Include a CTA (save, follow, comment)
- Output ONLY the caption text, nothing else.""",
}


def generate_post(topic: str, platform: str) -> str:
    """Call Claude CLI to generate platform-specific post."""
    claude = find_claude()
    instructions = PLATFORM_INSTRUCTIONS.get(platform, PLATFORM_INSTRUCTIONS["linkedin"])

    prompt = f"""{instructions}

Topic: {topic}
Date: {datetime.now().strftime('%Y-%m-%d')}
Business: AI Employee automation startup, Pakistan
"""

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                         delete=False, encoding='utf-8') as f:
            f.write(prompt)
            tmp_path = f.name

        cmd = f'type "{tmp_path}" | "{claude}" -p'
        result = subprocess.run(cmd, shell=True, capture_output=True, timeout=60,
                                cwd=str(VAULT_PATH))
        output = result.stdout.decode('utf-8', errors='replace').strip()
        if result.returncode == 0 and output:
            return output
        err = result.stderr.decode('utf-8', errors='replace').strip()
        return f"⚠️ Claude error: {err}"
    except subprocess.TimeoutExpired:
        return "⚠️ Claude CLI timed out"
    except Exception as e:
        return f"⚠️ Error: {e}"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def queue_for_approval(topic: str, content: str, platform: str,
                       image_path: str = None) -> Path:
    """Save post to Pending_Approval/ for human review."""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename  = f"{platform}_{timestamp}.md"
    filepath  = PENDING_DIR / filename

    action_map = {
        "linkedin": "post_linkedin",
        "twitter":  "post_twitter",
        "facebook": "post_facebook",
        "instagram": "post_instagram",
    }
    action = action_map.get(platform, f"post_{platform}")

    details = {
        "action":     action,
        "platform":   platform,
        "content":    content,
        "topic":      topic,
    }
    if image_path:
        details["image_path"] = image_path

    char_info = f"{len(content)} chars" + (" ⚠️ OVER 280 LIMIT!" if platform == "twitter" and len(content) > 280 else "")

    file_content = f"""---
action: {action}
platform: {platform}
topic: {topic}
created: {datetime.now().isoformat()}
details: {json.dumps(details)}
---

# Pending {platform.title()} Post Approval
**Platform:** {platform.title()}
**Topic:** {topic}
**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Length:** {char_info}
{f'**Image:** {image_path}' if image_path else ''}

## Proposed Post

{content}

---

## Actions
- Move this file to `Approved/` to **APPROVE** and auto-post
- Delete this file to **REJECT**

*Generated by AI Employee v1.0*
"""
    filepath.write_text(file_content, encoding='utf-8')
    return filepath


def list_pending():
    """List all pending social media posts."""
    total = 0
    for platform in PLATFORMS:
        files = list(PENDING_DIR.glob(f"{platform}_*.md"))
        if files:
            print(f"\n  {platform.title()} ({len(files)}):")
            for f in sorted(files):
                print(f"    📋 {f.name}")
            total += len(files)
    if total == 0:
        print("No pending social media posts.")
    else:
        print(f"\n  Total: {total} pending posts")


def main():
    parser = argparse.ArgumentParser(description="Social Media Post Generator")
    parser.add_argument("platform", nargs="?",
                        help=f"Platform: {', '.join(PLATFORMS)}, or 'all'")
    parser.add_argument("topic", nargs="?", help="Post topic or idea")
    parser.add_argument("--image", default=None,
                        help="Image path for Instagram posts")
    parser.add_argument("--list", action="store_true",
                        help="List all pending posts")
    args = parser.parse_args()

    if args.list:
        print(f"\n{'='*50}")
        print("  Pending Social Media Posts")
        print(f"{'='*50}")
        list_pending()
        print()
        return

    if not args.platform or not args.topic:
        parser.print_help()
        sys.exit(1)

    platforms_to_post = PLATFORMS if args.platform == "all" else [args.platform.lower()]

    for platform in platforms_to_post:
        if platform not in PLATFORMS:
            print(f"Unknown platform: {platform}. Choose from: {', '.join(PLATFORMS)}")
            continue

        print(f"\n{'='*50}")
        print(f"  {platform.title()} Post Generator")
        print(f"{'='*50}")
        print(f"  Topic : {args.topic}")
        print()

        print(f"[1] Generating {platform} post with Claude...")
        content = generate_post(args.topic, platform)

        if content.startswith("⚠️"):
            print(f"\nError: {content}")
            continue

        print(f"\n{'='*50}")
        print(f"GENERATED {platform.upper()} POST:")
        print(f"{'='*50}")
        print(content)
        print(f"{'='*50}")
        print(f"Character count: {len(content)}")
        if platform == "twitter" and len(content) > 280:
            print(f"⚠️  WARNING: Over 280 Twitter limit by {len(content) - 280} chars!")
        print()

        print("[2] Queuing for approval...")
        filepath = queue_for_approval(args.topic, content, platform, args.image)

        print(f"✅ Queued: {filepath.name}")
        print(f"   Review at: Pending_Approval/{filepath.name}")
        print(f"   Move to Done/ to approve and auto-post.")

    print()


if __name__ == '__main__':
    main()
