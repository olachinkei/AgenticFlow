"""Agentic Flow + Weave example with tools and a single question."""

from __future__ import annotations

import asyncio
from pathlib import Path

import agentic_flow as af
from agents import SQLiteSession, function_tool
from dotenv import load_dotenv
import weave
from agentic_flow.observability import WeaveConfig, enable_weave

EXAMPLE_QUESTION = "What's the price and stock for Widget A?"


@function_tool
def price_lookup(product: str) -> str:
    return f"{product}: 120 USD"


@function_tool
def inventory_lookup(product: str) -> str:
    return f"{product}: in stock (42)"


@function_tool
def shipping_eta(region: str) -> str:
    return f"{region}: 2 business days"


planner = af.Agent(name="planner", instructions="Classify as TOOL or DIRECT.", model="gpt-5.2")
researcher = af.Agent(
    name="researcher",
    instructions=(
        "Use tools for price/inventory/shipping questions before drafting your answer. "
        "Prefer factual summaries."
    ),
    model="gpt-5.2",
    tools=[price_lookup, inventory_lookup, shipping_eta],
)
responder = af.Agent(
    name="responder",
    instructions="Answer clearly in bullet points.",
    model="gpt-5.2",
)


def setup_weave() -> None:
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")
    load_dotenv(root / "sample" / ".env.local")
    enable_weave(WeaveConfig.from_env())


async def my_flow(user_message: str) -> str:
    async with af.phase("Triage"):
        route = await planner(user_message).silent().stream()
    async with af.phase("Research"):
        prompt = user_message if "TOOL" in route.upper() else f"{user_message}\nUse internal knowledge."
        research = await researcher(prompt).stream()
    async with af.phase("Final Response", persist=True):
        final_prompt = f"User question: {user_message}\n\nResearch:\n{research}"
        return await responder(final_prompt).stream()


@weave.op(name="af.flow.turn")
async def _run_thread_turn(
    question: str,
    runner: af.Runner,
) -> str:
    # This pattern wraps one runner turn as a single top-level Weave trace.
    # The flow internals (phases, agent/tool calls) are recorded under this traced turn.
    return await runner(question)


async def run_example_question(
    question: str = EXAMPLE_QUESTION,
) -> tuple[str, str]:
    setup_weave()
    runner = af.Runner(flow=my_flow, session=SQLiteSession("docs_examples_chat.db"))
    answer = await _run_thread_turn(
        question=question,
        runner=runner,
    )
    return question, answer


if __name__ == "__main__":
    question, answer = asyncio.run(run_example_question())
    print("\n=== Question ===")
    print(question)
    print("--- Answer ---")
    print(answer)
