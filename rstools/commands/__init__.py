"""The command line's commands, by area (TrainPlanningTools.py is the entry point and names each command's
function). A command checks its options before any input is read, imports its engine only then, and ends a failed
run through base._fail."""

COMMANDS = ("stationbook", "reorder", "cwn-split", "cwn-build", "cwn-check", "cwn-periods",
            "date-splits",
            "merge-check", "change-summary",
            "change-check",
            "crowding", "robustness", "statspack",
            "timetable", "section4",
            "berthing", "workings-berthing", "workings-check", "other-trains",
            "associations", "changes-sheet", "running",
            "delays", "late-running", "trains-at", "map-coverage", "stretch-seats", "speed-restrictions",
            "signal-waits", "live-learn",
            "crew-rules", "crew-changes", "crew-reliefs", "crew-cancellations", "crew-check",
            "schedule-check", "timetable-work", "rsid-check",
            "check-pc", "stp-macro",
            "timetable-set", "exchange", "selftest")
