"""
WhatsApp Watcher - AI Employee Vault
Playwright se WhatsApp Web monitor karta hai. Unread messages ko
Needs_Action/ mein .md files ki shakal mein save karta hai.

First run: QR code scan karna hoga. Session whatsapp_session/ mein save hoga.
Baad mein auto-login hoga.

Run: python whatsapp_watcher.py
"""

import time
import json
import logging
import pickle
from pathlib import Path
from datetime import datetime

# ── Config ─────────────────────────────────────────────────────────────────
VAULT_PATH       = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
SESSION_PATH     = VAULT_PATH / "whatsapp_session"
NEEDS_ACTION     = VAULT_PATH / "Needs_Action"
DASHBOARD        = VAULT_PATH / "Dashboard.md"
PROCESSED_FILE   = VAULT_PATH / "secrets" / "processed_whatsapp.pkl"
CHECK_INTERVAL   = 30   # seconds between polls

# Messages matching these keywords get HIGH priority
HIGH_PRIORITY_KEYWORDS = [
    "urgent", "asap", "invoice", "payment", "help", "price",
    "quote", "deal", "problem", "issue", "error", "deadline",
    "contract", "money", "bank", "transfer"
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WhatsApp] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(VAULT_PATH / "Logs" / "whatsapp_watcher.log", encoding="utf-8"),
    ],
)


# ── Processed IDs persistence ──────────────────────────────────────────────
def load_processed() -> set:
    if PROCESSED_FILE.exists():
        with open(PROCESSED_FILE, "rb") as f:
            return pickle.load(f)
    return set()


def save_processed(ids: set):
    with open(PROCESSED_FILE, "wb") as f:
        pickle.dump(ids, f)


# ── Needs_Action file creator ──────────────────────────────────────────────
def create_action_file(sender: str, messages: list[dict], chat_id: str) -> Path:
    """
    messages: list of {text: str, time: str, is_from_me: bool}
    """
    timestamp = datetime.now()
    safe_sender = "".join(c if c.isalnum() or c in "_ -" else "_" for c in sender)
    filename = f"WA_{safe_sender}_{timestamp.strftime('%Y%m%d_%H%M%S')}.md"
    filepath = NEEDS_ACTION / filename

    # Determine priority from message content
    all_text = " ".join(m["text"].lower() for m in messages if not m.get("is_from_me"))
    priority = "high" if any(kw in all_text for kw in HIGH_PRIORITY_KEYWORDS) else "normal"

    # Build message log
    msg_log = "\n".join(
        f"**{'Me' if m.get('is_from_me') else sender}** [{m.get('time', '')}]: {m['text']}"
        for m in messages[-10:]  # last 10 messages
    )

    content = f"""---
type: whatsapp_message
from: {sender}
chat_id: {chat_id}
received: {timestamp.isoformat()}
priority: {priority}
status: pending
message_count: {len(messages)}
---

## WhatsApp Message from: {sender}

{msg_log}

## Keywords Detected
{', '.join(kw for kw in HIGH_PRIORITY_KEYWORDS if kw in all_text) or 'None'}

## Suggested Actions
- [ ] Reply to {sender}
- [ ] Create approval file if payment/invoice needed
- [ ] Archive after processing
"""
    filepath.write_text(content, encoding="utf-8")
    logging.info(f"Created action file: {filename} | Priority: {priority}")
    return filepath


def log_to_dashboard(message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(DASHBOARD, "a", encoding="utf-8") as f:
        f.write(f"\n- [{timestamp}] [WhatsApp] {message}")


# ── WhatsApp Web automation ────────────────────────────────────────────────
class WhatsAppWatcher:
    def __init__(self):
        SESSION_PATH.mkdir(exist_ok=True)
        (VAULT_PATH / "Logs").mkdir(exist_ok=True)
        self.processed = load_processed()
        self.browser = None
        self.page = None

    def start_browser(self):
        """Launch persistent Chromium context with saved WhatsApp session."""
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().__enter__()
        self.browser = self._pw.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_PATH),
            headless=False,         # Visible so you can scan QR code on first run
            args=["--no-sandbox"],
        )
        if self.browser.pages:
            self.page = self.browser.pages[0]
        else:
            self.page = self.browser.new_page()

        self.page.set_default_timeout(60_000)

    def wait_for_login(self):
        """Navigate to WhatsApp Web and wait for full load (QR or direct login)."""
        logging.info("Opening WhatsApp Web...")
        self.page.goto("https://web.whatsapp.com")

        # Either we see the QR code canvas or the chat list
        self.page.wait_for_selector(
            '[data-testid="qrcode"], [data-testid="chat-list"], #side',
            timeout=60_000,
        )

        # Check if QR code needs to be scanned
        qr = self.page.query_selector('[data-testid="qrcode"]')
        if qr:
            logging.info("=" * 50)
            logging.info("QR CODE SCAN REQUIRED!")
            logging.info("Browser window mein WhatsApp Web ka QR code scan karo.")
            logging.info("=" * 50)
            # Wait up to 3 minutes for login
            self.page.wait_for_selector(
                '[data-testid="chat-list"], #side',
                timeout=180_000,
            )
            logging.info("WhatsApp login successful! Session save ho gaya.")
        else:
            logging.info("WhatsApp already logged in via saved session.")

        # Extra wait for full page load
        time.sleep(3)

    def get_unread_chats(self) -> list[dict]:
        """
        Walk UP from each unread badge until we find a span[title] (chat name).
        Also grabs the preview text from the same ancestor container.
        Returns list of {name, preview, unread_count, badge_element}.
        """
        unread_chats = []
        try:
            badges = self.page.query_selector_all('[aria-label*="unread"]')
            for badge in badges:
                info = badge.evaluate("""el => {
                    const count = el.innerText.trim();
                    let p = el;

                    // Walk up until we find an ancestor containing span[title]
                    for (let i = 0; i < 25; i++) {
                        p = p.parentElement;
                        if (!p || p.tagName === 'BODY') break;

                        const nameEl = p.querySelector('span[title]');
                        if (!nameEl) continue;

                        const name = (nameEl.getAttribute('title') || nameEl.innerText).trim();
                        if (!name) continue;

                        // Preview: span[dir] text that isn't the name or a timestamp
                        const spans = [...p.querySelectorAll('span[dir]')];
                        const preview = spans
                            .map(s => s.innerText.trim())
                            .filter(t => t && t !== name && !/^\\d{1,2}:\\d{2}/.test(t))
                            .join(' ')
                            .substring(0, 300);

                        return { name, preview, count };
                    }
                    return { name: 'Unknown', preview: '', count };
                }""")

                if not info or info["name"] == "Unknown":
                    continue

                count_str = str(info.get("count", "1")).strip()
                count = int(count_str) if count_str.isdigit() else 1

                unread_chats.append({
                    "name": info["name"],
                    "preview": info.get("preview", ""),
                    "unread_count": count,
                    "badge_element": badge,
                })
        except Exception as e:
            logging.warning(f"get_unread_chats error: {e}")

        return unread_chats

    def open_chat_and_read(self, chat_name: str, badge_el) -> list[dict]:
        """
        Click the chat title span (found by title attribute) to open the chat,
        then extract messages via JS from #main panel.
        Returns list of {text, time, is_from_me}.
        """
        messages = []
        try:
            # Click via span[title="<chat_name>"] — most reliable way to open a chat
            name_el = self.page.query_selector(f'span[title="{chat_name}"]')
            if name_el:
                name_el.click()
            else:
                # Fallback: click via JS walking up from badge
                badge_el.evaluate("""el => {
                    for (let i = 0; i < 25; i++) {
                        el = el.parentElement;
                        if (!el || el.tagName === 'BODY') return;
                        if (el.querySelector('span[title]')) { el.click(); return; }
                    }
                }""")

            time.sleep(2)

            # Wait for #main panel to populate
            try:
                self.page.wait_for_selector('#main', timeout=8_000)
            except Exception:
                pass
            time.sleep(1)

            # Extract messages entirely via JS
            raw_msgs = self.page.evaluate("""() => {
                const main = document.querySelector('#main');
                if (!main) return [];

                // Collect focusable message containers
                // WhatsApp wraps each message in a focusable div
                let candidates = [
                    ...main.querySelectorAll('[role="row"]'),
                    ...main.querySelectorAll('div.message-in'),
                    ...main.querySelectorAll('div.message-out'),
                ];

                // Deduplicate and keep last 15
                const seen = new Set();
                const unique = candidates.filter(el => {
                    if (seen.has(el)) return false;
                    seen.add(el);
                    return true;
                }).slice(-15);

                return unique.map(el => {
                    // Best-effort text extraction
                    const textEl = el.querySelector('span[dir="ltr"]')
                                || el.querySelector('span[dir="auto"]')
                                || el.querySelector('[dir="ltr"]');
                    const text = (textEl ? textEl.innerText : el.innerText)
                                    .trim().split('\\n')[0].substring(0, 500);

                    const isFromMe = el.classList.contains('message-out');

                    const allSpans = [...el.querySelectorAll('span')];
                    const timeSpan = allSpans.find(s => /^\\d{1,2}:\\d{2}/.test(s.innerText.trim()));
                    const msgTime = timeSpan ? timeSpan.innerText.trim() : '';

                    return { text, time: msgTime, isFromMe };
                }).filter(m => m.text.length > 1);
            }""")

            for m in raw_msgs:
                messages.append({
                    "text": m["text"],
                    "time": m["time"],
                    "is_from_me": m["isFromMe"],
                })

        except Exception as e:
            logging.warning(f"open_chat_and_read error for '{chat_name}': {e}")

        return messages

    def make_chat_id(self, sender: str, messages: list[dict]) -> str:
        """
        Create a unique ID for this batch of messages to avoid duplicates.
        Based on sender + last message text.
        """
        last_msg = messages[-1]["text"][:50] if messages else ""
        return f"{sender}::{last_msg}"

    def check_once(self):
        """Single poll cycle: find unread chats, process each one."""
        logging.info("Checking WhatsApp for unread messages...")
        unread = self.get_unread_chats()

        if not unread:
            logging.info("No unread messages found.")
            return

        logging.info(f"Found {len(unread)} chat(s) with unread messages.")
        new_count = 0

        for chat in unread:
            sender = chat["name"]
            messages = self.open_chat_and_read(sender, chat["badge_element"])

            # Fallback: use preview from chat list if full read failed
            if not messages and chat.get("preview"):
                logging.info(f"Using preview fallback for '{sender}'")
                messages = [{"text": chat["preview"], "time": "", "is_from_me": False}]

            if not messages:
                logging.warning(f"Could not read messages from '{sender}'")
                continue

            chat_id = self.make_chat_id(sender, messages)
            if chat_id in self.processed:
                logging.info(f"Already processed: '{sender}' — skipping")
                continue

            create_action_file(sender, messages, chat_id)
            self.processed.add(chat_id)
            new_count += 1

        save_processed(self.processed)

        if new_count:
            log_to_dashboard(f"{new_count} new WhatsApp message(s) added to Needs_Action")
            logging.info(f"Processed {new_count} new chat(s).")

    def run(self):
        """Main loop — polls WhatsApp every CHECK_INTERVAL seconds."""
        logging.info("Starting WhatsApp Watcher...")
        self.start_browser()
        self.wait_for_login()
        logging.info(f"WhatsApp Watcher running. Polling every {CHECK_INTERVAL}s.")

        while True:
            try:
                self.check_once()
            except Exception as e:
                logging.error(f"Poll error: {e}")
                # Try to recover: navigate back to WhatsApp main screen
                try:
                    self.page.goto("https://web.whatsapp.com")
                    time.sleep(5)
                except Exception:
                    logging.error("Could not recover — restarting browser...")
                    self._restart_browser()

            time.sleep(CHECK_INTERVAL)

    def _restart_browser(self):
        """Close and re-open browser on unrecoverable error."""
        try:
            self.browser.close()
            self._pw.__exit__(None, None, None)
        except Exception:
            pass
        time.sleep(5)
        self.start_browser()
        self.wait_for_login()

    def close(self):
        try:
            self.browser.close()
            self._pw.__exit__(None, None, None)
        except Exception:
            pass


# ── Entry point ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    watcher = WhatsAppWatcher()
    try:
        watcher.run()
    except KeyboardInterrupt:
        logging.info("WhatsApp Watcher stopped by user.")
        watcher.close()
