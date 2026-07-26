"""
dashboard.py

Builds the "Quantitative Savings Dashboard" deliverable. Reads the
baseline vs controlled EnergyPlus runs (and, if present, the
iteration-by-iteration agent/rule-based log) and produces:

  - dashboard_summary.json  the headline numbers, for the architecture
                             doc / presentation
  - dashboard.png           bar chart of baseline vs AI-driven kWh,
                             plus a per-iteration energy trend if a
                             loop log exists

Usage:
    python dashboard.py
"""

import json
from pathlib import Path

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASELINE_CSV = Path("baseline_output/eplusout.csv")
CONTROLLED_CSV = Path("controlled_output/eplusout.csv")
AGENT_LOG = Path("runs/agent_log.csv")
LOOP_LOG = Path("runs/loop_log.csv")

OUT_JSON = Path("dashboard_summary.json")
OUT_PNG = Path("dashboard.png")

WEATHER_HOURS = 168  # 7-day run: drop the design-day rows at the top of the CSV


def electricity_kwh(df: pd.DataFrame) -> float:
    cols = [c for c in df.columns if "Electricity:Facility [J](Hourly)" in c]
    return df[cols].sum().sum() / 3_600_000


def comfort_percentage(df: pd.DataFrame):
    cols = [c for c in df.columns if "Zone Thermal Comfort Fanger Model PMV" in c]
    if not cols:
        return None
    comfortable = (df[cols] >= -0.5) & (df[cols] <= 0.5)
    return comfortable.mean().mean() * 100


def load_weather_rows(csv_path: Path) -> pd.DataFrame:
    return pd.read_csv(csv_path).tail(WEATHER_HOURS).copy()


def main():
    if not BASELINE_CSV.exists() or not CONTROLLED_CSV.exists():
        raise SystemExit(
            f"Expected {BASELINE_CSV} and {CONTROLLED_CSV} - run the baseline and "
            f"a controlled EnergyPlus simulation first (see README's 'Run it' section)."
        )

    baseline = load_weather_rows(BASELINE_CSV)
    controlled = load_weather_rows(CONTROLLED_CSV)

    baseline_kwh = electricity_kwh(baseline)
    controlled_kwh = electricity_kwh(controlled)
    baseline_comfort = comfort_percentage(baseline)
    controlled_comfort = comfort_percentage(controlled)

    savings_pct = (baseline_kwh - controlled_kwh) / baseline_kwh * 100

    summary = {
        "baseline_kwh": round(baseline_kwh, 2),
        "controlled_kwh": round(controlled_kwh, 2),
        "energy_savings_percent": round(savings_pct, 2),
        "baseline_comfort_percent": round(baseline_comfort, 2) if baseline_comfort is not None else None,
        "controlled_comfort_percent": round(controlled_comfort, 2) if controlled_comfort is not None else None,
    }

    with open(OUT_JSON, "w") as f:
        json.dump(summary, f, indent=2)

    # ---------------- figure ----------------
    log_path = AGENT_LOG if AGENT_LOG.exists() else (LOOP_LOG if LOOP_LOG.exists() else None)
    fig, axes = plt.subplots(1, 2 if log_path else 1, figsize=(12 if log_path else 6, 5))
    axes = axes if log_path else [axes]

    ax0 = axes[0]
    values = [baseline_kwh, controlled_kwh]
    bars = ax0.bar(["Baseline", "AI-driven"], values, color=["#94a3b8", "#22c55e"])
    ax0.set_ylabel("Electricity (kWh, 7-day period)")
    ax0.set_title(f"Energy use \u2014 {savings_pct:.1f}% reduction")
    for b, v in zip(bars, values):
        ax0.text(b.get_x() + b.get_width() / 2, v, f"{v:.0f}", ha="center", va="bottom")

    if log_path:
        log_df = pd.read_csv(log_path)
        kwh_col = "total_kwh" if "total_kwh" in log_df.columns else "electricity_kwh"
        iter_col = log_df.columns[0]
        if kwh_col in log_df.columns:
            per_iter = log_df.groupby(iter_col)[kwh_col].mean()
            ax1 = axes[1]
            ax1.plot(per_iter.index, per_iter.values, marker="o", color="#0ea5e9")
            ax1.set_xlabel("Iteration")
            ax1.set_ylabel("kWh")
            ax1.set_title(f"Energy per control iteration ({log_path.name})")

    plt.tight_layout()
    plt.savefig(OUT_PNG, dpi=150)

    print("=== Eco-Loop Savings Dashboard ===")
    print(json.dumps(summary, indent=2))
    print(f"\nWrote {OUT_JSON} and {OUT_PNG}")


if __name__ == "__main__":
    main()
