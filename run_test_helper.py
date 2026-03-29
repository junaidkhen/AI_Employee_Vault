import subprocess, sys

result = subprocess.run(
    [sys.executable, 'test_new_flow.py'],
    capture_output=True,
    text=True,
    cwd=r'E:\Junaid\Hackathon-0\AI_Employee_Vault',
    timeout=120
)

print('=== STDOUT ===')
print(result.stdout)
print('=== STDERR ===')
print(result.stderr)
print('=== RETURN CODE ===', result.returncode)
