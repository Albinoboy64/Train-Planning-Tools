"""National Rail's engineering works and disruption (rstools.mapdata.works). Synthetic incidents only."""
from __future__ import annotations

import datetime as dt

import pytest

from rstools.mapdata import stretches as S
from rstools.mapdata import works as W

NOW = dt.datetime(2026, 12, 11, 12, 0)


def incident(number, planned, summary, routes, periods, ops=("SN",), cleared="false", priority=2):
    spans = "".join(f"<ValidityPeriod><com:StartTime>{a}</com:StartTime>"
                    + (f"<com:EndTime>{b}</com:EndTime>" if b else "") + "</ValidityPeriod>" for a, b in periods)
    who = "".join(f"<AffectedOperator><OperatorRef>{o}</OperatorRef><OperatorName/></AffectedOperator>"
                  for o in ops) if ops else "<AllOperators/>"
    return (f"<PtIncident><CreationTime>2026-12-01T09:00:00.000Z</CreationTime>"
            f"<IncidentNumber>{number}</IncidentNumber>{spans}<Planned>{planned}</Planned>"
            f"<Summary><![CDATA[ {summary} ]]></Summary>"
            f"<Description><![CDATA[ <p>Buses replace trains.</p><p>Allow extra time &amp; check before you "
            f"travel.</p> ]]></Description>"
            f"<Affects><Operators>{who}</Operators><RoutesAffected><![CDATA[ <p>{routes}</p> ]]></RoutesAffected>"
            f"</Affects><ClearedIncident>{cleared}</ClearedIncident><IncidentPriority>{priority}</IncidentPriority>"
            f"</PtIncident>")


def feed(*items) -> bytes:
    return ('<?xml version="1.0" encoding="utf-8"?><Incidents xmlns:com="http://nationalrail.co.uk/xml/common" '
            'xmlns="http://nationalrail.co.uk/xml/incident">' + "".join(items) + "</Incidents>").encode()


SAMPLE = feed(
    incident("A1", "true", "Engineering works between Brighton and Haywards Heath",
             "between Brighton and Haywards Heath all lines are closed",
             [("2026-12-13T00:30:00.000Z", "2026-12-14T05:00:00.000Z")]),
    incident("B2", "false", "Disruption at Burgess Hill", "Trains to and from Brighton",
             [("2026-12-11T10:00:00.000Z", "")], ops=(), priority=1),
    incident("C3", "true", "Works between Nowhere Junction and Elsewhere", "",
             [("2026-12-12T01:00:00.000Z", "2026-12-12T05:00:00.000Z")]),
    incident("D4", "true", "Works next month between Brighton and Hove", "",
             [("2027-01-20T01:00:00.000Z", "2027-01-20T05:00:00.000Z")]),
    incident("E5", "false", "Cleared: disruption between Brighton and Hove", "",
             [("2026-12-11T08:00:00.000Z", "")], cleared="true"))


def test_the_incidents_feed_is_read():
    found = W.parse(SAMPLE)
    assert [i.number for i in found] == ["A1", "B2", "C3", "D4", "E5"]
    a1 = found[0]
    assert a1.planned and a1.summary == "Engineering works between Brighton and Haywards Heath"
    assert a1.description == "Buses replace trains.\nAllow extra time & check before you travel."
    assert a1.periods == [(dt.datetime(2026, 12, 13, 0, 30), dt.datetime(2026, 12, 14, 5, 0))]
    assert a1.operators == ["SN"] and not a1.in_force(NOW) and a1.soon(NOW)
    b2 = found[1]
    assert not b2.planned and b2.operators == ["all"] and b2.priority == 1 and b2.in_force(NOW)
    assert found[4].cleared and not found[3].soon(NOW)
    assert W.ends(a1) == [("Brighton", "Haywards Heath")] and W.ends(b2) == [("Burgess Hill", "")]


def test_a_wrong_answer_is_refused_in_plain_words():
    with pytest.raises(W.WorksError, match="looks like JSON"):
        W.parse(b'{"incidents": []}')
    with pytest.raises(W.WorksError, match="not National Rail's incidents"):
        W.parse(b"<Other/>")
    with pytest.raises(Exception, match="DOCTYPE"):
        W.parse(b'<!DOCTYPE x [<!ENTITY a "b">]><Incidents/>')


def test_the_works_are_fetched_with_the_planners_key(monkeypatch):
    import urllib.error
    import urllib.request
    seen = {}

    class Answer:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return self.body

    def opener(req, timeout=0):
        seen["url"], seen["key"] = req.full_url, req.get_header("X-apikey")
        return Answer(SAMPLE)
    assert W.fetch("https://example.test/incidents", "k123", opener) == SAMPLE
    assert seen == {"url": "https://example.test/incidents", "key": "k123"}
    with pytest.raises(W.WorksError, match="Settings > Accounts and keys"):
        W.fetch("", "k123", opener)
    with pytest.raises(W.WorksError, match="https://"):
        W.fetch("http://example.test/incidents", "k123", opener)

    def refused(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    with pytest.raises(W.WorksError, match="refused the key"):
        W.fetch("https://example.test/incidents", "bad", refused)
    assert urllib.request.urlopen is not opener


def test_the_works_are_placed_between_their_ends():
    from rstools.network import model
    net = model.railway_only()
    placer = S.Placer(net, way=lambda a, b: [a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), b])
    from rstools.mapdata.possessions import end_finder
    got, lost = W.stretches(W.parse(SAMPLE), placer, end_finder(net), NOW)
    assert lost == 1                                                   # (C3: no such places)
    assert [s.card[0][0] for s in got] == ["Engineering works between Brighton and Haywards Heath",
                                           "Disruption at Burgess Hill"]
    works, disruption = got
    assert len(works.way) == 3 and works.level == 0 and works.colour == S.WORKS_COLOURS[0]
    assert works.card[1] == ("Engineering works, planned", "")
    assert ("Sun 13/12/2026 00:30 to Mon 14/12/2026 05:00", "") in works.card
    assert len(disruption.way) == 1 and disruption.level == 4 and disruption.card[1] == ("Disruption, in force now",
                                                                                         "warn")
    assert W.summary(got, lost, W.parse(SAMPLE), NOW) == (
        "Engineering works and disruption for the next 7 days: 2 engineering works notices and 1 disruption, "
        "2 stretches shown (1 incident with no place found).")


def test_the_incidents_key_is_kept_protected(tmp_path):
    from rstools.livefeed import account
    where = str(tmp_path / "live.json")
    account.save_kb("incidents", "https://example.test/incidents", "secret-key", where)
    assert account.kb_url("incidents", where) == "https://example.test/incidents"
    assert account.kb_key("incidents", where) == "secret-key"
    assert "secret-key" not in (tmp_path / "live.json").read_text(encoding="utf-8")
    account.save_kb("incidents", "https://example.test/other", "", where)
    assert account.kb_key("incidents", where) == "secret-key"
    account.forget(where)
    assert account.kb_key("incidents", where) == "" and account.kb_url("incidents", where) == "https://example.test/other"
