import pyautogui
import cv2
import pytesseract
import pyperclip
import tkinter as tk
import win32gui
import win32con

# Path to your local Tesseract installation
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def minimize_active_window():
    """Minimize the currently active window (Jarvis GUI)."""
    hwnd = win32gui.GetForegroundWindow()
    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)


def restore_window():
    """Restore the previously active window (Jarvis GUI)."""
    hwnd = win32gui.GetForegroundWindow()
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)


def capture_screen_region():
    """
    Allows the user to draw a rectangle on screen,
    capture that region, extract text, and copy it to clipboard.
    """
    print("🖼 Capture mode started — drag to select region.")

    # Transparent fullscreen overlay
    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-alpha", 0.3)
    root.config(cursor="cross")

    start_x = start_y = end_x = end_y = 0
    rect_id = None

    canvas = tk.Canvas(root, bg="gray", highlightthickness=0)
    canvas.pack(fill="both", expand=True)

    def on_mouse_down(event):
        nonlocal start_x, start_y, rect_id
        start_x, start_y = event.x, event.y
        rect_id = canvas.create_rectangle(start_x, start_y, start_x, start_y, outline="red", width=2)

    def on_mouse_drag(event):
        nonlocal rect_id
        canvas.coords(rect_id, start_x, start_y, event.x, event.y)

    def on_mouse_up(event):
        nonlocal end_x, end_y
        end_x, end_y = event.x, event.y
        root.destroy()

    canvas.bind("<Button-1>", on_mouse_down)
    canvas.bind("<B1-Motion>", on_mouse_drag)
    canvas.bind("<ButtonRelease-1>", on_mouse_up)
    root.mainloop()

    # Validate region
    if start_x == end_x or start_y == end_y:
        print("❌ Invalid region selected.")
        return None

    # Sort coordinates
    x1, x2 = sorted([start_x, end_x])
    y1, y2 = sorted([start_y, end_y])
    width, height = x2 - x1, y2 - y1

    # Capture screenshot
    screenshot = pyautogui.screenshot(region=(x1, y1, width, height))
    save_path = "temp_capture.png"
    screenshot.save(save_path)
    print(f"✅ Captured region saved: {save_path}")

    # OCR extraction
    img = cv2.imread(save_path)
    text = pytesseract.image_to_string(img).strip()

    if text:
        print("\n🧾 Extracted Text:\n", text)
        pyperclip.copy(text)
        print("✅ Copied text to clipboard.")
    else:
        print("❌ No text detected in region.")

    return text
