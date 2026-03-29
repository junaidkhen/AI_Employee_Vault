#!/usr/bin/env python3
"""
Facebook Playwright Automation
Posts approved content to Facebook after human approval.

Note: Facebook heavily detects automation. This uses persistent login session.
First run will require manual login in the browser window.

Requires: pip install playwright && playwright install chromium

Usage:
  python post_to_facebook.py <approval_file_path>
  python post_to_facebook.py --test "Post content here"
"""
import sys
import time
import json
import logging
from pathlib import Path

VAULT_PATH    = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')
FACEBOOK_URL  = "https://www.facebook.com/"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')


def _check_playwright() -> bool:
    try:
        import playwright  # noqa
        return True
    except ImportError:
        logging.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return False


def _get_session_dir() -> str:
    session_dir = VAULT_PATH / 'secrets' / 'facebook_session'
    session_dir.mkdir(parents=True, exist_ok=True)
    return str(session_dir)


def post_to_facebook(content: str) -> bool:
    """
    Automate Facebook post using Playwright persistent context.
    Returns True on success, False on failure.
    """
    if not _check_playwright():
        return False

    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

    session_dir = _get_session_dir()

    with sync_playwright() as p:
        try:
            logging.info(f"Using Facebook session at: {session_dir}")
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=False,
                slow_mo=150,
                viewport={"width": 1280, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()

            logging.info("Navigating to Facebook...")
            page.goto(FACEBOOK_URL, timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                pass

            # Check login
            if "login" in page.url or page.locator("[id='email']").is_visible():
                logging.warning("Facebook login required!")
                print("\n" + "="*50)
                print("ACTION NEEDED: Log in to Facebook in the Chromium window.")
                print("After logging in fully (news feed visible), press Enter here...")
                print("="*50 + "\n")
                input()
                try:
                    page.wait_for_load_state("networkidle", timeout=60000)
                except Exception:
                    pass

            logging.info("Facebook loaded. Finding post composer...")
            time.sleep(2)

            # Click "What's on your mind?" composer
            composer_selectors = [
                "[aria-label=\"What's on your mind?\"]",
                "[data-testid='status-attachment-mentions-input']",
                "//span[contains(text(),\"What's on your mind\")]",
                "//div[@role='button'][contains(.,'What')]",
                "[role='button'][tabindex='0'] span",
            ]

            composed = False
            for sel in composer_selectors:
                try:
                    if sel.startswith("//"):
                        locator = page.locator(f"xpath={sel}")
                    else:
                        locator = page.locator(sel)
                    locator.first.wait_for(state="visible", timeout=5000)
                    locator.first.click()
                    composed = True
                    logging.info(f"Composer opened (selector: {sel})")
                    break
                except Exception:
                    continue

            if not composed:
                logging.error("Could not find Facebook post composer. Taking screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'facebook_debug.png'))
                return False

            time.sleep(2)

            # Type in the post dialog editor
            editor_selectors = [
                "[contenteditable='true'][role='textbox']",
                "div[aria-label*='mind' i][contenteditable]",
                ".notranslate[contenteditable='true']",
                "div[data-lexical-editor='true']",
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
                logging.error("Facebook editor not found. Taking screenshot...")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'facebook_editor_debug.png'))
                return False

            editor.click()
            time.sleep(0.5)

            logging.info(f"Typing post content ({len(content)} chars)...")
            page.keyboard.type(content, delay=35)
            time.sleep(1.5)

            # Click "Post" button
            post_btn_selectors = [
                "[aria-label='Post'][role='button']",
                "//div[@aria-label='Post'][@role='button']",
                "//span[text()='Post']//ancestor::div[@role='button']",
                "//div[@role='button'][contains(@aria-label,'Post')]",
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
                logging.error("Could not find Facebook 'Post' button.")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'facebook_post_btn_debug.png'))
                return False

            time.sleep(4)
            logging.info("✓ Posted to Facebook successfully!")
            _log_to_dashboard(f"Facebook POST published: {content[:80]}...")
            time.sleep(2)
            return True

        except PlaywrightTimeout as e:
            logging.error(f"Facebook automation timed out: {e}")
            return False
        except Exception as e:
            logging.error(f"Facebook automation error: {e}")
            return False
        finally:
            time.sleep(2)
            try:
                context.close()
            except Exception:
                pass


def post_from_approval_file(approval_file_path: str) -> bool:
    filepath = Path(approval_file_path)
    if not filepath.exists():
        logging.error(f"Approval file not found: {filepath}")
        return False

    raw = filepath.read_text(encoding='utf-8')
    post_content = ""
    for line in raw.splitlines():
        if line.startswith("details:"):
            try:
                details = json.loads(line.split("details:", 1)[1].strip())
                post_content = details.get("content", "")
            except Exception:
                pass
            break

    if not post_content:
        in_section = False
        lines = []
        for line in raw.splitlines():
            if "## Proposed" in line or "## Post Content" in line:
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

    return post_to_facebook(post_content)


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
        print("Usage: python post_to_facebook.py <approval_file_path>")
        print("   or: python post_to_facebook.py --test 'post content'")
        sys.exit(1)

    if sys.argv[1] == '--test':
        test_content = sys.argv[2] if len(sys.argv) > 2 else (
            "Testing AI Employee automation! 🤖\n\n"
            "Our vault system is live and running.\n\n"
            "#AI #Automation #Pakistan"
        )
        print(f"Test mode — posting:\n{test_content}\n")
        success = post_to_facebook(test_content)
        print("SUCCESS" if success else "FAILED")
    else:
        success = post_from_approval_file(sys.argv[1])
        sys.exit(0 if success else 1)
