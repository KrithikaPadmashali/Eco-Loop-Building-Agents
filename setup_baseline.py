from eppy.modeleditor import IDF
import os

IDD_PATH = r"C:\EnergyPlusV26-1-0\Energy+.idd"

SOURCE_IDF = r"models\baseline.idf"
WEATHER_FILE = r"weather\weather.epw"

OUTPUT_IDF = r"models\baseline_7day.idf"

IDF.setiddname(IDD_PATH)

print("Loading baseline building...")

idf = IDF(SOURCE_IDF, WEATHER_FILE)

# ------------------------------------------------
# 1. Enable weather-file simulation
# ------------------------------------------------

sim_controls = idf.idfobjects["SIMULATIONCONTROL"]

if not sim_controls:
    raise RuntimeError("No SimulationControl object found.")

sim_control = sim_controls[0]

sim_control.Run_Simulation_for_Weather_File_Run_Periods = "Yes"

print("Weather-file simulation enabled.")


# ------------------------------------------------
# 2. Configure a 7-day RunPeriod
# ------------------------------------------------

run_periods = idf.idfobjects["RUNPERIOD"]

if not run_periods:
    raise RuntimeError("No RunPeriod object found.")

run_period = run_periods[0]

# July 20 → July 26
run_period.Begin_Month = 7
run_period.Begin_Day_of_Month = 20

run_period.End_Month = 7
run_period.End_Day_of_Month = 26

print("RunPeriod configured: July 20 - July 26")


# ------------------------------------------------
# 3. Save AS A NEW IDF
# ------------------------------------------------

idf.saveas(OUTPUT_IDF)

print()
print("SUCCESS!")
print("Original model was NOT modified.")
print("New model created:")
print(os.path.abspath(OUTPUT_IDF))