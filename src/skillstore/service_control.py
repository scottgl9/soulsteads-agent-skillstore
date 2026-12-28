"""Lifecycle commands for the current user's installed registry listener."""

import fcntl
import os
import plistlib
import stat
import subprocess
import sys
from pathlib import Path

from .errors import UsageError
from .service import (
    LAUNCHD_LABEL,
    UNIT_NAME,
    _open_destination_directory,
    _quoted,
    _require_write_privileges,
    _user_unit_dir,
)

ACTIONS = ("status", "start", "stop", "restart", "enable", "disable", "uninstall")
DEFINITION_LIMIT = 32768


def _run(arguments, *, optional=False):
    manager_env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    manager_env.update(
        (name, os.environ[name]) for name in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME")
        if name in os.environ
    )
    try:
        result = subprocess.run(arguments, text=True, timeout=30, env=manager_env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UsageError("The local user service manager did not respond.") from exc
    if result.returncode and not optional:
        raise UsageError("The local user service manager refused the operation.")
    return result


def _linux_definition_matches(document, executable):
    section, start, wanted = "", False, False
    binary = str(executable)
    names = {_quoted(binary)}
    if not any(character in binary for character in "\\\"' %$;"):
        names.add(binary)
    for raw in document.splitlines():
        line = raw.strip()
        if line.endswith("\\"):
            return False
        if not line or line.startswith(("#", ";")):
            continue
        if line in ("[Unit]", "[Service]", "[Install]"):
            section = line
            continue
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator:
            return False
        if section == "[Service]" and key == "ExecStart" and not start and any(
            value == name or value.startswith((name + " ", name + "\t")) for name in names
        ):
            start = True
        elif section == "[Install]" and key == "WantedBy" and value == "default.target" and not wanted:
            wanted = True
        elif section == "[Unit]" and key in ("Description", "After", "Wants", "Documentation"):
            continue
        elif section == "[Service]" and not key.startswith("Exec") and key not in (
            "User", "Group", "DynamicUser", "RootDirectory", "RootImage"
        ):
            continue
        else:
            return False
    return start and wanted


def _definition(parent, leaf, executable, macos):
    descriptor = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > DEFINITION_LIMIT):
            raise UsageError("The user service definition must be a private regular file.")
        data = handle.read(DEFINITION_LIMIT + 1)
    try:
        if len(data) != info.st_size:
            raise ValueError("service changed")
        if macos:
            document = plistlib.loads(data)
            args = document["ProgramArguments"]
            valid = (document["Label"] == LAUNCHD_LABEL and isinstance(args, list) and args[0] == str(executable)
                     and not any(key in document for key in ("Program", "UserName", "GroupName", "RootDirectory")))
        else:
            valid = _linux_definition_matches(data.decode(), executable)
    except (ValueError, KeyError, IndexError, TypeError, plistlib.InvalidFileException):
        valid = False
    if not valid:
        raise UsageError("The installed user definition does not match this Skillstore executable.")
    return info


def _unchanged(parent, path, original):
    current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
    if (current.st_dev, current.st_ino, current.st_ctime_ns, current.st_mtime_ns) != (
        original.st_dev, original.st_ino, original.st_ctime_ns, original.st_mtime_ns
    ):
        raise UsageError("The installed user service definition changed during the operation.")


def _status(state, *, enabled=False, reload_required=False):
    return {
        "scope": "user", "unit": UNIT_NAME, "installed": state != "unmanaged",
        "state": state, "enabled": enabled, "reloadRequired": reload_required,
    }


def _linux_status(path):
    command = ["/usr/bin/systemctl", "--user", "--no-pager"]
    result = _run(command + [
        "show", UNIT_NAME, "--property=FragmentPath,ActiveState,UnitFileState,DropInPaths,NeedDaemonReload",
    ])
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    loaded_path = fields.get("FragmentPath")
    if (loaded_path and loaded_path != str(path)) or fields.get("DropInPaths"):
        raise UsageError("The user service manager loaded a different or overridden definition.")
    states = {"active": "running", "inactive": "stopped", "failed": "failed",
              "activating": "starting", "deactivating": "stopping", "reloading": "running"}
    return _status(
        states.get(fields.get("ActiveState"), "unknown"),
        enabled=fields.get("UnitFileState") in ("enabled", "enabled-runtime"),
        reload_required=fields.get("NeedDaemonReload") == "yes",
    )


def _linux_action(action, path, parent, original):
    command = ["/usr/bin/systemctl", "--user", "--no-pager"]
    if action != "status":
        _run(command + ["daemon-reload"])
        _linux_status(path)
        _unchanged(parent, path, original)
        if action == "uninstall":
            _run(command + ["disable", "--now", UNIT_NAME])
            _unchanged(parent, path, original)
            os.unlink(path.name, dir_fd=parent)
            os.fsync(parent)
            _run(command + ["daemon-reload"])
            return _status("unmanaged")
        _run(command + [action, UNIT_NAME])
    return _linux_status(path)


def _mac_status(domain, path):
    command = ["/bin/launchctl"]
    loaded = _run(command + ["print", f"{domain}/{LAUNCHD_LABEL}"], optional=True)
    disabled = _run(command + ["print-disabled", domain])
    state = "stopped"
    if loaded.returncode == 0:
        lines = [line.strip() for line in loaded.stdout.splitlines()]
        if f"path = {path}" not in lines:
            raise UsageError("The user service manager loaded a different definition.")
        if "state = running" in lines:
            state = "running"
    enabled = not any(
        LAUNCHD_LABEL in line and ("=> disabled" in line or "=> true" in line)
        for line in disabled.stdout.splitlines()
    )
    return _status(state, enabled=enabled), loaded.returncode == 0


def _mac_action(action, path, parent, original):
    command = ["/bin/launchctl"]
    domain = f"gui/{os.geteuid()}"
    target = f"{domain}/{LAUNCHD_LABEL}"
    status, loaded = _mac_status(domain, path)
    if action == "status":
        return status
    _unchanged(parent, path, original)
    if action in ("start", "restart"):
        if not loaded:
            _run(command + ["bootstrap", domain, str(path)])
        _run(command + ["kickstart"] + (["-k"] if action == "restart" else []) + [target])
    elif action in ("stop", "uninstall"):
        if loaded:
            _run(command + ["bootout", target])
        if action == "uninstall":
            _run(command + ["disable", target])
            _unchanged(parent, path, original)
            os.unlink(path.name, dir_fd=parent)
            os.fsync(parent)
            return _status("unmanaged")
    else:
        _run(command + [action, target])
    return _mac_status(domain, path)[0]


def control(action, executable):
    if action not in ACTIONS:
        raise UsageError("Choose a user service action.")
    _require_write_privileges("user")
    macos = sys.platform == "darwin"
    if not macos and sys.platform != "linux":
        raise UsageError("User service control supports Linux and macOS.")
    path = (Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
            if macos else _user_unit_dir(None) / UNIT_NAME)
    try:
        parent = _open_destination_directory(path.parent, create=False)
        try:
            lock = fcntl.LOCK_SH if action == "status" else fcntl.LOCK_EX
            try:
                fcntl.flock(parent, lock | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise UsageError("Another user service operation is in progress.") from exc
            original = _definition(parent, path.name, executable, macos)
        except BaseException:
            os.close(parent)
            raise
    except FileNotFoundError:
        if action == "status":
            return _status("unmanaged")
        raise UsageError("Install Skillstore's user listener with service install --user first.") from None
    try:
        run = _mac_action if macos else _linux_action
        return run(action, path, parent, original)
    finally:
        os.close(parent)
