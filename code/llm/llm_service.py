
import os
from typing import Optional

from dotenv import load_dotenv
from openai import OpenAI


class LlmService:
    def __init__(self):
        load_dotenv()

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not configured.")

        self.model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        self.client = OpenAI(api_key=api_key)

    def generate_response(
        self,
        instructions: str,
        input_data,
        tools: Optional[list] = None,
        tool_choice: str = "auto"
    ):
        return self.client.responses.create(
            model=self.model,
            instructions=instructions,
            input=input_data,
            tools=tools or [],
            tool_choice=tool_choice
        )
