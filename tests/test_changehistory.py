"""The change history (stage 11): each summary's train changes kept, with the change check's verdicts, so a later
summary can say when a change undoes an earlier one."""
import datetime as dt
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import changehistory as H  # noqa: E402

SX = (0, 1, 2, 3, 4)


def _kept(train, kinds, was=None, now=None, days=SX, at="BRGHTN"):
    return H.Kept(train, days, tuple(kinds), was, now, at)


def test_a_later_change_that_undoes_an_earlier_one_is_found(tmp_path):
    store = str(tmp_path / "history.json")
    dec = [_kept("1F04", ["Retimed"], 7 * 3600, 7 * 3600 + 300), _kept("2H10", ["Removed"], 9 * 3600),
           _kept("1A20", ["Added"], None, 10 * 3600), _kept("1B30", ["Retimed"], 8 * 3600, 8 * 3600 + 600)]
    entries = H.record([], ["Dec 26.xml"], ["May 27.xml"], dec, today=dt.date(2027, 1, 5))
    assert H.add_verdicts(entries, ["Dec 26.xml"], ["May 27.xml"], {"1F04": "weekdays improved"})
    assert not H.add_verdicts(entries, ["x.xml"], ["y.xml"], {"1F04": "worse"})
    assert H.save(entries, store)
    back = H.load(store)
    assert back == entries
    may = [_kept("1F04", ["Retimed"], 7 * 3600 + 300, 7 * 3600 + 30),       # back, within a minute
           _kept("2H10", ["Added"], None, 9 * 3600),                       # added back
           _kept("1A20", ["Removed"], 10 * 3600, None, days=(5,)),         # Saturdays only: the earlier was SX
           _kept("1B30", ["Retimed"], 8 * 3600 + 600, 8 * 3600 + 300),     # moved again, not back
           _kept("1A20", ["Retimed"], 10 * 3600, 10 * 3600 - 300, days=(0,))]
    may.append(_kept("1F04", ["Retimed"], 7 * 3600 + 300, 7 * 3600, days=(0,), at="HYWRDSH"))   # (another place)
    found = H.reversals(back, ["May 27.xml"], ["Sep 27.xml"], may)
    assert [(r.train, r.what) for r in found] == [("1F04", "retimed back to 07:00 at BRGHTN"),
                                                  ("2H10", "added back")]
    assert found[0].text() == ("1F04 (Mon–Fri) is retimed back to 07:00 at BRGHTN, undoing a change in May 27.xml "
                               "(against Dec 26.xml, summarised 05/01/2027); the change check found: weekdays "
                               "improved.")
    assert found[1].text().endswith("summarised 05/01/2027).")
    assert H.reversals(back, ["Dec 26.xml"], ["May 27.xml"], may) == []    # (not against its own earlier copy)


def test_a_summary_made_again_takes_the_earlier_ones_place():
    entries = H.record([], ["a.xml"], ["b.xml"], [_kept("1F04", ["Retimed"], 1, 2), _kept("2H10", ["Added"])],
                       today=dt.date(2027, 1, 5))
    H.add_verdicts(entries, ["a.xml"], ["b.xml"], {"1F04": "weekdays worse", "2H10": "no verdict"})
    again = H.record(entries, ["a.xml"], ["b.xml"], [_kept("1F04", ["Retimed"], 1, 3)], today=dt.date(2027, 2, 1))
    assert len(again) == 1 and again[0].made == "01/02/2027" and again[0].verdicts == {"1F04": "weekdays worse"}
    many = []
    for k in range(H.MOST + 5):
        many = H.record(many, [f"{k}.xml"], ["n.xml"], [])
    assert len(many) == H.MOST + 5


def test_the_history_keeps_only_the_latest_and_passes_over_damage(tmp_path):
    store = str(tmp_path / "history.json")
    many = []
    for k in range(H.MOST + 5):
        many = H.record(many, [f"{k}.xml"], ["n.xml"], [])
    H.save(many, store)
    assert [e.old for e in H.load(store)][0] == ("5.xml",) and len(H.load(store)) == H.MOST
    (tmp_path / "bad.json").write_text('{"summaries": [{"old": ["a"]}, {"old": ["b.xml"], "new": ["c.xml"], '
                                       '"made": "01/01/2027", "trains": [["1F04", [0], ["Added"], null, 60]]}]}',
                                       encoding="utf-8")
    got = H.load(str(tmp_path / "bad.json"))
    assert [(e.old, e.trains[0].now) for e in got] == [(("b.xml",), 60)]
    assert H.load(str(tmp_path / "none.json")) == []


def test_a_summary_keeps_its_changes_and_notes_what_it_undoes(monkeypatch):
    from rstools import changesummary as CS
    saved = []
    earlier = H.record([], ["Dec 26.xml"], ["May 27.xml"], [_kept("2H10", ["Removed"], 9 * 3600)],
                       today=dt.date(2027, 1, 5))
    monkeypatch.setattr(H, "load", lambda where="": list(earlier))
    monkeypatch.setattr(H, "save", lambda entries, where="": saved.append(entries) or True)
    run = SimpleNamespace(dep=9 * 3600, origin="BRGHTN")
    item = SimpleNamespace(headcode="2H10", days=SX, change=SimpleNamespace(kinds=(("Added", ""),), was=None, run=run))
    s = SimpleNamespace(groups=[SimpleNamespace(items=[item])], smaller=[], old=["C:/x/May 27.xml"],
                        new=["C:/x/Sep 27.xml"], names=lambda t: t)
    said = []
    CS.find_undone(s, said.append)
    sentence = ("2H10 (Mon–Fri) is added back, undoing a change in May 27.xml (against Dec 26.xml, summarised "
                "05/01/2027).")
    assert said == ["Note: " + sentence]
    assert CS._undone(s, [item]) == [sentence] and CS._undone(s, []) == []
    CS.keep_history(s, said.append)
    assert len(said) == 1
    assert [(e.old, e.new) for e in saved[0]] == [(("Dec 26.xml",), ("May 27.xml",)),
                                                  (("May 27.xml",), ("Sep 27.xml",))]


def test_the_word_summary_says_under_the_group_which_changes_undo_earlier_ones(tmp_path, monkeypatch):
    """Q-022 item 4 (the owner, 16 Dec: as drawn): the sentence also goes in the Word summary, under the group."""
    import re
    import zipfile
    import test_changesummary as T
    from rstools import changesummary as CS
    T.write_pair(str(tmp_path / "in"))
    old, new = str(tmp_path / "in" / "old.xml"), str(tmp_path / "in" / "new.xml")
    said: list = []
    CS.run([old], [new], str(tmp_path), name="first", real=False, reasons_file=str(tmp_path / "none.json"))
    res = CS.run([new], [old], str(tmp_path), name="back", real=False, reasons_file=str(tmp_path / "none.json"),
                 log=said.append)
    with zipfile.ZipFile(res.path) as z:
        text = re.sub(r"<[^>]+>", "", z.read("word/document.xml").decode("utf-8"))
    removed = "2H05 (Every day) is removed again, undoing a change in new.xml (against old.xml, summarised "
    assert removed in text and f"Note: {removed}" in "\n".join(said)
    assert "1A01 (Every day) is retimed back to 06:16 at Haywards Heath, undoing" in text
    assert "1A03 (Every day) is retimed back to 07:16 at Haywards Heath" in text
    first = text.index("1A01 (Every day) is retimed back")
    assert text.rfind("Reason:", 0, first) < text.rfind("Evidence:", 0, first)       # (under its group's evidence)


def test_the_change_check_puts_its_verdicts_on_the_summary(monkeypatch):
    from rstools import changecheck as K
    entries = H.record([], ["a.xml"], ["b.xml"], [_kept("1F04", ["Retimed"], 1, 2)])
    monkeypatch.setattr(H, "load", lambda where="": entries)
    monkeypatch.setattr(H, "save", lambda e, where="": True)
    result = SimpleNamespace(day_type="weekdays", headline=SimpleNamespace(verdict=K.IMPROVED))
    rep = SimpleNamespace(judged=[SimpleNamespace(trains=["1F04", "1F06"], results=[result])])
    K.keep_verdicts(rep, ["C:/a.xml"], ["C:/b.xml"])
    assert entries[0].verdicts == {"1F04": "weekdays improved", "1F06": "weekdays improved"}
