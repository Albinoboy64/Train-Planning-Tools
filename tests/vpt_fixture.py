"""Made-up Voyager Plan train exports (VPT) for the tests: one writer and one row maker, so each test file builds
only its own trains. A VPT is comma-separated, in Latin-1, with Windows line ends: a 00 line (the export and its
dates), then each train's 01 line (86 columns as Attune writes them) and its 04 legs (33 columns)."""
from typing import Dict, Iterable

TRAIN = 86       # columns of a train's 01 line
LEG = 33         # columns of a leg's 04 line


def row(width: int, cols: Dict[int, str]) -> str:
    """A line of `width` columns, blank but for cols ({index: text})."""
    out = [""] * width
    for i, text in cols.items():
        out[i] = text
    return ",".join(out)


def write(path, start: str, end: str, rows: Iterable[str]) -> str:
    """The VPT at path: its 00 line for start to end (yyyymmdd), then rows. Returns the path."""
    head = f"00,VoyagerPlanTrainExport,2,20261126152819,AA,{start},{end},"
    with open(path, "w", encoding="latin-1", newline="") as fh:
        fh.write("\r\n".join([head, *rows]) + "\r\n")
    return str(path)
