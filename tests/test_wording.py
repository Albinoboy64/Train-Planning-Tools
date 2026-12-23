"""3.38.8: clearing remembered inputs, the built-in chart's wording, counts with the right plural, and suggestion
lists that close when the task or tab changes. Synthetic data only."""
import gzip
import json
import os
import re
import sys


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_clear_options_empties_remembered_inputs_and_keeps_defaults():
    from cwn_compare.options import Options
    from rstools import remembered
    o = Options()
    o.original, o.updated, o.output_dir, o.book_station = "a.xlsx", "b.xlsx", "C:\\out", "Brighton"
    o.berth_leave_out, o.berth_add = {"SNGX": ["Barnham"]}, {"TLGN": ["Bedford"]}
    o.recent = {"cwn": ["x.xlsx"]}
    o.berth_files = {"berth_make": ["p.xml"]}
    o.colour, o.theme, o.text_size, o.book_group, o.output_type = "00FF00", "dark", "large", "SNGX", "acwn"
    o.saved = {"k": {"tab": 0, "state": {}}}
    o.mode, o.categories["PLATFORM"]["cwn"] = "batch", False
    remembered.clear_options(o)
    fresh = Options()
    for name in remembered.OPTION_FIELDS:
        assert getattr(o, name) == getattr(fresh, name), name
    assert (o.colour, o.theme, o.text_size, o.book_group, o.output_type, o.mode) == \
        ("00FF00", "dark", "large", "SNGX", "acwn", "batch")
    assert o.saved and o.categories["PLATFORM"]["cwn"] is False
    assert "No input or output files are deleted" in remembered.question()


def test_clear_fields_are_real_options():
    from cwn_compare.options import Options
    from rstools import remembered
    assert all(hasattr(Options(), n) for n in remembered.OPTION_FIELDS)


def _layout_text():
    from rstools.berthing import layout
    with gzip.open(layout.DEFAULT_FILE, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    out = []

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            out.append(o)
    walk(data)
    return out


def test_built_in_layout_wording():
    """The hand-typed text of the built-in chart is spelt correctly: 'outberth' as one word, no 'ATTATCH',
    'FUTHER' or '1s a', no double spaces."""
    text = _layout_text()
    joined = "\n".join(text)
    assert "outberth" in joined.lower()
    for bad in ("Out Berth", "out berth", "ATTATCH", "Attatch", "FUTHER", "1s a ", "indicated coupled", "en-route",
                "Walk Way", "377'S", "dual Voltage"):
        assert bad not in joined, bad
    assert not [t for t in text if "  " in t]


def test_built_in_sheets_still_find_their_berths():
    """Renamed sheets (St Leonards, RDH Up Tonb Sdg) still match the berth list."""
    from rstools.berthing import layout, mapping
    locations = mapping.load()
    lay = layout.load_default()
    found = {s.name: sum(1 for b in s.blocks if locations.berth(s.name, b.label)) for s in lay.sheets
             if isinstance(s, layout.GridSheet)}
    assert found["St Leonards"] > 0 and found["RDH Up Tonb Sdg"] > 0


def test_plural_and_agree():
    from rstools.naming import agree, plural
    assert f"{plural(1, 'unit')} {agree(1, 'does', 'do')}" == "1 unit does"
    assert f"{plural(3, 'unit')} {agree(3, 'does', 'do')}" == "3 units do"
    assert plural(2, "headcode mismatch") == "2 headcode mismatches"


def test_no_count_with_s_in_brackets_followed_by_a_verb():
    """Output text never says '1 unit(s) do': counts are written with the right singular or plural."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    verbs = r"(?:do|does|have|has|are|is|were|was|go|goes|need|needs|berth|end|start|name|point|form|differ|belong)"
    pattern = re.compile(r"\{[^{}]+\} (?:[A-Za-z-]+ )*[A-Za-z-]+\(s\)[^\"{]* " + verbs + r"\b")
    bad = []
    for folder in ("rstools", "cwn_compare"):
        for dirpath, _dirs, files in os.walk(os.path.join(root, folder)):
            for f in files:
                if f.endswith(".py"):
                    with open(os.path.join(dirpath, f), encoding="utf-8") as fh:
                        for n, line in enumerate(fh, 1):
                            if pattern.search(line):
                                bad.append(f"{f}:{n}")
    assert not bad, bad


def test_old_menu_names_are_not_shown():
    """The Words guide in CLAUDE.md: one name for each thing. 'Load/Save' became 'Saved settings' (3.42.97) and the
    resets 'Back to built-in'; text shown in the window uses the new names only (comments may say what was)."""
    import io
    import pathlib
    import tokenize
    old = ("Load/Save", "Back to default", "Reset to defaults")
    root = pathlib.Path(__file__).resolve().parent.parent
    found = []
    for path in [root / "TrainPlanningTools.py"] + sorted((root / "rstools").rglob("*.py")) \
            + sorted((root / "cwn_compare").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.STRING and any(o in tok.string for o in old):
                found.append(f"{path.name}:{tok.start[0]}")
    assert not found, found


def test_side_by_sides_run_button_says_what_the_task_does_as_on_its_own_tab():
    """Audit 3 (DOC-1), and the owner's choice in 4.37: the run button says what the task does, in the same words on
    its own tab and in Side by side (rstools.sidebyside.choices.run_text): Add new round / Add round of changes for the
    two tasks that add a round, and the tool page's own button for a task a tool page also runs."""
    from rstools.sidebyside.adapters import MODE_GROUPS
    from rstools.sidebyside.choices import run_text
    from rstools.statspack.choices import MODES as STATS_MODES
    tasks = dict(t for _g, group in MODE_GROUPS for t in group)
    words = {m: run_text(m, t) for m, t in tasks.items()}
    assert words["cwn_round"] == "Add new round"
    assert words["berth_round"] == "Add round of changes"
    assert words["cwn"] == "Compare two CWNs or platform workings"
    assert words["sp_plans"] == STATS_MODES["plans"][1] == "Compare plans"
    assert words["units"] == STATS_MODES["units_compare"][1] and words["capacity"] == STATS_MODES["seats_compare"][1]
    assert words["timetables"] == "Check against Network Rail" and words["running"] == "Check running"
    assert words["berth_next"] == "Create next-day diagram numbers"
    assert all(w.startswith("Check") for m, w in words.items() if tasks[m].startswith("Check"))
