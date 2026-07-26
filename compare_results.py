import pandas as pd


BASELINE_CSV = r"baseline_output\eplusout.csv"
CONTROLLED_CSV = r"controlled_output\eplusout.csv"


# --------------------------------------------------
# Load data
# --------------------------------------------------

baseline = pd.read_csv(BASELINE_CSV)
controlled = pd.read_csv(CONTROLLED_CSV)


# Keep only the 7-day weather run
baseline = baseline.tail(168).copy()
controlled = controlled.tail(168).copy()


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def get_columns(df, text):

    return [
        c for c in df.columns
        if text in c
    ]


def electricity_kwh(df):

    cols = [
        c for c in df.columns
        if "Electricity:Facility [J](Hourly)" in c
    ]

    joules = df[cols].sum().sum()

    return joules / 3_600_000


def average_pmv(df):

    cols = get_columns(
        df,
        "Zone Thermal Comfort Fanger Model PMV"
    )

    return df[cols].mean().mean()


def comfort_percentage(df):

    cols = get_columns(
        df,
        "Zone Thermal Comfort Fanger Model PMV"
    )

    comfortable = (
        (df[cols] >= -0.5)
        &
        (df[cols] <= 0.5)
    )

    return comfortable.mean().mean() * 100


def average_temperature(df):

    cols = [
        c for c in df.columns
        if "Zone Mean Air Temperature" in c
        and not c.startswith("ATTIC:")
    ]

    return df[cols].mean().mean()


# --------------------------------------------------
# Calculate
# --------------------------------------------------

baseline_energy = electricity_kwh(baseline)
controlled_energy = electricity_kwh(controlled)

baseline_pmv = average_pmv(baseline)
controlled_pmv = average_pmv(controlled)

baseline_comfort = comfort_percentage(baseline)
controlled_comfort = comfort_percentage(controlled)

baseline_temp = average_temperature(baseline)
controlled_temp = average_temperature(controlled)


savings = (
    (baseline_energy - controlled_energy)
    / baseline_energy
) * 100


# --------------------------------------------------
# Display
# --------------------------------------------------

print("\n========== BASELINE vs CONTROLLED ==========\n")

print(f"Baseline electricity:   {baseline_energy:.2f} kWh")
print(f"Controlled electricity: {controlled_energy:.2f} kWh")

print()
print(f"Energy savings:          {savings:.2f}%")

print()
print(f"Baseline avg temp:       {baseline_temp:.2f} °C")
print(f"Controlled avg temp:     {controlled_temp:.2f} °C")

print()
print(f"Baseline avg PMV:        {baseline_pmv:.3f}")
print(f"Controlled avg PMV:      {controlled_pmv:.3f}")

print()
print(f"Baseline comfort:        {baseline_comfort:.2f}%")
print(f"Controlled comfort:      {controlled_comfort:.2f}%")