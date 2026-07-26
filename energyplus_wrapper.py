"""
energyplus_wrapper.py

EnergyPlus engine for the Eco-Loop project.

Responsibilities:
- Load the Small Office EnergyPlus model
- Configure a requested simulation period
- Modify occupied heating/cooling Schedule:Compact setpoints
- Enforce hard safety limits
- Run EnergyPlus
- Parse zone temperature, PMV and facility electricity
"""

import os
import csv
import subprocess
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from eppy.modeleditor import IDF


# ============================================================
# CONFIGURATION
# ============================================================

ENERGYPLUS_EXE = os.environ.get(
    "ENERGYPLUS_EXE",
    r"C:\EnergyPlusV26-1-0\energyplus.exe"
)
IDD_PATH = os.environ.get(
    "ENERGYPLUS_IDD",
    r"C:\EnergyPlusV26-1-0\Energy+.idd"
)

# Use the model that already contains our requested outputs
BASELINE_IDF = r"models\baseline_7day_outputs.idf"

WEATHER_FILE = r"weather\weather.epw"

RUN_DIR = Path("runs")

OCCUPANCY_THRESHOLD = 0.10
# The actual occupied zones we discovered
OCCUPIED_ZONES = [
    "CORE_ZN",
    "PERIMETER_ZN_1",
    "PERIMETER_ZN_2",
    "PERIMETER_ZN_3",
    "PERIMETER_ZN_4",
]


# ============================================================
# RESULTS
# ============================================================

@dataclass
class ZoneState:
    zone_name: str
    mean_air_temp_c: float
    pmv: Optional[float]

    min_pmv: Optional[float] = None
    max_pmv: Optional[float] = None
    comfort_percent: Optional[float] = None


@dataclass
class SimResult:
    total_kwh: float
    zones: list[ZoneState] = field(default_factory=list)
    raw_csv_path: str = ""


# ============================================================
# ENERGYPLUS ENGINE
# ============================================================

class EnergyPlusEngine:

    def __init__(
        self,
        idf_path=BASELINE_IDF,
        epw_path=WEATHER_FILE,
        idd_path=IDD_PATH,
        run_dir=RUN_DIR,
    ):

        # eppy only allows the IDD to be set once
        try:
            IDF.setiddname(idd_path)
        except IDF.IDDAlreadySetError:
            pass

        self.idf_path = idf_path
        self.epw_path = epw_path

        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)

        self.idf = IDF(idf_path, epw_path)
        self._ensure_occupancy_output()
        # Current occupied setpoints
        self.heating_setpoint = 21.0
        self.cooling_setpoint = 24.0


    # ========================================================
    # SETPOINT CONTROL
    # ========================================================

    def set_occupied_setpoints(
        self,
        heating_c: float,
        cooling_c: float,
    ):
        """
        Change the occupied heating/cooling setpoints.

        HARD GUARDRAILS:
            Heating: 16–24 C
            Cooling: 22–28 C
        """

        # ---------- safety clamps ----------

        heating_c = max(16.0, min(float(heating_c), 24.0))
        cooling_c = max(22.0, min(float(cooling_c), 28.0))

        # Prevent heating setpoint >= cooling setpoint
        if heating_c >= cooling_c:
            raise ValueError(
                f"Invalid setpoints: heating={heating_c}, "
                f"cooling={cooling_c}"
            )

        # ---------- heating schedule ----------

        heating_schedule = self._find_compact_schedule(
            "HTGSETP_SCH"
        )

        # Our inspected baseline has occupied heating = 21 C
        self._replace_numeric_schedule_value(
            heating_schedule,
            old_value=self.heating_setpoint,
            new_value=heating_c,
        )

        # ---------- cooling schedule ----------

        cooling_schedule = self._find_compact_schedule(
            "CLGSETP_SCH"
        )

        self._replace_numeric_schedule_value(
            cooling_schedule,
            old_value=self.cooling_setpoint,
            new_value=cooling_c,
        )

        self.heating_setpoint = heating_c
        self.cooling_setpoint = cooling_c

        return heating_c, cooling_c


    def _find_compact_schedule(self, name):

        for schedule in self.idf.idfobjects["SCHEDULE:COMPACT"]:

            if schedule.Name.upper() == name.upper():
                return schedule

        raise ValueError(
            f"Schedule:Compact '{name}' was not found."
        )
    def _ensure_occupancy_output(self):
            
            """
            Ask EnergyPlus to report the BLDG_OCC_SCH
            schedule value every hour.
            """

            variable_name = "Schedule Value"
            key_value = "BLDG_OCC_SCH"

            for obj in self.idf.idfobjects["OUTPUT:VARIABLE"]:
                if (
                    obj.Variable_Name.upper() == variable_name.upper()
                    and
                    obj.Key_Value.upper() == key_value.upper()
                ):
                    return

            self.idf.newidfobject(
                "OUTPUT:VARIABLE",
                Key_Value=key_value,
                Variable_Name=variable_name,
                Reporting_Frequency="Hourly",
            )

    def _replace_numeric_schedule_value(
        self,
        schedule,
        old_value,
        new_value,
    ):
        """
        Replace numeric values matching the current occupied
        setpoint while leaving setback values such as 26.7 C alone.
        """

        changes = 0

        # Schedule:Compact fields are dynamic.
        # Iterate through all available fields.
        for field_name in schedule.fieldnames:

            if not field_name.startswith("Field_"):
                continue

            value = getattr(schedule, field_name)

            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue

            if abs(numeric - old_value) < 0.001:

                setattr(
                    schedule,
                    field_name,
                    new_value
                )

                changes += 1

        if changes == 0:
            raise ValueError(
                f"No {old_value} C values found in "
                f"{schedule.Name}"
            )


    # ========================================================
    # RUN ENERGYPLUS
    # ========================================================

    def run_chunk(
        self,
        chunk_label: str,
        timeout_sec: int = 600,
    ) -> SimResult:

        chunk_dir = self.run_dir / chunk_label

        chunk_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        idf_snapshot = chunk_dir / "in.idf"

        self.idf.saveas(str(idf_snapshot))

        command = [
            ENERGYPLUS_EXE,
            "-w",
            self.epw_path,
            "-d",
            str(chunk_dir),
            "-r",
            str(idf_snapshot),
        ]

       
        print(
            f"\nRunning EnergyPlus: {chunk_label}",
            file=sys.stderr,
        )

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )

        if result.returncode != 0:

            raise RuntimeError(
                f"EnergyPlus failed during "
                f"{chunk_label}\n\n"
                f"{self.tail_err_log(chunk_dir)}"
            )

        return self._parse_output_csv(
            chunk_dir / "eplusout.csv"
        )


    # ========================================================
    # ERROR LOG
    # ========================================================

    def tail_err_log(
        self,
        chunk_dir,
        n_lines=40,
    ):

        err_path = (
            Path(chunk_dir)
            / "eplusout.err"
        )

        if not err_path.exists():
            return "(no eplusout.err found)"

        lines = err_path.read_text(
            errors="ignore"
        ).splitlines()

        return "\n".join(
            lines[-n_lines:]
        )


    # ========================================================
    # PARSE RESULTS
    # ========================================================

    def _parse_output_csv(
        self,
        csv_path: Path,
    ) -> SimResult:

        if not csv_path.exists():
            raise FileNotFoundError(
                f"CSV not found: {csv_path}"
            )

        # ----------------------------------------------------
        # Read CSV
        # ----------------------------------------------------

        with open(
            csv_path,
            newline="",
            encoding="utf-8",
            errors="ignore",
        ) as f:

            reader = csv.DictReader(f)

            headers = reader.fieldnames or []

            rows = list(reader)

        if not rows:
            raise ValueError(
                "EnergyPlus CSV contained no rows."
            )

        # ----------------------------------------------------
        # Isolate the 7-day weather simulation
        #
        # EnergyPlus output contains:
        # 24 h heating design day
        # 24 h cooling design day
        # 168 h weather run
        #
        # We only want the final 168 weather hours.
        # ----------------------------------------------------

        weather_rows = rows[-168:]

        # ----------------------------------------------------
        # Find occupancy schedule column
        # ----------------------------------------------------

        occupancy_col = next(
            (
                h for h in headers
                if "BLDG_OCC_SCH:Schedule Value" in h
            ),
            None,
        )

        if occupancy_col is None:
            raise ValueError(
                "BLDG_OCC_SCH occupancy column was not "
                "found in the EnergyPlus CSV."
            )

        # ----------------------------------------------------
        # Electricity
        # ----------------------------------------------------

        electricity_col = next(
            (
                h for h in headers
                if "Electricity:Facility [J](Hourly)" in h
            ),
            None,
        )

        total_joules = 0.0

        if electricity_col:

            for row in weather_rows:

                try:
                    total_joules += float(
                        row[electricity_col]
                    )

                except (
                    ValueError,
                    TypeError,
                    KeyError,
                ):
                    pass

        total_kwh = (
            total_joules / 3_600_000
        )

        # ----------------------------------------------------
        # Zone states
        # ----------------------------------------------------

        zones = []

        for zone_name in OCCUPIED_ZONES:

            # ------------------------------------------------
            # Temperature column
            # ------------------------------------------------

            temp_col = next(
                (
                    h for h in headers

                    if h.startswith(
                        zone_name + ":"
                    )

                    and

                    "Zone Mean Air Temperature"
                    in h
                ),
                None,
            )

            # ------------------------------------------------
            # PMV column
            #
            # PMV uses the PEOPLE object:
            #
            # CORE_ZN PEOPLE:
            # PERIMETER_ZN_1 PEOPLE:
            # etc.
            # ------------------------------------------------

            pmv_col = next(
                (
                    h for h in headers

                    if h.startswith(
                        zone_name + " PEOPLE:"
                    )

                    and

                    "Zone Thermal Comfort Fanger Model PMV"
                    in h
                ),
                None,
            )

            temperatures = []

            # IMPORTANT:
            # PMV values stored here are ONLY from
            # occupied hours.
            occupied_pmvs = []

            # ------------------------------------------------
            # Read each hour
            # ------------------------------------------------

            for row in weather_rows:

                # --------------------------------------------
                # Temperature
                #
                # Keep all temperatures for reporting.
                # --------------------------------------------

                if temp_col:

                    try:
                        temperatures.append(
                            float(row[temp_col])
                        )

                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                    ):
                        pass

                # --------------------------------------------
                # Occupancy
                # --------------------------------------------

                try:
                    occupancy = float(
                        row[occupancy_col]
                    )

                except (
                    ValueError,
                    TypeError,
                    KeyError,
                ):
                    continue

                # --------------------------------------------
                # PMV
                #
                # Only evaluate PMV when occupancy
                # is >= our threshold.
                # --------------------------------------------

                if (
                    pmv_col
                    and
                    occupancy >= OCCUPANCY_THRESHOLD
                ):

                    try:
                        occupied_pmvs.append(
                            float(row[pmv_col])
                        )

                    except (
                        ValueError,
                        TypeError,
                        KeyError,
                    ):
                        pass

            # ------------------------------------------------
            # Average temperature
            # ------------------------------------------------

            avg_temp = (
                sum(temperatures)
                / len(temperatures)
                if temperatures
                else 0.0
            )

            # ------------------------------------------------
            # Occupied-hour comfort statistics
            # ------------------------------------------------

            if occupied_pmvs:

                avg_pmv = (
                    sum(occupied_pmvs)
                    / len(occupied_pmvs)
                )

                min_pmv = min(
                    occupied_pmvs
                )

                max_pmv = max(
                    occupied_pmvs
                )

                comfortable_hours = sum(
                    1
                    for value in occupied_pmvs
                    if -0.5 <= value <= 0.5
                )

                comfort_percent = (
                    comfortable_hours
                    / len(occupied_pmvs)
                ) * 100

            else:

                avg_pmv = None
                min_pmv = None
                max_pmv = None
                comfort_percent = None

            # ------------------------------------------------
            # Create zone result
            # ------------------------------------------------

            zones.append(
                ZoneState(
                    zone_name=zone_name,
                    mean_air_temp_c=avg_temp,
                    pmv=avg_pmv,
                    min_pmv=min_pmv,
                    max_pmv=max_pmv,
                    comfort_percent=comfort_percent,
                )
            )

        # ----------------------------------------------------
        # Final simulation result
        # ----------------------------------------------------

        return SimResult(
            total_kwh=total_kwh,
            zones=zones,
            raw_csv_path=str(csv_path),
        )