"""
agent.py

LLM agent orchestration layer — the piece that replaces the rule-based
controller in chunked_runner.py with a real, tool-calling open-source
LLM, driven entirely through the MCP server in mcp_server.py.

Architecture:

    agent.py (this file)
        |  MCP stdio session  <-- the "communication bus"
        v
    mcp_server.py  --python call-->  energyplus_wrapper.py  --subprocess-->  EnergyPlus

The LLM only ever sees structured JSON tool results (zone temps, PMV,
kWh, comfort %) and only ever acts through the MCP tools exposed by
mcp_server.py - it never touches the .idf directly, and every setpoint
it proposes is clamped/validated inside EnergyPlusEngine regardless of
what the model says.

Requires an Ollama server running locally (https://ollama.com) with a
tool-calling-capable open-source model pulled, e.g.:

    ollama pull qwen2.5:7b-instruct

Usage:
    python agent.py --iterations 8 --model qwen2.5:7b-instruct
"""

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


LOG_PATH = Path("runs/agent_log.csv")

SYSTEM_PROMPT = """You are the control agent for an office building's HVAC system, \
running inside a closed simulation loop with EnergyPlus.

Each control cycle:
1. Call run_simulation to get the latest occupied-hour energy and comfort data.
2. Call check_comfort to confirm every zone stays above 95% comfortable occupied \
hours (PMV between -0.5 and +0.5).
3. If comfort is satisfied, try to reduce total kWh by proposing a cooling setpoint \
0.5 C higher than the current one (relaxing cooling saves energy). If comfort is \
failing, propose a setpoint that moves back toward comfort instead.
4. Call set_hvac_setpoints with your proposed heating/cooling values.
5. Finish with one short sentence explaining your reasoning.

Rules:
- Only ever change setpoints through the set_hvac_setpoints tool. Never claim to \
have changed something without calling the tool.
- Setpoints are clamped to safe bounds automatically - you do not need to enforce \
bounds yourself, but do not propose obviously extreme values (below 10 C or above 35 C).
- If a tool call returns an error, call read_simulation_log and use it to decide \
what to try differently - do not repeat the exact same failing call.
- Keep your final response to 1-2 sentences; you are not writing a report.
"""

MAX_TOOL_CALLS_PER_CYCLE = 6  # hard safety cap so a confused model can't loop forever


def mcp_tools_to_ollama(tools_response):
    """Convert MCP tool definitions into the JSON-schema tool format Ollama's
    chat() expects. This is the adapter between the MCP 'communication bus'
    and the LLM's own tool-calling format."""
    ollama_tools = []
    for tool in tools_response.tools:
        ollama_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.inputSchema or {"type": "object", "properties": {}},
            },
        })
    return ollama_tools


def log_iteration(iteration, tool_calls_made, state, note):
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    is_new = not LOG_PATH.exists()
    with open(LOG_PATH, "a", newline="") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(["iteration", "tool_calls", "heating_sp", "cooling_sp",
                              "total_kwh", "min_comfort_percent", "agent_note"])
        writer.writerow([
            iteration, tool_calls_made,
            state.get("heating_setpoint_c"),
            state.get("cooling_setpoint_c"),
            state.get("electricity_kwh"),
            state.get("min_comfort_percent"),
            note,
        ])


def extract_state(text_result, state):
    """Pull the fields we care about out of whichever tool just replied,
    so the CSV log has a running picture of each cycle even though the
    data arrives via several different tool calls."""
    try:
        parsed = json.loads(text_result)
    except (json.JSONDecodeError, TypeError):
        return
    if "electricity_kwh" in parsed:
        state["electricity_kwh"] = parsed["electricity_kwh"]
        state["heating_setpoint_c"] = parsed.get("heating_setpoint_c")
        state["cooling_setpoint_c"] = parsed.get("cooling_setpoint_c")
    if "failing_zones" in parsed:
        if parsed["failing_zones"]:
            state["min_comfort_percent"] = min(
                (z["comfort_percent"] or 0) for z in parsed["failing_zones"]
            )
        else:
            state["min_comfort_percent"] = 100.0


async def run_one_cycle(session, tools, model, iteration):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": (
            f"This is control cycle {iteration}. Run the simulation, check "
            f"comfort, and decide on the next setpoints."
        )},
    ]

    tool_calls_made = 0
    state = {}
    final_note = ""

    for _ in range(MAX_TOOL_CALLS_PER_CYCLE):
        response = ollama.chat(model=model, messages=messages, tools=tools)
        msg = response["message"]
        messages.append(msg)

        if not msg.get("tool_calls"):
            final_note = (msg.get("content") or "").strip()
            break

        for call in msg["tool_calls"]:
            tool_calls_made += 1
            name = call["function"]["name"]
            args = call["function"]["arguments"]
            print(f"  -> tool call: {name}({args})")

            try:
                result = await session.call_tool(name, arguments=args)
                text_result = "\n".join(c.text for c in result.content if hasattr(c, "text"))
            except Exception as e:  # noqa: BLE001 - surface any tool failure to the LLM
                text_result = json.dumps({"error": str(e)})
                print(f"     tool error: {e}")

            extract_state(text_result, state)
            messages.append({"role": "tool", "content": text_result})

    return tool_calls_made, state, final_note


async def run_agent(iterations: int, model: str):
    server_params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_response = await session.list_tools()
            tools = mcp_tools_to_ollama(tools_response)
            print(f"Connected. {len(tools)} MCP tools available to the agent.")

            for iteration in range(1, iterations + 1):
                print(f"\n========== AGENT ITERATION {iteration} ==========")
                tool_calls_made, state, final_note = await run_one_cycle(
                    session, tools, model, iteration
                )
                print(f"Agent note: {final_note}")
                log_iteration(iteration, tool_calls_made, state, final_note)

    print(f"\nDone. Agent log written to {LOG_PATH}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=8)
    parser.add_argument("--model", default="qwen2.5:7b-instruct",
                         help="Any tool-calling-capable model already pulled in Ollama")
    args = parser.parse_args()
    asyncio.run(run_agent(args.iterations, args.model))


if __name__ == "__main__":
    main()
