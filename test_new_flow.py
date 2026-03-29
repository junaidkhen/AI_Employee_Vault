"""
Direct test of new filesystem_watcher flow.
Run: python test_new_flow.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'Watcher'))

VAULT = Path(r'E:\Junaid\Hackathon-0\AI_Employee_Vault')

# Create a fresh test email file
test_file = VAULT / 'Needs_Action' / 'TEST_flow_check.md'
test_file.write_text("""---
type: email
from: client@example.com
subject: Invoice Request for PKR 50000
received: 2026-03-29T10:00:00
status: pending
---

## Email Content

Hi Junaid,

Can you please send me the invoice for the web development project?
Amount agreed was PKR 50,000.

Thanks,
Test Client
""", encoding='utf-8')

print(f"[1] Test file created: {test_file.name}")

# Import and run new process_task directly
from filesystem_watcher import TaskFolderHandler

handler = TaskFolderHandler(str(VAULT))
print("[2] Calling process_task with NEW code...")
handler.process_task(test_file)

# Check results
print("\n[3] Results:")
pending = list((VAULT / 'Pending_Approval').glob('reply_TEST_flow_check*'))
plan    = list((VAULT / 'Plans').glob('Plan_TEST_flow_check*'))
done    = list((VAULT / 'Done').glob('TEST_flow_check*'))

print(f"   Plans/          : {[f.name for f in plan]}")
print(f"   Pending_Approval: {[f.name for f in pending]}")
print(f"   Done/           : {[f.name for f in done]}")

if pending:
    print("\n[4] Pending_Approval file content (first 60 lines):")
    lines = pending[0].read_text(encoding='utf-8').splitlines()
    for line in lines[:60]:
        print(f"   {line}")
elif plan:
    print("\n[4] Plan file content (first 30 lines):")
    lines = plan[0].read_text(encoding='utf-8').splitlines()
    for line in lines[:30]:
        print(f"   {line}")
    print("\n   *** reply_needed was False — check if Claude returned proper JSON ***")
else:
    print("\n   *** ERROR: No plan or pending file created ***")
