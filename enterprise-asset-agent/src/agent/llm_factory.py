import os
from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import AzureChatOpenAI

load_dotenv()

def get_llm(temperature: float = 0.0) -> BaseChatModel:
    """
    Factory returning the configured ChatModel.
    Supports Azure OpenAI (enterprise target) and Gemini (local fallback).
    """
    provider = os.getenv("LLM_PROVIDER", "azure").lower().strip()

    if provider == "azure":
        api_key = os.getenv("AZURE_OPENAI_API_KEY")
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
        api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")

        if not all([api_key, endpoint, deployment]):
            raise ValueError(
                "Missing Azure OpenAI config. Ensure AZURE_OPENAI_API_KEY, "
                "AZURE_OPENAI_ENDPOINT, and AZURE_OPENAI_DEPLOYMENT_NAME are set in .env."
            )

        return AzureChatOpenAI(
            azure_endpoint=endpoint,
            azure_deployment=deployment,
            api_key=api_key,
            api_version=api_version,
            temperature=temperature,
        )

    if provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing in your .env file.")
        model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            temperature=temperature,
        )

    raise ValueError(f"Unsupported LLM_PROVIDER: '{provider}'. Use 'azure' or 'gemini'.")

# if __name__ == "__main__":
#     llm = get_llm()
#     resp = llm.invoke("Reply with 'LLM connected successfully!' if you can read this.")
#     print(resp.content)
