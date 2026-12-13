
from code.agent.tool_registry import ToolRegistry
from code.analysis.performance_analyzer import PerformanceAnalyzer
from code.data.data_repository import DataRepository

from code.tools.campaign_tool import CampaignTool
from code.tools.performance_tool import PerformanceTool
from code.tools.creative_tool import CreativeTool
from code.tools.comparison_tool import ComparisonTool


def register_campaign_tools(
    registry: ToolRegistry,
    dataset_path: str
):
    repository = DataRepository(dataset_path)
    analyzer = PerformanceAnalyzer()

    campaign_tool = CampaignTool(repository, dataset_path)
    performance_tool = PerformanceTool(repository, analyzer)
    creative_tool = CreativeTool(repository)
    comparison_tool = ComparisonTool(repository)

    request_parameters = {
        "type": "object",
        "properties": {
            "case_id": {"type": "string"},
            "campaign_id": {"type": "string"},
            "as_of": {"type": "string"}
        },
        "required": ["case_id", "campaign_id", "as_of"],
        "additionalProperties": False
    }

    performance_parameters = {
        "type": "object",
        "properties": {
            "case_id": {"type": "string"},
            "campaign_id": {"type": "string"},
            "as_of": {"type": "string"},
            "success_event": {"type": "string"},
            "secondary_metric": {"type": "string"}
        },
        "required": [
            "case_id",
            "campaign_id",
            "as_of",
            "success_event",
            "secondary_metric"
        ],
        "additionalProperties": False
    }

    registry.register(
        name="get_campaign_context",
        description=(
            "Retrieve the campaign brief, eligible scopes, and campaign ads."
        ),
        parameters=request_parameters,
        handler=campaign_tool.execute
    )

    registry.register(
        name="get_performance_evidence",
        description=(
            "Retrieve campaign deliveries, outcomes, secondary metrics, "
            "calculated performance metrics, and ad spending limits."
        ),
        parameters=performance_parameters,
        handler=performance_tool.execute
    )

    registry.register(
        name="get_creative_evidence",
        description=(
            "Retrieve ad copy, calls to action, media paths, delivery data, "
            "and video segment metrics."
        ),
        parameters=request_parameters,
        handler=creative_tool.execute
    )

    registry.register(
        name="get_ab_test_evidence",
        description=(
            "Retrieve completed A/B test comparisons and their test arms."
        ),
        parameters=request_parameters,
        handler=comparison_tool.execute
    )

    return repository
