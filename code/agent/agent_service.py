
import json

from code.agent.tool_registry import ToolRegistry
from code.llm.llm_service import LlmService


class AgentService:
    def __init__(
        self,
        llm_service: LlmService,
        tool_registry: ToolRegistry,
        max_iterations: int = 5
    ):
        self.llm_service = llm_service
        self.tool_registry = tool_registry
        self.max_iterations = max_iterations
        self.tool_calls = []

    def run(self, user_input: str) -> str:
        conversation = [
            {
                "role": "user",
                "content": user_input
            }
        ]

        tool_definitions = self.tool_registry.get_tool_definitions()

        for iteration in range(self.max_iterations):

            response = self.llm_service.generate_response(
                instructions=self._get_instructions(),
                input_data=conversation,
                tools=tool_definitions,
                tool_choice="auto"
            )

            tool_calls = [
                item for item in response.output
                if item.type == "function_call"
            ]

            if not tool_calls:
                return response.output_text

            # Preserve the assistant response, including its tool calls.
            conversation.extend([
                item.model_dump(exclude_none=True)
                for item in response.output
            ])

            # Execute every tool requested in this response.
            for tool_call in tool_calls:
                result = self._execute_tool(tool_call)

                conversation.append({
                    "type": "function_call_output",
                    "call_id": tool_call.call_id,
                    "output": json.dumps(
                        result,
                        ensure_ascii=False,
                        default=str
                    )
                })

        raise RuntimeError(
            f"Agent reached the maximum of {self.max_iterations} iterations."
        )

    def pop_tool_calls(self) -> list:
        calls, self.tool_calls = self.tool_calls, []
        return calls

    def _execute_tool(self, tool_call) -> dict:
        self.tool_calls.append(
            {"tool": tool_call.name, "arguments": tool_call.arguments}
        )
        try:
            arguments = json.loads(tool_call.arguments)

            if not isinstance(arguments, dict):
                raise ValueError("Tool arguments must be a JSON object.")

            result = self.tool_registry.execute(
                name=tool_call.name,
                arguments=arguments
            )

            return {
                "success": True,
                "data": result
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc)
            }

    @staticmethod
    def _get_instructions() -> str:
        return """
You are an AI agent responsible for analyzing marketing campaigns.

Use the available tools to retrieve evidence before making recommendations.

Rules:
1. Retrieve relevant campaign evidence before making decisions.
2. Never invent campaign information, metrics, or evidence references.
3. Respect the as_of reporting cutoff.
4. Distinguish confirmed outcomes from pending outcomes.
5. Consider eligible scopes, audiences, channels, and spending limits.
6. Use actual A/B test evidence when discussing comparisons.
7. Recommend creative changes only when supported by evidence.
8. Explain missing or insufficient evidence.
9. Do not invent calculations or override Python-calculated results.
10. Base recommendations on the retrieved evidence.

You may call multiple tools when necessary.
After gathering sufficient evidence, provide a structured final response.
"""
