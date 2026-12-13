
import argparse
import csv
import json
import os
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
9. If the question asks for creative advice, an edit or a brief, give at least
   one creative recommendation grounded in the retrieved ad copy or metrics.
10. If the question asks for a test or comparison, report the completed one or
    propose one: arms, what changes, what stays fixed, and the decision rule.
11. For priced tests, total both arms and one-time fees, compare that with the
    unallocated budget, and check delivery plus reporting time against any date.
12. Do not describe image or video details you have not actually been shown.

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
    traces=None,
    llm_failures=None,
):
    result = orchestrator.process_request(request)

    analysis = {}

    if use_llm:
        try:
            prompt = build_agent_prompt(request, result)
            response = agent.run(prompt)
            analysis = parse_llm_analysis(response)

            if not analysis:
                if llm_failures is not None:
                    llm_failures.append(request.get("case_id"))
                print(
                    f"Warning: Could not parse LLM analysis for "
                    f"{request.get('case_id')}.",
                    file=sys.stderr,
                )

        except Exception as exc:
            if llm_failures is not None:
                llm_failures.append(request.get("case_id"))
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

    if traces is not None:
        traces.append({
            "case_id": request.get("case_id"),
            "eligible_scopes": [s["scope_id"] for s in result["eligible_scopes"]],
            "evidence_ids": [e["source_id"] for e in json.loads(row["evidence_refs_json"])],
            "tool_calls": agent.pop_tool_calls() if use_llm else [],
            "llm_analysis_ok": bool(analysis) if use_llm else None,
            "allocations": json.loads(row["allocations_json"]),
        })

    return row


def write_traces(traces):
    path = Path(__file__).with_name("agent_traces.jsonl")
    with path.open("w", encoding="utf-8") as file:
        for trace in traces:
            file.write(json.dumps(trace, default=str) + "\n")


def write_usage_report(llm, request_count, failures):
    # USD per million tokens. Check these against current provider pricing.
    price_in = float(os.getenv("PRICE_INPUT_PER_M", "0.40"))
    price_out = float(os.getenv("PRICE_OUTPUT_PER_M", "1.60"))
    total = llm.input_tokens + llm.output_tokens
    cost = (llm.input_tokens * price_in + llm.output_tokens * price_out) / 1e6

    Path(__file__).with_name("usage_report.md").write_text(f"""# Token usage and cost (final full run)

| Item | Value |
|---|---|
| Provider | OpenAI |
| Model | {llm.model} |
| Requests | {request_count} |
| Model calls | {llm.calls} |
| Input tokens | {llm.input_tokens} |
| Output tokens | {llm.output_tokens} |
| Total tokens | {total} |
| Average tokens per request | {total / request_count:.1f} |
| Estimated total cost (USD) | {cost:.4f} |
| Estimated cost per request (USD) | {cost / request_count:.6f} |
| Cases without usable LLM analysis | {len(failures)} |

Prices assumed: ${price_in} input and ${price_out} output per million tokens.
""", encoding="utf-8")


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
    traces = []
    llm_failures = []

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
                traces=traces,
                llm_failures=llm_failures,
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
            lineterminator="\n",
        )

        writer.writeheader()
        writer.writerows(rows)

    write_traces(traces)

    if not args.no_llm and args.limit is None:
        write_usage_report(agent.llm_service, len(requests), llm_failures)

    if llm_failures:
        print(f"LLM analysis failed for {len(llm_failures)} cases: {llm_failures}")

    print()
    print(f"Successfully generated: {OUTPUT_FILE}")
    print(f"Rows written: {len(rows)}")


if __name__ == "__main__":
    main()
