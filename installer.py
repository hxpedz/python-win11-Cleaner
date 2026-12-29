"""Installs everything listed in requirements.txt. Run: python installer.py"""
import subprocess
import sys
from pathlib import Path

requirements = Path(__file__).with_name("requirements.txt")
code = subprocess.call([sys.executable, "-m", "pip", "install", "-r", str(requirements)])
print("\nDone." if code == 0 else f"\nInstall failed (pip exit code {code}).")
input("Press Enter to close...")
sys.exit(code)
