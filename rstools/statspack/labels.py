"""The Stats Pack's output and unit report names, kept apart from the engine so the window can show them without
loading it (rstools.statspack.choices)."""

OUTPUTS = {
    "totals_days": "One workbook: totals for the selected days, then every day's tabs",
    "totals": "One workbook: totals for the selected days only",
    "days": "A separate workbook for each day",
}

UNIT_REPORTS = {"washes": "Washes", "cets": "CETs", "depots": "Depot returns / swaps",      # (the window's ticks
                "captive": "Captive units", "fuel": "Fuel check (171s)",                    # and the run summary)
                "ran": "Diagrams run (PTAC archive)"}
