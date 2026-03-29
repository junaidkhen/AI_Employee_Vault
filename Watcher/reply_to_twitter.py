#!/usr/bin/env python3
"""
Twitter/X Reply Automation
Posts an AI-drafted reply to a specific tweet after human approval.

Called by filesystem_watcher.py when a reply_twitter action is approved.

Usage:
  python reply_to_twitter.py <approval_file_path>
"""
import sys
import time
import json
import logging
from pathlib import Path

VAULT_PATH = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')


def _get_session_dir() -> str:
    session_dir = VAULT_PATH / 'secrets' / 'twitter_session'
    session_dir.mkdir(parents=True, exist_ok=True)
    return str(session_dir)


def reply_to_tweet(post_url: str, reply_text: str) -> bool:
    """
    Navigate to a tweet URL and post a reply using Playwright.
    Returns True on success.
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except ImportError:
        logging.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return False

    if len(reply_text) > 280:
        logging.warning(f"Reply is {len(reply_text)} chars, truncating to 277...")
        reply_text = reply_text[:277] + "..."

    session_dir = _get_session_dir()

    with sync_playwright() as p:
        try:
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=False,
                slow_mo=100,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()

            # Navigate to the specific tweet
            logging.info(f"Opening tweet: {post_url}")
            page.goto(post_url, timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass

            # Check login
            if any(x in page.url for x in ["login", "i/flow/login", "signin"]):
                logging.warning("Twitter/X login required!")
                print("\nACTION NEEDED: Log in to Twitter/X in the Chromium window.")
                print("After logging in, press Enter...")
                input()

            time.sleep(2)

            # Find the reply textbox — Twitter shows a "Reply" input below the tweet
            reply_selectors = [
                "[data-testid='tweetTextarea_0']",
                "div[role='textbox'][data-testid*='Textarea']",
                "div[contenteditable='true'][role='textbox']",
                "[aria-label*='Reply' i][role='textbox']",
                "[aria-label*='Post your reply' i]",
            ]

            editor = None
            for sel in reply_selectors:
                try:
                    editor = page.wait_for_selector(sel, timeout=5000)
                    if editor and editor.is_visible():
                        logging.info(f"Reply editor found (selector: {sel})")
                        break
                    editor = None
                except Exception:
                    continue

            # If editor not visible, try clicking the "Reply" placeholder first
            if not editor:
                try:
                    placeholder = page.locator("[data-testid='reply']").first
                    placeholder.wait_for(state="visible", timeout=5000)
                    placeholder.click()
                    time.sleep(1)
                    for sel in reply_selectors:
                        try:
                            editor = page.wait_for_selector(sel, timeout=3000)
                            if editor and editor.is_visible():
                                break
                            editor = None
                        except Exception:
                            continue
                except Exception:
                    pass

            if not editor:
                logging.error("Reply editor not found. Taking debug screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'twitter_reply_debug.png'))
                return False

            editor.click()
            time.sleep(0.5)

            logging.info(f"Typing reply ({len(reply_text)} chars)...")
            page.keyboard.type(reply_text, delay=10)
            time.sleep(3)

            # Click the Reply/Post button
            reply_btn_selectors = [
                "[data-testid='tweetButtonInline']",
                "[data-testid='tweetButton']",
                "button[data-testid='tweetButtonInline']",
                "button[data-testid='tweetButton']",
            ]

            posted = False
            for sel in reply_btn_selectors:
                try:
                    btn = page.locator(sel).first
                    btn.wait_for(state="visible", timeout=8000)
                    btn.click(force=True)
                    posted = True
                    logging.info(f"Reply button clicked (selector: {sel})")
                    break
                except Exception:
                    continue

            if not posted:
                for xpath in ["//span[text()='Reply']", "//span[text()='Post']"]:
                    try:
                        btn = page.locator(f"xpath={xpath}").first
                        btn.wait_for(state="visible", timeout=5000)
                        btn.click(force=True)
                        posted = True
                        logging.info(f"Reply button clicked (xpath: {xpath})")
                        break
                    except Exception:
                        continue

            if not posted:
                try:
                    result = page.evaluate("""
                        () => {
                            const btns = [...document.querySelectorAll('button')];
                            const btn = btns.find(b =>
                                b.getAttribute('data-testid') === 'tweetButtonInline' ||
                                b.getAttribute('data-testid') === 'tweetButton' ||
                                b.textContent.trim() === 'Reply' ||
                                b.textContent.trim() === 'Post'
                            );
                            if (btn) { btn.click(); return true; }
                            return false;
                        }
                    """)
                    if result:
                        posted = True
                        logging.info("Reply posted via JavaScript")
                except Exception as e:
                    logging.warning(f"JS click failed: {e}")

            if not posted:
                logging.error("Could not find/click reply button.")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'twitter_reply_btn_debug.png'))
                return False

            time.sleep(4)
            logging.info("✓ Reply posted to Twitter/X successfully!")
            return True

        except Exception as e:
            logging.error(f"Twitter reply automation error: {e}")
            return False
        finally:
            time.sleep(2)
            try:
                context.close()
            except Exception:
                pass


def reply_from_approval_file(approval_file_path: str) -> bool:
    filepath = Path(approval_file_path)
    if not filepath.exists():
        logging.error(f"Approval file not found: {filepath}")
        return False

    raw = filepath.read_text(encoding='utf-8')
    post_url = ""
    reply_text = ""

    for line in raw.splitlines():
        if line.startswith("details:"):
            try:
                details = json.loads(line.split("details:", 1)[1].strip())
                post_url = details.get("post_url", "")
                reply_text = details.get("reply", "")
            except json.JSONDecodeError:
                pass
            break

    if not reply_text:
        logging.error("Could not extract reply text from approval file")
        return False

    if not post_url:
        logging.error("No tweet URL found in approval file")
        return False

    logging.info(f"Replying to: {post_url}")
    return reply_to_tweet(post_url, reply_text)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python reply_to_twitter.py <approval_file_path>")
        sys.exit(1)
    success = reply_from_approval_file(sys.argv[1])
    sys.exit(0 if success else 1)
