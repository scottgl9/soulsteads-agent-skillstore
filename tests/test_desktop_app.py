import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "linux", reason="Linux desktop launcher")
def test_app_uses_the_fixed_installed_executable(tmp_path):
    home = tmp_path / "home"
    user_bin = home / ".local" / "bin"
    home.mkdir(mode=0o700)
    user_bin.parent.mkdir(mode=0o700)
    user_bin.mkdir(mode=0o755)
    launcher = user_bin / "soulsteads-skillstore-desktop"
    old_path = tmp_path / "path"
    old_path.mkdir()
    impostor = old_path / launcher.name
    impostor.write_text("#!/bin/sh\nexit 23\n")
    impostor.chmod(0o755)
    command = [sys.executable, "-m", "skillstore", "app"]
    source = Path(__file__).resolve().parents[1] / "src"
    env = os.environ | {"HOME": str(home), "DISPLAY": ":fixture", "PATH": str(old_path), "PYTHONPATH": str(source)}

    missing = subprocess.run(command, env=env, capture_output=True, text=True)
    assert missing.returncode not in (0, 23)
    assert "Install the Soulsteads Skillstore desktop app" in missing.stderr

    launcher.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
    launcher.chmod(0o755)
    setup = home / "private files" / "open-setup.html"
    result = subprocess.run(
        command + ["--port", "8877", "--open-setup", str(setup)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == ["--port", "8877", "--open-setup", str(setup)]

    launcher.chmod(0o777)
    unsafe = subprocess.run(command, env=env, capture_output=True, text=True)
    assert unsafe.returncode not in (0, 23)
    assert "Install the Soulsteads Skillstore desktop app" in unsafe.stderr
