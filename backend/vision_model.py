# vision_module.py
import io
import base64
from PIL import Image
from config import MODEL

def analyze_image(image_path: str, prompt: str = "Describe this image"):
    """
    Analyze an image with optional text prompt using the Gemini Vision model.
    Example: analyze_image('screenshot.png', 'extract all visible links')
    """
    try:
        img = Image.open(image_path)
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes = img_bytes.getvalue()
        b64_img = base64.b64encode(img_bytes).decode('utf-8')

        full_prompt = f"""
You are Jarvis, an AI assistant with vision capabilities.
User asked: "{prompt}"

Look at the image and respond precisely.
Return clean text output, no markdown or base64.
        """

        response = MODEL.generate_content(
            [{"role": "user", "parts": [full_prompt, {"mime_type": "image/png", "data": b64_img}]}]
        )

        return response.text.strip()

    except Exception as e:
        return f"[Vision Error]: {e}"
