
import os
from dotenv import load_dotenv
from google import genai

# Load API key from .env
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise RuntimeError(
        "GEMINI_API_KEY not found. Check your .env file."
    )

# Initialize Gemini
client = genai.Client(api_key=api_key)

# Test AI response using simulated motor data
prompt = """
You are an embedded motor maintenance assistant.

Analyze this simulated motor telemetry:

Motor ID: Motor-01
Vibration: 3.8 mm/s
Temperature: 46.5 C
Motor State: WARNING

Explain:
1. What does this condition indicate?
2. What could be the possible causes?
3. What should a maintenance engineer check?

Keep the response practical and concise.
"""

try:
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt
    )

    print("\n========== GEMINI AI RESPONSE ==========\n")
    print(response.text)

except Exception as error:
    print("\nGemini API request failed:")
    print(error)
