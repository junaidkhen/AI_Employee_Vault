#!/usr/bin/env python3
"""
LinkedIn Playwright Automation
Posts approved content to LinkedIn after human approval.

Called by filesystem_watcher.py when a post_linkedin action is approved.
Also runnable directly for testing.

Requires: pip install playwright && playwright install chromium

Usage:
  python post_to_linkedin.py <approval_file_path>
  python post_to_linkedin.py --test "Test post content"
"""
import sys
import time
import json
import logging
from pathlib import Path

VAULT_PATH = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')
LINKEDIN_FEED = "https://www.linkedin.com/feed/"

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
    """
    Return dedicated LinkedIn session dir inside secrets/.
    Uses Playwright's bundled Chromium — no conflict with running Chrome.
    Session persists across runs (login once, reused forever).
    """
    session_dir = VAULT_PATH / 'secrets' / 'linkedin_session'
    session_dir.mkdir(parents=True, exist_ok=True)
    return str(session_dir)


def post_to_linkedin(content: str, post_type: str = "post") -> bool:
    """
    Automate LinkedIn post using Playwright.
    - post_type="post"  → publishes the post
    - post_type="draft" → saves as LinkedIn draft (close editor)
    Returns True on success, False on failure.
    """
    if not _check_playwright():
        return False

    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

    session_dir = _get_session_dir()

    with sync_playwright() as p:
        try:
            # Persistent context with dedicated session dir (Playwright bundled Chromium)
            # No conflict with running Chrome — completely separate browser instance
            logging.info(f"Using LinkedIn session at: {session_dir}")
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=False,
                slow_mo=100,
                viewport={"width": 1280, "height": 800},
            )
            page = context.pages[0] if context.pages else context.new_page()

            # --- Navigate to LinkedIn ---
            logging.info("Navigating to LinkedIn...")
            page.goto(LINKEDIN_FEED, timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=60000)
            except Exception:
                pass  # Continue even if networkidle times out — page may still be usable

            # --- Check login status ---
            if "login" in page.url or "signup" in page.url or "authwall" in page.url:
                logging.warning("LinkedIn login required!")
                logging.info("Waiting for user to log in (up to 5 minutes)...")
                print("\n" + "="*50)
                print("ACTION NEEDED: Log in to LinkedIn in the Chromium window.")
                print("After logging in fully (feed visible), press Enter here...")
                print("="*50 + "\n")
                input()
                # Wait for feed to appear after login
                try:
                    page.wait_for_url("**/feed/**", timeout=60000)
                except Exception:
                    pass
                try:
                    page.wait_for_load_state("networkidle", timeout=30000)
                except Exception:
                    pass
                if "feed" not in page.url:
                    page.goto(LINKEDIN_FEED, timeout=90000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=60000)
                    except Exception:
                        pass

            logging.info("LinkedIn feed loaded. Opening post composer...")

            # --- Click "Start a post" ---
            post_triggers = [
                "[aria-label='Start a post']",          # ✅ confirmed working
                ".share-box-feed-entry__trigger",
                "button[aria-label*='post' i]",
                "[data-control-name='share.post']",
                ".share-creation-state__placeholder",
                "//button[contains(., 'Start a post')]",
                "//div[contains(@class,'share-box')]//button",
            ]

            triggered = False
            for sel in post_triggers:
                try:
                    if sel.startswith("//"):
                        locator = page.locator(f"xpath={sel}")
                    else:
                        locator = page.locator(sel)
                    locator.first.wait_for(state="visible", timeout=5000)
                    locator.first.click()
                    triggered = True
                    logging.info(f"Post composer opened (selector: {sel})")
                    break
                except Exception:
                    continue

            if not triggered:
                logging.error("Could not find 'Start a post' button. Taking screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'linkedin_debug.png'))
                logging.info("Debug screenshot saved to Logs/linkedin_debug.png")
                return False

            time.sleep(2)  # Let the modal animate open

            # --- Find editor and type content ---
            editor_selectors = [
                ".ql-editor[contenteditable='true']",   # ✅ confirmed working
                "div[contenteditable='true'][role='textbox']",
                ".ql-editor",
                "[data-placeholder][contenteditable]",
                "div.editor-container [contenteditable]",
                "[contenteditable='true']",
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
                logging.error("Post editor not found. Taking screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'linkedin_editor_debug.png'))
                return False

            editor.click()
            time.sleep(0.5)

            # Type content character by character (slow) to mimic human input
            logging.info(f"Typing post content ({len(content)} chars)...")
            page.keyboard.type(content, delay=25)
            time.sleep(1)

            # --- Post or Draft ---
            if post_type == "draft":
                logging.info("Saving as draft (closing editor)...")
                # LinkedIn auto-saves draft when you close the modal
                close_selectors = [
                    "button[aria-label='Dismiss']",
                    "button[aria-label='Close']",
                    ".share-box-footer__close",
                    "button.artdeco-modal__dismiss",
                ]
                for sel in close_selectors:
                    try:
                        btn = page.wait_for_selector(sel, timeout=3000)
                        if btn:
                            btn.click()
                            break
                    except Exception:
                        continue

                time.sleep(2)
                # Confirm "Save" in discard dialog if it appears
                try:
                    save_btn = page.wait_for_selector(
                        "button:has-text('Save')", timeout=3000
                    )
                    if save_btn:
                        save_btn.click()
                        logging.info("Draft saved via confirmation dialog.")
                except Exception:
                    pass  # No discard dialog — draft already auto-saved

                logging.info("✓ Saved as LinkedIn draft!")

            else:
                # Post it
                post_btn_selectors = [
                    "button.share-actions__primary-action",  # ✅ confirmed working
                    ".share-actions__primary-action",
                    "button.artdeco-button--primary[class*='share']",
                    "button[aria-label*='Post' i]:not([disabled])",
                    "//button[normalize-space(.)='Post']",
                    "//button[contains(@class,'share-actions__primary')]",
                ]

                posted = False
                for sel in post_btn_selectors:
                    try:
                        if sel.startswith("//"):
                            btn = page.locator(f"xpath={sel}").first
                        else:
                            btn = page.locator(sel).first
                        btn.wait_for(state="visible", timeout=5000)
                        if btn.is_enabled():
                            btn.click()
                            posted = True
                            logging.info(f"Post button clicked (selector: {sel})")
                            break
                    except Exception:
                        continue

                if not posted:
                    logging.error("Could not find/click 'Post' button.")
                    page.screenshot(path=str(VAULT_PATH / 'Logs' / 'linkedin_post_btn_debug.png'))
                    return False

                # Wait for confirmation (post dialog closes)
                time.sleep(4)
                logging.info("✓ Posted to LinkedIn successfully!")

            # Log success
            _log_to_dashboard(f"LinkedIn {post_type.upper()} published: {content[:80]}...")
            time.sleep(2)
            return True

        except PlaywrightTimeout as e:
            logging.error(f"LinkedIn automation timed out: {e}")
            return False
        except Exception as e:
            logging.error(f"LinkedIn automation error: {e}")
            return False
        finally:
            time.sleep(2)
            try:
                context.close()
            except Exception:
                pass


def post_from_approval_file(approval_file_path: str) -> bool:
    """
    Read an approved LinkedIn post file and post its content.
    Called by filesystem_watcher.py after human approval.
    """
    filepath = Path(approval_file_path)
    if not filepath.exists():
        logging.error(f"Approval file not found: {filepath}")
        return False

    raw = filepath.read_text(encoding='utf-8')

    # Parse from frontmatter JSON
    post_content = ""
    post_type = "post"
    for line in raw.splitlines():
        if line.startswith("details:"):
            details_str = line.split("details:", 1)[1].strip()
            try:
                details = json.loads(details_str)
                post_content = details.get("content", "")
                post_type = details.get("post_type", "post")
            except json.JSONDecodeError:
                pass
            break

    # Fallback: extract content between section markers
    if not post_content:
        in_section = False
        lines = []
        for line in raw.splitlines():
            if "## Proposed LinkedIn Post" in line:
                in_section = True
                continue
            if in_section and line.strip() == "---":
                break
            if in_section:
                lines.append(line)
        post_content = "\n".join(lines).strip()

    if not post_content:
        logging.error("Could not extract post content from approval file")
        return False

    logging.info(f"Posting to LinkedIn (type: {post_type})...")
    return post_to_linkedin(post_content, post_type)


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
        print("Usage: python post_to_linkedin.py <approval_file_path>")
        print("   or: python post_to_linkedin.py --test 'test post content'")
        sys.exit(1)

    if sys.argv[1] == '--test':
        test_content = sys.argv[2] if len(sys.argv) > 2 else (
            "Testing AI Employee automation! 🤖\n\n"
            "Our vault system is live and running.\n\n"
            "#AI #Automation #Pakistan #Tech"
        )
        print(f"Test mode — posting:\n{test_content}\n")
        success = post_to_linkedin(test_content)
        print("SUCCESS" if success else "FAILED")
    else:
        success = post_from_approval_file(sys.argv[1])
        sys.exit(0 if success else 1)
