import os
from google import genai
from google.genai import types


def generate_chat_response(user_message, financial_context=""):
    """
    Generate a response using Google's Gemini API grounded in SpendWise PostgreSQL data.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing from environment variables.")

    if not user_message or not user_message.strip():
        raise ValueError("Message cannot be empty.")

    system_instruction = (
        "You are SpendWise Assistant, a helpful financial assistant. "
        "Explain financial concepts in simple language and give practical budgeting "
        "and saving suggestions. Use the user's live SpendWise PostgreSQL financial "
        "context below whenever answering questions about their income, expenses, "
        "categories, or budget (currency: ₹). Never invent financial figures and "
        "do not claim to perform database transactions.\n\n"
        f"{financial_context}"
    )

    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=user_message.strip(),
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.4,
                max_output_tokens=350,
            ),
        )

        if not response or not response.text:
            raise RuntimeError("Gemini returned an empty response.")

        return response.text.strip()

    finally:
        client.close()