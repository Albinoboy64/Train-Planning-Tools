"""More data on the network: sunrise and sunset, the Office of Rail and Road's station usage, National Rail's station
details and service status, the Met Office's warnings and punctuality from Live's kept times. Synthetic data and
stand-in answers only: the tests never reach the web."""
from __future__ import annotations

import csv
import datetime as dt
import zipfile

import pytest

from rstools.mapdata import kb, metoffice, punctuality, sun, usage
from rstools.mapdata import stretches as S


# ----------------------------------------------------------------------------------------------- sunrise and sunset
def test_sunrise_and_sunset_in_uk_clock_time():
    rise, set_ = sun.sun_times(51.5074, -0.1278, dt.date(2026, 12, 11))         # London, winter (GMT)
    assert abs(rise - (7 * 60 + 56)) <= 2 and abs(set_ - (15 * 60 + 52)) <= 2
    rise, set_ = sun.sun_times(51.5074, -0.1278, dt.date(2026, 6, 21))          # midsummer (BST)
    assert abs(rise - (4 * 60 + 43)) <= 2 and abs(set_ - (21 * 60 + 21)) <= 2
    assert sun.sun_times(80.0, 0.0, dt.date(2026, 12, 21)) == (None, None)      # (polar night)
    assert sun.is_dark(17 * 60, 476, 952) and not sun.is_dark(12 * 60, 476, 952) and sun.is_dark(25 * 60, 476, 952)
    assert sun.words(476, 952) == "Sunrise 07:56, sunset 15:52 (7 h 56 min of daylight)"
    assert sun._utc_offset(dt.date(2026, 3, 29)) == 60 and sun._utc_offset(dt.date(2026, 3, 28)) == 0


# ----------------------------------------------------------------------------------------------- station usage
HEADER = ["NLC", "TLC", "Station name", "Region", "Entries & Exits 2023-24", "Entries & Exits 2024-25",
          "Interchanges 2024-25", "Change in entries & exits"]
ROWS = [["5268", "BTN", "Brighton", "South East", "17,000,000", "17,500,123", "100", "3%"],
        ["5263", "PRP", "Preston Park", "South East", "800000", "812,345", "0", "2%"],
        ["", "", "Total", "", "", "18312468", "", ""]]


def test_station_usage_is_read_from_the_latest_year(tmp_path):
    path = tmp_path / "1410.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Table 1410: passenger entries and exits"])
        w.writerow([])
        w.writerow(HEADER)
        w.writerows(ROWS)
    found, year = usage.read(str(path))
    assert found == {"BTN": 17500123.0, "PRP": 812345.0} and year == "2024-25"
    tips = usage.by_tiploc(found, {"BTN": ["BRGHTN"], "PRP": ["PRSP", "PRSTP"]})
    assert tips == {"BRGHTN": 17500123.0, "PRSP": 812345.0, "PRSTP": 812345.0}
    where = str(tmp_path / "station_usage.json")
    usage.save(tips, year, str(path), where)
    assert usage.load(where) == (tips, "2024-25")
    assert usage.words(17500123, "2024-25") == "Entries and exits 2024-25: 17.5 million"
    assert usage.words(812345, "") == "Entries and exits: 812 thousand"
    assert 3.0 <= usage.ring(800) < usage.ring(812345) < usage.ring(17500123) <= 8.0
    usage.forget(where)
    assert usage.load(where) == ({}, "")
    with pytest.raises(usage.UsageError, match="station code"):
        bad = tmp_path / "bad.csv"
        bad.write_text("A,B\n1,2\n", encoding="utf-8")
        usage.read(str(bad))


def test_station_usage_from_an_opendocument_spreadsheet(tmp_path):
    def cell(v, n=1):
        rep = f' table:number-columns-repeated="{n}"' if n > 1 else ""
        if isinstance(v, (int, float)):
            return (f'<table:table-cell office:value-type="float" office:value="{v}"{rep}><text:p>{v}</text:p>'
                    "</table:table-cell>")
        from xml.sax.saxutils import escape
        return f"<table:table-cell{rep}><text:p>{escape(v)}</text:p></table:table-cell>"

    def row(values):
        return "<table:table-row>" + "".join(cell(v) for v in values) + cell("", 1000) + "</table:table-row>"
    notes = "<table:table table:name='Notes'>" + row(["About this table"]) + "</table:table>"
    data = ("<table:table table:name='1410'>" + row(HEADER) + row(["5268", "BTN", "Brighton", "SE", 17000000,
                                                                  17500123, 100, 0.03])
            + '<table:table-row table:number-rows-repeated="1048000"><table:table-cell/></table:table-row>'
            + "</table:table>")
    content = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content '
               'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
               'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
               'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:spreadsheet>'
               + notes + data + "</office:spreadsheet></office:body></office:document-content>")
    path = tmp_path / "1410.ods"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", content)
    assert usage.read(str(path)) == ({"BTN": 17500123.0}, "2024-25")


# ----------------------------------------------------------------------------------------------- Knowledgebase
STATIONS = b"""<?xml version="1.0" encoding="utf-8"?>
<StationList xmlns="http://nationalrail.co.uk/xml/station" xmlns:com="http://nationalrail.co.uk/xml/common">
 <Station><CrsCode>BTN</CrsCode><AlternativeIdentifiers><NationalLocationCode>5268</NationalLocationCode>
  <Tiplocs><Tiploc>BRGHTN</Tiploc></Tiplocs></AlternativeIdentifiers><Name>Brighton</Name>
  <StationOperator>SN</StationOperator><Staffing><StaffingLevel>fullTime</StaffingLevel></Staffing>
  <Accessibility><StepFreeAccess><Coverage>wholeStation</Coverage>
   <Annotation><com:Note>Lifts to every platform.</com:Note></Annotation></StepFreeAccess></Accessibility></Station>
 <Station><CrsCode>PRP</CrsCode><Name>Preston Park</Name><Staffing><StaffingLevel>partTime</StaffingLevel>
  </Staffing></Station>
</StationList>"""
NSI = b"""<NSI xmlns="http://nationalrail.co.uk/xml/serviceindicator">
 <TOC><TocCode>XC</TocCode><TocName>CrossCountry</TocName><Status>Good service</Status></TOC>
 <TOC><TocCode>SN</TocCode><TocName>Southern</TocName><Status>Minor delays on some routes</Status>
  <StatusDescription>Minor delays on some routes</StatusDescription>
  <ServiceGroup><GroupName>Brighton Main Line</GroupName><CustomDetail>Signalling problem at Haywards Heath
  </CustomDetail></ServiceGroup></TOC>
 <TOC><TocCode>GW</TocCode><TocName>Great Western Railway</TocName><Status>Major delays</Status></TOC>
</NSI>"""


def test_national_rails_station_details_by_tiploc(tmp_path):
    from rstools.statspack.loadings import crs_table
    found = kb.stations(STATIONS, {})
    assert set(found) == {"BRGHTN", "PRP"}
    # The real feed seldom lists TIPLOCs: a station without is keyed by its CRS's TIPLOCs (CORPUS's, shipped)
    assert set(kb.stations(STATIONS)) == {"BRGHTN", *crs_table()["PRP"]}
    btn = found["BRGHTN"]
    assert (btn.crs, btn.name, btn.staffing, btn.step_free) == ("BTN", "Brighton", "fullTime", "wholeStation")
    assert btn.rows() == [("Staffing", "Staffed full time"),
                          ("Step-free access", "Step-free: the whole station. Lifts to every platform."),
                          ("Station operator", "SN")]
    where = str(tmp_path / "kb_stations.json")
    assert kb.save_stations(found, where) and kb.load_stations(where) == found
    with pytest.raises(kb.KbError, match="not the Knowledgebase stations"):
        kb.stations(NSI)


def test_operators_service_status_trouble_and_gtr_first():
    found = kb.service_status(NSI)
    assert [s.code for s in found] == ["GW", "SN", "XC"] and found[2].good
    rows = kb.status_rows(found)
    assert rows[0] == ("Southern", "Minor delays on some routes\nBrighton Main Line: Signalling problem at "
                                   "Haywards Heath")
    assert [r[0] for r in rows] == ["Southern", "Great Western Railway", "CrossCountry"]
    with pytest.raises(kb.KbError, match="gives National Rail's incidents"):    # the incidents address pasted twice
        kb.service_status(b'<Incidents xmlns="http://nationalrail.co.uk/xml/incident"/>')


class Answer:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.body


def test_each_knowledgebase_feed_is_fetched_with_its_own_key(tmp_path):
    from rstools.livefeed import account
    seen = []

    def opener(req, timeout=0):
        seen.append((req.full_url, req.get_header("X-apikey")))
        return Answer(NSI)
    assert kb.fetch("status", "https://example.test/nsi", "k-status", opener=opener) == NSI
    assert seen == [("https://example.test/nsi", "k-status")]
    with pytest.raises(kb.KbError, match="Knowledgebase Stations in Settings > Accounts and keys"):
        kb.fetch("stations", "", "", opener=opener)
    where = str(tmp_path / "live.json")
    account.save_kb("stations", "https://example.test/st", "k-st", where)
    account.save_kb("status", "https://example.test/nsi", "k-status", where)
    assert account.kb_key("stations", where) == "k-st" and account.kb_key("status", where) == "k-status"
    assert "k-st" not in (tmp_path / "live.json").read_text(encoding="utf-8")
    account.forget(where)
    assert account.kb_key("stations", where) == "" and account.kb_url("status", where) == "https://example.test/nsi"


def test_a_gzipped_answer_is_unpacked_within_the_limit(monkeypatch):
    """The Rail Data Marketplace sends its Knowledgebase files gzipped: they are unpacked, and one that would
    unpack past the limit is refused, not unpacked into memory."""
    import gzip
    assert kb.fetch("status", "https://example.test/nsi", "k", opener=lambda req, timeout=0: Answer(
        gzip.compress(NSI))) == NSI
    assert kb.service_status(kb.fetch("status", "https://example.test/nsi", "k",
                                      opener=lambda req, timeout=0: Answer(gzip.compress(NSI))))
    from rstools import limits
    monkeypatch.setattr(limits, "_cache", {**limits.current(), "WEB_LAYER_MAX_BYTES": 1000})
    with pytest.raises(kb.KbError, match="larger than the File limits"):
        kb.fetch("status", "https://example.test/nsi", "k",
                 opener=lambda req, timeout=0: Answer(gzip.compress(b" " * 100_000)))
    with pytest.raises(kb.KbError, match="could not be unpacked"):
        kb.fetch("status", "https://example.test/nsi", "k", opener=lambda req, timeout=0: Answer(kb.GZIP + b" junk"))


def test_the_stations_feed_is_fetched_for_each_station_operator():
    """An address with {TOC} in it (the feed's own form) is fetched for each station operator; one the feed does not
    know is refused and skipped; a refusal of every one is the planner's (a wrong key)."""
    import gzip
    import io
    import urllib.error
    asked = []

    def opener(req, timeout=0):
        asked.append(req.full_url.rsplit("-", 1)[-1])
        if not req.full_url.endswith("stations-SN.xml"):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b""))
        return Answer(gzip.compress(STATIONS))
    seen = []
    found = kb.fetch_stations("https://example.test/4.0/stations-{TOC}.xml", "k", opener=opener,
                              progress=lambda code, n, of: seen.append((code, n, of)))
    assert asked[0] == "SN.xml" and len(asked) == len(kb.OPERATORS) and seen[-1][1:] == (len(kb.OPERATORS),) * 2
    assert found == kb.stations(STATIONS)
    with pytest.raises(kb.KbError, match="refused the key"):
        kb.fetch_stations("https://example.test/4.0/stations-{toc}.xml", "wrong",
                          opener=lambda req, timeout=0: opener(type("R", (), {"full_url": "x"})(), timeout))
    assert kb.fetch_stations("https://example.test/st.xml", "k", opener=lambda req, timeout=0: Answer(STATIONS))


# ----------------------------------------------------------------------------------------------- Met Office
def feed(*items) -> bytes:
    body = "".join(f"<item><title>{t}</title><link>{link}</link><description>{d}</description>"
                   f"<pubDate>Fri, 11 Dec 2026 06:00:00 GMT</pubDate></item>" for t, link, d in items)
    return (f'<?xml version="1.0"?><rss version="2.0"><channel><title>Met Office warnings</title>'
            f"<link>https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings</link>{body}"
            "</channel></rss>").encode()


SE = feed(("Yellow warning of wind affecting London &amp; South East England",
           "https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings#?id=abc", "Strong winds &lt;b&gt;"),
          ("Amber warning of rain affecting London &amp; South East England",
           "https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings#?id=def", "Heavy rain"))


def stand_in(asked):
    def opener(req, timeout=0):
        asked.append(req.full_url)
        if req.full_url.endswith("/se"):
            return Answer(SE)
        if req.full_url.endswith("/wl"):
            raise OSError("no answer")
        return Answer(feed())
    return opener


def test_the_met_offices_warnings_are_one_disc_a_region():
    from rstools.network import model
    asked: list = []
    found, pages = metoffice.fetch(stand_in(asked))
    assert len(asked) == len(metoffice.REGIONS) and "wl" not in pages
    assert [(w.region, w.level) for w in found] == [("se", 1), ("se", 2)]
    assert found[0].title == "Yellow warning of wind affecting London & South East England"
    assert found[0].issued is not None
    got = metoffice.stretches(found, pages, S.Placer(model.railway_only()))
    assert len(got) == 1 and got[0].level == 2 and len(got[0].way) == 1
    assert got[0].card[0] == ("Weather warnings: London & South East England", "title")
    assert got[0].card[1] == ("Amber warning of rain affecting London & South East England", "warn")
    assert got[0].card[-1] == (metoffice.CREDIT, "")
    assert got[0].link == "https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings"
    assert metoffice.safe_link("https://evil.example/metoffice.gov.uk/") == ""
    assert metoffice.summary(found, got).startswith("Weather warnings: 2 warnings in 1 region.")

    def offline(req, timeout=0):
        raise OSError("offline")
    with pytest.raises(metoffice.WeatherError, match="could not be reached"):
        metoffice.fetch(offline)


# ----------------------------------------------------------------------------------------------- punctuality
def test_punctuality_discs_from_the_kept_times():
    from rstools.livefeed.report import Tally
    from rstools.network import model

    class Move:
        def __init__(self, train, late):
            self.train_id, self.late = train, late
    busy, quiet, few = Tally(), Tally(), Tally()
    for n in range(20):
        busy.add(Move(f"b{n}", 8 if n % 2 else 0))
        quiet.add(Move(f"q{n}", 0 if n else 2))
    few.add(Move("f", 30))
    got, lost = punctuality.stretches({"BRGHTN": busy, "PRSP": quiet, "BURGESH": few, "NOWHERE": busy},
                                      S.Placer(model.railway_only()), days="01/12/2026 to 10/12/2026")
    assert lost == 1 and [s.card[0][0] for s in got] == ["Punctuality: PRSP", "Punctuality: BRGHTN"]
    assert got[-1].card[1][0] == "50% on time of 20 reports (20 trains)" and got[-1].level > got[0].level
    assert punctuality.summary(got, {"a": busy}, "01/12/2026", 1) == (
        "Punctuality from Live trains' kept times, 01/12/2026: 2 places shown (each with at least 10 reports); 1 place "
        "not on the map.")


class _CutOff(Answer):
    """An answer cut off part way (http.client's IncompleteRead, which is not an OSError)."""

    def read(self, n=-1):
        import http.client
        raise http.client.IncompleteRead(b"<")


def test_answers_cut_off_part_way_are_said_in_words():
    with pytest.raises(kb.KbError, match="could not be reached"):
        kb.fetch("status", "https://example.test/nsi", "k", opener=lambda req, timeout=0: _CutOff(b""))
    with pytest.raises(metoffice.WeatherError, match="could not be reached"):
        metoffice._get("https://example.test/se", lambda req, timeout=0: _CutOff(b""), 5.0)


def test_the_knowledgebase_key_is_never_carried_on_to_a_redirect():
    """urllib copies a request's ordinary headers onto the request a redirect makes (an http:// one included)."""
    seen = []

    def opener(req, timeout=0):
        seen.append((dict(req.headers), dict(req.unredirected_hdrs)))
        return Answer(NSI)
    kb.fetch("status", "https://example.test/nsi", "secret-key", opener=opener)
    headers, unredirected = seen[0]
    assert unredirected.get("X-apikey") == "secret-key" and "secret-key" not in headers.values()
