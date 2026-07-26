# Eco-Loop Building Agents — System Architecture

## 1. Overview

Eco-Loop is a closed-loop building energy control PoC. An EnergyPlus
simulation of a Small Office building is driven by an autonomous LLM
agent that reads live occupied-hour comfort and energy data, reasons
against comfort/energy targets, and adjusts HVAC setpoints — with
every proposed action safety-clamped in code before it reaches the
simulation.

```
   agent.py (LLM + tool-calling loop)
        |
        |  MCP stdio session  <-- communication bus
        v
   mcp_server.py (FastMCP tool server)
        |
        |  direct Python calls
        v
   energyplus_wrapper.py (EnergyPlusEngine)
        |
        |  subprocess + IDF/EPW files
        v
   EnergyPlus (Small Office reference building, 7-day weather run)
```

## 2. Components

### 2.1 Simulation engine — `energyplus_wrapper.py`
- Loads a DOE Small Office reference building (`models/baseline_7day_outputs.idf`)
  via `eppy`, run against a fixed 7-day weather window (`weather/weather.epw`).
- Exposes `set_occupied_setpoints(heating_c, cooling_c)`, which:
  - **Hard-clamps** heating to 16–24 °C and cooling to 22–28 °C, and rejects
    heating ≥ cooling, regardless of what the caller (agent or human) requests.
  - Writes the new value into the matching `Schedule:Compact` objects
    (`HTGSETP_SCH`, `CLGSETP_SCH`) that the building's occupied-hour
    thermostats reference.
- Runs EnergyPlus per chunk via `subprocess`, each chunk isolated in its own
  `runs/<label>/` folder so nothing overwrites a previous iteration.
- Parses `eplusout.csv`, restricting to the final 168 hourly rows (the actual
  weather run, excluding the two design-day rows EnergyPlus always includes),
  and computes, per occupied zone:
  - mean air temperature
  - average/min/max PMV **during occupied hours only** (occupancy gated via
    the `BLDG_OCC_SCH` schedule value, threshold 0.10)
  - `comfort_percent`: the share of occupied hours with PMV in [-0.5, +0.5]
- Facility electricity is summed from `Electricity:Facility [J](Hourly)`
  across the weather window and converted to kWh.

### 2.2 Communication bus — `mcp_server.py`
An MCP (Model Context Protocol) server built with FastMCP, exposing five tools
that are the *only* interface the LLM has to the building model:

| Tool | Purpose |
|---|---|
| `run_simulation()` | Runs the next chunk, returns zone temps/PMV/comfort/kWh |
| `get_simulation_state()` | Re-reads the last result without re-running EnergyPlus |
| `set_hvac_setpoints(heating_c, cooling_c)` | Proposes new setpoints (clamped downstream) |
| `check_comfort(minimum_comfort_percent=95.0)` | Flags any zone below the comfort bar |
| `read_simulation_log(lines=30)` | Returns only the tail of `eplusout.err` |

MCP is the "communication bus" required by the brief: it standardizes how any
tool-calling LLM (not just one specific model or framework) can drive the
simulation, and it's the layer that enforces *what the LLM is allowed to touch*
— there is no tool that lets the model edit the IDF directly.

### 2.3 LLM agent orchestration — `agent.py`
- Connects to `mcp_server.py` as an MCP client over stdio and converts the
  server's MCP tool schemas into the JSON-schema tool format Ollama's
  `chat()` API expects (`mcp_tools_to_ollama`) — this conversion is the
  adapter between the two protocols.
- Runs a fixed number of **control cycles**. Each cycle is itself a small
  tool-calling loop (capped at 6 tool calls) where the model is expected to:
  1. call `run_simulation`
  2. call `check_comfort`
  3. call `set_hvac_setpoints` with its proposed values
  4. return one sentence of reasoning
- Every tool result is fed back to the model as a `tool` message before it
  decides its next action — this is the actual "feedback → reasoning →
  control → forward injection" loop from the problem statement.
- Every cycle is logged to `runs/agent_log.csv` (setpoints, kWh, minimum
  comfort %, and the model's stated reasoning) for the dashboard and for
  after-the-fact debugging of agent decisions.

### 2.4 Rule-based controller — `chunked_runner.py`
A non-LLM baseline controller kept in the repo deliberately: it proves the
closed loop and safety clamps work independent of any LLM, and gives a
reference savings number even if the LLM path has issues. It hill-climbs the
cooling setpoint upward by 0.5 °C per iteration as long as `comfort_percent`
stays ≥ 95% for every occupied zone, and reports the best (lowest-kWh,
comfort-satisfying) configuration found.

### 2.5 Dashboard — `dashboard.py`
Reads the baseline run and the best/controlled run's `eplusout.csv`, computes
kWh and comfort % for each, and writes:
- `dashboard_summary.json` — the headline numbers (see below)
- `dashboard.png` — a bar chart of baseline vs. AI-driven kWh, plus a
  per-iteration energy trend line if `runs/agent_log.csv` or
  `runs/loop_log.csv` is present

## 3. Prompt engineering

The system prompt (in `agent.py`) is deliberately narrow and procedural rather
than open-ended: it enumerates the exact tool sequence expected per cycle,
states the comfort/energy trade-off rule in one sentence, and caps the
model's final answer to 1–2 sentences. This keeps the model from writing
long, unstructured "reasoning essays" that add latency without adding
control-relevant information, and keeps its tool-calling behavior predictable
across cycles.

## 4. Latency management

- **Small, local model**: the agent targets a 7–8B instruct model served via
  Ollama rather than a large hosted model, since round-trip latency directly
  gates how many control cycles fit in a demo or evaluation run.
- **Evaluation cadence**: the agent reasons once per multi-hour simulation
  chunk, not once per EnergyPlus timestep — this bounds the number of LLM
  calls to the number of control cycles, not the number of simulated hours.
- **Bounded tool-call loop**: each control cycle is capped at 6 tool calls,
  preventing a confused model from stalling the whole run.

## 5. Handling lengthy simulation logs

EnergyPlus's own log (`eplusout.err`) can run to thousands of lines for a
multi-day run — far more than is useful or affordable to hand an LLM.
`EnergyPlusEngine.tail_err_log()` returns only the **last N lines** (default
30, exposed to the agent via the `read_simulation_log` tool), which is
sufficient for the error patterns that actually occur (schedule name
mismatches, out-of-range field values) without spending tokens or latency on
the full log. The agent is only expected to call this tool reactively, after
a failed `run_simulation` or `set_hvac_setpoints` call — not on every cycle.

## 6. Safety model

Three independent layers keep the LLM from ever causing an unsafe or
uncomfortable outcome, in order of enforcement:
1. **Prompt-level guidance** — the system prompt asks the model not to
   propose extreme values.
2. **MCP tool contract** — `set_hvac_setpoints` is the only control surface;
   there is no tool that edits the IDF text directly.
3. **Code-level clamps** — `EnergyPlusEngine.set_occupied_setpoints()` hard-
   clamps every value to 16–24 °C (heating) / 22–28 °C (cooling) and rejects
   heating ≥ cooling, regardless of what called it. This is the layer that
   actually matters — the other two are defense in depth.

## 7. Results (this run)

| Metric | Baseline | Controlled |
|---|---|---|
| Electricity (7-day window) | 1495.25 kWh | 1388.29 kWh |
| Occupied-hour comfort | 98.57% | 98.45% |
| **Energy savings** | — | **7.15%** |

Comfort stayed within 0.12 points of baseline while cutting energy use by
just over 7% — i.e. the controller found real savings without trading away
occupant comfort. See `dashboard.png` / `dashboard_summary.json` for the
generated chart and machine-readable summary.
