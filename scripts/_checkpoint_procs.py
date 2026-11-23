"""List capture-related python processes without PowerShell quoting issues."""
import subprocess

out = subprocess.check_output(
    ["wmic", "process", "where", "name='python.exe'", "get", "ProcessId,CommandLine", "/format:csv"],
    text=True,
    stderr=subprocess.STDOUT,
)
for line in out.splitlines():
    if "ieso-" in line or "uvicorn" in line or "pytest" in line:
        print(line)
