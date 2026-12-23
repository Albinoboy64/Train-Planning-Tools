"""Live signalling (TD S-class): the bytes kept per area, and the meaning of each bit learned from the berth steps.
Every message here is made up: a line of five berths with trains every four minutes, each berth's signal on one bit
and its track circuit on another, and a bit that changes at random."""
from __future__ import annotations

import json
import random

from rstools.livefeed import model, sclass

BERTHS = ["0101", "0103", "0105", "0107", "0109"]
AREA = "ZZ"


def _msg(kind: str, when: float, **fields) -> bytes:
    body = {"time": str(int(when * 1000)), "area_id": AREA, "msg_type": kind}
    body.update(fields)
    return json.dumps([{f"{kind}_MSG": body}]).encode()


def _line(trains: int = 30, start: float = 1_800_000_000.0, seed: int = 4):
    """The made-up day's messages in time order: (time, body). Address 00 bit i is berth i's signal (1 = off), 01
    bit i its track circuit (1 = occupied), 02 bit 0 changes at random."""
    rng = random.Random(seed)
    events = []
    t0 = start + 360
    for n in range(trains):
        t0 += rng.uniform(150, 420)                              # (trains every few minutes, not like clockwork)
        head = f"1A{n:02d}"
        for i, berth in enumerate(BERTHS):
            into = t0 + i * 60                                   # the train steps into berth i
            out = into + 60                                      # ... and out of it
            nxt = BERTHS[i + 1] if i + 1 < len(BERTHS) else "0111"
            events.append((into + 0.5, "bit", (1, i, 1)))         # its track occupied
            events.append((out + 5, "bit", (1, i, 0)))            # ... and clear behind it
            events.append((out - 90, "bit", (0, i, 1)))           # the signal clears ahead of it
            events.append((out + 1, "bit", (0, i, 0)))            # ... and goes back to danger as it passes
            if i == 0:
                events.append((into, "step", ("", berth, head)))
            events.append((out, "step", (berth, nxt, head)))
    t = start
    while t < t0 + 400:
        t += rng.uniform(20, 200)
        events.append((t, "noise", None))
    events.sort(key=lambda e: e[0])
    data = {0: 0, 1: 0, 2: 0}
    out_msgs = [(start, _msg("SG", start, address="00", data="00000000"))]       # (the refresh: all clear)
    for when, kind, what in events:
        if kind == "step":
            a, b, head = what
            out_msgs.append((when, _msg("CA", when, **{"from": a, "to": b, "descr": head})))
            continue
        if kind == "noise":
            data[2] ^= 1
            out_msgs.append((when, _msg("SF", when, address="02", data=f"{data[2]:02X}")))
            continue
        address, bit, value = what
        data[address] = data[address] | (1 << bit) if value else data[address] & ~(1 << bit)
        out_msgs.append((when, _msg("SF", when, address=f"{address:02X}", data=f"{data[address]:02X}")))
    return out_msgs


def _fed(msgs, learner=None) -> model.LiveState:
    """The messages taken in order, this PC's clock (for the day fault and the signalling's clock) kept at each
    message's time as it arrives (the made-up day is in the future)."""
    live = model.LiveState()
    live.signalling = sclass.Signalling(learner)
    now = [0.0]
    live.clock = live.signalling.clock = lambda: now[0]
    for when, body in msgs:
        now[0] = when
        live.take("TD_ALL_SIG_AREA", body)
    return live


def test_the_bytes_of_each_area_are_kept_from_each_kind_of_message():
    sig = sclass.Signalling()
    sig.take("SG", {"area_id": "ab", "address": "10", "data": "01020304"}, 100.0)
    sig.take("SH", {"area_id": "AB", "address": "14", "data": "FF000000"}, 100.0)
    assert [sig.data[("AB", a)] for a in range(0x10, 0x15)] == [1, 2, 3, 4, 255]
    assert not sig.changed                                # (first heard: no change yet)
    sig.take("SF", {"area_id": "AB", "address": "11", "data": "06"}, 105.0)
    assert sig.data[("AB", 0x11)] == 6
    assert sig.changed == {("AB", 0x11, 2): 105.0}       # (2 to 6: bit 2 set, bit 1 unchanged)
    assert sig.value(("AB", 0x11, 2)) == 1 and sig.value(("AB", 0x11, 0)) == 0
    sig.take("SG", {"area_id": "AB", "address": "10", "data": "01000304"}, 110.0)   # a refresh changes it again
    assert sig.changed[("AB", 0x11, 1)] == 110.0 and len(sig.waiting) == 1    # (only the SF change is learned)
    for bad in ({"area_id": "AB", "address": "1", "data": "06"}, {"area_id": "AB", "address": "11", "data": "6"},
                {"area_id": "", "address": "11", "data": "06"}, {"area_id": "AB", "address": "zz", "data": "06"}):
        sig.take("SF", bad, 120.0)
    sig.take("SG", {"area_id": "AB", "address": "FE", "data": "01020304"}, 120.0)   # (past the last address: cut)
    assert ("AB", 0xFF) in sig.data and ("AB", 0x100) not in sig.data


def test_signals_and_track_circuits_are_learned_from_the_berth_steps():
    live = _fed(_line())
    known = live.signalling.learner.known()
    for i, berth in enumerate(BERTHS):
        sig, track = known.get((AREA, 0, i)), known.get((AREA, 1, i))
        assert sig is not None and (sig.kind, sig.berth, sig.level) == ("signal", berth, 1), (berth, sig)
        assert track is not None and (track.kind, track.berth, track.level) == ("track", berth, 1), (berth, track)
        assert sig.confidence >= 0.8 and track.confidence >= 0.8
    assert (AREA, 2, 0) not in known                      # (the bit that changes at random means nothing)
    assert set(known) <= {(AREA, a, b) for a in (0, 1) for b in range(5)}


def test_a_few_trains_are_not_enough_to_be_sure():
    live = _fed(_line(trains=1))
    assert not live.signalling.learner.known()


def test_the_state_now_of_each_learned_signal_and_its_card():
    msgs = _line()
    live = _fed(msgs)
    states = live.signalling.known(AREA)
    signals = sclass.signals_by_berth(states)
    assert set(signals) == {(AREA, b) for b in BERTHS}
    assert set(sclass.tracks_by_berth(states)) == {(AREA, b) for b in BERTHS}
    end = msgs[-1][0]                                     # (after the last train: every signal back at danger)
    live.take("TD_ALL_SIG_AREA", _msg("SF", end + 10, address="00", data="04"))     # berth 0105's signal clears
    signals = sclass.signals_by_berth(live.signalling.known(AREA))
    assert sclass.is_off(signals[(AREA, "0105")]) and not sclass.is_off(signals[(AREA, "0101")])
    rows = sclass.signal_card("TVS0105", signals[(AREA, "0105")], clock=lambda t: "12:00:00")
    assert rows[0] == ("Signal TVS0105", "title") and rows[1][0] == "Off (cleared)"
    assert rows[2][0] == "Last changed at 12:00:00" and rows[3][0].startswith("Meaning learned here: ")
    assert rows[4][0] == "Train describer ZZ, 00 bit 2"


def test_what_is_learned_is_kept_and_read_back(tmp_path):
    path = str(tmp_path / "learned.json")
    live = _fed(_line())
    assert live.signalling.dirty
    assert sclass.save(sclass.Learner.from_json(live.signalling.to_json()), path)
    assert not live.signalling.dirty
    back = sclass.load(path)
    assert back.known() == live.signalling.learner.known()
    again = _fed(_line(trains=2, start=1_900_000_000.0), back)     # (more trains another day: still known)
    assert len(again.signalling.learner.known()) == 10
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    assert not sclass.load(str(tmp_path / "bad.json")).changes
    (tmp_path / "odd.json").write_text(json.dumps({"version": 1, "bits": {"ZZ:XX:1": {}, "ZZ:01:9": {"n": 3},
                                                                       "ZZ:01:2": {"n": 3, "fits": {"Q": 2}}}}))
    odd = sclass.load(str(tmp_path / "odd.json"))
    assert list(odd.changes) == [("ZZ", 1, 2)] and not odd.fits[("ZZ", 1, 2)]
    assert not sclass.load(str(tmp_path / "none.json")).changes


def test_a_renumbered_bit_is_learned_again():
    """Resignalling: the bit that was berth 0101's signal becomes berth 0105's; old evidence is halved as the bit
    keeps changing, so the new meaning takes over."""
    learner = sclass.Learner()
    key = (AREA, 0, 0)
    for _ in range(150):
        learner.count(key, ["S10101"])
    assert learner.meaning(key).berth == "0101"
    for _ in range(600):
        learner.count(key, ["S10105"])
    m = learner.meaning(key)
    assert m is not None and m.berth == "0105" and learner.changes[key] < sclass.MOST_CHANGES


def test_learned_signals_and_occupied_track_on_a_track_diagram_page():
    """Each learned signal at the signal its berth is named after (TVS0105 for berth 0105), and an occupied track
    circuit shown as the stretch of track by it."""
    from types import SimpleNamespace

    from rstools.livefeed import onmap
    from rstools.trackmap.pdfmap import Track
    from rstools.trackmap.signs import Sign
    msgs = _line()
    live = _fed(msgs)
    live.take("TD_ALL_SIG_AREA", _msg("SF", msgs[-1][0] + 10, address="01", data="04"))     # berth 0105 occupied
    signs = {"0105": Sign("signal", "TVS0105", (100.0, 90.0), (100.0, 100.0)),
             "0101": Sign("signal", "TVS0101", (10.0, 90.0), (10.0, 100.0))}
    index = dict(signs) | {"TVS" + k: v for k, v in signs.items()}
    plates = SimpleNamespace(find=lambda area, berth: SimpleNamespace(name="TVS" + berth), prefixes={})
    assert onmap.page_signalling(index, live.signalling.known()) == []        # (no plates yet: nothing guessed)
    marks = onmap.page_signalling(index, live.signalling.known(), plates)
    got = sorted((m.kind, m.name, m.off) for m in marks)
    assert got == [("signal", "TVS0101", False), ("signal", "TVS0105", False), ("track", "TVS0105", True)]
    page = SimpleNamespace(tracks=[Track("running", [(0.0, 100.0), (300.0, 100.0)]),
                                   Track("points", [(90.0, 100.0), (110.0, 120.0)]),
                                   Track("running", [(0.0, 200.0), (300.0, 200.0)])])
    near = onmap.track_near(page, (100.0, 100.0))
    assert near[0] == (76.0, 100.0) and near[-1] == (124.0, 100.0) and all(p[1] == 100.0 for p in near)
    assert onmap.track_near(page, (100.0, 150.0)) == []


TABLE = """Made-up S-class definitions (headings and page footers are passed over)
Address Identity
ZZ00:0 S101(OFF)
ZZ00:1 R101A(M)
ZZ00:2 R101B-2(C)
ZZ00:3 TAB
ZZ01:0 SVS103
ZZ01:1 RT103BS
ZZ01:2 L5TRS
ZZ01:3 TZY-VC
YY0A:7 S(SL)7(OFF)
https://example.invalid/a page footer 1/3
"""


def test_a_signalling_table_gives_each_bit_its_meaning(tmp_path):
    path = tmp_path / "table.txt"
    path.write_text(TABLE, encoding="utf-8")
    got = sclass.read_table(str(path))
    words = {k: (m.kind, m.berth, m.table) for k, m in got.items()}
    assert words == {("ZZ", 0, 0): ("signal", "101", True), ("ZZ", 0, 1): ("route", "101", True),
                     ("ZZ", 0, 2): ("route", "101", True), ("ZZ", 0, 3): ("section", "AB", True),
                     ("ZZ", 1, 0): ("signal", "103", True), ("ZZ", 1, 1): ("route", "103", True),
                     ("ZZ", 1, 2): ("other", "L5TRS", True), ("ZZ", 1, 3): ("section", "ZY-VC", True),
                     ("YY", 10, 7): ("signal", "7", True)}
    assert sclass.route_words("R101A(M)") == "101A (main)" and sclass.route_words("R101B-2(C)") == "101B-2 (call-on)"
    assert sclass.route_words("RT103BS") == "T103BS" and got[("ZZ", 0, 0)].sure.startswith("from Network Rail")


def test_a_table_wins_over_what_is_learned_and_its_signal_card_names_the_routes_set(tmp_path):
    path = tmp_path / "table.txt"
    path.write_text(TABLE, encoding="utf-8")
    sig = sclass.Signalling()
    for _ in range(20):                                   # (learned: 00 bit 0 is berth 0109's track circuit)
        sig.learner.count(("ZZ", 0, 0), ["T10109"])
    sig.take("SG", {"area_id": "ZZ", "address": "00", "data": "03000000"}, 100.0)   # signal 101 off, route A set
    sig.adopt(sclass.Learner(), sclass.read_table(str(path)))
    states = sig.known("ZZ")
    assert {(s.meaning.kind, s.meaning.berth) for s in states if (s.address, s.bit) == (0, 0)} == {("signal", "101")}
    signals = sclass.signals_by_berth(states)
    assert set(signals) == {("ZZ", "101"), ("ZZ", "103")}
    assert sclass.is_off(signals[("ZZ", "101")]) and not sclass.is_off(signals[("ZZ", "103")])
    rows = sclass.signal_card("VS101", signals[("ZZ", "101")])
    assert rows[1][0] == "Off (cleared)" and rows[2][0] == "Route set: 101A (main)"
    assert rows[3][0] == "Not changed since Live trains was switched on"
    assert rows[4][0] == "Meaning from Network Rail's signalling table" and rows[5][0] == "Train describer ZZ, 00 bit 0"


def test_tables_are_added_summed_up_and_removed(tmp_path):
    folder = str(tmp_path / "tables")
    src = tmp_path / "copied from the wiki.txt"
    src.write_text(TABLE, encoding="utf-8")
    assert sclass.add_table(str(src), folder) == (["YY", "ZZ"], 9)
    assert sclass.add_table(str(src), folder) == (["YY", "ZZ"], 9)       # (a second copy: its own name)
    assert sclass.tables_summary(folder) == (["YY", "ZZ"], 9)
    (tmp_path / "none.txt").write_text("nothing here\n", encoding="utf-8")
    try:
        sclass.add_table(str(tmp_path / "none.txt"), folder)
        raise AssertionError("a file with no table lines was added")
    except ValueError as exc:
        assert "XA0D:3 R505A(M)" in str(exc)
    assert sclass.remove_tables(folder) == 2 and sclass.tables_summary(folder) == ([], 0)
    assert sclass.load_tables(str(tmp_path / "missing")) == {}


def test_the_tables_line_names_a_few_areas_and_counts_many():
    """Settings' line stays short however many areas are added: past four they are counted, and every one is
    named in the tooltip, a few to a line (75 areas named on one line made the Accounts and keys page too wide)."""
    assert sclass.tables_text([], 0) == "None added" and sclass.areas_tip([]) == ""
    assert sclass.tables_text(["ZZ"], 1) == "1 bit for ZZ"
    assert sclass.tables_text(["AA", "BB", "CC", "DD"], 9) == "9 bits for AA, BB, CC, DD"
    areas = [f"{chr(65 + i // 10)}{i % 10}" for i in range(75)]
    assert sclass.tables_text(areas, 26357) == "26,357 bits for 75 areas"
    tip = sclass.areas_tip(areas)
    assert tip.startswith("Areas: A0, A1") and all(a in tip for a in areas)
    assert max(len(line) for line in tip.splitlines()) < 80


def _wiki_page(title: str, rows) -> str:
    """An Open Rail Data wiki page as the browser saves it (made up): its title, a heading, other text and a table
    of address and identity, an empty identity among them."""
    cells = "".join(f"<tr><td>{a}\n</td><td>\n{i}\n</td></tr>" for a, i in rows)
    return (f"<!DOCTYPE html><html><head><title>{title} - Open Rail Data Wiki</title></head><body>"
            f"<div>Offline copy, captured 2025-01-18.</div><h1>{title}</h1><p>Below are the S-class definitions.</p>"
            f"<table><tr><th>Address</th><th>Identity</th></tr>{cells}</table><p>Content is available under CC "
            "BY-SA.</p></body></html>")


def test_a_wiki_page_saved_from_the_browser_or_copied_reads_as_a_table(tmp_path):
    page = tmp_path / "ZZ - Test.html"
    page.write_text(_wiki_page("ZZ - Test", [("ZZ00:0", "S101(OFF)"), ("ZZ00:1", "R101(M)A"),
                                             ("ZZ00:2", ""), ("ZZ01:3", "TAB")]), encoding="utf-8")
    got = sclass.read_table(str(page))
    assert {k: m.kind for k, m in got.items()} == {("ZZ", 0, 0): "signal", ("ZZ", 0, 1): "route",
                                                    ("ZZ", 1, 3): "section"}    # (a bit with no identity: left out)
    assert sclass.route_words(got[("ZZ", 0, 1)].name) == "101A (main)"    # (the route's kind before its letter)
    bare = tmp_path / "chichester.html"                                   # rows without their area: the title's
    bare.write_text(_wiki_page("YY - Somewhere", [("00:0", "S7"), ("0A:5", "R7B-2(C)")]), encoding="utf-8")
    assert sorted(sclass.read_table(str(bare))) == [("YY", 0, 0), ("YY", 10, 5)]
    copied = tmp_path / "XX.txt"                                          # copied from the browser: tabs and bars
    copied.write_text("Address\tIdentity\n00:0\tS9\n00:1 | TCD |\n00:2\t\n", encoding="utf-8")
    assert sorted(sclass.read_table(str(copied))) == [("XX", 0, 0), ("XX", 0, 1)]   # (the area: the file's name)
    unnamed = tmp_path / "table.txt"                                      # no area anywhere: nothing taken
    unnamed.write_text("00:0 S9\n", encoding="utf-8")
    assert sclass.read_table(str(unnamed)) == {}
    areas, bits = sclass.add_table(str(page), str(tmp_path / "tables"))
    assert (areas, bits) == (["ZZ"], 3)
    kept = (tmp_path / "tables" / "ZZ.txt").read_text(encoding="utf-8").splitlines()
    assert kept == ["ZZ00:0 S101(OFF)", "ZZ00:1 R101(M)A", "ZZ01:3 TAB"]   # kept as plain lines


def _wide_page(title, rows):
    cells = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<!DOCTYPE html><html><head><title>{title}</title></head><body><table>{cells}</table></body></html>"


def test_the_wikis_other_table_layouts_read_too(tmp_path):
    # (20 Dec 2026) six wiki pages (IN, M1, M7, M8, WW, YZ) set their tables out a cell per column, not 'XA0D:3 S1'
    def read(name, title, rows):
        page = tmp_path / name
        page.write_text(_wide_page(title, rows), encoding="utf-8")
        return {k: m.name for k, m in sclass.read_table(str(page)).items()}
    m1 = read("m1.html", "M1 - Open Rail Data Wiki",
              [("TD", "Address", "bit", "Meaning when '1'"),
               ("M1", "00", "0", "LL1577 (Position light ground signal.) off."),
               ("M1", "0A", "1", "Route set LL1577 to LL3572 Huyton P1."), ("M1", "03", "6", "Unused.")])
    assert m1 == {("M1", 0, 0): "S(LL)1577", ("M1", 10, 1): "RLL1577"}
    assert sclass.plate_of([sclass.BitState("M1", 0, 0, sclass.table_meaning("S(LL)1577"), True, None)]) == "LL1577"
    yz = read("yz.html", "YZ - Bowesfield", [("Address:Bit", "Element type", "Description"), ("0:0", "Signal", "795"),
                                             ("A:1", "Route", "965"), ("1:2", "Points", "1501")])
    assert yz == {("YZ", 0, 0): "S795", ("YZ", 10, 1): "R965"}           # (the address in hex; points left out)
    decimal = read("in.html", "IN - Inverness", [("Byte", "Bit", "Function", "Destination"), ("0", "0", "R373", "I375"),
                                                 ("18", "0", "S373", ""), ("18", "2", "S374(RRI)\u2020", "[1]"),
                                                 ("4", "4", "?", "")])
    assert decimal == {("IN", 0, 0): "R373", ("IN", 18, 0): "S373", ("IN", 18, 2): "S374(RRI)"}   # (bytes in decimal)
    assert sclass.table_meaning(decimal[("IN", 18, 2)]).kind == "other"  # (a restricted indication: not the signal)
    masks = read("ww.html", "WW - Westbury", [("Byte", "Bit", "Item", "Type", "From", "To", "Location"),
                                              ("00", "01", "R298A", "Route", "W298", "WW202", "Westbury North"),
                                              ("0F", "80", "R249B", "Route", "W249", "W154SL", "Castle Cary"),
                                              ("0F", "40", "?", "?", "?", "?", "?")])
    assert masks == {("WW", 0, 0): "R298A", ("WW", 15, 7): "R249B"}      # (hex bytes, the bit as its value)
    plain = tmp_path / "zz.html"                                         # (a page in the usual layout: unchanged)
    plain.write_text(_wiki_page("ZZ - Test", [("ZZ00:0", "S101(OFF)")]), encoding="utf-8")
    assert list(sclass.read_table(str(plain))) == [("ZZ", 0, 0)]


def test_live_learn_reads_what_is_learned_under_the_signallings_lock(tmp_path, monkeypatch):
    """live-learn's regular save counts the learned bits through Signalling.learned (under its lock), never the
    learner itself, which the feed's thread changes meanwhile."""
    from rstools.livefeed import learn
    live = _fed(_line())
    sig = live.signalling
    real = sig.learner.known

    def known():
        assert sig._lock._is_owned()                       # (only ever read while the lock is held)
        return real()
    monkeypatch.setattr(sig.learner, "known", known)
    monkeypatch.setattr(sig, "keep", lambda path=None: False)
    said: list = []
    learn._save(live, False, said.append)
    assert "10 bits learned in 1 area" in said[0]
    got = sig.learned()
    got.clear()                                            # (a copy)
    assert sig.learned()


def test_a_berth_is_put_on_a_page_only_at_its_own_signal_plate():
    """A berth number is in many areas (0273 at Three Bridges is T273; elsewhere it is another signal): a page's
    signal is used only when it is the berth's own plate (TPS), or, for a berth TPS does not know, when it has the
    plate letters the berth's area uses."""
    from types import SimpleNamespace

    from rstools.livefeed import onmap
    from rstools.trackmap.signs import Sign
    t273 = Sign("signal", "T273", (10.0, 10.0), (10.0, 20.0))
    vs55 = Sign("signal", "VS55", (50.0, 10.0), (50.0, 20.0))
    index = {"T273": t273, "273": t273, "VS55": vs55, "55": vs55}
    own = {("TB", "0273"): SimpleNamespace(name="T273")}
    plates = SimpleNamespace(find=lambda area, berth: own.get((area, berth)), prefixes={"VC": {"VS"}})
    assert onmap.berth_signal(index, "TB", "0273", plates) is t273
    assert onmap.berth_signal(index, "G1", "0273", plates) is None              # another area's berth 0273
    assert onmap.berth_signal(index, "VC", "0055", plates) is vs55               # TPS does not know it: VS letters
    assert onmap.berth_signal(index, "Q1", "0055", plates) is None
    assert onmap.berth_signal(index, "TB", "0273", None) is None                # (plates not made yet)


def test_the_pages_drawing_a_berths_signal_are_found_and_a_train_by_its_headcode():
    """Live: 'Show it on its track diagram' looks through every kept page's signals for the berth's own plate;
    Find takes a headcode or TRUST ID, the train heard of last first."""
    from types import SimpleNamespace

    from rstools.livefeed import onmap
    from rstools.livefeed.model import LiveTrain
    from rstools.trackmap.signs import Sign
    t273 = Sign("signal", "T273", (10.0, 10.0), (10.0, 20.0))
    pages = [("Sussex", 4, {"T271": Sign("signal", "T271", (0.0, 0.0), (0.0, 1.0))}),
             ("Sussex", 7, {"T273": t273, "273": t273}),
             ("Kent", 2, {"T273": t273})]
    own = {("TB", "0273"): SimpleNamespace(name="T273")}
    plates = SimpleNamespace(find=lambda area, berth: own.get((area, berth)), prefixes={})
    assert onmap.berth_pages(pages, "TB", "0273", plates) == [("Sussex", 7), ("Kent", 2)]
    assert onmap.berth_pages(pages, "G1", "0273", plates) == []
    old = LiveTrain("2C08", 100.0, train_id="872C08MZ10")
    new = LiveTrain("2C08", 200.0)
    other = LiveTrain("1A23", 300.0)
    assert onmap.find_live([old, other, new], " 2c08 ") == [new, old]
    assert onmap.find_live([old, other, new], "872c08mz10") == [old]
    assert onmap.find_live([old, other, new], "") == [] and onmap.find_live([other], "9Z99") == []


def test_a_tables_signal_keeps_its_plate_and_its_card_says_how_it_was_placed():
    table = {k: sclass.table_meaning(n) for k, n in ((("ZZ", 0, 0), "S(TW)103"), (("ZZ", 0, 1), "RT103BS"),
                                                      (("ZZ", 0, 2), "SBEF2149"), (("ZZ", 0, 3), "S160"))}
    states = [sclass.BitState(k[0], k[1], k[2], m, False, None) for k, m in table.items()]
    signals = sclass.signals_by_berth(states)
    assert set(signals) == {("ZZ", "103"), ("ZZ", "2149"), ("ZZ", "160")}     # (its routes still with it)
    assert [sclass.plate_of(signals[("ZZ", b)]) for b in ("103", "2149", "160")] == ["TW103", "BEF2149", "160"]
    learned = sclass.Meaning("signal", "0103", 1, 5, 6, 0.8)
    assert sclass.plate_of([sclass.BitState("ZZ", 1, 0, learned, False, None)]) == ""
    rows = sclass.signal_card("BEF2149", signals[("ZZ", "2149")], where="Placed between signals BEF2147 and BEF2151")
    assert rows[-1][0] == "Placed between signals BEF2147 and BEF2151 (its own place is not known)"


def _sections(learner, counts):
    for key, berths, times in counts:
        for _ in range(times):
            learner.count_section(key, berths)


def test_a_track_section_is_in_the_berth_a_train_has_just_entered_whenever_it_occupies():
    """Each time a table's track section occupies, the berths a train had just stepped into are counted; its berth
    is the one that has a train in far more often then than when the area's other sections occupy (a siding with a
    train in all day has one every time, and means nothing)."""
    a, b, c = ("ZZ", 1, 0), ("ZZ", 1, 1), ("ZZ", 1, 2)
    got = sclass.Learner()
    _sections(got, [(a, ["0101", "SID"], 10), (b, ["0103", "SID"], 10), (c, ["0105", "SID"], 8),
                    (c, ["0107", "SID"], 8)])
    assert got.section_berths(a)[0][:3] == ("0101", 10, 10) and got.section_berths(b)[0][0] == "0103"
    assert [b[0] for b in got.section_berths(c)] == ["0105", "0107"]      # (two routes: both)
    assert sclass.Learner().section_berths(a) == []
    back = sclass.Learner.from_json(json.loads(json.dumps(got.to_json())))
    assert back.section_berths(a) == got.section_berths(a) and back.area_occupied == {"ZZ": 36}
    more = sclass.Learner()
    more.merge(back)
    assert more.occupied[a] == 10 and more.inside[a]["0101"] == 10


def test_a_section_with_no_sure_berth_takes_the_one_beside_its_neighbours_in_the_table():
    """TAB had a train just in 0103 and in 0901 about as often, so its own counts place it nowhere; the section
    listed beside it, TAA, is in 0101, which trains step from into 0103, so TAB is in 0103. With no berth there
    counted often enough, it stays unplaced."""
    a, b, c, d = ("ZZ", 1, 0), ("ZZ", 1, 1), ("ZZ", 1, 2), ("ZZ", 9, 0)
    table = {a: sclass.table_meaning("TAA"), b: sclass.table_meaning("TAB"), c: sclass.table_meaning("TAC"),
             d: sclass.table_meaning("TZZ")}
    got = sclass.Learner()
    _sections(got, [(a, ["0101"], 10), (b, ["0103"], 6), (b, ["0901"], 5), (b, [], 9), (d, ["0500"], 100),
                    (c, ["0901"], 2), (c, [], 8)])
    assert got.section_berths(b) == []
    assert got.section_places(table) == {a: got.section_berths(a), d: got.section_berths(d)}
    got.link("ZZ", "0101", "0103")
    places = got.section_places(table)
    assert places[b][0][:3] == ("0103", 6, 20) and c not in places


def test_live_counts_a_sections_occupation_against_the_trains_just_in_their_berths():
    """A section occupied as a train steps on into the next berth counts that berth, not the one it leaves; once
    placed, the section shows as that berth's track circuit, named as the table names it."""
    sig = sclass.Signalling()
    key = ("ZZ", 1, 0)
    sig.adopt(sclass.Learner(), {key: sclass.table_meaning("TAB"), ("ZZ", 1, 1): sclass.table_meaning("TCD")})
    sig.take("SG", {"area_id": "ZZ", "address": "00", "data": "00000000"}, 50.0)   # (the refresh: all clear)
    sig.step("ZZ", "", "0101", 100.0)
    sig.step("ZZ", "", "SID", 100.0)                                     # (a train standing in a siding)
    sig.take("SF", {"area_id": "ZZ", "address": "01", "data": "01"}, 160.0)    # TAB occupied...
    sig.step("ZZ", "0101", "0103", 161.0)                                # ... as the train steps on into 0103
    assert sig.trains_in("ZZ", 160.0) == ["0103", "SID"]
    sig.step("ZZ", "", "0201", 200.0)
    assert sig.learner.occupied == {key: 1} and sig.learner.inside[key] == {"0103": 1, "SID": 1}
    counted = sclass.Learner()
    _sections(counted, [(key, ["0103", "SID"], 10), (("ZZ", 1, 1), ["0105", "SID"], 10)])
    sig.take_sections(counted)
    assert sig.dirty and sig.learner.occupied[key] == 10
    track = [s for s in sig.known("ZZ") if (s.address, s.bit) == (1, 0)]
    assert [(s.meaning.kind, s.meaning.berth, s.meaning.name, s.on) for s in track] == [("track", "0103", "TAB", True)]
    assert ("ZZ", "0103") in sclass.tracks_by_berth(track)


def test_audit5_after_a_break_in_the_feed_old_signals_are_not_shown_as_now():
    """LIV-14: what a signal showed before a break in the feed was drawn as how it is now, and the changes made
    during the break were learned from as if they had just happened."""
    s = sclass.Signalling()
    s.clock = lambda: 1_900_009_000.0
    s.take("SF", {"area_id": AREA, "address": "00", "data": "01"}, 1_900_000_000.0)
    s.take("SF", {"area_id": AREA, "address": "00", "data": "03"}, 1_900_000_060.0)
    assert s.value((AREA, 0, 0)) == 1 and len(s.waiting) == 1
    s.take("SF", {"area_id": "XX", "address": "00", "data": "00"}, 1_900_000_060.0 + sclass.BREAK + 1)
    assert s.value((AREA, 0, 0)) is None and not s.waiting and not s.changed
    s.take("SF", {"area_id": AREA, "address": "00", "data": "00"}, 1_900_000_062.0 + sclass.BREAK)
    assert s.value((AREA, 0, 0)) == 0 and not s.waiting             # (its first value again, not a change)


def test_audit5_a_new_berth_step_clears_only_its_own_areas_meanings():
    """LIV-18: one step never heard before made every area's meanings be worked out again."""
    got = sclass.Learner()
    got._cache = {("AA", 0, 0): None, ("BB", 0, 0): None}
    got.link("AA", "0001", "0002")
    assert list(got._cache) == [("BB", 0, 0)]
