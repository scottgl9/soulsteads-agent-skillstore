"""Open the separately installed Skillstore native desktop application."""

import os
import stat
import sys
from pathlib import Path

from .errors import UsageError

EXECUTABLE = "soulsteads-skillstore-desktop"


def _trusted_executable(candidate, uid):
    try:
        path = candidate.resolve(strict=True)
        info = path.stat()
        if (
            path.name != EXECUTABLE
            or not stat.S_ISREG(info.st_mode)
            or not info.st_mode & 0o111
            or info.st_mode & 0o022
            or info.st_uid not in (0, uid)
        ):
            return None
        for parent in path.parents:
            info = parent.stat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, uid):
                return None
            if info.st_mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX):
                return None
        return path
    except (OSError, RuntimeError):
        return None


def launch(port, open_setup):
    if port is not None and not 1 <= port <= 65535:
        raise UsageError("Choose a nonzero local port.")
    if open_setup is not None and (not open_setup.is_absolute() or open_setup.name != "open-setup.html"):
        raise UsageError("Choose the absolute path to the private open-setup.html file.")
    if sys.platform != "linux":
        raise UsageError("Soulsteads product desktop apps are currently available on Linux.")

    directories = []
    invocation = Path(sys.argv[0])
    if invocation.is_absolute():
        directories.append(invocation.resolve().parent)
    home = Path(os.environ.get("HOME", ""))
    user_root = None
    if home.is_absolute() and home.parent != home and ".." not in home.parts:
        user_root = home / ".soulsteads"
        directories.append(user_root / "bin")

    for directory in directories:
        target = _trusted_executable(directory / EXECUTABLE, os.geteuid())
        if target is not None:
            break
    else:
        raise UsageError(
            "Install the Soulsteads Skillstore desktop app. Expected "
            f"{EXECUTABLE} beside the product executable or in ~/.soulsteads/bin."
        )
    if not any(os.environ.get(variable) for variable in ("DISPLAY", "WAYLAND_DISPLAY")):
        raise UsageError("Run the app command in your Linux graphical session.")

    if port is None:
        from .service import installed_user_web_port

        if user_root is None and "HOME" in os.environ:
            raise UsageError("Choose an absolute user home.")
        # The native app validates the same preference when opened directly.
        preferred = user_root / "skillstore" / "desktop.port" if user_root is not None else None
        if preferred is None or not os.path.lexists(preferred):
            port = installed_user_web_port()
    arguments = [str(target)]
    if port is not None:
        arguments.extend(("--port", str(port)))
    if open_setup is not None:
        arguments.extend(("--open-setup", str(open_setup)))
    try:
        os.execv(target, arguments)
    except OSError as error:
        raise UsageError(
            f"Could not start {EXECUTABLE}. Check the Linux desktop app and its WebKitGTK installation."
        ) from error
