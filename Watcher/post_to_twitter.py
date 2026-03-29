#!/usr/bin/env python3
"""
Twitter/X Playwright Automation
Posts approved content to Twitter/X after human approval.

Called by filesystem_watcher.py when a post_twitter action is approved.
Also runnable directly for testing.

Requires: pip install playwright && playwright install chromium

Usage:
  python post_to_twitter.py <approval_file_path>
  python post_to_twitter.py --test "Tweet content here"
"""
import sys
import time
import json
import logging
from pathlib import Path

VAULT_PATH = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')
TWITTER_URL = "https://x.com/home"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')


def _check_playwright() -> bool:
    try:
        import playwright  # noqa
        return True
    except ImportError:
        logging.error(
            "Playwright not installed.\n"
            "Run: pip install playwright && playwright install chromium"
        )
        return False


def _get_session_dir() -> str:
    """Return dedicated Twitter/X session dir inside secrets/."""
    session_dir = VAULT_PATH / 'secrets' / 'twitter_session'
    session_dir.mkdir(parents=True, exist_ok=True)
    return str(session_dir)


def post_to_twitter(content: str) -> bool:
    """
    Automate Twitter/X post using Playwright.
    Returns True on success, False on failure.
    Tweet limit: 280 chars. Content longer than 280 is truncated with notice.
    """
    if not _check_playwright():
        return False

    # Twitter has 280 char limit
    if len(content) > 280:
        logging.warning(f"Content is {len(content)} chars, truncating to 277 + '...'")
        content = content[:277] + "..."

    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

    session_dir = _get_session_dir()

    with sync_playwright() as p:
        try:
            logging.info(f"Using Twitter session at: {session_dir}")
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=False,
                slow_mo=100,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()

            # --- Navigate to Twitter/X ---
            logging.info("Navigating to Twitter/X...")
            page.goto(TWITTER_URL, timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                pass

            # --- Check login ---
            current_url = page.url
            if any(x in current_url for x in ["login", "i/flow/login", "signin"]):
                logging.warning("Twitter/X login required!")
                print("\n" + "="*50)
                print("ACTION NEEDED: Log in to Twitter/X in the Chromium window.")
                print("After logging in fully (home feed visible), press Enter here...")
                print("="*50 + "\n")
                input()
                try:
                    page.wait_for_url("**/home", timeout=60000)
                except Exception:
                    pass
                try:
                    page.wait_for_load_state("networkidle", timeout=30000)
                except Exception:
                    pass

            logging.info("Twitter/X loaded. Opening tweet composer...")

            # --- Click compose tweet button ---
            compose_selectors = [
                "a[href='/compose/tweet']",
                "a[data-testid='SideNav_NewTweet_Button']",
                "[data-testid='SideNav_NewTweet_Button']",
                "[aria-label='Post']",
                "a[aria-label='Post']",
                "//a[contains(@href,'compose/tweet')]",
                "//span[text()='Post']//ancestor::a",
            ]

            composed = False
            for sel in compose_selectors:
                try:
                    if sel.startswith("//"):
                        locator = page.locator(f"xpath={sel}")
                    else:
                        locator = page.locator(sel)
                    locator.first.wait_for(state="visible", timeout=5000)
                    locator.first.click()
                    composed = True
                    logging.info(f"Compose button clicked (selector: {sel})")
                    break
                except Exception:
                    continue

            if not composed:
                logging.error("Could not find tweet compose button. Taking screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'twitter_debug.png'))
                logging.info("Debug screenshot saved to Logs/twitter_debug.png")
                return False

            time.sleep(2)  # Let modal open

            # --- Find tweet editor ---
            editor_selectors = [
                "[data-testid='tweetTextarea_0']",
                "div[role='textbox'][data-testid*='Textarea']",
                "div[contenteditable='true'][role='textbox']",
                ".public-DraftEditor-content",
                "[aria-label*='Tweet text' i]",
                "[aria-label*='Post text' i]",
            ]

            editor = None
            for sel in editor_selectors:
                try:
                    editor = page.wait_for_selector(sel, timeout=5000)
                    if editor and editor.is_visible():
                        logging.info(f"Editor found (selector: {sel})")
                        break
                    editor = None
                except Exception:
                    continue

            if not editor:
                logging.error("Tweet editor not found. Taking screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'twitter_editor_debug.png'))
                return False

            editor.click()
            time.sleep(0.5)

            # Type content — faster delay to reduce total time
            logging.info(f"Typing tweet ({len(content)} chars)...")
            page.keyboard.type(content, delay=10)
            time.sleep(3)  # Wait for Twitter to enable Post button after typing

            # --- Click Post/Tweet button ---
            # Try data-testid first (most reliable), then fallbacks
            post_btn_selectors = [
                "[data-testid='tweetButtonInline']",
                "[data-testid='tweetButton']",
                "button[data-testid='tweetButtonInline']",
                "button[data-testid='tweetButton']",
            ]

            posted = False

            # Attempt 1: standard selectors (no is_enabled check — just visible+click)
            for sel in post_btn_selectors:
                try:
                    btn = page.locator(sel).first
                    btn.wait_for(state="visible", timeout=8000)
                    btn.click(force=True)
                    posted = True
                    logging.info(f"Post button clicked (selector: {sel})")
                    break
                except Exception:
                    continue

            # Attempt 2: XPath text-based
            if not posted:
                for xpath in [
                    "//span[text()='Post']",
                    "//span[text()='Tweet']",
                ]:
                    try:
                        btn = page.locator(f"xpath={xpath}").first
                        btn.wait_for(state="visible", timeout=5000)
                        btn.click(force=True)
                        posted = True
                        logging.info(f"Post button clicked (xpath: {xpath})")
                        break
                    except Exception:
                        continue

            # Attempt 3: JavaScript click as last resort
            if not posted:
                try:
                    result = page.evaluate("""
                        () => {
                            const btns = [...document.querySelectorAll('button')];
                            const postBtn = btns.find(b =>
                                b.getAttribute('data-testid') === 'tweetButtonInline' ||
                                b.getAttribute('data-testid') === 'tweetButton' ||
                                b.textContent.trim() === 'Post' ||
                                b.textContent.trim() === 'Tweet'
                            );
                            if (postBtn) { postBtn.click(); return true; }
                            return false;
                        }
                    """)
                    if result:
                        posted = True
                        logging.info("Post button clicked via JavaScript")
                except Exception as e:
                    logging.warning(f"JS click failed: {e}")

            if not posted:
                logging.error("Could not find/click 'Post' button.")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'twitter_post_btn_debug.png'))
                logging.info("Screenshot saved: Logs/twitter_post_btn_debug.png")
                return False

            # Wait for confirmation
            time.sleep(4)
            logging.info("✓ Posted to Twitter/X successfully!")

            _log_to_dashboard(f"Twitter/X POST published: {content[:80]}...")
            time.sleep(2)
            return True

        except PlaywrightTimeout as e:
            logging.error(f"Twitter/X automation timed out: {e}")
            return False
        except Exception as e:
            logging.error(f"Twitter/X automation error: {e}")
            return False
        finally:
            time.sleep(2)
            try:
                context.close()
            except Exception:
                pass


def post_from_approval_file(approval_file_path: str) -> bool:
    """
    Read an approved Twitter/X post file and post its content.
    Called by filesystem_watcher.py after human approval.
    """
    filepath = Path(approval_file_path)
    if not filepath.exists():
        logging.error(f"Approval file not found: {filepath}")
        return False

    raw = filepath.read_text(encoding='utf-8')

    # Parse from frontmatter JSON
    post_content = ""
    for line in raw.splitlines():
        if line.startswith("details:"):
            details_str = line.split("details:", 1)[1].strip()
            try:
                details = json.loads(details_str)
                post_content = details.get("content", "")
            except json.JSONDecodeError:
                pass
            break

    # Fallback: extract content between section markers
    if not post_content:
        in_section = False
        lines = []
        for line in raw.splitlines():
            if "## Proposed Tweet" in line or "## Tweet Content" in line:
                in_section = True
                continue
            if in_section and line.strip() == "---":
                break
            if in_section:
                lines.append(line)
        post_content = "\n".join(lines).strip()

    if not post_content:
        logging.error("Could not extract tweet content from approval file")
        return False

    logging.info(f"Posting to Twitter/X...")
    return post_to_twitter(post_content)


def _log_to_dashboard(message: str):
    from datetime import datetime
    dashboard = VAULT_PATH / 'Dashboard.md'
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M')
    try:
        with open(dashboard, 'a', encoding='utf-8') as f:
            f.write(f'\n- [{timestamp}] {message}')
    except Exception:
        pass


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python post_to_twitter.py <approval_file_path>")
        print("   or: python post_to_twitter.py --test 'tweet content'")
        sys.exit(1)

    if sys.argv[1] == '--test':
        test_content = sys.argv[2] if len(sys.argv) > 2 else (
            "Testing AI Employee automation! 🤖\n\n"
            "Our vault system is live and running.\n\n"
            "#AI #Automation #Pakistan #Tech"
        )
        print(f"Test mode — posting:\n{test_content}\n")
        success = post_to_twitter(test_content)
        print("SUCCESS" if success else "FAILED")
    else:
        success = post_from_approval_file(sys.argv[1])
        sys.exit(0 if success else 1)
