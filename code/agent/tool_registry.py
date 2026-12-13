
class ToolRegistry:
    def __init__(self):
        self._tools = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: dict,
        handler
    ):
        if name in self._tools:
            raise ValueError(f"Tool '{name}' is already registered.")

        self._tools[name] = {
            "definition": {
                "type": "function",
                "name": name,
                "description": description,
                "parameters": parameters,
                "strict": True
            },
            "handler": handler
        }

    def get_tool_definitions(self) -> list:
        return [
            tool["definition"]
            for tool in self._tools.values()
        ]

    def execute(self, name: str, arguments: dict):
        tool = self._tools.get(name)

        if tool is None:
            raise ValueError(f"Unknown tool: {name}")

        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a dictionary.")

        return tool["handler"](arguments)
