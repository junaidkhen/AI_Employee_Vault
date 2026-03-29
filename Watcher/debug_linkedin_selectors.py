"""
LinkedIn Selenium Selector Debug Script
Current LinkedIn DOM mein kaunse selectors kaam karte hain check karo.
Run: python Watcher/debug_linkedin_selectors.py
"""
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

VAULT_PATH   = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
SESSION_DIR  = VAULT_PATH / "secrets" / "linkedin_session"
LOGS_PATH    = VAULT_PATH / "Logs"
SESSION_DIR.mkdir(parents=True, exist_ok=True)

def debug():
    with sync_playwright() as p:
        print("[1] Browser launch ho raha hai...")
        ctx = p.chromium.launch_persistent_context(
            str(SESSION_DIR),
            headless=False,
            slow_mo=50,
            viewport={"width": 1280, "height": 800},
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        print("[2] LinkedIn feed open ho raha hai...")
        page.goto("https://www.linkedin.com/feed/", timeout=60000)
        try:
            page.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            pass
        time.sleep(3)

        # Check login
        if any(x in page.url for x in ["login", "signup", "authwall"]):
            print("\n⚠️  LinkedIn login required!")
            print("   Browser mein login karo, phir Enter dabao...")
            input()
            page.goto("https://www.linkedin.com/feed/", timeout=60000)
            time.sleep(3)

        print(f"[3] Current URL: {page.url}")
        screenshot_path = str(LOGS_PATH / "linkedin_feed.png")
        page.screenshot(path=screenshot_path)
        print(f"    Screenshot: {screenshot_path}")

        print("\n" + "="*55)
        print("  Testing 'Start a Post' button selectors:")
        print("="*55)

        start_post_selectors = [
            "div.share-box-feed-entry__trigger",
            "button.share-box-feed-entry__trigger",
            "[aria-label='Start a post']",
            "[aria-label='Start a post, Try a Photo, Video, Event and more']",
            "[aria-placeholder*='post' i]",
            "div[role='button'][class*='share']",
            ".share-creation-state__placeholder",
            "button[class*='share-box']",
            "//span[text()='Start a post']",
            "//div[contains(@class,'share-box')]//button",
            "//button[contains(.,'Start a post')]",
        ]

        found_trigger = None
        for sel in start_post_selectors:
            try:
                if sel.startswith("//"):
                    els = page.locator(f"xpath={sel}").all()
                else:
                    els = page.locator(sel).all()
                count = len(els)
                status = "✅" if count > 0 else "❌"
                print(f"  {status} {count:2d} | {sel}")
                if count > 0 and not found_trigger:
                    found_trigger = sel
            except Exception as e:
                print(f"  ❌  0 | {sel}  ({e})")

        # Try clicking the found trigger
        if found_trigger:
            print(f"\n[4] Clicking: {found_trigger}")
            try:
                if found_trigger.startswith("//"):
                    page.locator(f"xpath={found_trigger}").first.click(timeout=5000)
                else:
                    page.locator(found_trigger).first.click(timeout=5000)
                time.sleep(2)
                page.screenshot(path=str(LOGS_PATH / "linkedin_after_click.png"))
                print(f"    Screenshot after click: Logs/linkedin_after_click.png")
            except Exception as e:
                print(f"    Click failed: {e}")

            print("\n" + "="*55)
            print("  Testing Editor selectors (after clicking trigger):")
            print("="*55)

            editor_selectors = [
                ".ql-editor[contenteditable='true']",
                "div[contenteditable='true'][role='textbox']",
                "div[contenteditable='true']",
                "[data-placeholder][contenteditable]",
                ".share-creation-state__editor [contenteditable]",
                "div.editor-container [contenteditable]",
            ]
            found_editor = None
            for sel in editor_selectors:
                try:
                    els = page.locator(sel).all()
                    count = len(els)
                    status = "✅" if count > 0 else "❌"
                    print(f"  {status} {count:2d} | {sel}")
                    if count > 0 and not found_editor:
                        found_editor = sel
                except Exception as e:
                    print(f"  ❌  0 | {sel}  ({e})")

            print("\n" + "="*55)
            print("  Testing Post button selectors:")
            print("="*55)
            post_btn_selectors = [
                "button[aria-label='Post']",
                ".share-actions__primary-action",
                "button.artdeco-button--primary[class*='share']",
                "//button[normalize-space(text())='Post']",
                "//button[normalize-space(.)='Post']",
                "//button[@aria-label='Post']",
                "button.share-actions__primary-action",
            ]
            for sel in post_btn_selectors:
                try:
                    if sel.startswith("//"):
                        els = page.locator(f"xpath={sel}").all()
                    else:
                        els = page.locator(sel).all()
                    count = len(els)
                    status = "✅" if count > 0 else "❌"
                    print(f"  {status} {count:2d} | {sel}")
                except Exception as e:
                    print(f"  ❌  0 | {sel}  ({e})")

            print(f"\n✅ Found trigger  : {found_trigger}")
            print(f"✅ Found editor   : {found_editor or 'NOT FOUND'}")

        else:
            print("\n❌ No 'Start a post' button found!")
            print("   Check Logs/linkedin_feed.png to see what's on screen.")

        print("\n[5] 5 seconds baad browser band hoga...")
        time.sleep(5)
        ctx.close()

if __name__ == "__main__":
    debug()
