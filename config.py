import google.generativeai as genai

# Initialize Gemini API
genai.configure(api_key="AIzaSyCTzYtXhqqI8rTMBKc6eocOSIDClh1Kn8o")

# Choose a model
MODEL = genai.GenerativeModel("gemini-2.5-flash")  # or "gemini-1.5-turbo"
