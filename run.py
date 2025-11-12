# run.py
import threading
import time
import sys
import os
import warnings
import logging
from backend.memory_manager import MemorySystem

memory = MemorySystem()  # global instance

# ─── Silence noisy logs ─────────────────────────────────────────────
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
warnings.filterwarnings("ignore")
logging.getLogger("tensorflow").setLevel(logging.ERROR)


# ─── Backend Server ─────────────────────────────────────────────────
def start_backend():
    import uvicorn
    uvicorn.run("backend.api:app", host="127.0.0.1", port=8000, log_level="info")


# ─── Wake-word Listener ─────────────────────────────────────────────
def start_wakeword_listener():
    try:
        from backend.wakeword import start_wakeword_thread
        start_wakeword_thread()
        print("🎧 Wake-word listener started (say 'Hey Jarvis' to activate).")
    except Exception as e:
        print(f"[Wakeword Error] {e}")


# ─── Main Entry ─────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Starting JARVIS backend...")
    t_backend = threading.Thread(target=start_backend, daemon=True)
    t_backend.start()

    # Give backend a moment to initialize
    time.sleep(1.5)

    # Start continuous wake-word recognition
    start_wakeword_listener()

    # Launch Flet UI (blocking)
    print("🚀 Launching Flet UI...")
    import flet
    from frontend import jarvis_ui_flet
    flet.app(target=jarvis_ui_flet.main)
