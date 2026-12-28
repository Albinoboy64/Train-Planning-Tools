"""Live trains on the map: the real trains, signals, restrictions and punctuality.

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, Any, Dict, Optional


from tpt_qt import workers
from tpt_qt.trackmap.common import (
    _fill)

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


def show_live(self: MapPage, on: bool) -> None:
    """Real trains now from Network Rail's feeds (the planner's own account): the network shown at today's time,
    the plan's trains faint under the real ones, which move as the feed tells of them; off, back to the plan."""
    if not on:
        self._loading_end("live")
        self._loading_end("timetable")
        self._live_layout(False)
        said = self._live_refused or "Live trains is off: the plan's trains are shown."
        self._live_refused = ""
        before, self._before_live = self._before_live, None
        if before is not None:                       # the planner's own day and time back (Live moved them to
            day, t, chosen = before                  # now)
            if self.day.currentIndex() != day:
                self.day.setCurrentIndex(day)
                self._day_chosen = chosen
                self._sticky_status = said           # (kept over the place hint once the day is read)
                self._read_places(then_show=False)
            self.set_time(t)
            from rstools.trackmap.engine import clock_day
            self.time_label.setText(clock_day(self.t))
            self.status.setText(said)
        if self.feed is not None and self.feed.on:
            self.feed.stop()
            net = self.network
            if net is not None:
                net.restrictions = []                # (taken off before the redraw, so no TSR is left drawn)
                net.signalling = []
                if net.panel.key is not None and net.panel.key[0] in ("live", "ppm"):
                    net.close_panel()                # (a real train's journey or today's punctuality)
                net.live_picked = None
                net.set_live([])
            self._live_all = None
            self._legend()
            self._draw_units()
            self.status.setText(said)
            if self.show_ticks["possessions"].isChecked():
                self._possessions()                  # (the plan's again, checked; the status line kept)
                self.status.setText(said)
        return
    if self.feed is None:
        from tpt_qt.trackmap.live import LiveFeed
        self.feed = LiveFeed(self)
        self.feed.changed.connect(self._live_moved)
        self.feed.stateChanged.connect(self._live_state)
        self.feed.restrictionsChanged.connect(self._live_restrictions)
        self.feed.timetableRead.connect(self._load_national)
        self.feed.timetableRead.connect(self._national_others)
        self.feed.punctualityChanged.connect(self._live_punctuality)
    why = self.feed.start()
    if why:
        self.status.setText(why)
        self.live_button.setChecked(False)
        return
    if self.playing:
        self.toggle_play()
    self._turning = None
    self._before_live = (self.day.currentIndex(), self.t, self._day_chosen)
    if not self.network_shown() and self.view is None:     # (a track diagram shown stays: its real trains are
        self.show_network(True)                            # drawn at their signals)
    if not self._places():                         # (no plan read: every station, to open its track diagram)
        _fill(self.place, sorted(set(self._all_names().values()), key=lambda n: (n.casefold(), n)))
    self._live_layout(True)
    self._loading_set("live", "Connecting to Network Rail")
    self.status.setText("Live trains: connecting...")
    self._live_moved()
    self._live_restrictions()
    if self.show_ticks["possessions"].isChecked():
        self._possessions()                          # (today's, from the rule set alone)


def _live_layout(self: MapPage, on: bool) -> None:
    """While Live is on, the controls for the plan's time (day, mode, play, the time bar, following a train,
    more plans) are put away: Live is now; they come back when it goes off."""
    plan_only = (self.day, self.mode, self.back, self.play_button, self.fwd,   # (the page box stays: a place's
                 self.speed, self.slider, self._follow_title, self.follow_box, self.follow_button,   # other pages
                 self.stop_button, self.follow_label, self.plans_button)                      # show Live too)
    if on:
        self._live_hid = [w for w in plan_only if not w.isHidden()]
        for w in self._live_hid:
            w.hide()
    else:
        for w in getattr(self, "_live_hid", []):
            w.show()
        self._live_hid = []
        if self.network_shown():
            self.plans_button.setVisible(True)
    self.time_label.setReadOnly(on)                  # (the time shown stays, and is now)
    self._legend()                                   # (Live's trains are coloured by lateness)


def _live_state(self: MapPage, text: str) -> None:
    if text.startswith("Account refused"):        # (only a refused account ends Live; anything else is tried
        from rstools import errorlog            # again; Network Rail's own words go to the error log)
        errorlog.write(f"Live trains: {text}")
        self._live_refused = ("Live trains is off: Network Rail refused the sign-in. Check the email and "
                              "password of the Network Rail open data account in Settings > Accounts and keys.")
        self.status.setText(self._live_refused, warn=True)
        self.live_button.setChecked(False)
        return
    if self.feed is None or not self.feed.on:      # (a message from a feed already switched off)
        return
    if text == "Connected":
        self._loading_end("live")
    elif text.startswith(("Fetching Network Rail's timetable", "Reading today's")):
        self._loading_set("timetable", text.rstrip("."))   # (today's timetable, read while the trains come)
    elif text.startswith(("Timetable read", "Network Rail's timetable could not")):
        self._loading_end("timetable")
    elif "live" in self._loads:
        self._loading_set("live", text.split(";")[0])
    self.status.setText(f"Live trains: {text}")


def _live_moved(self: MapPage) -> None:
    """The map's clock to now, then the live trains drawn where they are now: where last reported, or with Show >
    Move smoothly between reports, moved on between reports several times a second."""
    from rstools.livefeed.onmap import now_on_the_day
    feed = self.feed
    if feed is None or not feed.on:
        return
    t, weekday = now_on_the_day()
    if self.day.currentIndex() != weekday:         # (past midnight: the new day's plan read)
        self.day.setCurrentIndex(weekday)
        self._day_chosen = True                    # (as _day_picked, without a track map page: Live shows
        self._read_places(then_show=False)         # the network)
    if self.t != t:
        self.set_time(t)
    from rstools.trackmap.engine import clock
    self.time_label.setText(f"Now {clock(t)}")         # (Live trains: the real time, not the plan's)
    net = self.network
    if self._out_of_sight:                           # (28 Dec 2026, the owner: no placing or drawing while another
        return                                       # tool is shown; the feed is still heard, and showEvent
    if net is not None and self.network_shown():     # places the trains the moment the map is back)
        net.reports = feed.reports_of
        if net.map.moving or self._spots_asked:      # (not while the map is dragged or zooming, and one at a
            return                                   # time: the trains catch up when it stops)
        self._spots_asked = True
        plan_net, when = net.net, t + (time.time() % 1)
        feed.smooth = self.show_ticks["livesmooth"].isChecked()
        due = time.monotonic() - self._signalling_at >= 1.0  # (signals change far less often)
        if due:
            self._signalling_at = time.monotonic()
        shown = self.show_ticks["livesignals"].isChecked(), self.show_ticks["livetrack"].isChecked()

        def place() -> None:                         # (in a helper thread, which waits for Live's helper
            try:                                     # process: the window only draws them)
                spots, marks = feed.spots_and_marks(plan_net, when, shown if due else None)
                self.q.put(("live_spots", spots, plan_net, None, marks))
            except Exception as exc:      # in the error log once; the trains stay where they were
                self.q.put(("live_spots", None, plan_net, exc, None))
        workers.start(place)


def _live_spots_in(self: MapPage, spots, plan_net, error: Optional[BaseException], marks=None) -> None:
    """The live trains placed (in the helper thread): drawn, if Live is still on that network; an error is
    logged once a session (it may come again at every tick)."""
    self._spots_asked = False
    net = self.network
    if error is not None:
        from rstools import errorlog
        errorlog.note_once("Live trains could not be placed", error)
        return
    if spots is not None and net is not None and net.net is plan_net and self.feed is not None and self.feed.on:
        net.live_glide = self.show_ticks["livesmooth"].isChecked()
        self._live_all = spots
        net.set_live(self._without_hidden(spots))
        if self._operator_keys_changed():
            self._legend()
        if marks is not None:
            net.set_signalling(marks)


def _signalling_marks(feed, plan_net, signals: bool, tracks: bool, build: bool = True) -> list:
    """The learned signals (and occupied track circuits) to draw on the network `plan_net` (safe to make in a
    helper thread: the feed's state is read under its lock); `build` False uses the berth places only if the
    helper thread has made them."""
    from rstools.livefeed.onmap import network_signalling
    states = feed.signalling() if feed is not None and feed.on and (signals or tracks) else []
    if not states:
        return []
    return network_signalling(plan_net, states, feed.live.ref, signals, tracks,
                              berth_at=feed.berth_places(plan_net, build=build), links=feed.steps())


def _network_signalling(self: MapPage) -> None:
    """Live: the learned signals (and, ticked, the occupied track circuits) on the network (Show), now (when
    a tick changes; while Live runs they are made in the helper thread with the trains)."""
    net = self.network
    if net is None:
        return
    self._signalling_at = time.monotonic()
    net.set_signalling(self._signalling_marks(self.feed, net.net, self.show_ticks["livesignals"].isChecked(),
                                              self.show_ticks["livetrack"].isChecked(), build=False))


def _placed_restrictions(net, rows) -> tuple:
    """The restrictions on the network's rails (tsr.placed, with the map's routes, mileages and level crossings)."""
    from rstools.livefeed import position, tsr
    from rstools.network import mileage, osm
    from rstools.network.model import UNIT
    way, around = position.restriction_ways(net)
    lines = mileage.load()
    north = net.north or 0.0
    crossings = [((e / UNIT, (north - n) / UNIT), name) for e, n, name in osm.load().get("crossings", []) if name]
    return tsr.placed(net, rows, position.place_finder(net), way, around,
                      mileage.Mileages(lines) if lines else None, crossings if north else ())


def _live_restrictions(self: MapPage) -> None:
    """Network Rail's temporary speed restrictions in force, along the rails on the network (Show)."""
    net, feed = self.network, self.feed
    if net is None:
        return
    if feed is None or not feed.on or not self.show_ticks["livetsr"].isChecked():
        net.restrictions = []
        net._draw()
        return
    from rstools.livefeed import tsr
    from rstools.naming import plural
    net.restrictions, lost = _placed_restrictions(net.net, feed.tsr.now())
    net._draw()
    if not feed.tsr.by_route:
        self.status.setText("Speed restrictions: none received yet. Network Rail sends them once a week, on "
                            "Friday at 06:00; Live trains fetches the week's when it starts, and keeps them on "
                            "this PC.")
        return
    text = f"Speed restrictions: {plural(len(net.restrictions), 'restriction')} in force on the map"
    note = tsr.coverage_note(dict(feed.tsr.received))
    self.status.setText(text + (f" ({lost} could not be placed)." if lost else ".") +
                        " Hover one for its speed, dates and reason." + (f" {note}" if note else ""))


def _live_punctuality(self: MapPage) -> None:
    net, feed = self.network, self.feed
    if feed is None or feed.ppm is None:
        return
    if net is not None and net.panel.key == ("ppm",):
        self.show_punctuality()


def show_punctuality(self: MapPage) -> None:
    """Network Rail's punctuality today (RTPPM) in the panel beside the network: the country, each operator,
    and GTR's service groups."""
    net, feed = self.network, self.feed
    if net is None or feed is None or feed.ppm is None:
        return
    from rstools.livefeed import rtppm
    snap = feed.ppm
    when = time.strftime("%H:%M", time.localtime(snap.at)) if snap.at else ""
    net.live_picked = None
    net.panel.show_train(("ppm",), "Punctuality today", [rtppm.summary(snap), f"At {when}" if when else "",
                                                         "PPM: trains reaching their destination on time; "
                                                         "the day runs from 02:00."],
                         rtppm.table(snap), None, rtppm.COLUMNS)


def _live_on(self: MapPage) -> bool:
    return self.feed is not None and self.feed.on


def _all_names(self: MapPage) -> Dict[str, str]:
    """Every place's name by TIPLOC: the network's (the plan's and every station of Great Britain) once it is
    made, else the shipped stations' (rstools.network.stations)."""
    net = self.network
    if net is not None and net.net.names:
        return dict(net.net.names)
    from rstools.network import stations
    return {tip: st[0] for tip, st in stations.load().items()}


def _live_spot_of(self: MapPage, tr):
    """The network's placing of the real train `tr` (onmap.LiveSpot), else one of its own with no place."""
    from rstools.livefeed.model import live_key
    from rstools.livefeed.onmap import LiveSpot
    net, key = self.network, live_key(tr)
    got = next((s for s in net.live if live_key(s.train) == key), None) if net is not None else None
    return got if got is not None else LiveSpot(0.0, 0.0, tr, None)


def _live_train_under(self: MapPage, x: float, y: float):
    """The real train drawn on the page under the pointer (model.LiveTrain), or None."""
    for x0, y0, x1, y1, tr in getattr(self, "_live_boxes", []):
        if x0 - 3 <= x <= x1 + 3 and y0 - 3 <= y <= y1 + 3:
            return tr
    return None


def live_on_network(self: MapPage, tr) -> None:
    """A real train on the network: picked, glided to and followed, its journey beside the map."""
    from rstools.livefeed.model import live_key
    self.show_network(True)
    net = self.network
    if net is not None:
        key = live_key(tr)
        net.when_made(lambda: net.show_live_train(key))
        self.status.setText(f"{tr.headcode} (live) on the network: its journey is beside the map.")


def live_on_diagram(self: MapPage, tr) -> None:
    """A real train's track diagram: the page drawing the signal its berth is named after (looked for on every
    kept page, in a helper thread; the pages' signals found once a session)."""
    feed = self.feed
    plates = feed.plates() if feed is not None and feed.on else None
    if plates is None or not tr.berth:
        self.status.setText(f"Where {tr.headcode} is on the track diagrams is not known yet: Network Rail's "
                            "berth details are still being read.")
        return
    self.status.setText("")                         # (said on the loading bar)
    self._loading_set("place", f"Finding {tr.headcode}'s signal on the track diagrams")
    kept = self._page_signals

    def work() -> None:
        from rstools.livefeed.onmap import berth_pages, page_signals
        from rstools.trackmap.pdfmap import stored_maps
        try:
            maps = tuple(stored_maps())
            pages = kept[1] if kept is not None and kept[0] == maps else page_signals()
            self.q.put(("live_page", tr, (maps, pages), berth_pages(pages, tr.area, tr.berth, plates)))
        except Exception as exc:          # in the error log; said in the status line
            from rstools import errorlog
            errorlog.note_once("A train's track diagram could not be found", exc)
            self.q.put(("live_page", tr, None, None))
    workers.start(work)


def _live_page_in(self: MapPage, tr, pages, found) -> None:
    self._loading_end("place")
    if pages is not None:
        self._page_signals = pages
    if found is None:
        self.status.setText(f"{tr.headcode}'s track diagram could not be looked for. Try again; Help > Error "
                            "log... has the details.")
        return
    if not found:
        self.status.setText(f"No track diagram kept draws the signal of {tr.headcode}'s berth ({tr.area} "
                            f"{tr.berth}).")
        return
    name = self._live_place_name(tr)
    self.show_network(False)
    if self.following is not None:
        self.stop_following()
    self.place.setCurrentText(name)
    self._from_network = None
    self.show_place(found[0], alone=name not in self._places())
    self._from_network = name or None


def _live_place_name(self: MapPage, tr) -> str:
    """The name of the place a real train is at or by: its last reported place, else the network's place
    nearest where it is drawn."""
    names = self._all_names()
    if tr.tiploc and tr.tiploc in names:
        return names[tr.tiploc]
    net = self.network
    spot = self._live_spot_of(tr)
    if net is not None and net.net.places and (spot.x or spot.y):
        tip = min(net.net.places, key=lambda t: math.dist(net.net.places[t], (spot.x, spot.y)))
        return names.get(tip, tip)
    return ""


def live_on_page(self: MapPage) -> list:
    """The live trains on the page shown, at the signals their berths are named after: (Sign, LiveTrain)."""
    from rstools.livefeed.onmap import berth_signal
    feed, v = self.feed, self.view
    if feed is None or not feed.on or v is None:
        return []
    index = self.live_on_page_index()
    plates = feed.plates() if index else None
    if not index or plates is None:
        return []
    out = []
    hidden, plans = self._hidden_ops, {}
    if hidden:
        from rstools.trackmap.operators import live_key
        plans = {(s.train.headcode, s.train.area, s.train.berth): s.plan    # (each train's timetable, as
                 for s in self._live_all or ()}                            # matched for the network)
    for tr in feed.trains():
        if hidden and live_key(plans.get((tr.headcode, tr.area, tr.berth))) in hidden:
            continue                                 # (its operator ticked off in the key)
        sign = berth_signal(index, tr.area, tr.berth, plates)
        if sign is not None:
            out.append((sign, tr))
    return out


def live_signalling_on_page(self: MapPage) -> list:
    """The signals on the page shown whose state is learned, and its occupied track circuits (onmap.SignalMark),
    each at the signal its berth is named after."""
    from rstools.livefeed.onmap import page_signalling
    if self.feed is None or not self.feed.on or not self.live_on_page_index():
        return []
    states, plates = self.feed.signalling(), self.feed.plates()
    return page_signalling(self._live_signals[1], states, plates) if states and plates is not None else []


def live_on_page_index(self: MapPage) -> Dict[str, Any]:
    """The page's signals by what a berth may call them (signs.signal_index), made once a page."""
    v = self.view
    if v is None:
        return {}
    page, index = self._live_signals
    if page is not v.page:
        from rstools.trackmap.signs import signal_index
        index = signal_index(v.page)
        self._live_signals = (v.page, index)
    return index


def _live_mark_under(self: MapPage, x: float, y: float):
    """The learned signal drawn under the pointer (Live), or None."""
    best, best_d = None, 9.0
    for mx, my, m in self._live_marks:
        d = math.hypot(mx - x, my - y)
        if d <= best_d:
            best, best_d = m, d
    return best
