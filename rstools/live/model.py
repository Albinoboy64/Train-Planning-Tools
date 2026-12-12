"""What the Live View shows, whatever was compared: a list of items (trains / rows), each with a
side-by-side table of its details and the differences marked."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

# item states (filtering and colours)
SAME, CHANGED, ADDED, REMOVED, ISSUE = "same", "changed", "added", "removed", "issue"
DIFF_STATES = (CHANGED, ADDED, REMOVED, ISSUE)
# a mark for each kind of difference, so a detail row does not say it by colour alone (IMP-15)
STATE_MARK = {CHANGED: "~", ADDED: "+", REMOVED: "-", ISSUE: "?"}


def marked(cells: List[str], width: int, state: str) -> List[str]:
    """A detail row's values for the table: its cells filled out to `width` columns, then the mark for its state
    (the mark is shown first, but kept last so the first value stays the row's own first cell)."""
    out = [str(c) for c in cells][:width]
    return out + [""] * (width - len(out)) + [STATE_MARK.get(state, "")]


@dataclass
class LiveRow:
    cells: List[str]                    # what is shown in each detail column
    state: str = SAME                   # SAME / CHANGED / ADDED / REMOVED / ISSUE, or 'muted' (not compared)
    group: str = ""                     # 'details': a train-detail row (shown under a heading that folds)


@dataclass
class LiveItem:
    key: str                            # stable across refreshes (keeps the selection)
    group: str                          # section / location tab / stats tab
    label: str                          # train or row name
    state: str                          # SAME / CHANGED / ADDED / REMOVED / ISSUE
    status: str                         # short text for the list ('Platform changed', 'Missing from GTR'...)
    rows: List[LiveRow] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)      # the differences in words (as in the report)
    order: int = 0
    versions: tuple = field(default=(), compare=False, repr=False)  # the two trains compared (original, updated),
    names: tuple = field(default=(), compare=False, repr=False)     # ... and what each side is called
    where: tuple = field(default=(), compare=False, repr=False)     # the places it is at (TIPLOCs or names), for
    #                                                                 the network (rstools.mapdata.marks)

    def signature(self) -> tuple:
        """Changes when anything shown for the item changes (to mark items updated by a refresh)."""
        return (self.state, self.status, tuple((tuple(r.cells), r.state) for r in self.rows), tuple(self.notes))


@dataclass
class LiveResult:
    title: str
    columns: List[str]                  # detail table headings
    items: List[LiveItem]
    warnings: List[str] = field(default_factory=list)
    counts: Dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        seen: Dict[str, int] = {}
        for it in self.items:          # two items with one key would show as one: the later ones are numbered
            n = seen[it.key] = seen.get(it.key, 0) + 1
            if n > 1:
                while f"{it.key}#{n}" in seen:
                    n += 1
                it.key = f"{it.key}#{n}"
                seen[it.key] = 1
        if not self.counts:
            for it in self.items:
                self.counts[it.state] = self.counts.get(it.state, 0) + 1


PAIRED = "paired"                       # Check for differences off: put side by side, not judged


def view(result: LiveResult, ignore_source_only: bool = False, check: bool = True,
         word: str = "trains") -> LiveResult:
    """The result as the Live View should show it.

    ignore_source_only: leave out trains / rows that are only in the source (the first file: the
    original or the reference) and not in the file compared with it, e.g. trains outside a print that
    only covers part of a timetable.
    check=False: Check for differences off: matched trains are just put side by side for checking by eye
    (state PAIRED, nothing coloured or described as a difference). Trains found on one side only are
    still listed, so nothing can be missed. `word`: what the items are, in the notes (trains, items)."""
    if not ignore_source_only and check:
        return result
    items = []
    for it in result.items:
        if ignore_source_only and it.state == REMOVED:
            continue
        if not check and it.state in (SAME, CHANGED, ISSUE):
            it = LiveItem(it.key, it.group, it.label, PAIRED, "Paired (check by eye)",
                          [LiveRow(r.cells, SAME if r.state != "muted" else r.state, r.group) for r in it.rows], [],
                          it.order, it.versions, it.names, it.where)
        items.append(it)
    notes = list(result.warnings)
    if ignore_source_only:
        notes.append(f"{word[:1].upper() + word[1:]} only in the first file (the original or reference) are left out.")
    if not check:
        notes.append(f"Check for differences is off: {word} are paired for checking by eye, and differences are not "
                     "marked.")
    return LiveResult(result.title, result.columns, items, notes)


def step_target(keys: List[str], states: Dict[str, str], current: str, direction: int,
                every: bool = False) -> Optional[str]:
    """The row Next (direction 1) or Previous (-1) goes to from `current`, wrapping round: the next row with a
    difference, or (every=True: differences are not being checked, or the list shows no difference rows) simply
    the next row listed. None when there is nowhere to go."""
    if not keys:
        return None
    every = every or not any(states.get(k) in DIFF_STATES for k in keys)
    i = keys.index(current) if current in keys else -1
    for j in range(1, len(keys) + 1):
        k = keys[(i + direction * j) % len(keys)]
        if every or states.get(k) in DIFF_STATES:
            return k
    return None
