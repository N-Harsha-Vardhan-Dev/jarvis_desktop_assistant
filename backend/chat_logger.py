# backend/chat_logger.py
import os
import json
from datetime import datetime
from pathlib import Path

# ===== CONFIG =====
LOG_DIR = Path("jarvis_memory/chat_logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)  # ensure directory exists

def get_timestamp() -> str:
    """Return a readable timestamp for filenames or logs."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def create_log_file(session_name: str = None) -> Path:
    """
    Create a new JSON log file for a session.
    Returns the path to the log file.
    """
    if session_name is None:
        session_name = f"session_{get_timestamp()}.json"
    path = LOG_DIR / session_name
    if not path.exists():
        with open(path, "w", encoding="utf-8") as f:
            json.dump([], f, indent=2)
    return path

def append_to_log(user_text: str, assistant_text: str, log_file: Path = None) -> None:
    """
    Append a single exchange to a JSON log file.
    Creates a new file if none is provided.
    """
    if log_file is None:
        log_file = create_log_file()
    else:
        log_file = Path(log_file)

    # Load existing content safely
    if log_file.exists():
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError:
            data = []
    else:
        data = []

    # Append new exchange
    data.append({
        "timestamp": datetime.now().isoformat(),
        "user": user_text.strip(),
        "assistant": assistant_text.strip()
    })

    # Save back
    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def load_logs(log_file: Path) -> list:
    """Load log data from a file, return empty list if file missing."""
    log_file = Path(log_file)
    if log_file.exists():
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []
    return []

def list_logs() -> list:
    """Return all log files in the log directory, sorted by last modified."""
    return sorted(LOG_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
