"""
WhatsApp Watcher - Quick Test Script
Sirf ek baar check karta hai (loop nahi karta).
Batata hai: session valid hai? Koi unread messages hain?

Run: python Watcher/test_whatsapp.py
"""

import time
from pathlib import Path
from playwright.sync_api import sync_playwright

SESSION_PATH = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault\whatsapp_session")
VAULT_PATH   = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")

def test_whatsapp():
    print("\n" + "="*55)
    print("  WhatsApp Watcher - Connection Test")
    print("="*55)

    with sync_playwright() as p:
        print("\n[1] Browser launch ho raha hai...")
        browser = p.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_PATH),
            headless=False,
        )

        page = browser.pages[0] if browser.pages else browser.new_page()
        page.set_default_timeout(30_000)

        print("[2] WhatsApp Web open ho raha hai...")
        page.goto("https://web.whatsapp.com")

        # Check login status
        try:
            page.wait_for_selector(
                '[data-testid="qrcode"], [data-testid="chat-list"], #side',
                timeout=20_000,
            )
        except Exception:
            print("\n❌ WhatsApp Web load nahi hua. Internet check karo.")
            browser.close()
            return

        if page.query_selector('[data-testid="qrcode"]'):
            print("\n⚠️  Session expire ho gaya — dobara QR scan karna hoga.")
            print("   whatsapp_session/ folder delete karo aur watcher dobara chalao.")
            browser.close()
            return

        print("[3] ✅ Login successful! Session valid hai.\n")
        time.sleep(3)  # Let WhatsApp fully load

        # Count unread badges
        badges = page.query_selector_all(
            '[data-testid="icon-unread-count"], span[data-testid="count"]'
        )
        unread_count = len(badges)

        print(f"[4] Unread chats found: {unread_count}")

        if unread_count == 0:
            print("\n📭 Koi unread message nahi hai abhi.")
            print("\n👉 TEST KARO:")
            print("   1. Kisi doosre phone se apne WhatsApp pe message bhejo")
            print("      (keyword use karo jaise: 'urgent', 'invoice', 'payment')")
            print("   2. Phir watcher dobara chalao:")
            print("      python Watcher/whatsapp_watcher.py")
            print("   3. Needs_Action/ folder mein WA_*.md file banana chahiye.")
        else:
            print(f"\n📬 {unread_count} unread chat(s) available hain!")
            print("   Watcher chalao to ye Needs_Action/ mein save ho jaenge:")
            print("   python Watcher/whatsapp_watcher.py")

            # Show chat names if possible
            print("\n   Unread chats:")
            for i, badge in enumerate(badges[:5], 1):
                try:
                    # Try to get chat name from parent element
                    name = badge.evaluate("""el => {
                        let p = el;
                        for (let i = 0; i < 12; i++) {
                            p = p.parentElement;
                            if (!p) return null;
                            let title = p.querySelector('[data-testid="cell-frame-title"] span');
                            if (title) return title.innerText;
                        }
                        return null;
                    }""")
                    count = badge.inner_text().strip()
                    print(f"   {i}. {name or 'Unknown'} ({count} unread)")
                except Exception:
                    print(f"   {i}. (could not read name)")

        print("\n[5] Test complete. Browser band ho raha hai...")
        time.sleep(2)
        browser.close()

    print("\n" + "="*55)
    print("  Files to check:")
    print(f"  - Needs_Action/: {len(list((VAULT_PATH / 'Needs_Action').glob('WA_*.md')))} WA file(s)")
    print(f"  - Logs/: {len(list((VAULT_PATH / 'Logs').glob('whatsapp*.log')))} log file(s)")
    print("="*55 + "\n")


if __name__ == "__main__":
    test_whatsapp()
