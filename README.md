# Eco-Loop Building Agents

A closed-loop building energy control PoC: an EnergyPlus simulation of a
Small Office building, driven by an autonomous open-source LLM agent (via
MCP tool-calling) that reads live comfort/energy data and adjusts HVAC
setpoints each cycle — with every proposed setpoint safety-clamped in code.

See **`ARCHITECTURE.md`** for the full system design, prompt engineering
approach, and latency/log-handling strategy. This file only covers setup
and how to run everything.

```
agent.py  --MCP-->  mcp_server.py  --calls-->  energyplus_wrapper.py  --subprocess-->  EnergyPlus
```
![alt text](image-11.png)
## 1. Install EnergyPlus itself

`eppy` is just a Python wrapper — it does not include the EnergyPlus engine.
Install the actual binary separately:

1. Download from https://github.com/NREL/EnergyPlus/releases (this project
   was built against EnergyPlus 26.1.0; Windows path shown below).
2. Install it and note the folder — e.g. `C:\EnergyPlusV26-1-0\`. It contains
   both `energyplus.exe` and `Energy+.idd`.
3. Verify: `energyplus --version` should print a version string.

## 2. Install Ollama (for the LLM agent)

The LLM agent (`agent.py`) needs a local, tool-calling-capable open-source
model served through [Ollama](https://ollama.com):

```bash
# after installing Ollama itself:
ollama pull qwen2.5:7b-instruct
ollama serve          # if it isn't already running as a background service
```

Any tool-calling model works — swap `--model` on the command line if you'd
rather use `llama3.1:8b` or similar.

## 3. Python environment

```bash
python -m venv venv
venv\Scripts\activate        # source venv/bin/activate on Linux/macOS
pip install -r requirements.txt
```

## 4. Configure paths

Paths are set at the top of `energyplus_wrapper.py` (`ENERGYPLUS_EXE`,
`IDD_PATH`) and default to the Windows install location above. Override via
environment variables instead of editing the file if you're on a different OS
or install path:

```bash
set ENERGYPLUS_EXE=C:\EnergyPlusV26-1-0\energyplus.exe
set ENERGYPLUS_IDD=C:\EnergyPlusV26-1-0\Energy+.idd
```

## 5. Project layout

```
models/
  baseline.idf                  original DOE Small Office reference model
  baseline_7day.idf              + 7-day RunPeriod  (via setup_baseline.py)
  baseline_7day_outputs.idf       + zone temp/PMV/electricity output requests
                                   (via setup_outputs.py) - this is the file
                                   energyplus_wrapper.py actually loads
  controlled_25C.idf              a fixed-setpoint comparison model
                                   (via create_controlled_model.py)
weather/weather.epw              7-day weather window used by every run

energyplus_wrapper.py            EnergyPlusEngine: run + parse + safety clamps
mcp_server.py                    MCP tool server (the "communication bus")
agent.py                         LLM agent orchestration (the actual brain)
chunked_runner.py                rule-based controller (no LLM) - reference/insurance run
dashboard.py                     builds dashboard.png + dashboard_summary.json
compare_results.py                quick text-only baseline vs controlled comparison
analyze_baseline.py, setup_baseline.py, setup_outputs.py, create_controlled_model.py
                                  one-off scripts used to prepare the models above
test_*.py                        scratch scripts used while developing the wrapper
                                  (schedules/thermostats/occupancy/setpoints/MCP client)

baseline_output/, controlled_output/   EnergyPlus output for the baseline and
                                        the fixed-25C comparison run (eplusout.csv
                                        is what dashboard.py and compare_results.py read)
runs/                                   per-chunk output from chunked_runner.py / agent.py,
                                        one folder per iteration
```

## 6. Run it

### a. Baseline vs. fixed-setpoint comparison (fastest path to a savings number)
Already produced once in this repo (`baseline_output/`, `controlled_output/`)
via `setup_outputs.py` + `create_controlled_model.py` + a direct EnergyPlus
run per model. To regenerate:
```bash
energyplus -w weather\weather.epw -d baseline_output -r models\baseline_7day_outputs.idf
energyplus -w weather\weather.epw -d controlled_output -r models\controlled_25C.idf
python compare_results.py
```

### b. Rule-based closed loop (no LLM - the reliability baseline)
```bash
python chunked_runner.py --iterations 10 --mode rule_based
```
Hill-climbs the cooling setpoint while comfort holds ≥ 95%, logging every
iteration to `runs/loop_log.csv`.

### c. LLM-driven closed loop (the actual deliverable)
Two processes: Ollama must already be running (`ollama serve`), then:
```bash
python agent.py --iterations 8 --model qwen2.5:7b-instruct
```
`agent.py` starts `mcp_server.py` itself (as an MCP subprocess) - you do not
need to launch the MCP server separately. Each iteration is logged to
`runs/agent_log.csv` (setpoints, kWh, minimum comfort %, and the model's
stated reasoning).

You can sanity-check the MCP layer on its own, without any LLM, using:
```bash
python test_mcp_client.py
```

### d. Build the dashboard
```bash
python dashboard.py
```
Reads `baseline_output/eplusout.csv` + `controlled_output/eplusout.csv` (and
`runs/agent_log.csv` / `runs/loop_log.csv` if present) and writes
`dashboard.png` + `dashboard_summary.json`.

## 7. Current results

| Metric | Baseline | Controlled |
|---|---|---|
| Electricity (7-day window) | 1495.25 kWh | 1388.29 kWh |
| Occupied-hour comfort | 98.57% | 98.45% |
| **Energy savings** | — | **7.15%** |

## 8. Where the LLM plugs in (already done, documented for reference)

`agent.py`'s `mcp_tools_to_ollama()` is the seam between the MCP tool
definitions in `mcp_server.py` and whatever tool-calling format the model you
choose expects — if you swap Ollama for a different local/self-hosted LLM
runtime, this is the one function to rewrite.

## Troubleshooting

- **`RuntimeError: EnergyPlus failed during ...`** — the error message
  includes the tail of `eplusout.err`. Usually a schedule name mismatch or an
  idf version that doesn't match your installed EnergyPlus version.
- **No PMV values in output** — PMV requires a `People` object with a valid
  comfort model set on every zone you care about; check `baseline_7day_outputs.idf`.
- **`ollama.chat` connection errors** — confirm `ollama serve` is running and
  that `ollama pull qwen2.5:7b-instruct` (or your chosen model) completed.
- **Agent seems stuck / not calling tools** — some smaller models are
  inconsistent tool-callers; try a larger model (`qwen2.5:14b-instruct`) or
  lower `--iterations` while you debug prompt behavior.

---

# Project Execution Screenshots

The following screenshots demonstrate the main stages of the Eco-Loop EnergyPlus optimization and LLM-based control system.

## 1. Baseline EnergyPlus Simulation

```powershell
python chunked_runner.py --iterations 1 --mode baseline
```

### Screenshot
![alt text](image-5.png)

This shows the original building performance at the **24.0°C cooling setpoint**, including electricity consumption, zone temperatures, PMV values, and occupied-hour comfort.

---

## 2. Rule-Based HVAC Optimization

```powershell
python chunked_runner.py --iterations 10 --mode rule_based
```

### Screenshot
![alt text](image-1.png)
![alt text](image-2.png)
![alt text](image-3.png)
![alt text](image-4.png)

The controller progressively increases the cooling setpoint while checking the thermal comfort constraint.

### Final Result

```text
Best cooling setpoint: 26.0 C
Best electricity: 1308.34 kWh
Energy savings vs baseline: 12.50%
```

At **26.5°C**, the comfort constraint fails, making **26.0°C the best acceptable configuration**.

---

## 3. Baseline vs Controlled Model

```powershell
python compare_results.py
```

### Screenshot
![alt text](image-6.png)

The controlled model reduces electricity consumption while maintaining similar thermal comfort.

```text
Baseline electricity:    1495.25 kWh
Controlled electricity:  1388.29 kWh
Energy savings:           7.15%

Baseline comfort:         98.57%
Controlled comfort:       98.45%
```

---

## 4. MCP Tool Integration

```powershell
python test_mcp_client.py
```

### Screenshot
![alt text](image-7.png)

The MCP connection exposes the following EnergyPlus control tools:

```text
run_simulation
get_simulation_state
set_hvac_setpoints
check_comfort
read_simulation_log
```

This provides the communication layer between the LLM agent and the EnergyPlus simulator.

---

## 5. LLM Agent Connected to EnergyPlus

```powershell
python agent.py --iterations 8 --model qwen2.5:7b-instruct
```

### Screenshot
![alt text](image-8.png)

Expected execution begins with:

```text
Connected. 5 MCP tools available to the agent.

========== AGENT ITERATION 1 ==========

-> tool call: run_simulation({})
```

This demonstrates that the Qwen-based agent successfully connects to the MCP server and invokes the EnergyPlus simulation tool.

---

## 6. Agent-Triggered EnergyPlus Simulation

```powershell
Get-Content runs\agent_iteration_01\eplusout.end
```

### Screenshot
![alt text](image-9.png)

The output confirms:

```text
EnergyPlus Completed Successfully
0 Severe Errors
```

This verifies the complete execution path:

```text
Qwen LLM
   ↓
agent.py
   ↓
MCP Server
   ↓
EnergyPlus Wrapper
   ↓
EnergyPlus Simulation
```

---

## 7. Final Energy Savings Dashboard

```powershell
python dashboard.py
```

### Screenshot
![alt text](image-10.png)

Final dashboard output:

```text
=== Eco-Loop Savings Dashboard ===
{
  "baseline_kwh": 1495.25,
  "controlled_kwh": 1388.29,
  "energy_savings_percent": 7.15,
  "baseline_comfort_percent": 98.57,
  "controlled_comfort_percent": 98.45
}
```

---

## Final Results

| Configuration | Electricity | Energy Savings | Comfort |
|---|---:|---:|---:|
| Baseline | 1495.25 kWh | 0% | 98.57% |
| Controlled | 1388.29 kWh | 7.15% | 98.45% |
| Rule-Based Optimum | 1308.34 kWh | **12.50%** | ≥95% occupied-hour comfort |

The results demonstrate that Eco-Loop can reduce building electricity consumption while maintaining the required thermal comfort constraints.

---