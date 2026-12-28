"""The STP macro workbook (rstools/stpmacro): made by Excel through PowerShell, here with a stand-in for Excel's
run, so no Excel is needed. What Excel itself makes is checked by hand on a PC with Excel (the owner's work PC)."""
import collections
import os
import re
from types import SimpleNamespace

import pytest

from rstools import stpmacro
from stpmacro_support import NEEDS_LIBREOFFICE, own_folders


MODULES = ["Berthing.bas", "ChartIssues.bas", "Common.bas", "DiffRead.bas", "Differences.bas", "Front.bas",
           "Missing.bas", "Platforms.bas", "RsidRules.bas", "Trial.bas", "XmlRead.bas"]


def _excel(lines, save=True, **extra):
    """A stand-in for rstools.checkpc.excel.run: saves a file where it is told (when `save`) and says `lines`."""
    seen: dict = {}

    def run(script, env, timeout, dialogs=False):
        seen.update(env=env, script=script)
        if save:
            with open(env["TPT_MACRO_OUT"], "wb") as fh:
                fh.write(b"PK made")
        return SimpleNamespace(lines=lines, started=True, timed_out=False, **extra)
    return run, seen


def test_the_modules_ship_as_plain_ascii_with_their_names():
    found = stpmacro.modules()
    assert [os.path.basename(m) for m in found] == MODULES
    every = b""
    for path in found:
        with open(path, "rb") as fh:
            text = fh.read()
        text.decode("ascii")                                     # (Excel's import reads the PC's code page)
        name = os.path.splitext(os.path.basename(path))[0].encode()
        assert text.startswith(b'Attribute VB_Name = "' + name + b'"')
        every += text
    for sub in (b"Sub SetUp(", b"Sub RunTrial()", b"Sub CheckPlatformWorkings()", b"Function CheckWorkings("):
        assert every.count(sub) == 1


def test_no_name_is_used_that_is_also_a_module_s_name():
    """VBA's names ignore case, so Excel's compiler takes a name spelt as a module's (Common's FRONT for the Front
    module) as the module and stops: 'Expected variable or procedure, not module' (5.0.5; LibreOffice ran it)."""
    texts = {}
    for path in stpmacro.modules():
        with open(path, encoding="ascii") as fh:
            texts[os.path.splitext(os.path.basename(path))[0]] = fh.read()
    names = {m.lower() for m in texts}
    clashes = []
    for module, text in texts.items():
        for n, line in enumerate(text.splitlines(), 1):
            if line.startswith("Attribute "):
                continue
            code = re.sub(r'"[^"]*"', '""', line).split("'")[0]
            for word in re.findall(r"(?<![.\w])[A-Za-z_]\w*(?!\s*\.)", code):   # (Module.Name is fine)
                if word.lower() in names:
                    clashes.append(f"{module}.bas:{n}: {word}")
    assert clashes == []


_PROC = re.compile(r"^\s*(Public |Private )?(?:Sub|Function)\s+(\w+)\s*\((.*?)\)(?:\s+As\s+\w+)?\s*$", re.I)


def _vba_lines(text):
    """A module's lines with ' _' continuations joined, strings emptied and comments taken off."""
    out, buf = [], ""
    for line in text.splitlines():
        buf = (buf + " " + line.strip()) if buf else line
        if re.search(r"\s_\s*$", line):
            buf = re.sub(r"\s_\s*$", "", buf)
            continue
        out.append(re.sub(r'"[^"]*"', '""', buf).split("'")[0])
        buf = ""
    return out


def _typed(decl):
    """(name, type, is an array) of 'ByVal x As Long', 'list() As String', 'v'."""
    m = re.match(r"\s*(?:Optional\s+)?(?:ByVal\s+|ByRef\s+)?(\w+)(\([^)]*\))?(?:\s+As\s+(?:New\s+)?(\w+))?", decl)
    return (m.group(1).lower(), (m.group(3) or "variant").lower(), bool(m.group(2))) if m else None


def _one_item(text):
    """How many (...) follow each other in `text` when that is all it holds: '(i)(2)' is 2, '(i) & x' is 0."""
    depth = n = 0
    for ch in text:
        if depth == 0 and ch != "(":
            return 0
        depth += (ch == "(") - (ch == ")")
        n += ch == ")" and depth == 0
    return n


def test_no_variable_is_passed_to_a_byref_argument_of_another_type():
    """Excel's compiler refuses a variable passed to a typed ByRef argument when the variable is declared another
    type ('ByRef argument type mismatch'); LibreOffice, which runs the checks, accepts it (5.0.6). An item of a
    Variant's array is a Variant too, and a module's own variables count (5.0.40: Excel would run neither Check
    platform workings nor Find missing activities)."""
    mods = {}
    for path in stpmacro.modules():
        with open(path, encoding="ascii") as fh:
            mods[os.path.basename(path)[:-4]] = _vba_lines(fh.read())
    procs = {}                                         # (module or None for Public, name) -> params
    for mod, lines in mods.items():
        for line in lines:
            m = _PROC.match(line)
            if m:
                params = []
                for decl in filter(None, (x.strip() for x in m.group(3).split(","))):
                    t = _typed(decl)
                    params.append((bool(re.match(r"(Optional\s+)?ByVal\b", decl, re.I)),) + t[1:])
                procs[(None if (m.group(1) or "Public ").startswith("Public") else mod, m.group(2).lower())] = params
    found = []
    for mod, lines in mods.items():
        whole, scope, inside = {}, {}, False
        for line in lines:
            m = _PROC.match(line)
            if m:
                inside = True
                scope = {**whole, **{t[0]: t[1:] for t in map(_typed, filter(None, m.group(3).split(","))) if t}}
                continue
            if not inside:
                d = re.match(r"\s*(?:Private|Public|Dim)\s+(?!Const\b|Type\b|Declare\b|Enum\b)(.*)", line)
                if d:
                    whole.update({t[0]: t[1:] for t in map(_typed, d.group(1).split(",")) if t})
                continue
            for d in re.finditer(r"\b(?:Dim|Static)\s+(.*)", line):
                scope.update({t[0]: t[1:] for t in map(_typed, d.group(1).split(",")) if t})
            for (owner, name), params in procs.items():
                if owner not in (None, mod) or name in scope:
                    continue
                for call in re.finditer(r"(?<![.\w])" + name + r"\b(\s*\(|\s+(?=\w))", line, re.I):
                    args, depth, cur = [], 0, ""
                    for ch in line[call.end():]:
                        depth += (ch == "(") - (ch == ")")
                        if depth < 0 or (ch == ":" and depth == 0):
                            break
                        if ch == "," and depth == 0:
                            args.append(cur)
                            cur = ""
                        else:
                            cur += ch
                    args.append(cur)
                    for (byval, typ, arr), arg in zip(params, (a.strip().lower() for a in args)):
                        have = scope.get(arg)
                        item = re.match(r"(\w+)\s*\(", arg)
                        if item and scope.get(item.group(1)) and _one_item(arg[item.end() - 1:]):
                            kept, is_list = scope[item.group(1)]     # an item of it: found(i), or found(i)(2)
                            nested = _one_item(arg[item.end() - 1:]) > 1
                            have = ("variant" if nested or not is_list else kept, False)
                        if have and not byval and (typ != "variant" or arr) and have != (typ, arr):
                            found.append(f"{mod}.bas: {name}({arg}) {have} for {(typ, arr)}: {line.strip()[:90]}")
    assert found == [], "\n".join(found)


def test_it_saves_a_new_xlsm_and_never_over_one_already_there(tmp_path):
    run, seen = _excel(["PID 1", "SAVED"])
    first = stpmacro.build(str(tmp_path), run=run)
    second = stpmacro.build(str(tmp_path), run=run)
    assert os.path.basename(first) == "STP macro workbook.xlsm"
    assert os.path.basename(second) == "STP macro workbook (2).xlsm"
    assert sorted(os.listdir(tmp_path)) == ["STP macro workbook (2).xlsm", "STP macro workbook.xlsm"]
    modules = seen["env"]["TPT_MACRO_MODULES"].split("|")
    assert [os.path.basename(m) for m in modules] == MODULES
    assert not any(os.path.exists(m) for m in modules)           # (the CRLF copies are removed)
    assert seen["env"]["TPT_MACRO_VERSION"] and "SaveAs($out, 52)" in seen["script"]
    assert "$env:TPT_MACRO_DATA" in seen["script"] and not os.path.exists(seen["env"]["TPT_MACRO_DATA"])


@pytest.mark.parametrize("lines, words", [
    (["BLOCKED Class not registered"], "Excel could not be started"),
    (["PID 1", "NO-ACCESS"], "Trust access to the VBA project object model"),
    (["PID 1", "ERROR The macro could not be run"], "Excel could not make the STP macro workbook: The macro"),
    (["SHARED"], "Excel is already open"),
])
def test_each_problem_is_said_in_plain_words_and_leaves_no_file(tmp_path, lines, words):
    run, _seen = _excel(lines, save=True)
    with pytest.raises(stpmacro.MacroError, match=words):
        stpmacro.build(str(tmp_path), run=run)
    assert os.listdir(tmp_path) == []                            # (the half-made temporary file is removed)


def test_a_timed_out_excel_is_reported(tmp_path):
    def run(script, env, timeout, dialogs=False):
        return SimpleNamespace(lines=["PID 1"], started=True, timed_out=True)
    with pytest.raises(stpmacro.MacroError, match="took too long"):
        stpmacro.build(str(tmp_path), run=run)


def test_the_command_line_check_lists_the_modules(capsys):
    import TrainPlanningTools as tpt
    tpt.stp_macro_cli(["--check"])
    assert capsys.readouterr().out.strip() == "Macro modules: " + ", ".join(MODULES)


def test_audit5_an_excel_already_open_is_left_alone(tmp_path):
    """The script uses only an Excel it started: one already open (the planner's own) is never hidden or used."""
    run, seen = _excel(["SHARED"], save=False)
    with pytest.raises(stpmacro.MacroError, match="Close every Excel window"):
        stpmacro.build(str(tmp_path), run=run)
    assert "if ($new.Count -eq 0) { Say 'SHARED'" in seen["script"]


def test_audit5_excel_s_error_carries_no_path_or_name(tmp_path):
    def run(script, env, timeout, dialogs=False):
        return SimpleNamespace(lines=["PID 1", f"ERROR Cannot access '{env['TPT_MACRO_OUT']}'."], started=True,
                               timed_out=False)
    with pytest.raises(stpmacro.MacroError) as err:
        stpmacro.build(str(tmp_path), run=run)
    assert str(tmp_path) not in str(err.value) and "~tpt" not in str(err.value)


def test_audit5_a_name_taken_meanwhile_is_said_in_plain_words(tmp_path, monkeypatch):
    from rstools import fsutil
    run, _seen = _excel(["PID 1", "SAVED"])

    def taken(tmp, final):
        raise FileExistsError(final)
    monkeypatch.setattr(fsutil, "move_new", taken)
    with pytest.raises(stpmacro.MacroError, match="Another file took the name"):
        stpmacro.build(str(tmp_path), run=run)
    assert os.listdir(tmp_path) == []


def test_stage14_the_data_sheet_carries_the_tpr_lengths_margins_and_fleet(tmp_path, monkeypatch):
    """What the macros read from the app: each station's TPR lengths and the margin worked out for each platform a
    TPR row covers (the app's own margin_for), the fleet's lengths and the default margin, as plain ASCII lines."""
    import gzip
    import json
    from rstools.trackmap import lengths as TL
    own_folders(monkeypatch, tmp_path)
    TL._CACHE.clear()
    os.makedirs(os.path.dirname(TL.store_path()), exist_ok=True)
    with gzip.open(TL.store_path(), "wt", encoding="utf-8") as fh:
        json.dump({"london victoria central": {"name": "London Victoria (Central)", "platforms": {"12": 150.0},
                                               "berths": {}, "turns": [],
                                               "reoccupy": [["Platforms 9 to 12 7*", 7.0],
                                                            ["A second train in Platforms 5 and 6 8\u00bd", 8.5]]}}, fh)
    TL._CACHE.clear()
    try:
        lines = stpmacro.data_lines()
    finally:
        TL._CACHE.clear()
    assert lines[0] == "setting\tdefault_margin\t3"
    vic = [x for x in lines if x.startswith(("length\t", "margin\t")) and "\tVictoria\t" in x]
    assert vic == ["length\tVictoria\t12\t150", "margin\tVictoria\t5\t8.5", "margin\tVictoria\t6\t8.5",
                   "margin\tVictoria\t9\t7", "margin\tVictoria\t10\t7", "margin\tVictoria\t11\t7",
                   "margin\tVictoria\t12\t7"]
    assert "fleet\t377/4\t80.77\t4" in lines                  # (the built-in fleet list)
    "\n".join(lines).encode("ascii")
    path = stpmacro.write_data(str(tmp_path))
    with open(path, "rb") as fh:
        assert fh.read().count(b"\r\n") == len(lines)


@NEEDS_LIBREOFFICE
def test_the_macro_takes_a_part_of_a_stations_lengths_as_the_app_does(tmp_path, monkeypatch):
    """A platform's length under a side of the station in the TPRs (26 Dec 2026, the owner; all invented): the macro and
    the app both list the train too long for it, and nothing from the place with a similar name."""
    import macro_check_fn5
    import test_workings_check as T
    from cwn_compare import workings_check as W
    from rstools.trackmap import lengths as TL
    import workings_fixture as wf
    own_folders(monkeypatch, tmp_path)
    T.quillby(monkeypatch)
    try:
        src, out = str(tmp_path / "Victoria.xlsx"), str(tmp_path / "run")
        wf.make(src, "victoria", edit=T._faults)
        assert macro_check_fn5.check_workings(src, out) == []            # (the same findings, each on the same cell)
        assert [f.plat for f in W.run(src, out).findings if f.kind == W.LONG] == ["12F"]
    finally:
        TL._CACHE.clear()


@NEEDS_LIBREOFFICE
def test_the_macro_counts_a_train_across_0300_on_both_days_as_the_app_does(tmp_path, monkeypatch):
    """(28 Dec 2026, the owner; all invented) A train due after midnight and leaving after 03:00 is in its platform to
    the end of its day and at the start of the next: the macro and the app list the same clashes."""
    import macro_check_fn5
    import test_workings_check as T
    from cwn_compare import workings_check as W
    import workings_fixture as wf
    own_folders(monkeypatch, tmp_path)
    src, out = str(tmp_path / "Victoria.xlsx"), str(tmp_path / "run")
    wf.make(src, "victoria", edit=T._across)
    assert macro_check_fn5.check_workings(src, out) == []                # (the same findings, each on the same cell)
    assert [(f.train, f.other) for f in W.run(src, out).findings if f.plat == "9"] == [("1Z03", "1Z01"),
                                                                                       ("1Z05", "1Z01")]


@NEEDS_LIBREOFFICE
def test_the_macro_uses_a_part_of_a_stations_margins_as_the_app_does(tmp_path, monkeypatch):
    """Re-occupation margins under a side of the station in the TPRs (26 Dec 2026, the owner; all invented): the macro
    and the app list the same trains. Where the TPR was kept without them, the macro's summary says so."""
    import macro_check_fn5
    import test_workings_check as T
    from cwn_compare import workings_check as W
    from rstools.trackmap import lengths as TL
    import workings_fixture as wf
    own_folders(monkeypatch, tmp_path)
    T.quillby(monkeypatch, T.MARGINS)
    try:
        src, out = str(tmp_path / "Victoria.xlsx"), str(tmp_path / "run")
        wf.make(src, "victoria", edit=T._faults)
        assert macro_check_fn5.check_workings(src, out) == []            # (the same findings, each on the same cell)
        assert any("is 41 minutes" in f.detail for f in W.run(src, out).findings)
        T.quillby(monkeypatch)
        os.makedirs(tmp_path / "old")
        said = macro_check_fn5.run_vba(stpmacro.modules(), [
            ("Front", "SetUp", ["9.9", stpmacro.write_data(str(tmp_path / "old"))]),
            ("Platforms", "CheckWorkings", [src, str(tmp_path / "old" / "copy.xlsx")])], str(tmp_path / "old"))
        assert "made without the TPRs' re-occupation margins for Victoria, so 3 minutes was used" in str(said[1])
    finally:
        TL._CACHE.clear()


@NEEDS_LIBREOFFICE
def test_stage14_the_macro_finds_what_the_app_finds_in_platform_workings(tmp_path, monkeypatch):
    """Function 5 run as VBA (in LibreOffice) and by the app on made-up workings with every kind of fault: the same
    summary and findings, each marking the same cell (packaging/macro_check_fn5.py)."""
    import macro_check_fn5
    import test_workings_check as T
    from cwn_compare import workings_check
    import workings_fixture as wf
    own_folders(monkeypatch, tmp_path)
    src = str(tmp_path / "Victoria.xlsx")
    wf.make(src, "victoria", edit=T._faults)
    assert macro_check_fn5.check_workings(src, str(tmp_path / "run")) == []
    # the same faults every day: each finding's cell is its own day's (5.0.44: the check once took the first day's)
    daily = str(tmp_path / "Every day.xlsx")
    wf.make(daily, "victoria", edit=lambda _day, rows: T._faults("MO", rows))
    assert macro_check_fn5.check_workings(daily, str(tmp_path / "run2")) == []
    # no train with a platform: said, and not left as "nothing found"
    empty = str(tmp_path / "No platforms.xlsx")
    wf.make(empty, "victoria", edit=lambda _day, rows: [{**r, "plat": ""} if "plat" in r else r for r in rows])
    assert "Nothing was checked: no train on the day tabs has a platform and times." in \
        workings_check.run(empty, str(tmp_path)).unchecked
    assert macro_check_fn5.check_workings(empty, str(tmp_path / "run3")) == []


def test_a_message_box_excel_stopped_at_is_said_at_once(tmp_path):
    # (18 Dec 2026) the owner: "nothing happens". Hidden, Excel waited on a message box until the time limit; now
    # the run looks for one (dialogs=True) and the window says what Excel said, with no path in it
    seen = {}

    def run(script, env, timeout, dialogs=False):
        seen["dialogs"] = dialogs
        return SimpleNamespace(lines=["PID 1"], started=True, timed_out=True,
                               dialog=f"Microsoft Visual Basic: Cannot open '{env['TPT_MACRO_DATA']}'")
    with pytest.raises(stpmacro.MacroError) as err:
        stpmacro.build(str(tmp_path), run=run)
    assert seen["dialogs"] is True
    said = str(err.value)
    assert said.startswith("Excel stopped at a message") and "Microsoft Visual Basic: Cannot open" in said
    assert str(tmp_path) not in str(err.value) and "tpt-macro-" not in str(err.value)
    assert not list(tmp_path.iterdir())


def test_the_stock_tools_task_runs_the_build_and_says_what_stopped_it(monkeypatch, tmp_path):
    """Stock Tools > Create the STP macro workbook (moved from the Help menu, 18 Dec 2026): the job runs build with
    the output folder and name, and Excel's own stop is said as the task's error."""
    import queue

    from cwn_compare import stock_jobs, stock_state
    from cwn_compare.options import Options
    from cwn_compare.stock_specs import BERTH_MODES, STOCK_TASKS
    assert ("stp_macro", "Create the STP macro workbook") in STOCK_TASKS and BERTH_MODES["stp_macro"][1] == []
    assert stock_state.task_name("stp_macro") == "STP macro workbook"
    got = {}

    def build(out_dir, name, log=None):
        got.update(out=out_dir, name=name)
        return str(tmp_path / "STP macro workbook.xlsm")
    monkeypatch.setattr(stpmacro, "build", build)
    o = Options(mode="stp_macro", output_dir=str(tmp_path), output_name="Mine")
    q: queue.Queue = queue.Queue()
    stock_jobs.berthing("stp_macro", [], o, q)
    kind, res = q.get_nowait()
    assert kind == "berth_done" and res.chart.endswith(".xlsm") and got == {"out": str(tmp_path), "name": "Mine"}

    def stopped(out_dir, name, log=None):
        raise stpmacro.MacroError(stpmacro.STOPPED.format("Compile error"))
    monkeypatch.setattr(stpmacro, "build", stopped)
    stock_jobs.berthing("stp_macro", [], o, q)
    kind, said = q.get_nowait()
    assert kind == "error" and "Excel said: Compile error" in said


@NEEDS_LIBREOFFICE
def test_the_data_sheet_s_index_finds_what_a_search_of_every_row_finds(tmp_path, monkeypatch):
    """Common.DataValue looks rows up by an index made once (5.0.9; it read every row each time): every kind and
    key the app writes gives the first row a search of every row gives, with and without its second key. Kinds of
    over 200 rows (the RSID lists, which repeat no key) are sampled, every 40th row: LibreOffice empties the index
    between calls, so each call here makes it again, where Excel makes it once."""
    import macro_check
    own_folders(monkeypatch, tmp_path)
    lines = stpmacro.data_lines()
    sizes = collections.Counter(line.split("\t")[0] for line in lines)
    assert sizes["rsid_place"] > 200 and len(sizes) > 10       # (what is sampled is there to sample)
    seen: collections.Counter = collections.Counter()
    kept = []
    for line in lines:
        kind = line.split("\t")[0]
        seen[kind] += 1
        if sizes[kind] <= 200 or seen[kind] % 40 == 1:
            kept.append(line)
    data = str(tmp_path / "data.txt")
    with open(data, "w", encoding="ascii", newline="\r\n") as fh:
        fh.write("\n".join(kept) + "\n")
    rows = [line.split("\t") for line in kept]
    assert {r[0] for r in rows} == set(sizes)
    calls, want, asked = [("Front", "SetUp", ["5.0.8", data])], [], set()
    for row in rows:
        for key2 in ("", row[2] if len(row) > 2 else ""):
            if (row[0], row[1].lower(), key2.lower()) in asked:
                continue
            asked.add((row[0], row[1].lower(), key2.lower()))
            first = next(r for r in rows if r[0] == row[0] and r[1].lower() == row[1].lower()
                         and (key2 == "" or (r[2] if len(r) > 2 else "").lower() == key2.lower()))
            calls.append(("Common", "DataValue", [row[0], row[1], key2, 4, "?"]))
            want.append(first[3] if len(first) > 3 else "")
    calls.append(("Common", "DataValue", ["fleet", "no such unit", "", 4, "?"]))
    want.append("?")
    os.makedirs(tmp_path / "run")
    got = macro_check.run_vba(stpmacro.modules(), calls, str(tmp_path / "run"))[1:]
    assert [str(g) for g in got] == want


def _said_by_the_macros():
    """Each module's lines of code, its comments left out."""
    for path in stpmacro.modules():
        with open(path, encoding="ascii") as fh:
            yield os.path.basename(path), [x for x in fh.read().splitlines() if not x.lstrip().startswith("'")]


def test_phase7_the_macros_speak_in_the_apps_words():
    """(5.0.36) One wording for each situation, from Common.bas and XmlRead.bas, and the app's own for a missing file
    and an XML it cannot use."""
    from rstools.fsutil import no_file
    texts = {name: "\n".join(lines) for name, lines in _said_by_the_macros()}
    every = "\n".join(texts.values())
    for was in ("This file could not be found", "The macro stopped", "in Excel first", "sheet first", "Not marked, as",
                "Not changed, as", "the first file", "files selected", "cannot show where units berth",
                "The STP XML is", "Take the password off"):
        assert was not in every, was
    assert every.count("MsgBox ") == 2                                       # (Common's Tell, and the trial's)
    joined = re.sub(r'" & _\s+"', "", every)
    assert no_file("x.xlsx").split("\n")[0].removeprefix("x.xlsx") in joined
    import inspect

    from rstools.berthing import xmlread
    app = re.sub(r'"\s+f?"', "", inspect.getsource(xmlread))
    for words in re.findall(r"No(?:Diagrams|Trains) = \"'\" & FileNameOf\(path\) & \"'([^\"]+)\"", joined):
        assert words in app, words


def test_phase7_why_a_macro_stopped_is_kept_for_its_message():
    """RunDone's own On Error lines empty Err, so 'The macro stopped: ' was followed by nothing. Each button hands the
    reason over before the run is ended."""
    buttons = 0
    for name, lines in _said_by_the_macros():
        for i, line in enumerate(lines):
            if line.startswith("Stopped:"):
                buttons += 1
                assert re.fullmatch(r'    Halted "[^"]+", Err\.Description', lines[i + 1]), (name, lines[i + 1])
    assert buttons == 6
