"""
mcp_server.py

MCP interface for the Eco-Loop EnergyPlus controller.

The MCP server exposes safe tools that an LLM agent can use to:
1. Run EnergyPlus
2. Read simulation results
3. Change HVAC setpoints
4. Read EnergyPlus error logs

The LLM never edits the IDF directly.
"""

from pathlib import Path
from mcp.server.fastmcp import FastMCP

from energyplus_wrapper import EnergyPlusEngine


# ---------------------------------------------------------
# MCP server
# ---------------------------------------------------------

mcp = FastMCP("EcoLoop Energy Controller")


# ---------------------------------------------------------
# Shared EnergyPlus engine
# ---------------------------------------------------------

engine = EnergyPlusEngine()

current_heating_setpoint = 21.0
current_cooling_setpoint = 24.0

last_result = None
simulation_counter = 0


# ---------------------------------------------------------
# TOOL 1
# Run EnergyPlus
# ---------------------------------------------------------

@mcp.tool()
def run_simulation() -> dict:
    """
    Run the current EnergyPlus building configuration.

    Returns electricity consumption and occupied-hour
    comfort information for every occupied zone.
    """

    global last_result
    global simulation_counter

    simulation_counter += 1

    label = (
        f"agent_iteration_"
        f"{simulation_counter:02d}"
    )

    last_result = engine.run_chunk(label)

    zones = []

    for zone in last_result.zones:

        zones.append(
            {
                "zone": zone.zone_name,
                "temperature_c": round(
                    zone.mean_air_temp_c,
                    3,
                ),
                "average_pmv": (
                    round(zone.pmv, 3)
                    if zone.pmv is not None
                    else None
                ),
                "minimum_pmv": (
                    round(zone.min_pmv, 3)
                    if zone.min_pmv is not None
                    else None
                ),
                "maximum_pmv": (
                    round(zone.max_pmv, 3)
                    if zone.max_pmv is not None
                    else None
                ),
                "comfort_percent": (
                    round(
                        zone.comfort_percent,
                        2,
                    )
                    if zone.comfort_percent
                    is not None
                    else None
                ),
            }
        )

    return {
        "simulation": simulation_counter,
        "heating_setpoint_c":
            current_heating_setpoint,
        "cooling_setpoint_c":
            current_cooling_setpoint,
        "electricity_kwh": round(
            last_result.total_kwh,
            2,
        ),
        "zones": zones,
    }


# ---------------------------------------------------------
# TOOL 2
# Read current state
# ---------------------------------------------------------

@mcp.tool()
def get_simulation_state() -> dict:
    """
    Return the most recent EnergyPlus result without
    running another simulation.
    """

    if last_result is None:

        return {
            "status": "no_simulation_yet",
            "message":
                "Call run_simulation first.",
        }

    zones = []

    for zone in last_result.zones:

        zones.append(
            {
                "zone": zone.zone_name,
                "temperature_c": round(
                    zone.mean_air_temp_c,
                    3,
                ),
                "average_pmv": (
                    round(zone.pmv, 3)
                    if zone.pmv is not None
                    else None
                ),
                "minimum_pmv": (
                    round(zone.min_pmv, 3)
                    if zone.min_pmv is not None
                    else None
                ),
                "maximum_pmv": (
                    round(zone.max_pmv, 3)
                    if zone.max_pmv is not None
                    else None
                ),
                "comfort_percent": (
                    round(
                        zone.comfort_percent,
                        2,
                    )
                    if zone.comfort_percent
                    is not None
                    else None
                ),
            }
        )

    return {
        "heating_setpoint_c":
            current_heating_setpoint,
        "cooling_setpoint_c":
            current_cooling_setpoint,
        "electricity_kwh": round(
            last_result.total_kwh,
            2,
        ),
        "zones": zones,
    }


# ---------------------------------------------------------
# TOOL 3
# Change HVAC setpoints
# ---------------------------------------------------------

@mcp.tool()
def set_hvac_setpoints(
    heating_c: float,
    cooling_c: float,
) -> dict:
    """
    Change occupied-zone HVAC setpoints.

    Safety limits are also enforced inside
    EnergyPlusEngine, so invalid LLM proposals cannot
    directly reach the building simulation.
    """

    global current_heating_setpoint
    global current_cooling_setpoint

    applied_heating, applied_cooling = (
        engine.set_occupied_setpoints(
            heating_c,
            cooling_c,
        )
    )

    current_heating_setpoint = (
        applied_heating
    )

    current_cooling_setpoint = (
        applied_cooling
    )

    return {
        "status": "setpoints_applied",
        "heating_setpoint_c":
            current_heating_setpoint,
        "cooling_setpoint_c":
            current_cooling_setpoint,
    }


# ---------------------------------------------------------
# TOOL 4
# Check comfort
# ---------------------------------------------------------

@mcp.tool()
def check_comfort(
    minimum_comfort_percent: float = 95.0,
) -> dict:
    """
    Check whether every occupied zone satisfies the
    required occupied-hour comfort percentage.
    """

    if last_result is None:

        return {
            "status": "no_simulation_yet",
            "message":
                "Call run_simulation first.",
        }

    failing_zones = []

    for zone in last_result.zones:

        if (
            zone.comfort_percent is None
            or
            zone.comfort_percent
            < minimum_comfort_percent
        ):

            failing_zones.append(
                {
                    "zone":
                        zone.zone_name,
                    "comfort_percent":
                        zone.comfort_percent,
                }
            )

    return {
        "comfortable":
            len(failing_zones) == 0,
        "required_comfort_percent":
            minimum_comfort_percent,
        "failing_zones":
            failing_zones,
    }


# ---------------------------------------------------------
# TOOL 5
# Read EnergyPlus error log
# ---------------------------------------------------------

@mcp.tool()
def read_simulation_log(
    lines: int = 30,
) -> dict:
    """
    Return only the tail of the latest EnergyPlus error
    log instead of sending a huge log to the LLM.
    """

    if simulation_counter == 0:

        return {
            "status": "no_simulation_yet"
        }

    chunk_dir = Path(
        "runs"
    ) / (
        f"agent_iteration_"
        f"{simulation_counter:02d}"
    )

    log_text = engine.tail_err_log(
        chunk_dir,
        n_lines=lines,
    )

    return {
        "simulation":
            simulation_counter,
        "log_tail":
            log_text,
    }


# ---------------------------------------------------------
# Start MCP server
# ---------------------------------------------------------

if __name__ == "__main__":
    mcp.run()