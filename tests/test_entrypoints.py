from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_python_module_entrypoint_has_help():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-m", "chatgpt2latex", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "public ChatGPT share link" in proc.stdout


def test_windows_bootstrap_launcher_uses_module_entrypoint():
    launcher = (ROOT / "chatgpt2latex.cmd").read_text(encoding="utf-8")
    assert ".venv" in launcher
    assert "-m venv" in launcher
    assert "pip install" in launcher
    assert "-m chatgpt2latex %*" in launcher
    assert ".venv\\Scripts\\chatgpt2latex.exe" not in launcher
