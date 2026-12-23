"""Punctuality on the network from the real train times Live keeps on this PC (Network Rail's train movements,
kept day by day: rstools.livefeed.model, the late running report's tallies, rstools.livefeed.report): each place a
disc coloured by its average minutes late, pale yellow to deep red among the rest. A place with fewer than
MOST_FEW reports is left out, as one late train would colour it."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

from rstools.mapdata.stretches import COLOURS, Stretch, levels

MOST_FEW = 10                       # reports a place needs to be shown


def stretches(places: Dict[str, object], placer, names: Callable[[str], str] = lambda t: t,
              days: str = "") -> Tuple[List[Stretch], int]:
    """The places' tallies (TIPLOC -> report.Tally) as discs. Returns (the discs, places not on the map)."""
    from rstools.naming import plural
    kept = {tip: t for tip, t in places.items() if getattr(t, "reports", 0) >= MOST_FEW}
    mean = {tip: t.minutes / t.reports for tip, t in kept.items()}      # type: ignore[attr-defined]
    level = levels(list(mean.values()))
    out: List[Stretch] = []
    lost = 0
    for tip, t in kept.items():
        spot = placer.place(tip)
        if spot is None:
            lost += 1
            continue
        share = 100.0 * t.on_time / t.reports                         # type: ignore[attr-defined]
        card = [(f"Punctuality: {names(tip)}", "title"),
                (f"{share:.0f}% on time of {plural(t.reports, 'report')} "   # type: ignore[attr-defined]
                 f"({plural(len(t.trains), 'train')})", ""),                  # type: ignore[attr-defined]
                (f"Average {mean[tip]:.1f} min late; the most {plural(t.most, 'minute')}", ""),  # type: ignore[attr-defined]
                (f"More than 5 minutes late: {plural(t.late_more, 'report')}", "")]  # type: ignore[attr-defined]
        if days:
            card.append((f"From Live trains' kept times, {days}", ""))
        out.append(Stretch("punctuality", [spot], level(mean[tip]) if mean[tip] > 0 else 0, card, COLOURS))
    out.sort(key=lambda s: s.level)
    return out, lost


def tallies(stop: Callable[[], bool] = lambda: False) -> Tuple[Dict[str, object], str]:
    """Every place's tally from the days kept, and the days ('01/12/2026 to 10/12/2026'; '' when none)."""
    from rstools.livefeed import model, report
    seen: List[str] = []

    def movements():
        for day in model.kept_by_day(stop=stop):
            if stop():
                return
            for m in day:
                yield m
    places, _hours, days = report._tally(movements(), None)
    seen = [f"{d[8:10]}/{d[5:7]}/{d[:4]}" for d in sorted(days)]
    span = f"{seen[0]} to {seen[-1]}" if len(seen) > 1 else (seen[0] if seen else "")
    return dict(places), span


def summary(shown: List[Stretch], places: Dict[str, object], days: str, lost: int) -> str:
    from rstools.naming import plural
    if not places:
        return ("No live times are kept yet: switch Live trains on, and the real times are kept as trains run.")
    text = (f"Punctuality from Live trains' kept times{(', ' + days) if days else ''}: "
            f"{plural(len(shown), 'place')} shown (each with at least {MOST_FEW} reports)")
    if lost:
        text += f"; {plural(lost, 'place')} not on the map"
    return text + "."


def most(found: Dict[str, object]) -> Optional[str]:
    """The place with the most reports (for tests and the status line)."""
    return max(found, key=lambda tip: getattr(found[tip], "reports", 0), default=None)
