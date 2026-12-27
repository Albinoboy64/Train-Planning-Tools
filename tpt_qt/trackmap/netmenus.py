"""The network view's menus and place details (right-click a place, track or stretch).

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations

import os
from urllib.parse import urlsplit
from typing import TYPE_CHECKING, Callable, Optional

from PySide6.QtWidgets import QMenu

from tpt_qt import workers
from tpt_qt.trackmap.common import (
    save_failed)

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


def network_menu_for(self: MapPage, what) -> QMenu:
    """The network's right-click menu for what is under the pointer (NetworkView.what_at): a train's route,
    following it and its ID; a place's track diagram and a closer look; and the whole network, a picture of it
    and the way back to the track diagram. Made, not shown, so the tests can use it."""
    net = self.network
    menu = QMenu(self)
    if what is not None and what[0] == "stretch" and getattr(what[1], "link", ""):
        link = what[1].link                         # (a warning or works: its own page, then the network's menu)
        host = (urlsplit(link).hostname or "").lower()
        site = ("the Met Office website" if host == "metoffice.gov.uk" or host.endswith(".metoffice.gov.uk")
                else "National Rail's website")
        menu.addAction(f"Open on {site}").triggered.connect(lambda _c=False, u=link: self._open_link(u))
        menu.addSeparator()
    if what is not None and what[0] == "mark":     # (a mark is at a place: that place's menu)
        what = ("place", what[1].tip)
    if what is not None and what[0] in ("livesignal", "stretch", "tsr"):    # (the whole network's menu)
        what = None
    if what is not None and what[0] == "live":
        tr = what[1].train
        head = menu.addAction(f"{tr.headcode} (live)")
        head.setEnabled(False)
        planned = what[1].planned
        national_plan = what[1].plan
        shown = bool(net.plan_shown) or net.route_shown is not None
        plan = menu.addAction("Hide its planned route" if shown else "Show its planned route")
        plan.setEnabled(shown or planned is not None or national_plan is not None)
        if shown:
            plan.triggered.connect(lambda _c=False: (net.show_route(None), net.show_plan(None)))
        elif planned is not None:
            plan.triggered.connect(lambda _c=False: net.show_route(planned))
        else:
            plan.triggered.connect(lambda _c=False: net.show_plan(national_plan))
        from rstools.livefeed.model import live_key
        key = live_key(tr)
        kept = net.live_picked == key and net.panel_follow
        keep = menu.addAction("Stop keeping it in view" if kept else "Keep it in view")
        keep.triggered.connect(lambda _c=False: net.panel.follow.setChecked(False) if kept
                               else net.show_live_train(key))
        diagram = menu.addAction("Show it on its track diagram")
        diagram.setEnabled(bool(tr.berth))
        diagram.triggered.connect(lambda _c=False: self.live_on_diagram(tr))
        menu.addAction("Copy its headcode").triggered.connect(lambda _c=False: self._copy(tr.headcode))
        menu.addSeparator()
    elif what is not None and what[0] == "train" and 0 <= what[1] < len(net.net.routes):
        i = what[1]
        r = net.net.routes[i]
        pts = r.points
        head = menu.addAction(f"{r.headcode} {pts[0].name} to {pts[-1].name}" if pts else r.headcode)
        head.setEnabled(False)
        shown = net.route_shown == i
        menu.addAction("Hide its route" if shown else "Show its route").triggered.connect(
            lambda _c=False: net.show_route(None if shown else i))
        ours = any(x is r for x in self._routes)
        follow = menu.addAction(f"Follow {r.headcode} through its journey")
        follow.setEnabled(ours)                    # (a train of another plan or operator is not in this XML)
        follow.triggered.connect(lambda _c=False: self.follow(r))      # (it stays on the network)
        fleets = list(getattr(r, "fleets", ())) + [""] * len(r.units or ())
        for unit, fleet in zip(r.units or (), fleets):
            if unit:
                menu.addAction(f"Show diagram {unit}'s day{f' ({fleet})' if fleet else ''}").triggered.connect(
                    lambda _c=False, u=unit: self.show_unit_day(u))
        menu.addAction("Copy its train ID").triggered.connect(lambda _c=False: self._copy(r.train))
        menu.addSeparator()
        if ours:                                   # the menu every page shares for a train (tpt_qt.trainmenu)
            from tpt_qt.trainmenu import add_items, train_for
            add_items(menu, self.window_, train_for(self.window_, r.headcode, self.xml.text().strip(),
                                                    self.day.currentIndex()), skip=("map",))
            menu.addSeparator()
    elif what is not None and what[0] == "place":
        tip = what[1]
        name = net.net.names.get(tip, tip)
        head = menu.addAction(name)
        head.setEnabled(False)
        open_it = menu.addAction("Open its track diagram")
        open_it.setEnabled(self._has_page(name))
        open_it.triggered.connect(lambda _c=False: self._open_from_network(name))
        menu.addAction("Details...").triggered.connect(lambda _c=False: self.place_details(tip))
        menu.addAction("Zoom in here").triggered.connect(lambda _c=False: net.zoom_to(tip))
        start = getattr(self, "_stretch_from", "")
        if start and start != tip and start in net.net.places:
            menu.addAction(f"Seats between {net.net.names.get(start, start)} and here...").triggered.connect(
                lambda _c=False: self.stretch_seats(start, tip))
        menu.addAction("Seats from here to...").triggered.connect(lambda _c=False: self._stretch_start(tip))
        from rstools.trackmap.placemenu import live_links
        live = menu.addMenu("Live trains here")
        for site, url in live_links(tip):
            live.addAction(f"On {site}").triggered.connect(lambda _c=False, u=url: self._open_web(u))
        menu.addAction("Copy its name").triggered.connect(lambda _c=False: self._copy(name))
        menu.addAction("Copy its TIPLOC").triggered.connect(lambda _c=False: self._copy(tip))
        menu.addSeparator()
    if net.route_shown is not None:
        menu.addAction("Hide the route shown").triggered.connect(lambda _c=False: net.show_route(None))
    if self.following is not None:
        menu.addAction(f"Stop following {self.following.headcode}").triggered.connect(
            lambda _c=False: self.stop_following())
    if net.unit_shown:
        menu.addAction(f"Stop showing diagram {net.unit_shown}'s day").triggered.connect(
            lambda _c=False: self.show_unit_day(""))
    if net.marks:
        menu.addAction("Take off the Side by side marks").triggered.connect(lambda _c=False: self.show_marks([]))
    if self.feed is not None and self.feed.on:
        ppm = menu.addAction("Punctuality today")
        ppm.setEnabled(self.feed.ppm is not None)
        ppm.triggered.connect(lambda _c=False: self.show_punctuality())
    menu.addAction("Show the whole network").triggered.connect(lambda _c=False: net.fit())
    menu.addAction("Export...").triggered.connect(lambda _c=False: self.export())
    back = menu.addAction("Back to the track diagram")
    back.setEnabled(self.view is not None)
    back.triggered.connect(lambda _c=False: self.show_network(False))
    return menu


def place_details(self: MapPage, tip: str):
    """The Details window of a network place: its routes and mileages, the day's trains, platforms, service
    groups, the next places along the rails, and what the Sectional Appendix PDFs read say about it
    (rstools.network.model.place_details), with its Table A page a click away."""
    from rstools.network.model import appendix_entry, place_details
    from rstools.trackmap.engine import clock_day
    from tpt_qt.dialogs import place_details as show
    net = self.network.net
    appendix = self._appendix()
    entry = appendix_entry(net, tip, appendix)
    page = None
    if entry is not None and appendix is not None:
        pdf, number = appendix.file_of(entry), int(entry[1].get("page", 0))
        title = f"{entry[2].get('name', '')}: {os.path.basename(pdf)} page {number + 1}"
        page = (lambda: self._table_a_page(pdf, number, title))
    rows = place_details(net, tip, clock=clock_day, appendix=appendix)
    rows += self.network.place_extra_rows(tip)     # (station usage, National Rail's details, daylight)
    if self.network.national is not None:         # every route's trains, from Network Rail's timetable
        rows += self.network.national.place_rows(tip, self.t, self.network.place_name, clock_day)
    return show(self, net.names.get(tip, tip), rows, page)


def _load_national(self: MapPage) -> None:
    """The day's national timetable on the network, when Live has fetched it today (kept on this PC)."""
    if self.network is None:
        return
    self.network.national_on = self.show_ticks["nationallines"].isChecked()

    self._national_busy = True
    self._network_loading()

    def load() -> None:                              # (in a helper thread: about 1.5 s for the whole country)
        from rstools import quietgc
        from rstools.mapdata import national
        try:
            with quietgc.held():                     # (some 600,000 calls: out of the collector's sight once
                nat = national.load_today()          # read, or each full collection looked through them all,
                if nat is not None:                  # holding the window for 200 ms; rstools.quietgc)
                    nat.busiest()                    # (worked out once, with the points placed wrongly)
        except Exception as exc:      # in the error log; the map shows the routes without it
            from rstools import errorlog
            errorlog.note_once("Network Rail's timetable could not be read", exc)
            nat = None
        self.q.put(("national", nat))
    workers.start(load)


def _national_in(self: MapPage, nat) -> None:
    """The day's national timetable, read in a helper thread."""
    self._national_busy = False
    if self.network is not None:
        self.network.set_national(nat)


def _appendix(self: MapPage):
    """What the Sectional Appendix PDFs read hold (rstools.network.appendix.Appendix), read again only when its
    file has changed; None when none have been read."""
    from rstools.network import appendix
    where = appendix.path()
    try:
        stamp = os.stat(where).st_mtime_ns
    except OSError:
        self._appendix_cache = None
        return None
    cached = getattr(self, "_appendix_cache", None)
    if cached is None or cached[0] != stamp:
        cached = (stamp, appendix.Appendix(appendix.load(where)))
        self._appendix_cache = cached
    return cached[1] or None


def _table_a_page(self: MapPage, pdf: str, page: int, title: str, original: bool = False) -> None:
    """A PDF page in its window: a Sectional Appendix's Table A page, or (`original`) a track diagram page in
    colour, as Network Rail drew it."""
    if not os.path.isfile(pdf):
        self.tell(f"The track diagram PDF this map was read from is no longer at {pdf}. Add it again from "
                  "Maps > Add PDFs..." if original else
                  f"The Sectional Appendix it was read from is no longer at {pdf}. Add it again from Maps > "
                  "Add Sectional Appendix PDFs...")
        return
    self.status.setText("Opening the page as drawn..." if original else "Opening the Table A page...")

    def work() -> None:
        from rstools.isolate import ReaderCrashed, run
        from rstools.network.appendix import render_page
        try:
            got = run(render_page, pdf, page, 2400, original, name=os.path.basename(pdf))
            self.q.put(("table_a", (got, title, original), ""))
        except (OSError, ValueError, ReaderCrashed) as exc:
            from rstools import errorlog
            plain = errorlog.file_problem(exc)
            if not plain:
                errorlog.describe(exc)               # (the detail in the error log; the message stays plain)
            self.q.put(("table_a", None, plain or "failed"))
    workers.start(work)


def _table_a_in(self: MapPage, value, error: str) -> None:
    if error or value is None:
        if error and error != "failed":
            self.tell("The page could not be shown.", error)
        else:
            self.tell("The page could not be shown: its PDF could not be read. Check the PDF opens in a PDF "
                      "reader, then add it again. The details are in the error log.")
        return
    from tpt_qt.dialogs import table_a_page
    (pixels, w, h), title, original = value
    self.status.setText("")
    table_a_page(self, title, pixels, w, h, "Track diagram as drawn" if original else "Table A page")


def show_original(self: MapPage) -> None:
    """The page shown, as Network Rail drew it (its PDF page in colour), in a window of its own."""
    from rstools.trackmap.pdfmap import map_source
    v = self.view
    if v is None:
        return
    name = v.map_name.split(":", 1)[-1] if v.map_name.startswith("joined:") else v.map_name
    pdf = map_source(name)[1]
    if not pdf:
        self.tell("It is not known which PDF this map was read from. Add the PDF again from Maps > Add PDFs... "
                  "to see its pages as drawn.")
        return
    title = f"{v.page.title or 'Page ' + str(v.page.index + 1)}: {os.path.basename(pdf)} page {v.page.index + 1}"
    self._table_a_page(pdf, v.page.index, title, original=True)


def place_menu_for(self: MapPage, name: str) -> QMenu:
    """The track map's right-click menu for a place named on the page (placemenu.place_at): the page as drawn,
    the place on the network and its details there, live trains there on the web, and its name and TIPLOC.
    Made, not shown, so the tests can use it."""
    from rstools.trackmap.placemenu import live_links, tiploc_of
    menu = QMenu(self)
    tip = tiploc_of(self._routes, name)
    head = menu.addAction(name + (f" ({tip})" if tip else ""))
    head.setEnabled(False)
    menu.addAction("Show the page as drawn...").triggered.connect(lambda _c=False: self.show_original())
    net = self.network.net if self.network is not None else None
    on_net = menu.addAction("Show it on the network")
    on_net.setEnabled(bool(self._routes) and bool(tip))
    on_net.triggered.connect(lambda _c=False: self._place_on_network(tip))
    details = menu.addAction("Details...")
    details.setEnabled(net is not None and tip in net.places or bool(self._routes) and bool(tip))
    details.triggered.connect(lambda _c=False: self._details_from_page(tip))
    live = menu.addMenu("Live trains here")
    for site, url in live_links(tip):
        live.addAction(f"On {site}").triggered.connect(lambda _c=False, u=url: self._open_web(u))
    menu.addSeparator()
    menu.addAction("Copy its name").triggered.connect(lambda _c=False: self._copy(name))
    copy_tip = menu.addAction("Copy its TIPLOC")
    copy_tip.setEnabled(bool(tip))
    copy_tip.triggered.connect(lambda _c=False: self._copy(tip))
    return menu


def _stretch_start(self: MapPage, tip: str) -> None:
    self._stretch_from = tip
    name = self.network.net.names.get(tip, tip) if self.network is not None else tip
    self.status.setText(f"Seats from {name}: right-click another location for the seats between the two.")


def stretch_seats(self: MapPage, a: str, b: str):
    """The seats window for the stretch between two network places (tpt_qt.trackmap.stretch)."""
    from tpt_qt.trackmap.stretch import StretchSeats
    from tpt_qt.widgets import alive
    win = getattr(self, "_stretch_win", None)
    if win is None or not alive(win):
        win = self._stretch_win = StretchSeats(self, self._stretch_saved,
                                               self.save_folder)
    net = self.network.net
    win.show_stretch(net.routes, a, b, net.names, self.day.currentIndex())
    return win


def late_running(self: MapPage) -> None:
    """The late running report from the real times kept (rstools.livefeed.report.run, as Timing Tools' task and the
    late-running command save it), made in a helper thread, then opened."""
    names = dict(self.network.net.names) if self.network is not None else {}
    out = self.save_folder()
    self.status.setText("Making the late running report...")

    def work() -> None:
        from rstools.fsutil import output_folder
        from rstools.livefeed import report
        folder = output_folder(out)
        try:
            self.q.put(("late", report.run(folder, names=names).path, ""))
        except report.LateRunningError as exc:
            self.q.put(("late", "", str(exc)))
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Late running report", exc)
            self.q.put(("late", "", errorlog.file_problem(exc) or save_failed("The late running report", folder)))
        except Exception as exc:                # shown, and in the error log
            from rstools import errorlog
            self.q.put(("late", "", errorlog.describe(exc)))
    workers.start(work)


def _late_in(self: MapPage, path: str, message: str) -> None:
    if path:
        self._stretch_saved(path)
    else:
        self.status.setText(message.split("\n\n")[0], warn=True)


def restrictions_report(self: MapPage) -> None:
    """Reports > Trains passing speed restrictions (rstools.restrictions.run, as speed-restrictions saves it)."""
    from rstools import restrictions
    self._xml_report("The speed restrictions report", "Finding the trains that pass each speed restriction...",
                     "Choose the Attune XML first: its trains are set against the speed restrictions.",
                     restrictions.run)


def waits_report(self: MapPage) -> None:
    """Reports > Where trains wait at signals (rstools.livefeed.waits.run, as signal-waits saves it)."""
    from rstools.livefeed import waits
    self._xml_report("The waits at signals report",
                     "Reading the train describer recordings: a few seconds for each day kept...",
                     "Choose the Attune XML first: only signals on the routes its trains run over are listed.",
                     waits.run)


def _xml_report(self: MapPage, what: str, doing: str, no_xml: str, make) -> None:
    """A report made from the map's XML by make(xml, folder), in a helper process (weeks of recordings take minutes,
    and the map stays smooth), then opened."""
    xml = self.xml.text().strip()
    if not os.path.isfile(xml):
        self.tell(no_xml)
        return
    out = self.save_folder()
    self.status.setText(doing)

    def work() -> None:
        from rstools import errorlog
        from rstools.fsutil import output_folder
        from rstools.isolate import run
        from rstools.livefeed.waits import WaitsError
        from rstools.restrictions import RestrictionsError
        folder = output_folder(out)
        try:
            res = run(make, xml, folder, name=what)
            self.q.put(("xml_report", (res.path, res.summary, res.warning), ""))
        except (RestrictionsError, WaitsError) as exc:
            self.q.put(("xml_report", None, str(exc)))
        except OSError as exc:
            errorlog.note_once(what, exc)
            self.q.put(("xml_report", None, errorlog.file_problem(exc) or save_failed(what, folder)))
        except Exception as exc:                # shown, and in the error log
            self.q.put(("xml_report", None, errorlog.describe(exc)))
    workers.start(work)


def _xml_report_in(self: MapPage, value, message: str) -> None:
    if value is None:
        self.status.setText(message.split("\n\n")[0], warn=True)
        return
    path, summary, warning = value
    self.window_.open_outputs([path])
    self.say_saved(path, " ".join(x for x in (summary, warning) if x))


def _stretch_saved(self: MapPage, path: str) -> None:
    self.window_.open_outputs([path])
    self.say_saved(path, f"Saved to {path}")


def _details_from_page(self: MapPage, tip: str) -> None:
    """Details of a place on the page: the network holds them, so it is opened at the place first if it has
    not been opened yet."""
    def details() -> None:
        if self.network is not None and tip in self.network.net.places:
            self.place_details(tip)
    if self.network is None or tip not in self.network.net.places:
        self._place_on_network(tip, details)
    else:
        details()


def _place_on_network(self: MapPage, tip: str, then: Optional[Callable[[], None]] = None) -> None:
    self.show_network(True)
    net = self.network

    def there() -> None:
        if tip in net.net.places:
            net.fly_to_place(tip)
        if then is not None:
            then()
    if net is not None:
        net.when_made(there)            # (a big day's network is made in a helper thread)


def _open_web(self: MapPage, url: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(url))
    self.status.setText("Opened in your browser.")
