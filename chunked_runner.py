"""
chunked_runner.py

Rule-based closed-loop prototype for Eco-Loop.

The controller:
1. Runs EnergyPlus
2. Reads temperature, PMV and electricity
3. Calculates average PMV
4. Chooses the next occupied cooling setpoint
5. Applies safety guardrails
6. Runs EnergyPlus again

Later the rule-based decision function can be replaced
with the MCP/LLM agent.
"""

import argparse
import csv

from pathlib import Path

from energyplus_wrapper import EnergyPlusEngine


LOG_PATH = Path(
    "runs/loop_log.csv"
)

COMFORT_THRESHOLD = 95.0

MIN_COOLING_SETPOINT = 22.0
MAX_COOLING_SETPOINT = 28.0

SETPOINT_STEP = 0.5
# ============================================================
# LOGGING
# ============================================================

def log_iteration(
    iteration,
    mode,
    result,
    heating_sp,
    cooling_sp,
):

    LOG_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    new_file = not LOG_PATH.exists()

    with open(
        LOG_PATH,
        "a",
        newline="",
    ) as f:

        writer = csv.writer(f)

        if new_file:

            writer.writerow([
                "iteration",
                "mode",
                "zone",
                "avg_temp_c",
                "avg_pmv",
                "heating_sp",
                "cooling_sp",
                "total_kwh",
            ])

        for zone in result.zones:

            writer.writerow([
                iteration,
                mode,
                zone.zone_name,
                zone.mean_air_temp_c,
                zone.pmv,
                heating_sp,
                cooling_sp,
                result.total_kwh,
            ])

def check_comfort(result):
    """
    A simulation is considered acceptable only if every
    occupied zone has at least 95% comfortable hours.
    """

    failing_zones = []

    for zone in result.zones:

        if zone.comfort_percent is None:
            failing_zones.append(zone.zone_name)
            continue

        if zone.comfort_percent < COMFORT_THRESHOLD:
            failing_zones.append(zone.zone_name)

    return len(failing_zones) == 0, failing_zones
# ============================================================
# RULE-BASED CONTROLLER
# ============================================================

def rule_based_controller(
    result,
    current_heating,
    current_cooling,
):

    valid_pmvs = [
        zone.pmv
        for zone in result.zones
        if zone.pmv is not None
    ]

    if not valid_pmvs:

        print(
            "No PMV values available. "
            "Keeping current setpoints."
        )

        return (
            current_heating,
            current_cooling,
        )


    avg_pmv = (
        sum(valid_pmvs)
        / len(valid_pmvs)
    )


    print(
        f"Average PMV = {avg_pmv:.3f}"
    )


    # --------------------------------------------------------
    # Comfort-aware control
    # --------------------------------------------------------

    if avg_pmv < -0.5:

        # Too cold.
        #
        # Relax cooling slightly.
        new_cooling = (
            current_cooling + 0.5
        )

        reason = "occupants too cold"


    elif avg_pmv > 0.5:

        # Too warm.
        #
        # Increase cooling.
        new_cooling = (
            current_cooling - 0.5
        )

        reason = "occupants too warm"


    else:

        # Comfortable.
        #
        # Cautiously relax cooling to
        # search for additional savings.
        new_cooling = (
            current_cooling + 0.5
        )

        reason = (
            "comfort acceptable; "
            "testing energy-saving setpoint"
        )


    # Hard controller bound.
    #
    # Wrapper has another safety clamp,
    # so this is defence-in-depth.
    new_cooling = max(
        22.0,
        min(new_cooling, 28.0)
    )


    print(
        f"Controller decision: "
        f"{current_cooling:.1f} C "
        f"-> {new_cooling:.1f} C"
    )

    print(
        f"Reason: {reason}"
    )


    return (
        current_heating,
        new_cooling,
    )


# ============================================================
# MAIN LOOP
# ============================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--iterations",
        type=int,
        default=10,
    )

    parser.add_argument(
        "--mode",
        choices=[
            "baseline",
            "rule_based",
        ],
        default="rule_based",
    )

    args = parser.parse_args()

    engine = EnergyPlusEngine()

    heating_sp = 21.0
    cooling_sp = 24.0


    # --------------------------------------------------------
    # Best result discovered so far
    # --------------------------------------------------------

    best_energy = None
    best_cooling = None
    best_result = None


    print("\n==============================")
    print(" ECO-LOOP CONTROLLER")
    print("==============================")

    print(
        f"Starting heating setpoint: "
        f"{heating_sp} C"
    )

    print(
        f"Starting cooling setpoint: "
        f"{cooling_sp} C"
    )


    for iteration in range(
        1,
        args.iterations + 1,
    ):

        print(
            f"\n========== ITERATION "
            f"{iteration} =========="
        )

        print(
            f"Testing cooling setpoint: "
            f"{cooling_sp:.1f} C"
        )


        # ----------------------------------------------------
        # RUN ENERGYPLUS
        # ----------------------------------------------------

        label = (
            f"{args.mode}_"
            f"iteration_{iteration:02d}"
        )

        result = engine.run_chunk(label)


        print(
            f"\nElectricity = "
            f"{result.total_kwh:.2f} kWh"
        )


        for zone in result.zones:

            print(
                f"{zone.zone_name:20s} "
                f"Temp={zone.mean_air_temp_c:.2f} C | "
                f"Avg PMV={zone.pmv:.3f} | "
                f"Min PMV={zone.min_pmv:.3f} | "
                f"Max PMV={zone.max_pmv:.3f} | "
                f"Comfort={zone.comfort_percent:.1f}%"
            )


        # ----------------------------------------------------
        # LOG
        # ----------------------------------------------------

        log_iteration(
            iteration,
            args.mode,
            result,
            heating_sp,
            cooling_sp,
        )


        # ----------------------------------------------------
        # BASELINE MODE
        # ----------------------------------------------------

        if args.mode == "baseline":
            continue


        # ----------------------------------------------------
        # CHECK COMFORT
        # ----------------------------------------------------

        comfortable, failing_zones = (
            check_comfort(result)
        )


        if not comfortable:

            print("\n❌ COMFORT CONSTRAINT FAILED")

            print(
                "Zones below "
                f"{COMFORT_THRESHOLD:.0f}% comfort:"
            )

            for zone in failing_zones:
                print(f" - {zone}")

            print(
                "\nRejecting this setpoint."
            )

            break


        print(
            f"\n✓ Comfort constraint satisfied "
            f"(all zones >= "
            f"{COMFORT_THRESHOLD:.0f}%)"
        )


        # ----------------------------------------------------
        # CHECK IF THIS IS THE BEST RESULT
        # ----------------------------------------------------

        if (
            best_energy is None
            or result.total_kwh < best_energy
        ):

            best_energy = result.total_kwh
            best_cooling = cooling_sp
            best_result = result

            print(
                "✓ New BEST configuration!"
            )

            print(
                f"Best cooling setpoint = "
                f"{best_cooling:.1f} C"
            )

            print(
                f"Best electricity = "
                f"{best_energy:.2f} kWh"
            )


        # ----------------------------------------------------
        # STOP IF MAX SETPOINT REACHED
        # ----------------------------------------------------

        if (
            cooling_sp + SETPOINT_STEP
            > MAX_COOLING_SETPOINT
        ):

            print(
                "\nMaximum allowed cooling "
                "setpoint reached."
            )

            break


        # ----------------------------------------------------
        # TRY NEXT SETPOINT
        # ----------------------------------------------------

        new_cooling = (
            cooling_sp
            + SETPOINT_STEP
        )


        print(
            f"\nController decision: "
            f"{cooling_sp:.1f} C "
            f"-> {new_cooling:.1f} C"
        )

        print(
            "Reason: comfort is acceptable "
            "and controller is searching "
            "for lower energy consumption."
        )


        heating_sp, cooling_sp = (
            engine.set_occupied_setpoints(
                heating_sp,
                new_cooling,
            )
        )


    # ========================================================
    # FINAL RESULT
    # ========================================================

    print("\n==============================")
    print(" OPTIMIZATION COMPLETE")
    print("==============================")


    if best_result is not None:

        print(
            f"\nBest cooling setpoint: "
            f"{best_cooling:.1f} C"
        )

        print(
            f"Best electricity: "
            f"{best_energy:.2f} kWh"
        )


        # baseline electricity from our first run
        baseline_energy = 1495.25

        savings = (
            (
                baseline_energy
                - best_energy
            )
            / baseline_energy
        ) * 100


        print(
            f"Energy savings vs baseline: "
            f"{savings:.2f}%"
        )


        print(
            "\nComfort requirement:"
        )

        print(
            f"Every occupied zone >= "
            f"{COMFORT_THRESHOLD:.0f}% "
            "comfortable hours"
        )


    else:

        print(
            "\nNo acceptable configuration "
            "was discovered."
        )


    print(
        f"\nResults logged to: "
        f"{LOG_PATH}"
    )

if __name__ == "__main__":
    main()