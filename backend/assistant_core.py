from urllib import response
import speech_recognition as sr
import pytesseract
import cv2
import os
import webbrowser
from google import generativeai as genai
import pyautogui
import threading
import queue
from concurrent.futures import ThreadPoolExecutor
from config import MODEL
import time
import asyncio
import edge_tts
import tempfile
import playsound
import random
from backend.screen_capture import capture_screen_region, minimize_active_window, restore_window
from backend.vision_model import analyze_image
from backend.image_text_selector import extract_text_from_image
from backend.chat_logger import append_to_log, create_log_file  # ✅ For logging
from backend.memory_manager import MemorySystem  # ✅ New Hybrid Memory System

# ============================================================
# 🔧 INITIALIZATION
# ============================================================
SESSION_LOG_FILE = create_log_file()
memory = MemorySystem()  # Unified memory system (short + long term)

# 🔁 Load saved memory from previous sessions (if exists)
try:
    print("🧠 Loading previous session memory...")
    memory.short_term.load()
    print("✅ Short-term memory loaded.")
except Exception as e:
    print(f"[Memory Load Error - short_term]: {e}")

try:
    # Optional: preload summary of long-term context (for continuity)
    print("🧠 Loading long-term memory summary...")
    _ = memory.long_term.summarize_recent(10)
    print("✅ Long-term memory summary loaded.")
except Exception as e:
    print(f"[Memory Load Error - long_term]: {e}")


conversation_counter = 0
_model_lock = threading.Lock()
# ============================================================
# 💾 AUTO-SAVE MEMORY EVERY 5 MINUTES
# ============================================================
def autosave_memory(interval=300):
    while True:
        try:
            memory.save_session()
            print(f"[AutoSave] Memory saved at {time.strftime('%H:%M:%S')}")
        except Exception as e:
            print(f"[AutoSave Error]: {e}")
        time.sleep(interval)

# Start background auto-save thread
autosave_thread = threading.Thread(target=autosave_memory, daemon=True)
autosave_thread.start()

# ============================================================
# 🧩 SYSTEM CONFIG
# ============================================================
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
_EXECUTOR = ThreadPoolExecutor(max_workers=4)
_OCR_EXECUTOR = ThreadPoolExecutor(max_workers=2)
stop_event = threading.Event()

# ============================================================
# 🔊 TEXT TO SPEECH (Edge-TTS)
# ============================================================
_tts_queue = queue.Queue()
_tts_thread = None
_tts_active = threading.Event()

async def _speak_async(text: str):
    """Use Edge-TTS to synthesize and play speech asynchronously."""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmpfile:
            out_path = tmpfile.name

        communicate = edge_tts.Communicate(
            text, 
            voice="en-US-GuyNeural" , # en-US-AriaNeural
            rate="+5%",
            pitch="-2Hz"
            )
        await communicate.save(out_path)

        if not stop_event.is_set():
            playsound.playsound(out_path, block=True)

        os.remove(out_path)
    except Exception as e:
        print(f"[TTS Error]: {e}")

def _tts_worker():
    """Continuously process queued text using Edge-TTS asynchronously."""
    _tts_active.set()
    while _tts_active.is_set():
        try:
            text = _tts_queue.get(timeout=0.5)
        except queue.Empty:
            continue
        if not text or stop_event.is_set():
            _clear_tts_queue()
            continue
        try:
            asyncio.run(_speak_async(text))
        except Exception as e:
            print(f"[TTS Worker Error]: {e}")
            time.sleep(0.2)
        _tts_queue.task_done()
    _tts_active.clear()

def _ensure_tts_thread():
    global _tts_thread
    if _tts_thread is None or not _tts_thread.is_alive():
        _tts_thread = threading.Thread(target=_tts_worker, daemon=True)
        _tts_thread.start()

def _clear_tts_queue():
    with _tts_queue.mutex:
        _tts_queue.queue.clear()

def speak(text: str):
    """Queue text for speech output using Edge-TTS."""
    if not text.strip():
        return
    _ensure_tts_thread()
    _tts_queue.put(text)

def stop_speaking(set_stop_flag: bool = False):
    """Immediately stop speaking and clear queue."""
    stop_event.set()
    _clear_tts_queue()
    if set_stop_flag:
        global _tts_thread
        _tts_active.clear()
        _tts_thread = None
    stop_event.clear()

# ============================================================
# 🎙️ SPEECH RECOGNITION
# ============================================================
def listen(timeout=5):
    if stop_event.is_set():
        return ""
    r = sr.Recognizer()
    with sr.Microphone() as source:
        r.adjust_for_ambient_noise(source, duration=0.5)
        try:
            audio = r.listen(source, timeout=timeout, phrase_time_limit=10)
        except sr.WaitTimeoutError:
            return ""
    if stop_event.is_set():
        return ""
    try:
        return r.recognize_google(audio).lower()
    except:
        return ""

def listen_async(timeout=5):
    return _EXECUTOR.submit(listen, timeout)

# ============================================================
# 🖼️ OCR
# ============================================================
def extract_text_from_image(path):
    try:
        img = cv2.imread(path)
        if img is None:
            return ""
        h, w = img.shape[:2]
        max_dim = 1200
        if max(h, w) > max_dim:
            scale = max_dim / float(max(h, w))
            img = cv2.resize(img, (int(w*scale), int(h*scale)))
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        th = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                   cv2.THRESH_BINARY, 31, 2)
        rgb = cv2.cvtColor(th, cv2.COLOR_GRAY2RGB)
        config = "--psm 6"
        return pytesseract.image_to_string(rgb, config=config, timeout=15).strip()
    except:
        return ""

def extract_text_from_image_async(path):
    return _OCR_EXECUTOR.submit(extract_text_from_image, path)

def analyze_image_async(path, prompt="Describe this image"):
    return _EXECUTOR.submit(analyze_image, path, prompt)

# ============================================================
# 🧠 LLM WITH HYBRID MEMORY INTEGRATION
# ============================================================
def ask_gemini(prompt):
    """Handles user queries with full memory integration."""
    global conversation_counter
    try:
        # Combine long-term and short-term memory
        context = memory.get_full_context()

        full_prompt = f"""
You are Jarvis — an intelligent, confident AI assistant.
Keep your responses concise, natural, and to the point.
Avoid moral lectures or emotional overreactions.
If the user swears or jokes, stay calm and respond neutrally.
Maintain a professional but friendly tone — like a real digital assistant.
Keep answers under 3 sentences unless explanation is explicitly requested.


{context}

User: {prompt}
Jarvis:
        """

        response = MODEL.generate_content(full_prompt).text.strip()

        # Store in memory (short + long)
        memory.record_exchange(prompt, response)
        memory.save_session()

        # Log conversation
        append_to_log(prompt, response, log_file=SESSION_LOG_FILE)

        # Periodically summarize
        conversation_counter += 1
        if conversation_counter % 20 == 0:
            summary_prompt = f"Summarize this for long-term storage:\n{context}"
            summary = MODEL.generate_content(summary_prompt).text.strip()
            memory.long_term.add(f"🧩 Summary: {summary}")

        return response
    except Exception as e:
        return f"Error: {e}"

def ask_gemini_async(prompt):
    return _EXECUTOR.submit(ask_gemini, prompt)


# =====================================================
# 🧩 1. MAIN ROUTE — DECISION COORDINATOR
# =====================================================
def process_user_input(user_text: str):
    """
    Decides whether to execute a system action or query the LLM.
    Returns the assistant's text response.
    """
    try:
        # Try performing a known desktop/system action
        action_response = perform_action(user_text)

        if action_response and action_response != "Command not recognized.":
            # ✅ It was a recognized command
            memory.short_term.add(user_text, action_response)
            memory.long_term.add(f"User: {user_text}\nAssistant: {action_response}")
            append_to_log(user_text, action_response, log_file=SESSION_LOG_FILE)
            return action_response

        # 🧠 Otherwise, fall back to AI reasoning
        ai_response = ask_gemini(user_text)
        return ai_response

    except Exception as e:
        return f"[Error in process_user_input]: {e}"


def stream_gemini(prompt: str):
    model = genai.GenerativeModel("gemini-1.5-pro")
    stream = model.generate_content(prompt, stream=True)
    for chunk in stream:
        if chunk.candidates:
            yield chunk.candidates[0].content.parts[0].text
    
# ============================================================
# 💾 FLUSH MEMORY BEFORE EXIT
# ============================================================
def flush_memory_before_exit():
    """Summarize and store current context before shutdown."""
    try:
        context = memory.short_term.get_context()
        if not context.strip():
            return
        prompt = f"""
Summarize the following user session before shutdown.
Focus on main discussions, topics, and tasks done.

Conversation:
{context}
        """
        summary = MODEL.generate_content(prompt).text.strip()
        memory.long_term.add(f"🧠 [Session End Summary]: {summary}")
        memory.save_session()
        print("\n💾 Memory summarized and saved before shutdown.\n")
    except Exception as e:
        print(f"[Exit Memory Save Error]: {e}")

# ============================================================
# 🖥️ DESKTOP ACTIONS
# ============================================================
def perform_action(command):
    if stop_event.is_set():
        return "Stopped"
    command = command.lower()
    result_text = None

    if "open youtube" in command:
        webbrowser.open("https://youtube.com")
        result_text = "Opening YouTube"

    elif "open vs code" in command:
        os.system("code")
        result_text = "Opening VS Code"

    elif "open spotify" in command:
        os.system("start spotify")
        result_text = "Opening Spotify"

    elif "screenshot" in command:
        pyautogui.screenshot("screenshot.png")
        result_text = "Screenshot saved"

    elif "open google" in command:
        webbrowser.open("https://google.com")
        result_text = "Opening Google"

    elif "capture" in command or "take a capture" in command or "screenshot text" in command:
        try:
            speak("Sure, please select the area you want to capture.")
            time.sleep(1)
            minimize_active_window()
            text = capture_screen_region()
            restore_window()
            if text:
                speak("Captured successfully, copied to clipboard.")
                result_text = f"I've captured and copied the text: {text[:150]}"
            else:
                result_text = "I couldn't detect any text in that region."
        except Exception as e:
            result_text = f"Error during capture: {e}"

    elif "sleep" in command or "shut down" in command:
        flush_memory_before_exit()
        farewell = random.choice([
            "That's so weird, thank you sir.",
            "Going to sleep now, sir.",
            "Good night, sir. See you soon.",
            "Powering down, thank you sir."
        ])
        speak(farewell)
        time.sleep(5)
        os._exit(0)

    # Save memory + log
    if result_text:
        memory.short_term.add(command, result_text)
        memory.long_term.add(f"User: {command}\nAssistant: {result_text}")
        append_to_log(command, result_text, log_file=SESSION_LOG_FILE)

    return result_text or "Command not recognized."

def perform_action_async(command):
    return _EXECUTOR.submit(perform_action, command)

# ============================================================
# 🛑 GLOBAL STOP
# ============================================================
def stop_all():
    stop_event.set()
    stop_speaking()
    time.sleep(0.1)
    stop_event.clear()
