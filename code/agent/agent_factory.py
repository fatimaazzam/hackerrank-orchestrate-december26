
from code.agent.agent_service import AgentService
from code.agent.tool_registry import ToolRegistry
from code.llm.llm_service import LlmService
from code.tools.register_tools import register_campaign_tools


def create_agent(dataset_path: str) -> AgentService:
    llm_service = LlmService()

    tool_registry = ToolRegistry()

    register_campaign_tools(
        registry=tool_registry,
        dataset_path=dataset_path
    )

    return AgentService(
        llm_service=llm_service,
        tool_registry=tool_registry
    )
