# backend/api.py
import asyncio
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse
import threading
import time
import os
from backend.assistant_core import process_user_input
# Import your project-specific modules (must exist in backend/)
# assistant_core should provide ask_gemini(), extract_text_from_image(), flush_memory_before_exit(), etc.
try:
    from backend.assistant_core import ask_gemini, extract_text_from_image, flush_memory_before_exit
except Exception:
    # Graceful fallback: keep API stable even if assistant_core isn't ready
    def ask_gemini(prompt):
        return "Assistant not configured."

    def extract_text_from_image(path):
        return ""

    def flush_memory_before_exit():
        pass

# Memory manager (must include ChatLogManager or similar)
try:
    from backend.memory_manager import ChatLogManager, get_context, add_to_memory as short_add, clear_memory, load_memory_from_file, save_memory_to_file
except Exception:
    # Simple fallback implementations to avoid import breaks during integration
    class ChatLogManager:
        def __init__(self, persist_dir="jarvis_logs"):
            self.index = {}
        def list_chat_logs(self): return []
        def log_conversation(self, full_text): return None
        def delete_chat_log(self, uid): return False
        def get_chat_log(self, uid): return None

    def get_context(): return ""
    def short_add(a,b): pass
    def clear_memory(): pass
    def load_memory_from_file(): pass
    def save_memory_to_file(): pass

from backend import voice_state  # thread-safe voice state

app = FastAPI(title="JARVIS Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_logs = ChatLogManager()

@app.on_event("startup")
def startup_event():
    try:
        load_memory_from_file()
    except Exception:
        pass

@app.get("/")
def root():
    return {"status": "ok", "message": "JARVIS backend running."}

# ---- Chat endpoint ----
@app.post("/chat")
async def chat(prompt: str):
    try:
        # include short-term context if you wish
        ctx = ""
        try:
            ctx = get_context()
        except Exception:
            ctx = ""
        full_prompt = f"Context:\n{ctx}\n\nUser: {prompt}\nAssistant:"
        response = process_user_input(full_prompt)
        try:
            short_add(prompt, response)
        except Exception:
            pass
        return {"response": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/chat_stream")
async def chat_stream(prompt: str):
    from backend.assistant_core import stream_gemini
    from backend.voice_streamer import stream_tts

    async def event_generator():
        loop = asyncio.get_event_loop()
        queue = asyncio.Queue()

        # Background TTS runner
        async def tts_runner():
            while True:
                chunk = await queue.get()
                if chunk is None:
                    break
                asyncio.create_task(edge_tts.Communicate(chunk, voice="en-US-GuyNeural").stream())

        asyncio.create_task(tts_runner())

        try:
            for chunk in stream_gemini(prompt):
                # Send partial chunk to TTS queue
                await queue.put(chunk)
                # Send text to UI
                yield {"event": "message", "data": chunk}
                await asyncio.sleep(0.05)

        finally:
            await queue.put(None)  # stop TTS

    return EventSourceResponse(event_generator())


# ---- OCR endpoint (file upload) ----
@app.post("/ocr")
async def ocr(file: UploadFile = File(...)):
    try:
        tmp_path = "temp_ocr_input.png"
        contents = await file.read()
        with open(tmp_path, "wb") as f:
            f.write(contents)
        text = extract_text_from_image(tmp_path)
        return {"extracted_text": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Summarize endpoint ----
@app.post("/summarize")
async def summarize(prompt: str):
    try:
        response = process_user_input(f"Summarize the following text:\n{prompt}")
        return {"summary": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Voice status endpoints: poll and clear ----
@app.get("/voice_status")
def voice_status():
    try:
        data = voice_state.pop_command()
        return data  # {"command": str or None, "ts": float or None}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Chat logs endpoints ----
@app.get("/chat_logs")
def chat_logs():
    try:
        logs = _logs.list_chat_logs()
        # Return list of dicts: {uid, title, ts}
        return {"logs": logs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/chat_log")
def get_chat_log(uid: str):
    try:
        text = _logs.get_chat_log(uid)
        if text is None:
            raise HTTPException(status_code=404, detail="Not found")
        return {"text": text}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/chat_log")
def delete_chat_log(uid: str):
    try:
        ok = _logs.delete_chat_log(uid)
        if not ok:
            raise HTTPException(status_code=404, detail="Not found or delete failed")
        return {"deleted": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Log current short-term session to long-term chat log ----
@app.post("/log_current_session")
def log_current_session():
    try:
        ctx = get_context()
        if not ctx or not ctx.strip():
            return {"saved": False, "reason": "No context"}
        title = _logs.log_conversation(ctx)
        clear_memory()
        return {"saved": True, "title": title}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Flush short-term memory ----
@app.post("/flush_memory")
def flush_memory():
    try:
        clear_memory()
        return {"flushed": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Optional capture endpoint (runs screen_capture.capture_screen_region and returns extracted text) ----
@app.post("/capture")
def capture_endpoint():
    try:
        # try to import screen_capture from backend
        from backend.screen_capture import capture_screen_region
    except Exception:
        # If screen_capture not available, return error
        raise HTTPException(status_code=404, detail="capture function not available")

    try:
        text = capture_screen_region()  # note: this may open overlay and block until done
        return {"text": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Shutdown endpoint ----
@app.post("/shutdown")
def shutdown():
    def _do_shutdown():
        try:
            save_memory_to_file()
        except Exception:
            pass
        time.sleep(0.5)
        os._exit(0)
    threading.Thread(target=_do_shutdown, daemon=True).start()
    return {"shutting_down": True}

@app.post("/clear_memory")
def clear_memory_route():
    try:
        from backend.assistant_core import memory
        memory.clear_all()
        return {"cleared": True, "message": "All memories wiped successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
