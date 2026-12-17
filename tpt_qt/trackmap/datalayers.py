"""Show > Data on the network: delays, works, floods, usage, weather, TPRs and the Sectional Appendix.

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any, Callable, Optional, Sequence, Tuple

from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox

from rstools.filetypes import dialog_filter
from tpt_qt import workers
from tpt_qt.trackmap.common import (
    TITLE, LOAD_NAMES, LAYER_OFF)

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


def _fill_data_menu(self: MapPage) -> None:
    self.data_menu.clear()
    self._data_menu(self.data_menu)


def _data_menu(self: MapPage, m: QMenu) -> QMenu:
    """Show > Data on the network: the layers read from other data (delays, engineering works, flood and
    weather warnings, punctuality), station details, station usage and operators' service status. Made, not
    shown, so the tests can use it."""
    m.setToolTipsVisible(True)
    delays = m.addAction("Show delays from Network Rail's delay files...")
    delays.setToolTip("Colour the network by delay minutes from Network Rail's historic delay attribution files "
                      "(CSV or zip, from the Rail Data Marketplace).")
    delays.triggered.connect(self._ask_delays)
    if self._delays is not None:
        self._delays_menu(m.addMenu("Delays shown"))
    punct = m.addAction("Show punctuality from Live trains' kept times")
    punct.setToolTip("Colour each place by its average lateness, from the real times kept with Live trains on.")
    punct.triggered.connect(lambda _c=False: self.show_lateness())
    m.addSeparator()
    works = m.addAction("Show engineering works and disruption")
    works.setToolTip("National Rail's engineering works and disruption for the next week, fetched with your "
                     "Rail Data Marketplace key (Settings > Accounts and keys).")
    works.triggered.connect(lambda _c=False: self._ask_works(False))
    saved = m.addAction("Show engineering works from a saved file...")
    saved.setToolTip("National Rail's engineering works and disruption from an incidents XML saved from the Rail "
                     "Data Marketplace.")
    saved.triggered.connect(lambda _c=False: self._ask_works(True))
    floods = m.addAction("Show flood warnings near the railway")
    floods.setToolTip("The Environment Agency's flood warnings in force in England, near stations and timing "
                      "points.")
    floods.triggered.connect(lambda _c=False: self.show_floods())
    weather = m.addAction("Show Met Office weather warnings")
    weather.setToolTip("The Met Office's severe weather warnings for each region of Great Britain.")
    weather.triggered.connect(lambda _c=False: self.show_weather())
    m.addSeparator()
    status = m.addAction("Operators' service status...")
    status.setToolTip("Each operator's service status from National Rail, fetched with your Rail Data "
                      "Marketplace key (Settings > Accounts and keys).")
    status.triggered.connect(lambda _c=False: self.service_status())
    kb = m.addAction("Fetch station details from National Rail")
    kb.setToolTip("Staffing and step-free access for each station's card and Details, kept on this PC.")
    kb.triggered.connect(lambda _c=False: self.fetch_station_details())
    usage = m.addAction("Add station usage from the Office of Rail and Road...")
    usage.setToolTip("Each station's yearly entries and exits (Table 1410), for larger rings at busier "
                     "stations.")
    usage.triggered.connect(self._ask_usage)
    shown = [(name, words) for name, words in LAYER_OFF if self.network is not None and name in self.network.extra]
    if shown:
        m.addSeparator()
        for name, words in shown:
            m.addAction(words).triggered.connect(lambda _c=False, n=name: self.clear_layer(n))
    return m


def _open_link(self: MapPage, url: str) -> None:
    """A layer's web page in the planner's browser: only the Met Office's or National Rail's own https pages."""
    import re

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    if re.match(r"https://(www\.|weather\.)?(metoffice\.gov\.uk|nationalrail\.co\.uk)/", url):
        QDesktopServices.openUrl(QUrl(url))


def clear_layer(self: MapPage, name: str) -> None:
    """Take a layer off the network (a placing under way is dropped)."""
    if name == "delays":
        self.clear_delays()
        return
    if name == "works":
        self._works = None
    self._layer_asked[name] = self._layer_asked.get(name, 0) + 1
    self._loading_end(name)
    if self.network is not None:
        self.network.extra.pop(name, None)
        self.network._draw()
    self.status.setText("")


def show_lateness(self: MapPage) -> None:
    """Each place's lateness from the real times kept (read in a helper thread), as discs."""
    self.show_network(True)
    self._loading_set("punctuality", "Reading Live trains' kept times")
    net = self.network

    def read(stop: Callable[[], bool]):
        from rstools.mapdata import punctuality
        return punctuality.tallies(stop)

    def place(value) -> None:
        places, days = value

        def make(placer) -> Tuple[list, str]:
            from rstools.mapdata import punctuality
            names = dict(net.net.names) if net is not None else {}
            got, lost = punctuality.stretches(places, placer, lambda t: names.get(t, t), days)
            return got, punctuality.summary(got, places, days, lost)
        self._place_layer("punctuality", make)
    self._fetch_layer("punctuality", read, place)


def show_weather(self: MapPage, opener: Optional[Callable] = None) -> None:
    """The Met Office's warnings for each region, fetched in a helper thread (`opener`: the tests' stand-in for
    the web), then placed as a disc in each region with warnings."""
    self.show_network(True)
    self._loading_set("weather", "Fetching the Met Office's weather warnings")
    self.status.setText("")

    def fetch(stop: Callable[[], bool]):
        from rstools.mapdata import metoffice
        return metoffice.fetch(opener, stop=stop)

    def place(value) -> None:
        found, pages = value

        def make(placer) -> Tuple[list, str]:
            from rstools.mapdata import metoffice
            got = metoffice.stretches(found, pages, placer)
            return got, metoffice.summary(found, got)
        self._place_layer("weather", make)
    self._fetch_layer("weather", fetch, place)


def service_status(self: MapPage, opener: Optional[Callable] = None) -> None:
    """Each operator's service status (National Rail's national service indicator), fetched in a helper thread
    and shown in a window, GTR's operators first."""
    self.status.setText("Fetching the operators' service status...")

    def work() -> None:
        from rstools.livefeed import account
        from rstools.mapdata import kb
        try:
            data = kb.fetch("status", account.kb_url("status"), account.kb_key("status"), opener=opener)
            self.q.put(("kb_status", kb.status_rows(kb.service_status(data)), ""))
        except kb.KbError as exc:
            self.q.put(("kb_status", None, str(exc)))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("kb_status", None, errorlog.describe(exc)))
    workers.start(work)


def _kb_status_in(self: MapPage, rows, error: str):
    if error or rows is None:
        self.tell("The operators' service status could not be fetched.",
                  error or "The service status could not be read.")
        return None
    from tpt_qt.dialogs import place_details as show
    self.status.setText("Operators' service status from National Rail Enquiries.")
    return show(self, "Operators' service status", rows or [("Operators", "None listed")])


def fetch_station_details(self: MapPage, opener: Optional[Callable] = None, where: str = "") -> None:
    """National Rail's stations feed fetched in a helper thread, each station's staffing and step-free access
    kept on this PC (kb_stations.json) for the network's place cards and Details."""
    self.status.setText("Fetching the station details from National Rail...")

    def work() -> None:
        from rstools.livefeed import account
        from rstools.mapdata import kb
        try:
            def progress(code: str, n: int, of: int) -> None:
                self.q.put(("status_note", f"Fetching the station details from National Rail ({n} of {of} "
                                           "station operators)..."))
            found = kb.fetch_stations(account.kb_url("stations"), account.kb_key("stations"), opener=opener,
                                      progress=progress)
            if not kb.save_stations(found, where):
                raise kb.KbError("The station details could not be kept: check the settings folder can be "
                                 "written to.")
            self.q.put(("kb_stations", found, ""))
        except kb.KbError as exc:
            self.q.put(("kb_stations", None, str(exc)))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("kb_stations", None, errorlog.describe(exc)))
    workers.start(work)


def _kb_stations_in(self: MapPage, found, error: str) -> None:
    if error or found is None:
        self.tell("The station details could not be fetched.", error or "The station details could not be read.")
        return
    from rstools.naming import plural
    if self.network is not None:
        self.network.kb_stations = found
    crs = {s.crs for s in found.values()}
    self.status.setText(f"Station details: {plural(len(crs), 'station')} from National Rail Enquiries, kept "
                        "on this PC. Hover a station, or open its Details, to see them.")


def _ask_usage(self: MapPage) -> None:
    path, _f = QFileDialog.getOpenFileName(self, "Choose the Office of Rail and Road's station usage table", "",
                                           dialog_filter("station_usage"))
    if path:
        self.add_usage(os.path.normpath(path))


def add_usage(self: MapPage, path: str, where: str = "") -> None:
    """The station usage table read in a helper thread; the totals by TIPLOC kept on this PC."""
    self.status.setText("Reading the station usage...")

    def work() -> None:
        from rstools.fsutil import UnsafeFileError
        from rstools.mapdata import usage
        from rstools.statspack.loadings import crs_table
        try:
            found, year = usage.read(path)
            tips = usage.by_tiploc(found, crs_table())
            usage.save(tips, year, path, where)
            self.q.put(("usage", (tips, year, usage.summary(tips, found, year)), ""))
        except (usage.UsageError, UnsafeFileError) as exc:
            self.q.put(("usage", None, str(exc)))
        except OSError as exc:            # (a file problem in plain words, never '[Errno 13] ...')
            self.q.put(("usage", None, workers.problem(exc, "The station usage file could not be read")))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("usage", None, errorlog.describe(exc)))
    workers.start(work)


def _usage_in(self: MapPage, value, error: str) -> None:
    if error or value is None:
        self.tell("The station usage could not be added.", error or "The station usage could not be read.")
        return
    tips, year, words = value
    if self.network is not None:
        self.network.usage, self.network.usage_year = tips, year
        self.network._draw()
    self.status.setText(words)

# ------------------------------------------------------------------------------------------- delays

def _ask_delays(self: MapPage) -> None:
    paths, _f = QFileDialog.getOpenFileNames(self, "Choose Network Rail's delay files", "",
                                             dialog_filter("delay_files"))
    if paths:
        self.show_delays([os.path.normpath(p) for p in paths])


def show_delays(self: MapPage, paths: Sequence[str]) -> None:
    """Network Rail's delay attribution files read in a helper thread (only totals are kept), then drawn on
    the network: every operator, all day, until another choice is made (Delays shown)."""
    if self.delays_job.running:
        self.status.setText("The delay file is still being read: wait for it, or press Stop, then try again.")
        return
    self.show_network(True)
    q = self.delays_q
    q.reset()
    self.delays_job.begin(q, "Reading the delay files..." if len(paths) > 1 else "Reading the delay file...")
    failed = "The delay file could not be read"

    def work() -> None:
        from rstools.fsutil import UnsafeFileError
        from rstools.mapdata import delays
        try:
            found = delays.read(paths, stop=lambda: q.stopping,
                                progress=lambda rows: q.put(("delays_rows", rows)))
            q.put(("delays", found, ""))
        except (delays.DelayFileError, UnsafeFileError) as exc:
            q.put(("delays", None, "" if q.stopping else str(exc)))
        except OSError as exc:            # (a file problem in plain words, never '[Errno 13] ...')
            q.put(("delays", None, workers.problem(exc, failed)))
        except (UnicodeError, ValueError):    # not text a delay file holds: said plainly, details logged
            from rstools import errorlog
            errorlog.write("Delay file not read: " + errorlog.format_exc())
            q.put(("delays", None, f"{failed}: it is not a CSV file (or a zip of them) as Network Rail "
                                   "publishes them."))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            q.put(("delays", None, errorlog.describe(exc)))
    workers.start(work)


def _delays_rows(self: MapPage, rows: int) -> None:
    self.delays_job.step(f"Reading the delay file ({rows:,} rows so far)...")


def _delays_in(self: MapPage, found, error: str) -> None:
    stopped = self.delays_q.stopping
    self.delays_job.end()
    self.delays_q.reset()
    self.status.setText("")
    if stopped and found is None:
        self.status.setText("Stopped: no delays were shown.")
        return
    if error or found is None:
        self.tell("The delays could not be shown.", error or "The delay file could not be read.")
        return
    if not found.sections:
        self.status.setText("The delay file holds no delays (only cancellations, or no rows).")
        return
    self._delays, self._delay_hours, self._delay_ops = found, "day", None
    self._draw_delays()


def _delays_menu(self: MapPage, menu: QMenu) -> None:
    """Show > Data on the network > Delays shown: the hours and operators counted, and taking them off."""
    from rstools.mapdata.delays import HOUR_NAMES
    found = self._delays
    if found is None:
        return
    for key, name in HOUR_NAMES.items():
        act = menu.addAction(name)
        act.setCheckable(True)
        act.setChecked(self._delay_hours == key)
        act.triggered.connect(lambda _c=False, k=key: self._delay_choice(hours=k))
    menu.addSeparator()
    every = menu.addAction("Every operator")
    every.setCheckable(True)
    every.setChecked(self._delay_ops is None)
    every.triggered.connect(lambda _c=False: self._delay_choice(ops=()))
    from rstools.naming import plural
    from rstools.mapdata.delays import most
    for code, mins in most(found.operators, 15):
        act = menu.addAction(f"Operator {code or '(not given)'}: {plural(round(mins), 'minute')}")
        act.setCheckable(True)
        act.setChecked(self._delay_ops == (code,))
        act.triggered.connect(lambda _c=False, c=code: self._delay_choice(ops=(c,)))
    menu.addSeparator()
    menu.addAction("Take the delays off").triggered.connect(self.clear_delays)


def _delay_choice(self: MapPage, hours: Optional[str] = None, ops: Optional[tuple] = None) -> None:
    if hours is not None:
        self._delay_hours = hours
    if ops is not None:
        self._delay_ops = tuple(ops) or None
    self._draw_delays()


def clear_delays(self: MapPage) -> None:
    self._delays = None
    if self.network is not None:
        self.network.extra.pop("delays", None)
        self.network._draw()
    self.status.setText("")


def _draw_delays(self: MapPage) -> None:
    """The delays chosen placed along the rails in a helper thread (each way found once), then drawn."""
    net, found = self.network, self._delays
    if net is None or found is None:
        return
    from rstools.mapdata import delays
    hours, ops = delays.HOURS[self._delay_hours], self._delay_ops
    self._loading_set("delays", "Placing the delays on the network")
    asked = self._delays_asked = self._delays_asked + 1

    def place() -> None:
        from rstools.mapdata.stretches import Placer
        try:
            plan_net = net.net
            if self._placer is None or self._placer[0] is not plan_net:
                self._placer = (plan_net, Placer(plan_net))
            got, lost = delays.stretches(found, self._placer[1], hours, ops)
            self.q.put(("delays_drawn", (asked, found, got, lost), ""))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("delays_drawn", None, errorlog.describe(exc)))
    net.when_made(lambda: workers.start(place))


def _delays_drawn_in(self: MapPage, value, error: str) -> None:
    if value is None or error:
        self._loading_end("delays")
        self.status.setText("The delays could not be placed: " + (error.splitlines() or ["failed"])[0])
        return
    asked, found, got, lost = value
    if asked != self._delays_asked or found is not self._delays:
        return                                       # (another choice since: its own placing follows)
    self._loading_end("delays")
    net = self.network
    if net is None:
        return
    from rstools.mapdata.delays import HOUR_NAMES, summary
    net.extra["delays"] = got
    net._draw()
    which = HOUR_NAMES[self._delay_hours].lower() if self._delay_hours != "day" else "all day"
    ops = f", operator {', '.join(self._delay_ops)}" if self._delay_ops else ""
    self.status.setText(summary(found, got, lost) + f" Shown: {which}{ops} (Show > Data on the network > "
                        "Delays shown).")

# ------------------------------------------------------------------------------------------- layers

def _fetch_layer(self: MapPage, name: str, fetch: Callable[[Callable[[], bool]], Any], then: Callable[[Any], None],
                 failed: Optional[Callable[[str], None]] = None) -> None:
    """A layer's data had in a helper thread of its own first (`fetch(stop)`: from the web, or Live's kept days
    read), never inside the placing (which holds the placer's lock), then `then(data)` on the window's thread
    to place it. Asking again, taking the layer off or closing the page stops it; a failure is said in its own
    words (`failed(words)`, else on the status line)."""
    asked = self._layer_asked[name] = self._layer_asked.get(name, 0) + 1
    closing = self._warm_stop

    def stop() -> bool:
        return self._layer_asked.get(name) != asked or closing.is_set()

    def work() -> None:
        try:
            got = fetch(stop)
        except Exception as exc:          # noqa: BLE001 - shown (a web service's own words), else logged
            self.q.put(("layer_data", (name, asked, None, then, failed), workers.problem(exc)))
        else:
            self.q.put(("layer_data", (name, asked, got, then, failed), ""))
    workers.start(work)


def _layer_data_in(self: MapPage, value, error: str) -> None:
    name, asked, got, then, failed = value
    if asked != self._layer_asked.get(name):
        return                                       # (asked again, or taken off, meanwhile)
    if error or got is None:
        self._loading_end(name)
        if failed is not None:
            failed(error)
        else:
            self.status.setText(f"The {LOAD_NAMES.get(name, name)} could not be shown: "
                                + (error.splitlines() or ["failed"])[0])
        return
    then(got)


def _place_layer(self: MapPage, name: str, make: Callable[[Any], Tuple[list, str]]) -> None:
    """A layer's stretches placed along the rails in a helper thread (`make(placer)` -> (stretches, status
    words)), then drawn as net.extra[name]; a placing asked for since replaces it."""
    net = self.network
    if net is None:
        self._loading_end(name)
        return
    asked = self._layer_asked[name] = self._layer_asked.get(name, 0) + 1

    def place() -> None:
        from rstools.mapdata.stretches import Placer
        try:
            with self._placer_lock:
                plan_net = net.net
                if self._placer is None or self._placer[0] is not plan_net:
                    self._placer = (plan_net, Placer(plan_net))
                got, words = make(self._placer[1])
            self.q.put(("layer", (name, asked, got, words), ""))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            self.q.put(("layer", (name, asked, None, ""), workers.problem(exc)))
    net.when_made(lambda: workers.start(place))


def _layer_in(self: MapPage, value, error: str) -> None:
    name, asked, got, words = value
    if asked != self._layer_asked.get(name):
        return
    self._loading_end(name)
    net = self.network
    if got is None or error:
        self.status.setText(f"The {LOAD_NAMES.get(name, name)} could not be placed: "
                            + (error.splitlines() or ["failed"])[0])
        return
    if net is not None:
        net.extra[name] = got
        net._draw()
    self.status.setText(words)


def _ask_works(self: MapPage, from_file: bool) -> None:
    from rstools.livefeed import account
    if not from_file and account.kb_url("incidents") and account.kb_key("incidents"):
        self.show_works()
        return
    if not from_file:                                # (said, not asked: the file is chosen from its own item)
        self.tell("To fetch the engineering works, add the incidents address and key in Settings > Accounts and "
                  "keys. An incidents XML saved from the Rail Data Marketplace can be shown instead: Show > Data "
                  "on the network > Show engineering works from a saved file...")
        return
    path, _f = QFileDialog.getOpenFileName(self, "Choose National Rail's incidents XML", "",
                                           dialog_filter("incidents"))
    if path:
        self.show_works(os.path.normpath(path))


def show_works(self: MapPage, path: str = "") -> None:
    """National Rail's incidents (fetched with the planner's key, or a saved copy) read in a helper thread, then
    placed on the network by their 'between X and Y'."""
    self.show_network(True)
    self._loading_set("works", "Reading the engineering works" if path else "Fetching the engineering works")
    self.status.setText("")

    def work() -> None:
        from rstools.livefeed import account
        from rstools.mapdata import works
        try:
            data = works.read_file(path) if path else works.fetch(account.kb_url("incidents"),
                                                                  account.kb_key("incidents"))
            self.q.put(("works", works.parse(data, os.path.basename(path) or "incidents"), ""))
        except works.WorksError as exc:
            self.q.put(("works", None, str(exc)))
        except OSError as exc:            # (a file problem in plain words; a fetch says it was one)
            self.q.put(("works", None, workers.problem(exc, "The incidents file could not be read" if path
                                                       else "National Rail's incidents could not be fetched")))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("works", None, errorlog.describe(exc)))
    workers.start(work)


def _works_in(self: MapPage, found, error: str) -> None:
    if error or found is None:
        self._loading_end("works")
        self.tell("The engineering works could not be shown.", error or "The incidents could not be read.")
        return
    self._works = found
    self._loading_set("works", "Placing the engineering works on the network")

    def make(placer) -> Tuple[list, str]:
        from rstools.mapdata import possessions, works
        if self._works_find is None or self._works_find[0] is not placer:
            self._works_find = (placer, possessions.end_finder(self._placer[0]))
        got, lost = works.stretches(found, placer, self._works_find[1])
        return got, works.summary(got, lost, found)
    self._place_layer("works", make)


def clear_works(self: MapPage) -> None:
    self.clear_layer("works")


def show_floods(self: MapPage, opener: Optional[Callable] = None) -> None:
    """The Environment Agency's flood warnings fetched in a helper thread (`opener`: the tests' stand-in for
    the web), then those near the railway drawn as discs."""
    self.show_network(True)
    self._loading_set("floods", "Fetching the flood warnings")
    self.status.setText("")

    def fetch(stop: Callable[[], bool]):
        from rstools.mapdata import floods
        return floods.fetch(opener, stop=stop)
    self._fetch_layer("floods", fetch, lambda value: self._floods_in(value, ""), self._floods_failed)


def _floods_failed(self: MapPage, error: str) -> None:
    self.tell("The flood warnings could not be shown.", error or "The flood warnings could not be read.")


def _floods_in(self: MapPage, value, error: str) -> None:
    if error or value is None:
        self._loading_end("floods")
        self._floods_failed(error)
        return
    found, centres = value
    self._loading_set("floods", "Placing the flood warnings")

    def make(placer) -> Tuple[list, str]:
        from rstools.mapdata import floods
        got, unknown = floods.stretches(found, centres, placer)
        return got, floods.summary(found, got, unknown)
    self._place_layer("floods", make)


def clear_floods(self: MapPage) -> None:
    self.clear_layer("floods")


def _ask_tpr(self: MapPage) -> None:
    xml = self.xml.text().strip()
    if not os.path.isfile(xml):
        self.tell("Choose the Attune XML first: its trains are checked against the rules.")
        return
    paths, _f = QFileDialog.getOpenFileNames(self, "Choose the route Timetable Planning Rules PDFs", "",
                                             dialog_filter("tpr"))
    if paths:
        self.check_tpr(xml, [os.path.normpath(p) for p in paths])


def check_tpr(self: MapPage, xml: str, pdfs: Sequence[str]) -> None:
    """The trains checked against the TPRs (rstools.timetable.tprcheck, as Timing Tools' task) in a helper
    thread, the breaches then marked on the network."""
    self.status.setText("Checking the trains against the Timetable Planning Rules...")

    def work() -> None:
        from rstools.timetable.tprcheck import TPRCheckError, check
        try:
            self.q.put(("tpr", check(xml, pdfs), ""))
        except TPRCheckError as exc:
            self.q.put(("tpr", None, str(exc)))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("tpr", None, errorlog.describe(exc)))
    workers.start(work)


def _tpr_in(self: MapPage, value, error: str) -> None:
    if error or value is None:
        self.tell(error or "The Timetable Planning Rules could not be checked.")
        return
    from rstools.naming import plural
    from rstools.timetable.tprcheck import on_map
    self.show_network(True)
    net = self.network
    if net is None:
        return

    def mark() -> None:
        net.breaches = on_map(value, net.net.places)
        net._draw()
    net.when_made(mark)
    heads = sum(1 for b in value.breaches if b.kind == "Headway")
    self.status.setText(f"Timetable Planning Rules: {plural(heads, 'headway')} closer than the rules and "
                        f"{plural(len(value.breaches) - heads, 'leg')} faster than BPLAN, at "
                        f"{plural(len(self.network.breaches), 'place')} (red). Timing Tools' task saves them "
                        "all as a report.")


def _add_appendix(self: MapPage) -> None:
    paths, _f = QFileDialog.getOpenFileNames(self, "Choose Network Rail Sectional Appendix PDFs", "",
                                             dialog_filter("appendix"))
    if paths:
        self.add_appendix([os.path.normpath(p) for p in paths])


def add_appendix(self: MapPage, pdfs: Sequence[str]) -> None:
    """Read Sectional Appendix PDFs for the network view's place details (rstools.network.appendix), with
    progress and Stop; what is read stays in the settings folder on this PC."""
    from rstools.network.appendix import add_books
    self._maps_work("appendix", "Reading the Sectional Appendix (about half a minute a book)...",
                    lambda progress, stop: add_books(pdfs, progress, stop))


def _forget_appendix(self: MapPage) -> None:
    if QMessageBox.question(self, TITLE, "Forget the line speeds and signalling read from Sectional Appendix "
                                         "PDFs? The PDFs themselves are not changed.") == \
            QMessageBox.StandardButton.Yes:
        from rstools.network.appendix import forget
        try:
            forget()
        except OSError as exc:
            self.tell(f"The Sectional Appendix's details could not be removed: {exc.strerror or exc}")
            return
        self._appendix_cache = None
        self._fill_maps_menu()
        self.status.setText("The line speeds and signalling read from the Sectional Appendix are forgotten.")


def _add_pdfs(self: MapPage) -> None:
    paths, _f = QFileDialog.getOpenFileNames(self, "Choose track diagram or Timetable Planning Rules PDFs", "",
                                             dialog_filter("pdf"))
    if paths:
        self._import([os.path.normpath(p) for p in paths])


def _import(self: MapPage, pdfs: Sequence[str]) -> None:
    self.status.setText(f"Reading {', '.join(os.path.basename(p) for p in pdfs)} (once; only the track layout or "
                        "the lengths are kept)...")

    def work() -> None:
        from rstools.trackmap.engine import add_pdf
        from rstools.trackmap.pdfmap import TrackMapError, outdated_maps
        done, errors = [], []
        for p in pdfs:
            try:
                done.append(add_pdf(p))
            except TrackMapError as exc:
                errors.append(str(exc))
            except Exception as exc:      # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                errors.append(errorlog.describe(exc))
        self.q.put(("added", (done, errors, [n for n, _s in outdated_maps()]), ""))
    workers.start(work)


def _added_in(self: MapPage, value, error: str) -> None:
    done, errors, self._outdated = value
    self._fill_notes()
    said = "Added: " + "; ".join(done) + "." if done else "Nothing was added."
    if errors:                                       # (what could not be added, after what was)
        said += " " + " ".join(e.strip().rstrip(".") + "." for e in errors)
    self.status.setText(said, warn=bool(errors))
    self._said_warn = bool(errors)
    if done and self.place.currentText().strip():
        self._said_before_view = self.status.text().rstrip(".") + "."
        self.show_place()


def _coverage(self: MapPage) -> None:
    xml = self.xml.text().strip()
    if not os.path.isfile(xml):
        self.tell("Choose the Attune XML first: the places its units stand at are checked.")
        return
    self.status.setText("Checking every place units stand at against the track maps...")
    day_name, folder = self._day_name(), self.save_folder()

    def work() -> None:
        from rstools.trackmap.engine import ALL_MAPS, coverage, save_coverage
        from rstools.trackmap.pdfmap import TrackMapError
        from rstools.trackmap.session import day_of
        try:
            d = day_of(xml, day_name)
            rows = coverage(xml, d, ALL_MAPS)
            self.q.put(("coverage", (save_coverage(rows, folder, d), rows), ""))
        except TrackMapError as exc:
            self.q.put(("coverage", None, str(exc)))
        except Exception as exc:          # noqa: BLE001 - shown, and in the error log
            from rstools import errorlog
            self.q.put(("coverage", None, errorlog.describe(exc)))
    workers.start(work)


def _coverage_in(self: MapPage, value, error: str) -> None:
    if error:
        self.tell(error)
        return
    from rstools.trackmap.follow import coverage_summary
    path, rows = value
    text, lines = coverage_summary(rows, path)
    self.info.setPlainText("".join(t for t, _tag in lines) if lines and isinstance(lines[0], tuple)
                           else "\n".join(str(x) for x in lines))
    self.window_.open_outputs([path])
    self.say_saved(path, text)
