"""Process-level helpers shared by the command-line bot and the app."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from firebot_web.config import ROOT


def awake_command(screen: bool, pid: int) -> list[str]:
    """macOS: `caffeinate` for this process; -d also keeps the displays on."""
    return ["caffeinate", "-di" if screen else "-i", "-w", str(pid)]


def keep_awake(screen=lambda: False, every: float = 30.0) -> threading.Thread:
    """Stop the computer from idle-sleeping while the bot runs, and keep the displays on while `screen()`
    says so (checked every `every` seconds, so a changed setting or a pause takes effect without a restart).

    The displays matter on a Mac: with them asleep Chrome draws no frames, the game stops (its saves stop)
    and every screenshot times out (2026-12-13: the lid closed, two external monitors, the displays off at
    05:23 and the game frozen from 05:25 until they came back on at 06:53).

    macOS: `caffeinate -i[d] -w PID` ends by itself with this process. Windows: the execution-state flag lasts
    as long as the calling thread, which is the daemon thread here, alive as long as the process. A closed
    laptop lid still sleeps the Mac unless it runs on power with an external display.
    """
    def hold() -> None:
        current, proc = None, None
        while True:
            try:
                want = bool(screen())
            except Exception:
                want = False
            if want != current:
                current = want
                if sys.platform == "darwin":
                    if proc is not None:
                        proc.terminate()
                    proc = subprocess.Popen(awake_command(want, os.getpid()))
                elif sys.platform == "win32":
                    import ctypes
                    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
                    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | (ES_DISPLAY_REQUIRED if want else 0)
                    ctypes.windll.kernel32.SetThreadExecutionState(flags)
            time.sleep(every)

    thread = threading.Thread(target=hold, name="awake", daemon=True)
    thread.start()
    return thread


def screen_wanted(settings, control) -> bool:
    """Keep the displays on: the setting is on and the bot isn't paused (a paused bot needs no frames)."""
    return bool(settings.section("bot").get("keep_screen_on", False)) and not control.paused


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
