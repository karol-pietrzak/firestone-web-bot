"""Process-level helpers shared by the command-line bot and the app."""

from __future__ import annotations

import os
import subprocess
import sys

from firebot_web.config import ROOT


def keep_awake() -> None:
    """Stop the computer from idle-sleeping while the bot runs (the display may still turn off).

    macOS: `caffeinate -i -w PID` ends by itself with this process. Windows: the execution-state flag lasts
    as long as the calling thread, which is the main thread here. A closed laptop lid still sleeps the Mac
    unless it runs on power with an external display.
    """
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    elif sys.platform == "win32":
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


class AlreadyRunning(RuntimeError):
    pass


def single_instance():
    """Hold an exclusive lock for as long as this process lives: two bots clicking the same game would
    fight each other, so a second copy refuses to start. The OS releases the lock when the process ends,
    however it ends. Keep the returned handle referenced."""
    path = ROOT / "data" / "bot.lock"
    path.parent.mkdir(exist_ok=True)
    handle = path.open("a+")  # not "w": that would empty a running copy's file before the lock check
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise AlreadyRunning("The bot is already running.")
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle
