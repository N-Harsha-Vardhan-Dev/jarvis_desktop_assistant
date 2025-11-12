# backend/voice_state.py
import threading
import time

_state = {"command": None, "ts": None}
_lock = threading.Lock()

def set_command(cmd: str):
    """Set latest voice command (called by wakeword/speech thread)."""
    with _lock:
        _state["command"] = cmd
        _state["ts"] = time.time()

def pop_command():
    """Return and clear the latest command. Returns dict {'command':..., 'ts':...}"""
    with _lock:
        cmd = _state["command"]
        ts = _state["ts"]
        _state["command"] = None
        _state["ts"] = None
        return {"command": cmd, "ts": ts}

def peek_command():
    """Return (without clearing) the latest command."""
    with _lock:
        return {"command": _state["command"], "ts": _state["ts"]}
