"""The issues a berthing chart's cover can name (the line under its title). A module of its own, so the window can
offer them when it opens without loading the chart code (rstools.berthing.auto pulls in the XML, station book and
Stats Pack readers: about 0.14 s of every start, from source)."""

ISSUES = ["Proof 1", "Proof 2", "Proof 3", "Proof 4", "Proof 5", "Proof 6", "Final"]
