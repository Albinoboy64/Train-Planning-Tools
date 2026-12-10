"""rstools.progress: how far a long read has gone, told only to a helper thread that listens."""
from __future__ import annotations

import threading

from rstools import attune_xml, progress


def test_shares_are_told_through_parts_and_only_where_someone_listens(tmp_path):
    heard: list = []
    with progress.listen(heard.append):
        with progress.part(0.0, 0.5):
            progress.tell(0.5)
        with progress.part(0.5, 1.0):
            with progress.part(0.0, 0.5):                 # (a part inside a part: 50% to 75%)
                progress.tell(1.0)
            progress.tell(0.001)                          # (less than STEP since the last: not told)
    assert heard == [0.25, 0.5, 0.75, 1.0]
    progress.tell(0.5)                                    # (no one listens: nothing happens)
    with progress.part(0.0, 1.0):
        pass
    assert heard == [0.25, 0.5, 0.75, 1.0]
    elsewhere: list = []
    with progress.listen(elsewhere.append):               # (another thread's reads are not told here)
        t = threading.Thread(target=lambda: progress.tell(0.9))
        t.start()
        t.join()
    assert elsewhere == []


def test_reading_an_attune_xml_tells_how_much_of_the_file_is_read(tmp_path):
    path = tmp_path / "plan.xml"
    trains = "".join(f'<train id="1A{i:02d}" trainKey="{i}"><leg/></train>' for i in range(4000))
    path.write_text(f'<?xml version="1.0"?><diagramExchange>{trains}</diagramExchange>', encoding="utf-8")
    plain = sum(1 for _e in attune_xml.walk(str(path)))   # (no one listens: read from the path, as before)
    heard: list = []
    with progress.listen(heard.append):
        told = sum(1 for _e in attune_xml.walk(str(path)))
    assert told == plain and heard and heard == sorted(heard) and heard[-1] == 1.0 and len(heard) > 2
