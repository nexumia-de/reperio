"""Runs code in a child process whose session bus and XDG folders are the
test's: Gio connects a process to one session bus only."""
import os
import subprocess
import sys


def run_child(code, bus, folder):
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus,
               XDG_CONFIG_HOME=str(folder), XDG_DATA_HOME=str(folder),
               GSETTINGS_BACKEND="memory",
               PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    out = subprocess.run([sys.executable, "-c", code], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout
