from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

def get_llm() -> BaseChatModel:
    return init_chat_model(
        model_provider="",
        model="",
        api_key="",
        reasoning_effort="",
        )