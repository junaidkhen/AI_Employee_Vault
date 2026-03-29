#!/usr/bin/env python3
"""
Social Media Notifications Monitor
Checks Twitter/X and LinkedIn notifications for new mentions, replies, comments.
For each new notification: AI drafts a reply → saves to Pending_Approval/.
Human approves → filesystem_watcher auto-posts the reply.

Run:
  python notifications_monitor.py              # monitor both Twitter + LinkedIn
  python notifications_monitor.py --twitter    # only Twitter
  python notifications_monitor.py --linkedin   # only LinkedIn
  python notifications_monitor.py --once       # single check (no loop)

Schedule: runs every 15 minutes by default.
"""
import sys
import time
import json
import logging
import pickle
import subprocess
import tempfile
import os
from pathlib import Path
from datetime import datetime

VAULT_PATH = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')
CHECK_INTERVAL = 15 * 60  # 15 minutes
SEEN_IDS_FILE = VAULT_PATH / 'secrets' / 'seen_notifications.pkl'

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [NOTIF] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(str(VAULT_PATH / 'Logs' / 'notifications_monitor.log'),
                            encoding='utf-8'),
    ]
)


# ── Seen IDs persistence ─────────────────────────────────────────────────────

def load_seen_ids() -> dict:
    if SEEN_IDS_FILE.exists():
        try:
            with open(SEEN_IDS_FILE, 'rb') as f:
                return pickle.load(f)
        except Exception:
            pass
    return {'twitter': set(), 'linkedin': set(), 'facebook': set()}


def save_seen_ids(seen: dict):
    SEEN_IDS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SEEN_IDS_FILE, 'wb') as f:
        pickle.dump(seen, f)


# ── Claude AI draft reply ────────────────────────────────────────────────────

def _find_claude_path() -> str:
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


def get_ai_reply(platform: str, author: str, original_text: str, context: str = "") -> str:
    """
    Ask Claude to draft a smart reply to a social media comment/mention.
    Returns the reply text, or empty string on failure.
    """
    prompt = f"""You are an AI assistant for a Pakistani business owner named Junaid who runs an AI automation business.

Someone posted a {platform} comment/mention and needs a reply.

Platform: {platform}
Author: {author}
Their message: {original_text}
{f'Context (your original post): {context}' if context else ''}

Write a professional, friendly reply in 1-3 sentences.
- Match the language (Urdu if they wrote Urdu, English if English)
- Be warm and engaging
- If it's a question, answer it helpfully
- If it's praise, thank them genuinely
- If it's criticism, respond calmly and professionally
- For Twitter: max 280 chars
- For LinkedIn: can be longer, more professional

Respond ONLY with the reply text — no quotes, no explanation."""

    claude_path = _find_claude_path()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                         delete=False, encoding='utf-8') as f:
            f.write(prompt)
            tmp_path = f.name

        cmd = f'type "{tmp_path}" | "{claude_path}" -p'
        result = subprocess.run(cmd, shell=True, capture_output=True, timeout=60)
        reply = result.stdout.decode('utf-8', errors='replace').strip()

        if result.returncode != 0 or not reply:
            logging.warning(f"Claude reply failed: {result.stderr.decode('utf-8', errors='replace')[:200]}")
            return ""
        return reply

    except Exception as e:
        logging.warning(f"AI reply generation failed: {e}")
        return ""
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


# ── Approval file creation ────────────────────────────────────────────────────

def create_reply_approval(platform: str, author: str, original_text: str,
                           draft_reply: str, post_url: str, notif_id: str):
    """Save draft reply to Pending_Approval/ for human review."""
    pending = VAULT_PATH / 'Pending_Approval'
    pending.mkdir(exist_ok=True)

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    action = f'reply_{platform}'
    details = json.dumps({
        'action': action,
        'platform': platform,
        'author': author,
        'original_text': original_text,
        'reply': draft_reply,
        'post_url': post_url,
        'notif_id': notif_id,
    }, ensure_ascii=False)

    filename = f'{platform}_reply_{ts}.md'
    filepath = pending / filename

    content = f"""---
action: {action}
platform: {platform}
author: {author}
created: {datetime.now().isoformat()}
details: {details}
---

# Pending {platform.title()} Reply Approval

**Platform:** {platform.title()}
**Reply to:** @{author}
**Original message:** {original_text[:300]}
{'**Post URL:** ' + post_url if post_url else ''}
**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M')}

---

## Their Message

> {original_text}

---

## AI Draft Reply

{draft_reply}

---

## Actions
- Move this file to `Approved/` to **POST REPLY**
- Delete this file to **SKIP**

*Generated by AI Employee Notifications Monitor*
"""
    filepath.write_text(content, encoding='utf-8')
    logging.info(f"Reply approval created: {filename}")
    return filepath


# ── Twitter/X Notifications ───────────────────────────────────────────────────

def check_twitter_notifications(seen_ids: set) -> list:
    """
    Open Twitter notifications page, scrape new mentions/replies.
    Returns list of dicts: {id, author, text, url}
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except ImportError:
        logging.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return []

    session_dir = str(VAULT_PATH / 'secrets' / 'twitter_session')
    notifications = []

    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=True,  # headless — background check
                slow_mo=50,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()

            # Go to Mentions tab
            logging.info("Checking Twitter mentions...")
            page.goto("https://x.com/notifications/mentions", timeout=60000)
            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass

            # Check if logged in
            if any(x in page.url for x in ["login", "i/flow/login", "signin"]):
                logging.warning("Twitter not logged in — run post_to_twitter.py first to log in")
                context.close()
                return []

            time.sleep(3)

            # Scrape mention tweets
            tweets = page.query_selector_all("article[data-testid='tweet']")
            logging.info(f"Found {len(tweets)} tweets in mentions")

            for tweet in tweets[:20]:  # Check latest 20
                try:
                    # Get tweet ID from permalink
                    link = tweet.query_selector("a[href*='/status/']")
                    tweet_url = ""
                    tweet_id = ""
                    if link:
                        href = link.get_attribute("href")
                        tweet_url = f"https://x.com{href}" if href.startswith("/") else href
                        # Extract ID from URL: /user/status/1234567890
                        parts = href.split("/status/")
                        if len(parts) > 1:
                            tweet_id = parts[1].split("?")[0].split("/")[0]

                    if not tweet_id or tweet_id in seen_ids:
                        continue

                    # Get author
                    author_el = tweet.query_selector("[data-testid='User-Name'] span")
                    author = author_el.inner_text() if author_el else "unknown"
                    # Clean up author (remove @ if present)
                    author = author.lstrip("@").strip()

                    # Get tweet text
                    text_el = tweet.query_selector("[data-testid='tweetText']")
                    text = text_el.inner_text() if text_el else ""

                    if text:
                        notifications.append({
                            'id': tweet_id,
                            'author': author,
                            'text': text,
                            'url': tweet_url,
                            'platform': 'twitter',
                        })
                        logging.info(f"New mention from @{author}: {text[:80]}")

                except Exception as e:
                    logging.warning(f"Error parsing tweet: {e}")
                    continue

            context.close()

        except PlaywrightTimeout:
            logging.error("Twitter check timed out")
        except Exception as e:
            logging.error(f"Twitter notification check failed: {e}")
        finally:
            try:
                context.close()
            except Exception:
                pass

    return notifications


# ── LinkedIn Notifications ────────────────────────────────────────────────────

def check_linkedin_notifications(seen_ids: set) -> list:
    """
    Open LinkedIn notifications, scrape new comments/mentions on your posts.
    Returns list of dicts: {id, author, text, url}
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except ImportError:
        logging.error("Playwright not installed.")
        return []

    session_dir = str(VAULT_PATH / 'secrets' / 'linkedin_session')
    notifications = []

    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=True,
                slow_mo=50,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()

            logging.info("Checking LinkedIn notifications...")
            page.goto("https://www.linkedin.com/notifications/", timeout=60000)
            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass

            if "login" in page.url or "authwall" in page.url:
                logging.warning("LinkedIn not logged in — run post_to_linkedin.py first to log in")
                context.close()
                return []

            time.sleep(3)

            # Scrape notification cards
            notif_cards = page.query_selector_all(
                ".nt-card-list__item, [data-urn], .notification-item"
            )
            logging.info(f"Found {len(notif_cards)} LinkedIn notification cards")

            for card in notif_cards[:20]:
                try:
                    # Get unique ID from data-urn or href
                    urn = card.get_attribute("data-urn") or ""
                    link_el = card.query_selector("a[href]")
                    href = link_el.get_attribute("href") if link_el else ""
                    notif_id = urn or href or ""

                    if not notif_id or notif_id in seen_ids:
                        continue

                    # Only process comment/mention notifications
                    card_text = card.inner_text().lower()
                    is_comment = any(w in card_text for w in [
                        "commented", "mentioned", "replied", "comment on",
                        "تبصرہ", "ذکر"  # Urdu
                    ])
                    if not is_comment:
                        continue

                    # Extract author name (first bold/strong text)
                    author_el = card.query_selector("strong, b, .actor-name, .notification-actor")
                    author = author_el.inner_text() if author_el else "Someone"
                    author = author.strip()

                    # Extract comment text — look for quoted text or description
                    desc_el = card.query_selector(
                        ".nt-card__body, .notification-description, p"
                    )
                    text = desc_el.inner_text() if desc_el else card.inner_text()
                    text = text.strip()[:500]

                    post_url = ""
                    if href:
                        post_url = href if href.startswith("http") else f"https://www.linkedin.com{href}"

                    if text:
                        notifications.append({
                            'id': notif_id,
                            'author': author,
                            'text': text,
                            'url': post_url,
                            'platform': 'linkedin',
                        })
                        logging.info(f"New LinkedIn comment from {author}: {text[:80]}")

                except Exception as e:
                    logging.warning(f"Error parsing LinkedIn notification: {e}")
                    continue

            context.close()

        except PlaywrightTimeout:
            logging.error("LinkedIn check timed out")
        except Exception as e:
            logging.error(f"LinkedIn notification check failed: {e}")
        finally:
            try:
                context.close()
            except Exception:
                pass

    return notifications


# ── Main check loop ───────────────────────────────────────────────────────────

def run_check(check_twitter: bool = True, check_linkedin: bool = True):
    """Single check cycle: fetch new notifications, draft replies, save approvals."""
    seen = load_seen_ids()
    new_count = 0

    if check_twitter:
        tw_notifs = check_twitter_notifications(seen['twitter'])
        for n in tw_notifs:
            seen['twitter'].add(n['id'])
            reply = get_ai_reply('Twitter', n['author'], n['text'])
            if reply:
                create_reply_approval('twitter', n['author'], n['text'],
                                      reply, n['url'], n['id'])
                new_count += 1
            else:
                logging.warning(f"AI reply failed for Twitter mention by @{n['author']}")

    if check_linkedin:
        li_notifs = check_linkedin_notifications(seen['linkedin'])
        for n in li_notifs:
            seen['linkedin'].add(n['id'])
            reply = get_ai_reply('LinkedIn', n['author'], n['text'])
            if reply:
                create_reply_approval('linkedin', n['author'], n['text'],
                                      reply, n['url'], n['id'])
                new_count += 1
            else:
                logging.warning(f"AI reply failed for LinkedIn comment by {n['author']}")

    save_seen_ids(seen)

    if new_count > 0:
        logging.info(f"Check complete: {new_count} new reply draft(s) saved to Pending_Approval/")
    else:
        logging.info("Check complete: no new notifications")

    return new_count


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == '__main__':
    args = sys.argv[1:]
    only_twitter  = '--twitter'  in args
    only_linkedin = '--linkedin' in args
    once          = '--once'     in args

    do_twitter  = only_twitter  or (not only_twitter and not only_linkedin)
    do_linkedin = only_linkedin or (not only_twitter and not only_linkedin)

    logging.info(f"Notifications monitor started | Twitter={do_twitter} LinkedIn={do_linkedin}")
    logging.info(f"Pending_Approval/ folder: {VAULT_PATH / 'Pending_Approval'}")

    if once:
        run_check(do_twitter, do_linkedin)
    else:
        logging.info(f"Checking every {CHECK_INTERVAL // 60} minutes. Press Ctrl+C to stop.")
        while True:
            try:
                run_check(do_twitter, do_linkedin)
            except Exception as e:
                logging.error(f"Check cycle error: {e}")
            time.sleep(CHECK_INTERVAL)
