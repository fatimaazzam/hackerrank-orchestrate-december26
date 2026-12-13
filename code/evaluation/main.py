
import argparse
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from code.agent.agent_factory import create_agent
from code.agent.agent_orchestrator import AgentOrchestrator
from code.output.output_builder import OutputBuilder


ROOT_DIR = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT_DIR / "dataset"

REQUEST_FILES = [
    DATASET_DIR / "marketing_requests.csv",
    DATASET_DIR / "sample_marketing_requests.csv",
]

OUTPUT_FILE = ROOT_DIR / "output.csv"


def extract_contribution_terms(request: Dict[str, Any]) -> Dict[str, float]:
    """
    Extract signed contribution per qualifying unit from request.question.

    Terms are applied only when their effective date is on or before
    the request's as_of date.
    """
    question = request.get("question", "")

    if not isinstance(question, str):
        return {}

    if not re.search(r"\bcontribution\b", question, re.IGNORECASE):
        return {}

    effective_match = re.search(
        r"\b(?:effective(?:\s+(?:on|from))?|takes\s+effect(?:\s+on)?)"
        r"\s+(\d{4}-\d{2}-\d{2})",
        question,
        re.IGNORECASE,
    )

    if effective_match:
        effective_date = datetime.strptime(
            effective_match.group(1), "%Y-%m-%d"
        ).date()

        as_of_value = request.get("as_of")

        if not as_of_value:
            return {}

        as_of_date = datetime.strptime(
            str(as_of_value)[:10], "%Y-%m-%d"
        ).date()

        if as_of_date < effective_date:
            return {}

    pattern = re.compile(
        r"\$\s*([0-9]+(?:\.[0-9]+)?)"
        r"\s*(?:per\s+(?:qualifying\s+)?units?\s*)?"
        r"for\s+(ad_[A-Za-z0-9_-]+)",
        re.IGNORECASE,
    )

    contributions = {}

    for match in pattern.finditer(question):
        amount = float(match.group(1))
        ad_id = match.group(2)

        contributions[ad_id] = amount

    return contributions


def load_requests(dataset_file: Path):
    requests = []

    with dataset_file.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            request = dict(row)

            for field in ("budget_usd", "secondary_limit_pct"):
                value = request.get(field)

                if value not in (None, ""):
                    request[field] = float(value)

            for field in ("contribution_per_unit_by_ad",):
                value = request.get(field)

                if isinstance(value, str) and value.strip():
                    request[field] = json.loads(value)

            existing_contributions = request.get(
                "contribution_per_unit_by_ad"
            ) or {}

            extracted_contributions = extract_contribution_terms(
                request
            )

            # Explicit structured input takes precedence.
            merged_contributions = dict(extracted_contributions)
            merged_contributions.update(existing_contributions)

            if merged_contributions:
                request["contribution_per_unit_by_ad"] = (
                    merged_contributions
                )

            requests.append(request)

    return requests


def parse_llm_analysis(response: str) -> Dict[str, Any]:
    """
    Extract structured analysis from the agent response.
    The LLM must never determine budget allocations.
    """
    if not response:
        return {}

    text = response.strip()

    if text.startswith("```"):
        lines = text.splitlines()

        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()

    try:
        data = json.loads(text)

    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")

        if start == -1 or end <= start:
            return {}

        try:
            data = json.loads(text[start:end + 1])

        except json.JSONDecodeError:
            return {}

    if not isinstance(data, dict):
        return {}

    return {
        "creative_recommendations": data.get(
            "creative_recommendations", []
        ),
        "comparisons": data.get("comparisons", []),
        "rationale": data.get("rationale", ""),
    }


def build_agent_prompt(request, result) -> str:
    """
    Give the LLM the deterministic recommendation as authoritative input.
    Ask it only to analyze creative and comparison evidence.
    """
    recommendation = result.get("recommendation", {})

    context = {
        "request": request,
        "deterministic_recommendation": recommendation,
        "evidence": {
            key: value
            for key, value in result.items()
            if key != "recommendation"
        },
    }

    return f"""
Analyze this campaign request using the available evidence tools.

IMPORTANT RULES:
1. The Python recommendation is authoritative.
2. Never change allocations, budget, or unallocated budget.
3. Do not invent performance metrics or evidence.
4. Respect the request's as_of date.
5. Treat pending evidence as pending, not confirmed.
6. Recommend creative changes only when supported by evidence.
7. Report A/B comparisons only when the evidence supports them.
8. If evidence is insufficient, return empty arrays rather than inventing findings.

Return ONLY a valid JSON object with exactly these top-level fields:

{{
  "creative_recommendations": [],
  "comparisons": [],
  "rationale": "Concise evidence-based explanation"
}}

Expected creative recommendation fields:
ad_variant_id, element, proposed_change, reference, reason, source_id.

Expected comparison fields:
status, comparison_id, arms, varied, held_fixed, finding, decision_rule.

For a proposed comparison, use status "proposed" and comparison_id null.
For an existing comparison, use status "analyzed".

Request and deterministic evidence:
{json.dumps(context, ensure_ascii=False, default=str)}
"""


def process_request(
    request,
    orchestrator,
    agent,
    output_builder,
    use_llm=True,
):
    result = orchestrator.process_request(request)

    analysis = {}

    if use_llm:
        try:
            prompt = build_agent_prompt(request, result)
            response = agent.run(prompt)
            analysis = parse_llm_analysis(response)

            if not analysis:
                print(
                    f"Warning: Could not parse LLM analysis for "
                    f"{request.get('case_id')}.",
                    file=sys.stderr,
                )

        except Exception as exc:
            print(
                f"Warning: LLM analysis failed for "
                f"{request.get('case_id')}: {exc}",
                file=sys.stderr,
            )

    row = output_builder.build_row(
        request=request,
        result=result,
        analysis=analysis,
    )

    output_builder.validate_row(row)

    return row


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N requests.",
    )

    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Run deterministic recommendations without LLM analysis.",
    )

    args = parser.parse_args()

    dataset_file = next(
        (path for path in REQUEST_FILES if path.exists()),
        None,
    )

    if dataset_file is None:
        raise FileNotFoundError(
            "Could not find marketing_requests.csv or "
            "sample_marketing_requests.csv in dataset/."
        )

    print(f"Loading requests from: {dataset_file}")

    requests = load_requests(dataset_file)

    if args.limit is not None:
        requests = requests[:args.limit]

    if not requests:
        raise ValueError("No marketing requests found.")

    print(f"Requests to process: {len(requests)}")

    orchestrator = AgentOrchestrator(str(DATASET_DIR))
    output_builder = OutputBuilder()

    agent = None

    if not args.no_llm:
        agent = create_agent(str(DATASET_DIR))

    rows = []

    for index, request in enumerate(requests, start=1):
        case_id = request.get("case_id", f"row_{index}")

        print(
            f"[{index}/{len(requests)}] Processing {case_id}",
            flush=True,
        )

        try:
            row = process_request(
                request=request,
                orchestrator=orchestrator,
                agent=agent,
                output_builder=output_builder,
                use_llm=not args.no_llm,
            )

            rows.append(row)

        except Exception as exc:
            print(
                f"ERROR processing {case_id}: {exc}",
                file=sys.stderr,
            )
            raise

    columns = output_builder.REQUIRED_COLUMNS

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=columns,
            extrasaction="ignore",
        )

        writer.writeheader()
        writer.writerows(rows)

    print()
    print(f"Successfully generated: {OUTPUT_FILE}")
    print(f"Rows written: {len(rows)}")


if __name__ == "__main__":
    main()
