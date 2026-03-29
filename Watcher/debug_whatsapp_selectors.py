"""
WhatsApp Web DOM Inspector
Actual selectors dhundne ke liye — WhatsApp ka UI frequently changes.
Run: python Watcher/debug_whatsapp_selectors.py

Screenshot + selector report Logs/ mein save hoga.
"""
import time
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

SESSION_PATH = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault\whatsapp_session")
LOGS_PATH    = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault\Logs")

def debug():
    with sync_playwright() as p:
        print("[1] Browser launch ho raha hai...")
        browser = p.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_PATH),
            headless=False,
        )
        page = browser.pages[0] if browser.pages else browser.new_page()
        page.set_default_timeout(30_000)

        print("[2] WhatsApp Web open ho raha hai...")
        page.goto("https://web.whatsapp.com")
        page.wait_for_selector('[data-testid="chat-list"], #side', timeout=30_000)
        time.sleep(4)  # Full load ka wait

        print("[3] DOM inspect kar raha hai...\n")

        # ── All data-testid values in the page ────────────────────────────
        all_testids = page.evaluate("""() => {
            const els = document.querySelectorAll('[data-testid]');
            const ids = [...new Set([...els].map(e => e.getAttribute('data-testid')))];
            return ids.sort();
        }""")
        print(f"Total unique data-testid values: {len(all_testids)}")

        # Filter relevant ones
        relevant = [t for t in all_testids if any(
            kw in t for kw in ['chat', 'cell', 'unread', 'count', 'msg', 'list', 'frame', 'badge']
        )]
        print(f"\nRelevant data-testid values ({len(relevant)}):")
        for t in relevant:
            print(f"  [{t}]")

        # ── Try specific selectors ─────────────────────────────────────────
        print("\n" + "="*50)
        print("Selector test results:")
        print("="*50)

        selectors_to_test = [
            '[data-testid="cell-frame-container"]',
            '[data-testid="chat-list"] > li',
            '[data-testid="chat-list"] [role="listitem"]',
            '#pane-side [role="listitem"]',
            '#pane-side li',
            '[data-testid="icon-unread-count"]',
            'span[data-testid="count"]',
            '[aria-label*="unread"]',
            'div[class*="unread"]',
            'span[class*="unread"]',
            '[data-testid="chat-list"] div[tabindex="-1"]',
            '[data-testid="chat-list"] > div',
        ]

        found_selectors = []
        for sel in selectors_to_test:
            els = page.query_selector_all(sel)
            count = len(els)
            status = "✅" if count > 0 else "❌"
            print(f"  {status} {count:3d} elements | {sel}")
            if count > 0:
                found_selectors.append((sel, count))

        # ── Deep inspect on best working selector ─────────────────────────
        print("\n" + "="*50)
        print("Chat list items - HTML structure sample:")
        print("="*50)

        # Find the first working selector with multiple results
        best_sel = None
        for sel, cnt in found_selectors:
            if cnt >= 2:
                best_sel = sel
                break

        if best_sel:
            print(f"\nUsing selector: {best_sel}")
            first_el = page.query_selector(best_sel)
            if first_el:
                # Walk up DOM — show parent chain tag/role/aria-label
                parent_chain = first_el.evaluate("""el => {
                    let chain = [];
                    let p = el;
                    for (let i = 0; i < 20; i++) {
                        p = p.parentElement;
                        if (!p || p.tagName === 'BODY') break;
                        chain.push({
                            tag: p.tagName,
                            id: p.id || '',
                            role: p.getAttribute('role') || '',
                            ariaLabel: (p.getAttribute('aria-label') || '').substring(0, 40),
                            tabindex: p.getAttribute('tabindex') || '',
                            classes: p.className.substring(0, 60),
                        });
                    }
                    return chain;
                }""")
                print("\nParent chain (from badge up to body):")
                for i, p in enumerate(parent_chain):
                    print(f"  [{i+1}] <{p['tag'].lower()}"
                          + (f" id='{p['id']}'" if p['id'] else '')
                          + (f" role='{p['role']}'" if p['role'] else '')
                          + (f" tabindex='{p['tabindex']}'" if p['tabindex'] else '')
                          + (f" aria-label='{p['ariaLabel']}'" if p['ariaLabel'] else '')
                          + ">")

                # Also find span[title] or [dir=auto] candidates for name
                name_candidates = first_el.evaluate("""el => {
                    let p = el;
                    for (let i = 0; i < 20; i++) {
                        p = p.parentElement;
                        if (!p || p.tagName === 'BODY') break;
                        let nameEl = p.querySelector('span[title]') ||
                                     p.querySelector('[dir="auto"] > span') ||
                                     p.querySelector('[dir="ltr"] > span');
                        if (nameEl) return {
                            text: nameEl.innerText.trim(),
                            title: nameEl.getAttribute('title') || '',
                            tag: nameEl.tagName
                        };
                    }
                    return null;
                }""")
                print(f"\nChat name candidate: {name_candidates}")

        # ── Screenshot ────────────────────────────────────────────────────
        screenshot_path = str(LOGS_PATH / "whatsapp_debug.png")
        page.screenshot(path=screenshot_path, full_page=False)
        print(f"\n📸 Screenshot saved: {screenshot_path}")

        # ── Save full report ───────────────────────────────────────────────
        report = {
            "all_testids": all_testids,
            "relevant_testids": relevant,
            "selector_results": {sel: cnt for sel, cnt in found_selectors},
        }
        report_path = LOGS_PATH / "whatsapp_selectors.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"📄 Full report saved: {report_path}")

        print("\n[4] Done! 5 seconds baad browser band hoga...")
        time.sleep(5)
        browser.close()

if __name__ == "__main__":
    debug()
