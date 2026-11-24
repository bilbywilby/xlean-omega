import subprocess
import sys
from pathlib import Path

def test_cli_execution():
    script = Path(__file__).parents[2] / "src" / "main.py"
    result = subprocess.run([sys.executable, str(script), "--payload", "test"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "ok" in result.stdout
