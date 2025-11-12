import sys
if sys.platform == "win32":
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


import tkinter as tk
from tkinter import filedialog
import threading
import requests
from backend.assistant_core import (
    analyze_image_async, flush_memory_before_exit, listen_async, speak, perform_action_async, stop_speaking,
    extract_text_from_image_async, ask_gemini_async, stop_all
)
from backend.wakeword import start_wakeword_thread, wakeword_detected


API_URL = "http://127.0.0.1:8000"


class JarvisGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("JARVIS — Multi-Modal AI Assistant")
        self.root.geometry("600x400")

        # ===== STATE =====
        self.stop_event = threading.Event()
        self.active_thread = None

        # ===== UI =====
        self.text_box = tk.Text(root, wrap=tk.WORD, height=15,
                                bg="#111", fg="#0f0", insertbackground="#0f0")
        self.text_box.pack(padx=10, pady=10, fill="both", expand=True)

        self.entry = tk.Entry(root, bg="#222", fg="white", insertbackground="white")
        self.entry.pack(padx=10, pady=5, fill="x")

        btn_frame = tk.Frame(root)
        btn_frame.pack(pady=5)

        tk.Button(btn_frame, text="Send", command=self.send_text,
                  bg="#007bff", fg="white").pack(side="left", padx=5)
        tk.Button(btn_frame, text="🎤 Voice", command=self.voice_input,
                  bg="#28a745", fg="white").pack(side="left", padx=5)
        tk.Button(btn_frame, text="🖼 OCR", command=self.run_ocr,
                  bg="#17a2b8", fg="white").pack(side="left", padx=5)
        tk.Button(btn_frame, text="🧠 Analyze Image", command=self.run_image_analysis,
                  bg="#6f42c1", fg="white").pack(side="left", padx=5)

        tk.Button(btn_frame, text="🛑 Stop Current Task", command=self.stop_current_task,
                  bg="#ffc107", fg="black").pack(side="left", padx=5)
        tk.Button(btn_frame, text="⛔ Exit Jarvis", command=self.exit_jarvis,
                  bg="#dc3545", fg="white").pack(side="left", padx=5)

        self.root.protocol("WM_DELETE_WINDOW", self.exit_jarvis)
        
        # ===== Start Wakeword Detection Thread =====
        start_wakeword_thread()
        self.root.after(100, self.check_wakeword)


    # ===== THREAD HANDLER =====
    def set_active_thread(self, target, *args):
        if self.active_thread and self.active_thread.is_alive():
            self.text_box.insert(tk.END, "\n⚠️ Task running. Stop first.\n")
            return
        self.stop_event.clear()
        t = threading.Thread(target=target, args=args, daemon=True)
        self.active_thread = t
        t.start()

    # ===== SEND TEXT =====
    def send_text(self):
        prompt = self.entry.get().strip()
        if not prompt:
            return
        stop_speaking()
        self.entry.delete(0, tk.END)
        self.text_box.insert(tk.END, f"\n🧑 You: {prompt}\n")
        self.set_active_thread(self.fetch_response, prompt)

    def fetch_response(self, prompt):
        try:
            res = requests.post(f"{API_URL}/chat", params={"prompt": prompt}).json()
            if self.stop_event.is_set():
                return
            response = res.get("response", "No response from API.")
            self.text_box.after(0, lambda: self.text_box.insert(tk.END, f"🤖 Jarvis: {response}\n"))
            speak(response)
        except Exception as e:
            self.text_box.after(0, lambda: self.text_box.insert(tk.END, f"❌ Error: {e}\n"))

    # ===== VOICE INPUT =====
    def voice_input(self):
        stop_speaking()
        self.set_active_thread(self._voice_task)

    def _voice_task(self):
        future = listen_async()
        command = future.result()
        if not command or self.stop_event.is_set():
            return
        self.text_box.after(0, lambda: self.text_box.insert(tk.END, f"\n🎤 Voice: {command}\n"))

        action_future = perform_action_async(command)
        action_result = action_future.result()
        if action_result:
            self.text_box.after(0, lambda: self.text_box.insert(tk.END, f"🤖 Jarvis: {action_result}\n"))
            speak(action_result)
        else:
            self.fetch_response(command)

    # ===== OCR =====
    def run_ocr(self):
        file_path = filedialog.askopenfilename(filetypes=[("Image Files", "*.png;*.jpg;*.jpeg")])
        if file_path:
            stop_speaking()
            self.set_active_thread(self._ocr_task, file_path)

    def _ocr_task(self, file_path):
        future = extract_text_from_image_async(file_path)
        extracted = future.result()
        if self.stop_event.is_set():
            return
        self.text_box.after(0, lambda: self.text_box.insert(tk.END, f"📄 OCR Text: {extracted}\n"))
        self.fetch_response(f"Summarize this text:\n{extracted}")

    # ===== CONTROL BUTTONS =====
    def stop_current_task(self):
        stop_speaking(set_stop_flag=True)
        if self.active_thread and self.active_thread.is_alive():
            self.stop_event.set()
            self.text_box.insert(tk.END, "\n🛑 Task stopped.\n")
        else:
            self.text_box.insert(tk.END, "\nℹ️ No task running.\n")

    def exit_jarvis(self):
        flush_memory_before_exit()
        stop_all()
        self.text_box.insert(tk.END, "\n⛔ Exiting Jarvis...\n")
        self.root.after(800, self.root.destroy)

    def check_wakeword(self):
        """Checks if wake word was detected and triggers voice input automatically."""
        try:
            if not wakeword_detected.empty():
                wakeword_detected.get()  # clear the event
                self.text_box.insert(tk.END, "\n🎙 Wake word detected — Listening for your command...\n")
                stop_speaking()
                self.voice_input()  # Trigger your existing voice handler
        except Exception as e:
            self.text_box.insert(tk.END, f"\n[Wakeword Error]: {e}\n")
        finally:
            self.root.after(500, self.check_wakeword)  # keep polling every 0.5s
    # ===== IMAGE ANALYSIS =====
    def run_image_analysis(self):
        file_path = filedialog.askopenfilename(filetypes=[("Image Files", "*.png;*.jpg;*.jpeg")])
        if file_path:
            stop_speaking()
            self.set_active_thread(self._image_analysis_task, file_path)

    def _image_analysis_task(self, file_path):
        user_prompt = self.entry.get().strip() or "Describe this image"
        future = analyze_image_async(file_path, user_prompt)
        result = future.result()

        if self.stop_event.is_set():
            return
        self.text_box.after(0, lambda: self.text_box.insert(tk.END, f"🖼 Image Analysis:\n{result}\n"))
        speak(result)


# ===== MAIN =====
def main():
    root = tk.Tk()
    app = JarvisGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
