"""packaging/output_check.py, the saved check of every tool's outputs (run by hand on the real test files, which
never come into the repository). Here only its inputs, masks, readers and comparison, on made-up files."""
import datetime
import importlib.util
import os
import zipfile

import openpyxl
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def oc():
    spec = importlib.util.spec_from_file_location("output_check", os.path.join(ROOT, "packaging", "output_check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_results_stay_outside_the_repository(oc, tmp_path):
    with pytest.raises(oc.CheckError):
        oc.outside_repo(os.path.join(ROOT, "build", "checks"))
    assert oc.outside_repo(str(tmp_path)) == str(tmp_path)


def test_every_run_names_only_known_inputs_and_earlier_runs(oc):
    names = [r.name for r in oc.RUNS]
    assert len(names) == len(set(names))
    for r in oc.RUNS:
        for a in r.args:
            m = oc._SLOT.fullmatch(a)
            if m and a != "{out}":
                assert m.group(1) in oc.ROLES, (r.name, a)
        assert all(x in names[:names.index(r.name)] for x in r.after), r.name


def test_inputs_are_filled_in_and_a_missing_one_is_named(oc, tmp_path):
    for n in ("b.docx", "a.docx", "c.pdf"):
        (tmp_path / n).write_text("x")
    args, missing = oc.expand(["x", "{xml}", "{folder/*.docx}", "--out", "{out}"],
                              {"xml": "plan.xml", "folder": str(tmp_path)}, "OUT")
    assert args == ["x", "plan.xml", str(tmp_path / "a.docx"), str(tmp_path / "b.docx"), "--out", "OUT"]
    assert missing == []
    assert oc.expand(["{cwn}", "{folder/*.xlsx}"], {"folder": str(tmp_path)}, "o")[1] == ["cwn", "folder/*.xlsx"]


def test_todays_date_and_the_version_are_masked(oc):
    mask = oc.masker(datetime.date(2026, 12, 15), "4.37.31")
    assert mask("Made 15/12/2026 22:41:05 by 4.37.31") == "Made <today> by <version>"
    assert mask("2026-12-15T09:00 and 15 December 2026") == "<today> and <today>"
    assert mask("14/12/2026, 4.37.310, 14.37.31") == "14/12/2026, 4.37.310, 14.37.31"


def test_a_workbook_is_kept_with_its_fills_bold_and_notes(oc, tmp_path):
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Chart"
    ws["A1"] = "1A23"
    ws["A1"].fill = PatternFill("solid", fgColor="FFFF00")
    ws["B2"] = 5
    ws["B2"].font = Font(b=True)
    ws["C3"].comment = Comment("BI8 + BI12", "x")
    path = str(tmp_path / "a.xlsx")
    wb.save(path)
    got = oc.read_output(path, lambda s: s)
    assert got["(sheets)"] == ["Chart"]
    cells = got["Chart"]
    assert cells["A1"][:2] == ["1A23", "00FFFF00"] and cells["B2"][:3] == [5, "", True]
    assert cells["C3"][4] == "BI8 + BI12"


def test_a_word_file_is_kept_paragraph_by_paragraph(oc, tmp_path):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    doc = (f'<w:document {w}><w:body><w:p><w:r><w:t>Heading</w:t></w:r></w:p><w:tbl><w:tr>'
           '<w:tc><w:p><w:r><w:t>a</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>b</w:t></w:r></w:p></w:tc>'
           '</w:tr></w:tbl></w:body></w:document>')
    path = str(tmp_path / "a.docx")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", doc)
    assert oc.read_output(path, lambda s: s) == {"(text)": ["Heading", "a | b"]}


def test_an_unreadable_output_is_itself_reported(oc, tmp_path):
    path = tmp_path / "bad.xlsx"
    path.write_text("not a workbook")
    assert "(unreadable)" in oc.read_output(str(path), lambda s: s)


def _result(cells, files=("out.xlsx",), code=0, lo=()):
    return {"runs": {"chart": {"code": code, "files": {f: {"Chart": dict(cells)} for f in files}}},
            "libreoffice failed": list(lo)}


def test_the_comparison_lists_each_cell_file_exit_code_and_open_failure(oc):
    old = _result({"A1": ["x", "", False, "", ""], "A2": [1, "", False, "", ""]})
    assert oc.compare(old, old) == {}
    new = _result({"A1": ["y", "", False, "", ""], "A2": [1, "", False, "", ""], "A3": ["new", "", False, "", ""]},
                  files=("out.xlsx", "notes.xlsx"), code=1, lo=["chart/out.xlsx"])
    d = oc.compare(old, new)
    assert d["chart"]["exit"] == [0, 1] and d["chart"]["files added"] == ["notes.xlsx"]
    assert [c[2] for c in d["chart"]["changes"]] == ["A1", "A3"]
    assert d["(LibreOffice)"] == {"cannot open now": ["chart/out.xlsx"]}
    lines = oc.report(d)
    assert lines[0].startswith("chart: 2 differences; exit code 0 -> 1; files added: notes.xlsx")


def test_libreoffice_opens_word_files_through_pdf_and_leaves_no_conversions(oc, tmp_path, monkeypatch):
    """A Word file is converted to PDF (LibreOffice's text export loops on the app's Word files) and a workbook to
    CSV; a conversion stopped at the limit is reported slow; nothing converted is left behind."""
    import subprocess
    soffice = tmp_path / "soffice.exe"
    soffice.write_text("")
    monkeypatch.setattr(oc, "SOFFICE", str(soffice))
    asked = []

    class Proc:
        def __init__(self, args, **_kw):
            asked.append(args[args.index("--convert-to") + 1])
            self.out, self.path, self.pid = args[args.index("--outdir") + 1], args[-1], 1

        def wait(self, timeout=None):
            if self.path.endswith("slow.docx") and timeout is not None:
                with open(os.path.join(self.out, "lu1.tmp"), "w") as fh:     # (what a runaway export leaves)
                    fh.write("x")
                raise subprocess.TimeoutExpired("soffice", timeout)
            if not self.path.endswith("bad.docx"):
                name = os.path.splitext(os.path.basename(self.path))[0]
                with open(os.path.join(self.out, name + "." + asked[-1]), "w") as fh:
                    fh.write("x")

    monkeypatch.setattr(subprocess, "Popen", Proc)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)
    paths = [str(tmp_path / n) for n in ("a.docx", "b.xlsx", "bad.docx", "slow.docx")]
    failed, slow = oc.libreoffice_check(paths, str(tmp_path))
    assert asked == ["pdf", "csv", "pdf", "pdf"]
    assert failed == [paths[2]] and slow == [paths[3]]
    assert os.listdir(tmp_path / "lo-out") == []
