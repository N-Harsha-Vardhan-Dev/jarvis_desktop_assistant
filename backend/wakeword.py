# backend/wakeword.py
import pvporcupine
import sounddevice as sd
import struct
import threading
import queue
import time
import speech_recognition as sr

from backend.assistant_core import stop_speaking
from backend.voice_state import set_command

# ===== CONFIG =====
ACCESS_KEY = "qz4GlqArikuPTjRKUZP2MrMYT23yRDzlNoVy+Nz1pJhhbhIWrvzimw=="
WAKEWORD_PATH = r"D:\Downloads\Jarvis_en_windows_v3_0_0.ppn"

wakeword_detected = queue.Queue()
recognizer = sr.Recognizer()
mic = sr.Microphone()


def listen_for_command_async():
    """Handles speech recognition in a separate thread."""
    def _listen():
        try:
            with mic as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.6)
                print("🎤 Listening for your command...")
                audio = recognizer.listen(source, timeout=5, phrase_time_limit=8)

            text = recognizer.recognize_google(audio)
            print(f"🎙 Recognized command: {text}")
            set_command(text)
        except sr.WaitTimeoutError:
            print("⌛ No speech detected after wake word.")
        except sr.UnknownValueError:
            print("❌ Could not understand audio.")
        except Exception as e:
            print(f"[Recognition Error] {e}")

    threading.Thread(target=_listen, daemon=True).start()


def wakeword_listener():
    """Continuously listen for the wake word using Porcupine."""
    try:
        porcupine = pvporcupine.create(
            access_key=ACCESS_KEY,
            keyword_paths=[WAKEWORD_PATH]
        )

        frame_length = porcupine.frame_length
        sample_rate = porcupine.sample_rate

        def audio_callback(indata, frames, time_info, status):
            if status:
                print(f"[Mic Warning] {status}")
            pcm = struct.unpack_from("h" * frame_length, indata)
            result = porcupine.process(pcm)
            if result >= 0:
                print("✅ Wake word detected: Hey Jarvis!")
                stop_speaking()
                wakeword_detected.put(True)
                listen_for_command_async()  # async = no blocking

        with sd.RawInputStream(
            samplerate=sample_rate,
            blocksize=frame_length,
            dtype="int16",
            channels=1,
            callback=audio_callback,
        ):
            print("🎧 Listening for wake word: 'Hey Jarvis' ...")
            while True:
                sd.sleep(100)

    except Exception as e:
        print(f"[Wakeword Error]: {e}")


def start_wakeword_thread():
    t = threading.Thread(target=wakeword_listener, daemon=True)
    t.start()
    return t
