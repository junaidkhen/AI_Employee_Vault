#!/usr/bin/env python3
"""
LinkedIn Reply Automation
Posts an AI-drafted comment/reply on a LinkedIn post after human approval.

Called by filesystem_watcher.py when a reply_linkedin action is approved.

Usage:
  python reply_to_linkedin.py <approval_file_path>
"""
import sys
import time
import json
import logging
from pathlib import Path

VAULT_PATH = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')


def _get_session_dir() -> str:
    session_dir = VAULT_PATH / 'secrets' / 'linkedin_session'
    session_dir.mkdir(parents=True, exist_ok=True)
    return str(session_dir)


def reply_to_linkedin_post(post_url: str, reply_text: str) -> bool:
    """
    Navigate to a LinkedIn post URL and post a comment/reply.
    Returns True on success.
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    except ImportError:
        logging.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return False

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

            logging.info(f"Opening LinkedIn post: {post_url}")
            page.goto(post_url, timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass

            if "login" in page.url or "authwall" in page.url:
                logging.warning("LinkedIn login required!")
                print("\nACTION NEEDED: Log in to LinkedIn in the Chromium window.")
                print("After logging in, press Enter...")
                input()

            time.sleep(2)

            # Click the "Comment" button to open the comment box
            comment_btn_selectors = [
                "button[aria-label*='comment' i]",
                "button[aria-label*='Comment' i]",
                ".comment-button",
                "[data-control-name='comment']",
                "//button[contains(@aria-label,'comment')]",
                "//span[text()='Comment']//ancestor::button",
            ]

            clicked_comment = False
            for sel in comment_btn_selectors:
                try:
                    if sel.startswith("//"):
                        btn = page.locator(f"xpath={sel}").first
                    else:
                        btn = page.locator(sel).first
                    btn.wait_for(state="visible", timeout=5000)
                    btn.click()
                    clicked_comment = True
                    logging.info(f"Comment button clicked (selector: {sel})")
                    break
                except Exception:
                    continue

            time.sleep(2)

            # Find the comment textbox
            editor_selectors = [
                "div[role='textbox'][contenteditable='true']",
                ".ql-editor[contenteditable='true']",
                "[data-placeholder*='Add a comment' i]",
                "[aria-label*='comment' i][contenteditable='true']",
                "[aria-label*='Add a comment' i]",
                ".comments-comment-box__text-editor div[contenteditable='true']",
            ]

            editor = None
            for sel in editor_selectors:
                try:
                    editor = page.wait_for_selector(sel, timeout=5000)
                    if editor and editor.is_visible():
                        logging.info(f"Comment editor found (selector: {sel})")
                        break
                    editor = None
                except Exception:
                    continue

            if not editor:
                logging.error("Comment editor not found. Taking debug screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'linkedin_reply_debug.png'))
                return False

            editor.click()
            time.sleep(0.5)

            logging.info(f"Typing reply ({len(reply_text)} chars)...")
            page.keyboard.type(reply_text, delay=15)
            time.sleep(2)

            # Submit the comment
            submit_selectors = [
                "button[type='submit'].comments-comment-box__submit-button",
                ".comments-comment-box__submit-button",
                "button[aria-label*='Post comment' i]",
                "button[aria-label*='Submit comment' i]",
                "//button[contains(@class,'submit')]",
                "//span[text()='Post']//ancestor::button",
                "//span[text()='Comment']//ancestor::button[@type='submit']",
            ]

            submitted = False
            for sel in submit_selectors:
                try:
                    if sel.startswith("//"):
                        btn = page.locator(f"xpath={sel}").first
                    else:
                        btn = page.locator(sel).first
                    btn.wait_for(state="visible", timeout=5000)
                    btn.click(force=True)
                    submitted = True
                    logging.info(f"Submit button clicked (selector: {sel})")
                    break
                except Exception:
                    continue

            if not submitted:
                # Try keyboard shortcut: Ctrl+Enter
                try:
                    page.keyboard.press("Control+Enter")
                    submitted = True
                    logging.info("Comment submitted via Ctrl+Enter")
                except Exception:
                    pass

            if not submitted:
                logging.error("Could not submit comment.")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'linkedin_reply_submit_debug.png'))
                return False

            time.sleep(4)
            logging.info("✓ Reply posted to LinkedIn successfully!")
            return True

        except Exception as e:
            logging.error(f"LinkedIn reply automation error: {e}")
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
        logging.error("No post URL found in approval file")
        return False

    logging.info(f"Replying to LinkedIn post: {post_url}")
    return reply_to_linkedin_post(post_url, reply_text)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python reply_to_linkedin.py <approval_file_path>")
        sys.exit(1)
    success = reply_from_approval_file(sys.argv[1])
    sys.exit(0 if success else 1)
