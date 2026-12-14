"""Generate the simulated shipment history the Predictions agent learns from.

Deterministic (seed 7). 12 months (2025-07..2026-06), 4 lanes, 15 shipments
per lane-month = 720 rows. Actual transit = planned transit + a per-lane
systematic delay (the signal a learned model can capture and the incumbent
planned-days rule cannot) + a winter slowdown + Gaussian noise.
This is simulated history, labelled as such everywhere it is used.
"""
import json, os, random

LANES = {  # lane: (planned base days, systematic delay days)
    "DEN-DAL": (2.0, 1.4), "CHI-ATL": (3.0, 0.9),
    "SEA-PDX": (1.0, 0.2), "MIA-ORL": (1.0, 0.6),
}
WINTER = {"2025-12": 0.5, "2026-01": 0.7, "2026-02": 0.4}

def main():
    rng = random.Random(7)
    months = [f"{y}-{m:02d}" for y, ms in ((2025, range(7, 13)), (2026, range(1, 7))) for m in ms]
    rows, n = [], 0
    for month in months:
        for lane, (base, bias) in LANES.items():
            for _ in range(15):
                n += 1
                planned = round(base + rng.choice([0, 0, 1]), 2)
                actual = max(0.5, planned + bias + WINTER.get(month, 0.0) + rng.gauss(0, 0.4))
                rows.append({"id": f"HST-{n:04d}", "month": month, "lane": lane,
                             "planned_days": planned, "actual_days": round(actual, 2)})
    out = os.path.join(os.path.dirname(__file__), "..", "data", "shipment_history.json")
    with open(os.path.normpath(out), "w") as f:
        json.dump(rows, f, indent=1)
    print(f"wrote {len(rows)} rows to {out}")

if __name__ == "__main__":
    main()
