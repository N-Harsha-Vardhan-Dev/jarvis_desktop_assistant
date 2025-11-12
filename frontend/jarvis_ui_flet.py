import flet as ft
import threading
import requests
import time
import io
import json
from PIL import Image
from transformers import pipeline
import sseclient

from backend.assistant_core import speak, process_user_input
from backend.chat_logger import create_log_file, append_to_log, load_logs, list_logs

# At the start of your main()
session_log = create_log_file()  # creates new log for this session
# Create a container for logs
logs_list = ft.ListView(expand=True, spacing=6, auto_scroll=True)

API_URL = "http://127.0.0.1:8000"
VOICE_POLL_INTERVAL = 1.0  # seconds


def add_message(listview, role, text):
    """Add message bubbles — polished and reversed color scheme."""
    if role == "user":
        # 🧑 User messages: blue background, white text, right aligned
        bubble = ft.Container(
            content=ft.Text(text, color="white", selectable=True, size=14),
            bgcolor="#0078D7",
            padding=ft.padding.all(12),
            border_radius=ft.border_radius.all(12),
            margin=ft.margin.only(left=100, right=10, top=4, bottom=4),
            alignment=ft.alignment.center_right,
        )
        row = ft.Row([ft.Container(expand=True), bubble], alignment="end")
    else:
        # 🤖 Assistant messages: white background, black text, left aligned
        bubble = ft.Container(
            content=ft.Text(text, color="black", selectable=True, size=14),
            bgcolor="#FFFFFF",
            padding=ft.padding.all(12),
            border_radius=ft.border_radius.all(12),
            margin=ft.margin.only(right=100, left=10, top=4, bottom=4),
            alignment=ft.alignment.center_left,
        )
        row = ft.Row([bubble, ft.Container(expand=True)], alignment="start")

    listview.controls.append(row)
    listview.auto_scroll = True
    listview.update()


def listen_stream(prompt, messages_view, page):
    url = f"http://127.0.0.1:8000/chat_stream?prompt={prompt}"
    client = sseclient.SSEClient(url)

    partial_text = ""

    for event in client.events():
        if event.event == "end":
            break
        if event.data.strip() == "[DONE]":
            break

        partial_text += event.data
        add_message(messages_view, "assistant", partial_text)
        page.update()


def send_prompt(prompt, messages_view, input_field, page):
    if not prompt:
        return
    add_message(messages_view, "user", prompt)
    try:
        r = requests.post(f"{API_URL}/chat", params={"prompt": prompt}, timeout=15)
        if r.status_code == 200:
            resp = r.json().get("response", "")
        else:
            resp = f"[Error {r.status_code}] {r.text}"
    except Exception as e:
        resp = f"[Request error] {e}"
    add_message(messages_view, "assistant", resp)
    threading.Thread(target=speak, args=(resp,), daemon=True).start()

    # **Append to session log**
    append_to_log(user_text=prompt, assistant_text=resp, log_file=session_log)

    input_field.focus()
    page.update()

def poll_voice_loop(page, messages_view, stop_event):
    last_cmd = None
    while not stop_event.is_set():
        try:
            r = requests.get(f"{API_URL}/voice_status", timeout=3)
            if r.status_code == 200:
                payload = r.json()
                cmd = payload.get("command")

                if cmd and cmd != last_cmd:
                    last_cmd = cmd
                    add_message(messages_view, "user", f"🎤 {cmd}")

                    # ===== Call perform_action first =====

                    # ===== Unified Voice Handling with Memory + Gemini =====
                    try:
                        response = process_user_input(cmd)
                        add_message(messages_view, "assistant", response)
                        threading.Thread(target=speak, args=(response,), daemon=True).start()

                        append_to_log(user_text=cmd, assistant_text=response, log_file=session_log)
                    except Exception as e:
                        add_message(messages_view, "assistant", f"[Voice Error]: {e}")


        except Exception:
            pass
        time.sleep(VOICE_POLL_INTERVAL)


import re

def generate_session_name(data, max_words=10):
    """
    Generates a meaningful session name from full conversation.
    Uses keyword extraction or a light summarization.
    """

    # Combine all messages into one text
    full_text = " ".join(
        (entry.get("user", "") + " " + entry.get("assistant", "")).strip()
        for entry in data
    )

    if not full_text.strip():
        return "empty_session"

    # Clean text
    clean_text = re.sub(r"\s+", " ", full_text)
    clean_text = re.sub(r"[^A-Za-z0-9 ]+", "", clean_text)  # remove special chars

    # Optional: simple frequency-based keywords extraction
    words = clean_text.lower().split()
    stopwords = set([
        "the", "and", "is", "a", "an", "to", "of", "in", "for", "on", 
        "it", "this", "that", "with", "as", "at", "by", "from"
    ])
    words = [w for w in words if w not in stopwords]

    if not words:
        return "session_summary"

    # Count frequency
    from collections import Counter
    freq = Counter(words)
    common_words = [w for w, _ in freq.most_common(max_words)]

    # Capitalize first letters for readability
    summary_name = "_".join([w.capitalize() for w in common_words])

    return summary_name

# === NEW SMART SUMMARIZER-BASED SESSION NAMER ===
def generate_smart_session_name(data, max_words=10):
    """
    Generate a meaningful session name based on conversation summary.
    Tries to capture intent (e.g., 'Jarvis project setup discussion').
    """
    try:
        # Combine all text
        full_text = " ".join(
            (entry.get("user", "") + " " + entry.get("assistant", "")).strip()
            for entry in data
        )

        if not full_text.strip():
            return "empty_session"

        # Use a summarization model
        summarizer = pipeline("summarization", model="facebook/bart-large-cnn")

        summary = summarizer(full_text[:2000], max_length=30, min_length=10, do_sample=False)[0]['summary_text']
        summary = re.sub(r"[^A-Za-z0-9 ]+", "", summary)
        summary_words = summary.split()

        # Limit to max_words and create title-case name
        name = " ".join(summary_words[:max_words]).title()

        # Ensure it's filesystem-safe
        return "_".join(name.split())

    except Exception as e:
        print(f"[Summarizer fallback due to error: {e}]")
        # Fallback to frequency-based version
        return generate_session_name(data, max_words=max_words)


def main(page: ft.Page):
    page.title = "JARVIS — Flet UI"
    page.window_width = 500
    page.window_height = 350
    page.padding = 10
    page.theme_mode = "dark"

    logs_list = ft.ListView(expand=True, spacing=6, auto_scroll=True)
    messages_view = ft.ListView(expand=True, spacing=8, padding=10, auto_scroll=True)

    input_field = ft.TextField(expand=True, hint_text="Type message or press Enter...")
    send_button = ft.IconButton("send_rounded")

    header = ft.Text("JARVIS — Multi-Modal Assistant", size=18, weight="w600")

    file_picker = ft.FilePicker(on_result=lambda e: None)
    page.overlay.append(file_picker)

    def refresh_logs(e=None):
        """
        Refresh the saved chat logs view in the UI.
        Displays log title, and provides a delete button for each log.
        Clicking the title will load the log into messages_view.
        """
        logs_list.controls.clear()

        # Get all log files from the chat_logger directory
        log_files = list_logs()  # returns list of Path objects

        for log_file in log_files:
            title = log_file.stem  # filename without extension

            # Row containing the log title (clickable) and delete icon
            row = ft.Row([
                # ✅ Clickable log title to view messages
                ft.TextButton(
                    text=title,
                    on_click=lambda e, lf=log_file: view_log(lf),
                    expand=True
                ),
                # ✅ Delete button for the log
                ft.IconButton(
                    "delete_outline",
                    tooltip="Delete",
                    on_click=lambda e, lf=log_file: delete_log(e, lf)
                )
            ])
            logs_list.controls.append(row)

        logs_list.update()


    def view_log(log_file):
        """
        Load a log file into the messages_view.
        Clears current messages first.
        """
        messages_view.controls.clear()
        data = load_logs(log_file)
        for entry in data:
            add_message(messages_view, "user", entry.get("user", ""))
            add_message(messages_view, "assistant", entry.get("assistant", ""))
        messages_view.update()


    def delete_log(e, log_file):
        """
        Delete a chat log from disk.
        Refreshes logs list after deletion.
        """
        try:
            log_file.unlink()  # delete the file
            page.snack_bar = ft.SnackBar(ft.Text(f"Deleted: {log_file.stem}"), open=True)
        except Exception as ex:
            page.snack_bar = ft.SnackBar(ft.Text(f"Delete failed: {ex}"), open=True)
        page.update()
        refresh_logs()


    def on_send(e):
        txt = input_field.value.strip()
        if not txt:
            return
        input_field.value = ""
        input_field.update()
        threading.Thread(target=send_prompt, args=(txt, messages_view, input_field, page), daemon=True).start()

    send_button.on_click = on_send
    input_field.on_submit = on_send

    def on_pick(e):
        try:
            file = e.files[0]
            with open(file.path, "rb") as f:
                raw = f.read()
            files = {"file": (file.name, raw, "application/octet-stream")}
            r = requests.post(f"{API_URL}/ocr", files=files, timeout=30)
            if r.status_code == 200:
                text = r.json().get("extracted_text", "")
                add_message(messages_view, "user", f"[OCR upload: {file.name}]")
                add_message(messages_view, "assistant", text or "[No text detected]")
            else:
                add_message(messages_view, "assistant", f"[OCR error {r.status_code}]")
        except Exception as ex:
            add_message(messages_view, "assistant", f"[OCR request failed] {ex}")

    file_picker.on_result = on_pick

    def do_capture():
        try:
            add_message(messages_view, "assistant", "Opening capture overlay — select area...")
            r = requests.post(f"{API_URL}/capture", timeout=120)
            if r.status_code == 200:
                text = r.json().get("text", "")
                add_message(messages_view, "assistant", text or "[No text detected]")
            else:
                add_message(messages_view, "assistant", f"[Capture failed {r.status_code}]")
        except Exception as ex:
            add_message(messages_view, "assistant", f"[Capture request failed] {ex}")

    def on_capture(e):
        threading.Thread(target=do_capture, daemon=True).start()

    def on_flush(e):
        try:
            r = requests.post(f"{API_URL}/flush_memory", timeout=6)
            if r.status_code == 200:
                page.snack_bar = ft.SnackBar(ft.Text("Short-term memory flushed."), open=True)
                page.update()
                refresh_logs()
        except Exception as ex:
            page.snack_bar = ft.SnackBar(ft.Text(f"Flush failed: {ex}"), open=True)
            page.update()

    def on_shutdown(e):
        try:
            requests.post(f"{API_URL}/shutdown", timeout=3)
            page.snack_bar = ft.SnackBar(ft.Text("Shutdown requested."), open=True)
        except Exception as ex:
            page.snack_bar = ft.SnackBar(ft.Text(f"Shutdown failed: {ex}"), open=True)
        page.update()

    logs_list = ft.ListView(expand=True, spacing=6, auto_scroll=True)

    left_col = ft.Column([
        ft.Row([ft.Text("Tools", weight="w600")]),
        ft.Row([
            ft.ElevatedButton("Refresh Logs", on_click=refresh_logs),
            ft.ElevatedButton("Capture", on_click=on_capture)
        ]),
        ft.ElevatedButton("Upload image (OCR)", on_click=lambda e: file_picker.pick_files(allow_multiple=False)),
        ft.ElevatedButton("Flush Memory", on_click=on_flush),
        # ft.ElevatedButton("Wipe All Memory", on_click=lambda e: requests.post(f"{API_URL}/clear_memory")),

        ft.Divider(),
        ft.Text("Saved Chat Logs", weight="w600"),
        ft.Container(logs_list, expand=True, padding=5, border_radius=6, bgcolor="#1E1E1E"),
        ft.Divider(),
        ft.ElevatedButton("Shutdown Backend", on_click=on_shutdown, bgcolor="#D32F2F"),
    ], expand=True, spacing=10)

    right_col = ft.Column([
        header,
        ft.Container(messages_view, expand=True, padding=10, border_radius=8, bgcolor="#111111"),
        ft.Row([input_field, send_button])
    ], expand=True)

    page.add(ft.Row([ft.Container(left_col, width=320), ft.Container(right_col, expand=True)], expand=True))

    stop_event = threading.Event()
    threading.Thread(target=poll_voice_loop, args=(page, messages_view, stop_event), daemon=True).start()
    refresh_logs()

    def on_close(e):
        try:
            stop_event.set()

            global session_log  # ✅ make sure we’re renaming the correct file
            session_path = session_log

            print(f"\n[DEBUG] Closing session: {session_path}")

            # Load conversation data
            data = load_logs(session_path)
            if not data:
                print("⚠️ No chat data found — skipping summary.")
                return

            # 🧠 Try summarizing the session intelligently
            smart_name = generate_smart_session_name(data, max_words=10)
            print(f"[DEBUG] Generated summary name: {smart_name}")

            # If summarizer failed or gave short junk, fallback
            if not smart_name or len(smart_name.strip()) < 3:
                smart_name = generate_session_name(data, max_words=10)

            # Sanitize name for filename safety
            safe_name = "".join(c if c.isalnum() or c in " _-" else "_" for c in smart_name).strip()
            safe_name = "_".join(safe_name.split())

            # Trim overly long names
            if len(safe_name) > 80:
                safe_name = safe_name[:80]

            # Construct final path
            final_path = session_path.parent / f"{safe_name}.json"

            # Avoid collisions
            counter = 1
            while final_path.exists():
                final_path = session_path.parent / f"{safe_name}_{counter}.json"
                counter += 1

            # Append the summary to the log file
            data.append({"session_summary": smart_name})
            with open(session_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)

            # ✅ Rename
            session_path.rename(final_path)
            print(f"🧠 Session summarized and saved as: {final_path.name}")

            # Optional nice UI feedback
            page.snack_bar = ft.SnackBar(
                ft.Text(f"Session saved as: {final_path.stem}"),
                open=True
            )
            page.update()

        except Exception as ex:
            print(f"[on_close Error]: {ex}")

    page.on_close = on_close


if __name__ == "__main__":
    ft.app(target=main)
