"""The Stats Pack's output and unit report names, kept apart from the engine so the window can show them without
loading it (rstools.statspack.choices)."""

OUTPUTS = {
    "totals_days": "One workbook: totals for the ticked days, then every day's tabs",
    "totals": "One workbook: totals for the ticked days only",
    "days": "A separate workbook for each day",
}

DASH = " \u2013 "      # an en dash between a sheet title's parts, as in 'Train miles – loaded' (4.37; a title
#                         cannot hold a colon). Packs read back are found by their tab names, which hold none.

UNIT_REPORTS = {"washes": "Washes", "cets": "CETs", "depots": "Depot returns / swaps",      # (the window's ticks
                "captive": "Captive units", "fuel": "Fuel check (171s)",                    # and the run summary)
                "ran": "Diagrams run (PTAC archive)",
                "allowances": "Attach, detach and change-ends times",
                "prep": "Prep and dispose times"}
