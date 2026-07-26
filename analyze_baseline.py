import pandas as pd

CSV_PATH = r"test_output\eplusout.csv"

print("Reading EnergyPlus results...\n")

df = pd.read_csv(CSV_PATH)

print("Rows:", len(df))
print("Columns:", len(df.columns))


# --------------------------------------------------
# Find useful columns
# --------------------------------------------------

temperature_cols = [
    c for c in df.columns
    if "Zone Mean Air Temperature" in c
]

heating_cols = [
    c for c in df.columns
    if "Zone Thermostat Heating Setpoint Temperature" in c
]

cooling_cols = [
    c for c in df.columns
    if "Zone Thermostat Cooling Setpoint Temperature" in c
]

pmv_cols = [
    c for c in df.columns
    if "Zone Thermal Comfort Fanger Model PMV" in c
]

electricity_cols = [
    c for c in df.columns
    if "Electricity:Facility" in c
]


# --------------------------------------------------
# Show what EnergyPlus actually gave us
# --------------------------------------------------

print("\n========== TEMPERATURE COLUMNS ==========")
for c in temperature_cols:
    print(c)

print("\n========== HEATING SETPOINT COLUMNS ==========")
for c in heating_cols:
    print(c)

print("\n========== COOLING SETPOINT COLUMNS ==========")
for c in cooling_cols:
    print(c)

print("\n========== PMV COLUMNS ==========")
for c in pmv_cols:
    print(c)

print("\n========== ELECTRICITY COLUMNS ==========")
for c in electricity_cols:
    print(c)


# --------------------------------------------------
# Basic statistics
# --------------------------------------------------

print("\n\n========== BASELINE SUMMARY ==========\n")

if temperature_cols:
    print("Average zone temperatures:")
    print(df[temperature_cols].mean())

if pmv_cols:
    print("\nAverage PMV:")
    print(df[pmv_cols].mean())

if electricity_cols:
    print("\nElectricity meter totals:")
    print(df[electricity_cols].sum())
# --------------------------------------------------
# Isolate the actual 7-day weather simulation
# --------------------------------------------------

# 7 days × 24 hours = 168 rows
weather_df = df.tail(168).copy()

print("\n========== WEATHER RUN ==========")
print("Weather simulation rows:", len(weather_df))


# --------------------------------------------------
# Baseline summary
# --------------------------------------------------

print("\n========== BASELINE 7-DAY SUMMARY ==========\n")

# Ignore Attic because it isn't an occupied office zone
occupied_temp_cols = [
    c for c in temperature_cols
    if not c.startswith("ATTIC:")
]


if occupied_temp_cols:
    print("Average occupied-zone temperatures:")
    print(weather_df[occupied_temp_cols].mean())


if pmv_cols:
    print("\nAverage PMV:")
    print(weather_df[pmv_cols].mean())


# --------------------------------------------------
# PMV comfort compliance
# --------------------------------------------------

if pmv_cols:

    comfort = (
        (weather_df[pmv_cols] >= -0.5)
        &
        (weather_df[pmv_cols] <= 0.5)
    )

    comfort_percentage = comfort.mean() * 100

    print("\nPMV comfort compliance (%):")
    print(comfort_percentage)


# --------------------------------------------------
# Electricity
# --------------------------------------------------

hourly_electricity_cols = [
    c for c in electricity_cols
    if "(Hourly)" in c
]

if hourly_electricity_cols:

    total_joules = (
        weather_df[hourly_electricity_cols]
        .sum()
        .sum()
    )

    total_kwh = total_joules / 3_600_000

    print("\nTotal electricity:")
    print(f"{total_kwh:.2f} kWh")