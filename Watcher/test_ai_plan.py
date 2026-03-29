"""
Test script: claude CLI location dhundo aur AI analysis test karo.
Run: python test_ai_plan.py
"""
import subprocess
import shutil
import os
import sys

print("=" * 60)
print("AI Employee - Claude CLI Test")
print("=" * 60)

# Step 1: Claude CLI dhundo
print("\n[1] Searching for claude CLI...")

claude_path = None

# Try shutil.which
found = shutil.which("claude") or shutil.which("claude.cmd")
if found:
    claude_path = found
    print(f"    Found via PATH: {claude_path}")

# Try common Windows npm paths
if not claude_path:
    candidates = [
        os.path.expandvars(r"%APPDATA%\npm\claude.cmd"),
        os.path.expandvars(r"%APPDATA%\npm\claude"),
        os.path.expandvars(r"%LOCALAPPDATA%\npm\claude.cmd"),
    ]
    for path in candidates:
        if os.path.exists(path):
            claude_path = path
            print(f"    Found at: {claude_path}")
            break

# Try shell=True fallback
if not claude_path:
    print("    Not found via PATH or npm folders.")
    print("    Trying shell=True fallback (CMD PATH)...")
    try:
        r = subprocess.run("claude --version", shell=True,
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            claude_path = "claude"
            print(f"    Found via CMD shell: {r.stdout.strip()}")
        else:
            print(f"    CMD shell also failed: {r.stderr.strip()}")
    except Exception as e:
        print(f"    CMD shell error: {e}")

if not claude_path:
    print("\n    FAIL - claude CLI kahin nahi mila.")
    print("\n    Solution options:")
    print("    1. Open a NEW terminal as Administrator and run: npm install -g @anthropic-ai/claude-code")
    print("    2. Ya terminal mein 'where claude' run karo aur path yahan paste karo")
    sys.exit(1)

# Step 2: Version check
print("\n[2] Checking claude version...")
try:
    r = subprocess.run([claude_path, "--version"], shell=True,
                       capture_output=True, text=True, timeout=10)
    if r.returncode == 0:
        print(f"    OK - {r.stdout.strip()}")
    else:
        print(f"    Warning: {r.stderr.strip()}")
except Exception as e:
    print(f"    Warning: {e}")

# Step 3: AI analysis test
print("\n[3] Testing AI email analysis...")
print("    (thoda waqt lagega — claude -p call ho raha hai)")

sample_email = """
type: email
from: GitHub <noreply@github.com>
subject: Your fine-grained personal access token is about to expire

Full Body:
Hi junaidkhen,
Your fine-grained personal access token 'book-writing-hackathon' will expire in 7 days.
Visit github.com/settings/personal-access-tokens to renew it.
"""

prompt = (
    "You are an AI Employee assistant. Analyze this email briefly:\n"
    "1. Summary (1 sentence)\n"
    "2. Priority: High/Medium/Low\n"
    "3. Action needed (2 bullets)\n\n"
    f"Email:\n{sample_email}"
)

import tempfile
tmp_path = None
try:
    # Write prompt to temp file — avoids CMD argument corruption
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                     delete=False, encoding='utf-8') as f:
        f.write(prompt)
        tmp_path = f.name
    cmd = f'type "{tmp_path}" | "{claude_path}" -p'
    result = subprocess.run(cmd, shell=True, capture_output=True, timeout=60)
    output = result.stdout.decode('utf-8', errors='replace').strip()
    if result.returncode == 0 and output:
        print("\n    Claude ka analysis:")
        print("    " + "-" * 50)
        for line in output.split("\n"):
            print(f"    {line}")
        print("    " + "-" * 50)
        print(f"\n    OK - Claude CLI working! Path: {claude_path}")
    else:
        err = result.stderr.decode('utf-8', errors='replace').strip()
        print(f"    FAIL - returncode={result.returncode}")
        print(f"    stdout: {output[:200]}")
        print(f"    stderr: {err[:200]}")
        sys.exit(1)
except subprocess.TimeoutExpired:
    print("    FAIL - 60 second timeout. Claude respond nahi kar raha.")
    sys.exit(1)
except Exception as e:
    print(f"    FAIL - {e}")
    sys.exit(1)
finally:
    if tmp_path and os.path.exists(tmp_path):
        os.unlink(tmp_path)

print("\n" + "=" * 60)
print(f"All tests passed! claude_path = {claude_path}")
print("filesystem_watcher.py ab AI se intelligent plans banayega.")
print("=" * 60)
