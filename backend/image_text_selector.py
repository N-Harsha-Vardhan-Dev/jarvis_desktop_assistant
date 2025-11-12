import pytesseract
import pyperclip
import cv2

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def extract_text_from_image(image_path):
    img = cv2.imread(image_path)
    text = pytesseract.image_to_string(img)
    text = text.strip()
    if text:
        pyperclip.copy(text)
        print("🧾 Extracted text:\n", text)
        print("✅ Copied to clipboard.")
    else:
        print("❌ No text detected.")
    return text
