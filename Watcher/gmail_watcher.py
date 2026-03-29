import os.path
import pickle
import base64
import json
import logging
import sys
from email.mime.text import MIMEText
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import time
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from audit_logger import log_action, log_error, ActionType

# ===================== CONFIG =====================
VAULT_PATH = Path(r"E:\Junaid\Hackathon-0\AI_Employee_Vault")
CREDENTIALS_PATH = VAULT_PATH / "secrets" / "credentials.json"  # Folder bana secrets naam ka
TOKEN_PATH = VAULT_PATH / "secrets" / "token.json"
SCOPES = [
    'https://www.googleapis.com/auth/gmail.modify',
    'https://www.googleapis.com/auth/gmail.send',
]
CHECK_INTERVAL = 120  # seconds (2 min)
PROCESSED_IDS_FILE = VAULT_PATH / "secrets" / "processed_gmail_ids.pkl"

NEEDS_ACTION = VAULT_PATH / "Needs_Action"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

class GmailWatcher:
    def __init__(self):
        self.service = self.get_gmail_service()
        self.processed_ids = self.load_processed_ids()

    def get_gmail_service(self):
        creds = None
        if os.path.exists(TOKEN_PATH):
            creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(TOKEN_PATH, 'w') as token:
                token.write(creds.to_json())
        return build('gmail', 'v1', credentials=creds)

    def load_processed_ids(self):
        if PROCESSED_IDS_FILE.exists():
            with open(PROCESSED_IDS_FILE, 'rb') as f:
                return pickle.load(f)
        return set()

    def save_processed_ids(self):
        with open(PROCESSED_IDS_FILE, 'wb') as f:
            pickle.dump(self.processed_ids, f)

    def check_for_new_emails(self):
        try:
            results = self.service.users().messages().list(
                userId='me',
                q='is:unread -in:sent',  # Unread + important, exclude sent
                maxResults=5  # Limit to recent ones
            ).execute()
            messages = results.get('messages', [])
            new_items = []
            for msg in messages:
                msg_id = msg['id']
                if msg_id not in self.processed_ids:
                    msg_data = self.service.users().messages().get(
                        userId='me', id=msg_id, format='full'
                    ).execute()
                    new_items.append(msg_data)
                    self.processed_ids.add(msg_id)
            self.save_processed_ids()
            return new_items
        except HttpError as error:
            logging.error(f'Gmail API error: {error}')
            return []

    def create_action_file(self, msg):
        payload = msg['payload']
        headers = {h['name']: h['value'] for h in payload.get('headers', [])}
        from_ = headers.get('From', 'Unknown')
        subject = headers.get('Subject', 'No Subject')
        date = headers.get('Date', datetime.now().isoformat())
        snippet = msg.get('snippet', '')

        # Get body (simple text extraction)
        body = ''
        if 'parts' in payload:
            for part in payload['parts']:
                if part['mimeType'] == 'text/plain':
                    data = part['body'].get('data', '')
                    body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    break
        else:
            data = payload['body'].get('data', '')
            body = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')

        body_text = body[:2000] + ('\n\n...(truncated)' if len(body) > 2000 else '')
        content = f'''---
type: email
from: {from_}
subject: {subject}
received: {date}
message_id: {msg['id']}
priority: high
status: pending
---

## Email Snippet
{snippet}

## Full Body
{body_text}

## Suggested Actions
- [ ] Reply
- [ ] Forward
- [ ] Archive
- [ ] Flag for approval if payment/invoice
'''

        filename = f"EMAIL_{msg['id']}_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
        filepath = NEEDS_ACTION / filename
        filepath.write_text(content, encoding='utf-8')
        logging.info(f'Created action file: {filepath}')
        log_action(ActionType.EMAIL_RECEIVED, target=from_,
                   parameters={"subject": subject, "file": filename})

    def send_email(self, to: str, subject: str, body: str, reply_to_msg_id: str = None) -> bool:
        """Send an email via Gmail API. Returns True on success."""
        try:
            message = MIMEText(body)
            message['to'] = to
            message['subject'] = subject
            if reply_to_msg_id:
                message['In-Reply-To'] = reply_to_msg_id
                message['References'] = reply_to_msg_id

            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            body_payload = {'raw': raw}
            if reply_to_msg_id:
                body_payload['threadId'] = reply_to_msg_id

            self.service.users().messages().send(
                userId='me', body=body_payload
            ).execute()
            logging.info(f'Email sent to: {to} | Subject: {subject}')
            return True
        except HttpError as error:
            logging.error(f'Failed to send email: {error}')
            return False

if __name__ == "__main__":
    watcher = GmailWatcher()
    logging.info("Gmail Watcher started. Checking every 2 minutes...")
    while True:
        try:
            new_emails = watcher.check_for_new_emails()
            for email in new_emails:
                watcher.create_action_file(email)
        except Exception as e:
            logging.error(f"Error in loop: {e}")
        time.sleep(CHECK_INTERVAL)