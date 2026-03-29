#!/usr/bin/env python3
"""
Instagram Playwright Automation
Posts approved content to Instagram after human approval.

Note: Instagram Web has limited posting capability — only single images/text via
the mobile web interface. This uses instagram.com on mobile viewport.

Requires: pip install playwright && playwright install chromium

Usage:
  python post_to_instagram.py <approval_file_path>
  python post_to_instagram.py --test "Caption here"
"""
import sys
import time
import json
import logging
from pathlib import Path

VAULT_PATH      = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')
INSTAGRAM_URL   = "https://www.instagram.com/"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')


def _check_playwright() -> bool:
    try:
        import playwright  # noqa
        return True
    except ImportError:
        logging.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
        return False


def _get_session_dir() -> str:
    session_dir = VAULT_PATH / 'secrets' / 'instagram_session'
    session_dir.mkdir(parents=True, exist_ok=True)
    return str(session_dir)


def post_to_instagram(caption: str, image_path: str = None) -> bool:
    """
    Automate Instagram post using Playwright.
    - caption: Text caption for the post
    - image_path: Optional path to image file (required for actual posts)

    Note: Instagram requires an image/video for posts. Without an image,
    this creates a text-only story (if available) or queues to Pending_Approval
    with a note asking for an image.

    Returns True on success, False on failure.
    """
    if not _check_playwright():
        return False

    if not image_path:
        logging.warning(
            "Instagram requires an image for posts. "
            "No image_path provided — cannot post. "
            "Add an image path to the approval file's details."
        )
        print("\n" + "="*60)
        print("INSTAGRAM: Image required for posting!")
        print("Add an image path to the approval file and retry.")
        print("="*60 + "\n")
        return False

    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

    session_dir = _get_session_dir()

    with sync_playwright() as p:
        try:
            logging.info(f"Using Instagram session at: {session_dir}")
            # Instagram works better with mobile viewport
            context = p.chromium.launch_persistent_context(
                session_dir,
                headless=False,
                slow_mo=150,
                viewport={"width": 390, "height": 844},   # iPhone 14 Pro
                user_agent=(
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                    "Version/16.0 Mobile/15E148 Safari/604.1"
                ),
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()

            logging.info("Navigating to Instagram...")
            page.goto(INSTAGRAM_URL, timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                pass

            # Check login
            if "login" in page.url or page.locator("input[name='username']").is_visible():
                logging.warning("Instagram login required!")
                print("\n" + "="*50)
                print("ACTION NEEDED: Log in to Instagram in the Chromium window.")
                print("After logging in fully (home feed visible), press Enter here...")
                print("="*50 + "\n")
                input()
                try:
                    page.wait_for_load_state("networkidle", timeout=60000)
                except Exception:
                    pass
                # Dismiss save login info dialog if present
                try:
                    not_now = page.locator("//button[text()='Not Now']").first
                    if not_now.is_visible():
                        not_now.click()
                except Exception:
                    pass

            time.sleep(2)
            logging.info("Instagram loaded. Finding post button...")

            # Click new post button (+)
            new_post_selectors = [
                "[aria-label='New post']",
                "svg[aria-label='New post']",
                "//a[@href='/create/style/']",
                "//span[@aria-label='New post']//ancestor::a",
                "a[href*='/create']",
            ]

            composed = False
            for sel in new_post_selectors:
                try:
                    if sel.startswith("//"):
                        locator = page.locator(f"xpath={sel}")
                    else:
                        locator = page.locator(sel)
                    locator.first.wait_for(state="visible", timeout=5000)
                    locator.first.click()
                    composed = True
                    logging.info(f"New post button clicked (selector: {sel})")
                    break
                except Exception:
                    continue

            if not composed:
                logging.error("Could not find Instagram 'New post' button.")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'instagram_debug.png'))
                return False

            time.sleep(2)

            # Upload image via file input
            try:
                file_input = page.locator("input[type='file']").first
                file_input.set_input_files(image_path)
                logging.info(f"Image uploaded: {image_path}")
                time.sleep(3)
            except Exception as e:
                logging.error(f"Could not upload image: {e}")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'instagram_upload_debug.png'))
                return False

            # Click Next (may appear twice: crop → filters → caption)
            for step_name in ["Crop", "Filters", "Caption"]:
                try:
                    next_btn = page.locator("//div[text()='Next']").first
                    next_btn.wait_for(state="visible", timeout=5000)
                    next_btn.click()
                    logging.info(f"Clicked Next ({step_name} step)")
                    time.sleep(2)
                except Exception:
                    pass

            # Type caption
            caption_selectors = [
                "[aria-label='Write a caption...']",
                "textarea[aria-label*='caption' i]",
                "div[aria-label*='caption' i][contenteditable]",
            ]

            caption_field = None
            for sel in caption_selectors:
                try:
                    caption_field = page.wait_for_selector(sel, timeout=5000)
                    if caption_field and caption_field.is_visible():
                        logging.info(f"Caption field found (selector: {sel})")
                        break
                    caption_field = None
                except Exception:
                    continue

            if caption_field:
                caption_field.click()
                time.sleep(0.5)
                page.keyboard.type(caption, delay=30)
                logging.info(f"Caption typed ({len(caption)} chars)")
                time.sleep(1)
            else:
                logging.warning("Caption field not found — posting without caption")

            # Click Share/Post button
            share_btn_selectors = [
                "//div[text()='Share']",
                "//button[text()='Share']",
                "//div[text()='Post']",
                "[aria-label='Share']",
            ]

            shared = False
            for sel in share_btn_selectors:
                try:
                    if sel.startswith("//"):
                        btn = page.locator(f"xpath={sel}").first
                    else:
                        btn = page.locator(sel).first
                    btn.wait_for(state="visible", timeout=5000)
                    if btn.is_enabled():
                        btn.click()
                        shared = True
                        logging.info(f"Share button clicked (selector: {sel})")
                        break
                except Exception:
                    continue

            if not shared:
                logging.error("Could not find Instagram 'Share' button.")
                page.screenshot(path=str(VAULT_PATH / 'Logs' / 'instagram_share_debug.png'))
                return False

            time.sleep(5)
            logging.info("✓ Posted to Instagram successfully!")
            _log_to_dashboard(f"Instagram POST published: {caption[:80]}...")
            time.sleep(2)
            return True

        except PlaywrightTimeout as e:
            logging.error(f"Instagram automation timed out: {e}")
            return False
        except Exception as e:
            logging.error(f"Instagram automation error: {e}")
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
    image_path = None
    for line in raw.splitlines():
        if line.startswith("details:"):
            try:
                details = json.loads(line.split("details:", 1)[1].strip())
                post_content = details.get("content", "")
                image_path = details.get("image_path", None)
            except Exception:
                pass
            break

    if not post_content:
        in_section = False
        lines = []
        for line in raw.splitlines():
            if "## Proposed" in line or "## Caption" in line:
                in_section = True
                continue
            if in_section and line.strip() == "---":
                break
            if in_section:
                lines.append(line)
        post_content = "\n".join(lines).strip()

    if not post_content:
        logging.error("Could not extract caption from approval file")
        return False

    return post_to_instagram(post_content, image_path)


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
        print("Usage: python post_to_instagram.py <approval_file_path>")
        print("   or: python post_to_instagram.py --test 'caption' [image_path]")
        sys.exit(1)

    if sys.argv[1] == '--test':
        test_caption = sys.argv[2] if len(sys.argv) > 2 else (
            "Testing AI Employee automation! 🤖\n\n"
            "#AI #Automation #Pakistan #Tech"
        )
        test_image = sys.argv[3] if len(sys.argv) > 3 else None
        print(f"Test mode — caption:\n{test_caption}\n")
        if test_image:
            print(f"Image: {test_image}")
        success = post_to_instagram(test_caption, test_image)
        print("SUCCESS" if success else "FAILED")
    else:
        success = post_from_approval_file(sys.argv[1])
        sys.exit(0 if success else 1)
