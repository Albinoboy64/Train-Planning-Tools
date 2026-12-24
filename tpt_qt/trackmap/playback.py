"""Playing the timetable: the clock, following a train and comparing versions.

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

from PySide6.QtCore import QTimer

from rstools.clock import DAY_SECONDS
from rstools.trackmap import playclock, style
from tpt_qt import workers
from tpt_qt.trackmap.common import (
    PLAY_WATCH_MS, WARM_AFTER_MS)

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


SAME_START = 120                    # s: a train read with its VPT's times starts this near the XML's own


def _real_time(self: MapPage) -> bool:
    return self.speed.currentText() == style.REAL_TIME


def _live_running(self: MapPage) -> bool:
    """Live is on: the map's clock is now, so play, the time keys and Real time leave it alone."""
    return self.feed is not None and self.feed.on


def toggle_play(self: MapPage) -> None:
    if self._live_running() and not self.playing:
        return
    if not self.playing and not self.network_shown() and (self.view is None or self.view.night):
        return
    self.playing = not self.playing
    self.play_button.setText("Pause" if self.playing else "Play")
    self._play_icon()
    if self.playing:
        self._start_play()
    else:
        self.play_timer.stop()
        self.clock.reset()
        if self.network_shown():                     # (paused: what is just off the screen drawn too)
            self.network._draw()


def _start_play(self: MapPage) -> None:
    """Play from the time shown; from the day's end, with no other day to go on to, from its start (a comparison: from
    where it starts)."""
    if self.t >= playclock.DAY_END and self._turning is None and (
            self.compare is not None or playclock.next_day(self.day.currentIndex(), self._run_days) is None):
        self.set_time(0 if self.compare is None else self.compare.start - 120)
    self._restart_play()


def play_real_time(self: MapPage) -> None:
    """Play in Real time from the time shown (as Side by side's route pane does)."""
    if self._live_running():
        return
    self.speed.setCurrentText(style.REAL_TIME)
    if self.mode.currentText() == style.NIGHT_MODE:
        self.mode.setCurrentText(style.DAY_MODE)
        self._mode_changed()
    self.playing = True
    self.play_button.setText("Pause")
    self._play_icon()
    self._start_play()


def _speed_picked(self: MapPage) -> None:
    self.window_.opts.trackmap_speed = self.speed.currentText()     # (chosen by hand: remembered)
    self._speed_changed()


def _speed_changed(self: MapPage) -> None:
    if self.playing:
        self._restart_play()


def _restart_play(self: MapPage) -> None:
    self.clock.reset()
    self._live_last = time.monotonic()
    self.play_timer.start(PLAY_WATCH_MS)
    self._frame()


def _swapped(self: MapPage) -> None:
    """The map has shown a new frame: while playing, the next picture is made now, so play keeps in step with
    the screen (144 frames a second on a 144 Hz screen) rather than with a timer of its own."""
    self._swapped_at = time.monotonic()
    if self._warm_waiting and not self._warm_soon:
        self._warm_soon = True                       # (the first frame is on the screen: the warm-ups a moment
        QTimer.singleShot(WARM_AFTER_MS, self, self._warm)   # later, not fighting it for Python)
    if self.playing:
        self._frame()


def _play_watch(self: MapPage) -> None:
    """Play goes on when no frame has come for a while (the map hidden, or nothing changed to draw)."""
    if time.monotonic() - self._swapped_at >= PLAY_WATCH_MS / 1000:
        self._frame()


def _shown_quick(self: MapPage):
    return self.network.quick if self.network_shown() else self.quick


def _frame(self: MapPage) -> None:
    if not self.playing:
        self.play_timer.stop()
        return
    if self._turning is not None:                    # (the next day is being read: the clock waits for it)
        return
    now = time.monotonic()
    if now - self._drawn_at < self._draw_cost:      # a busy map: frames are left out so drawing takes at
        self._shown_quick().update()                 # most half the time (the clock still keeps time; the
        return                                       # screen is asked for the next frame all the same)
    if self._real_time():
        gone, self._live_last, part = playclock.real_time(self._live_last, now)
    else:
        gone = self.clock.advance(style.SPEEDS.get(self.speed.currentText(), 300), now)
        part = self.clock.carry
    to = playclock.turns(self.t, gone, self.day.currentIndex(), self._run_days) if self.compare is None else None
    if to is not None:
        self._turn_day(*to)
        return
    if playclock.past_end(self.t + gone):
        self.toggle_play()
        self.set_time(playclock.DAY_END)
        self.status.setText(playclock.END_TEXT)
        return
    if self.view is None and not self.network_shown():
        self.t += gone
        return
    if gone or part != self.part:
        self.set_time(self.t + gone, part)


def _turn_day(self: MapPage, day: int, t: int) -> None:
    """Play has reached the end of the day shown: the next one is read, and play goes on from `t` in it once its
    trains (and the page) are ready. What is drawn stays until then."""
    from rstools.days import DAY_NAMES
    self.day.setCurrentIndex(day)
    self._day_chosen = True
    self._read_places(then_show=False, words=f"Reading {DAY_NAMES[day]}'s trains")
    if "xml" in self._loads:
        self._turning, self._turn_read = (day, t), False
    elif self.playing:                               # (the XML has gone: nothing to play on)
        self.toggle_play()


def _follow_on(self: MapPage) -> None:
    """The next day's trains are in as play goes on into it: the train followed, if it is still running, is followed on
    as the day before's train on this day's clock; one that has finished, as its next run if it runs this day too."""
    r = self.following
    if r is None:
        return
    on = next((x for x in self._late if x.train == r.train
               and abs(x.start + DAY_SECONDS - r.start) <= SAME_START), None)
    self.following = on or next((x for x in self._routes if x.train == r.train
                                     and abs(x.start - r.start) <= SAME_START), None)
    if self.following is None:
        self.stop_following()


def _turn_page(self: MapPage) -> None:
    """The next day's trains are in as play goes on into it: the track diagram page made again for that day, as it is
    shown now (the same page, place and zoom)."""
    if self._turning is None:
        return
    v = self.view
    if v is not None and not self._route_only():
        page = (v.map_name, v.page.index)
        self._restore = {"page": page, "view": (self.map.scale_, self.map.dx, self.map.dy)}
        self.show_place(page)
    self._turn_read = True
    self._turn_step()


def _turn_step(self: MapPage) -> None:
    """Play goes on in the next day once everything it draws there has been read."""
    if self._turning is None or not self._turn_read or "others" in self._loads:
        return
    if not self.network_shown():
        if "place" not in self._loads:
            self._turned()
        return
    if self._plans_got != self._plans_req or self._plans_day != self._turning[0]:
        return
    self.network.set_routes(self._network_routes(), self.colours(), self._other_colours)
    self.network.when_made(self._turned)


def _turned(self: MapPage) -> None:
    """The next day is ready: its time shown, and played on from (paused meanwhile, it stays there)."""
    if self._turning is None:
        return
    (_day, t), self._turning = self._turning, None
    self.set_time(t)
    if self.network_shown():
        self._network_loading()
        self._follow_on_network()
    else:
        self._report()
    if self.playing:
        self._restart_play()


def _slid(self: MapPage, value: int) -> None:
    if getattr(self, "_quiet", False):
        return
    if self._turning is not None:                    # (the next day is being read: it opens at this time)
        self._turning = (self._turning[0], int(value))
        return
    self.t, self.part, self._move_hint = int(value), 0.0, False
    if self.network_shown():
        self._network_time()
        return
    if self.view is not None and not self.view.night:
        self._draw_units()
    self._follow_check()


def set_time(self: MapPage, t: int, part: float = 0.0) -> None:
    self._move_hint = False
    self.t = playclock.clamp(t)
    self.part = part if 0 <= self.t < playclock.DAY_END else 0.0
    self._quiet = True
    try:
        self.slider.setValue(self.t)
    finally:
        self._quiet = False
    began = time.monotonic()
    if self.network_shown():
        self._network_time()
    else:
        self._draw_units()
        self._follow_check()
    self._drawn_at = done = time.monotonic()
    self._draw_cost = 0.8 * self._draw_cost + 0.2 * min(done - began, 0.25)


def _network_time(self: MapPage) -> None:
    from rstools.trackmap.engine import clock_day
    self.network.set_time(self.t + self.part)
    self._network_status()
    self.time_label.setText(clock_day(self.t))
    if self.following is not None and self.compare is None:
        self.follow_label.setText(self._follow_text())


def _time_typed(self: MapPage, text: str) -> None:
    """A time typed in the time box: the map moves there; what is not a time is said, and the time stays."""
    from tpt_qt.widgets import typing_in
    if self._live_running():
        return
    t = playclock.typed_time(text)
    if t is None:
        self.tell(f"{text} {playclock.TYPE_TEXT}")
        return
    if self._turning is not None:                    # (the next day is being read: it opens at this time)
        self._turning = (self._turning[0], t)
        return
    self.clock.reset()                               # (while playing, it plays on from there)
    self.set_time(t)
    if typing_in(self.time_label):                   # (Space and the arrow keys then work the map again)
        (self.network.container if self.network_shown() else self.container).setFocus()


def step(self: MapPage, direction: int) -> None:
    if self._live_running() or self._turning is not None:
        return
    if self.network_shown():                       # the network: a minute at a time
        self.set_time(self.t + 60 * direction)
        return
    if self.view is None or self.view.night:
        return
    nxt = playclock.step_to(self.view.events(), self.t, direction)
    if nxt is not None:
        self.set_time(nxt)

# ================================================================================================ following

def follow_train(self: MapPage, train: str) -> None:
    day = self.view.day if self.view is not None else None
    self.show_train(self.xml.text().strip(), train, day, self.t, follow=True)


def _follow_picked(self: MapPage) -> None:
    text = self.follow_box.currentText().strip()
    if not text:
        return
    route = next((r for r in self._routes if r.label() == text), None)
    if route is not None:
        self._end_compare()
        self.follow(route)
        return
    from rstools.trackmap.route import headcode_in
    code = headcode_in(text)
    if not code:
        self.follow_label.setText("Type a headcode (e.g. 1A23), or pick a train from the list.")
        return
    self.follow_train(code)


def show_train(self: MapPage, xml: str, train: str, day: Optional[int] = None, t: Optional[int] = None,
               follow: bool = False, near: Optional[int] = None) -> None:
    """Show a train on the map (from Side by side, or followed): the place it is at, at t, picked; with
    `follow`, the map then moves with it from place to place as the time moves."""
    if not os.path.isfile(xml):
        self.tell("Choose the Attune XML first (Browse..., or drop it on the map).")
        return
    day_name, asked = self._day_name(), time.monotonic()

    def work() -> None:
        from rstools.trackmap.pdfmap import TrackMapError
        from rstools.trackmap.route import RouteError, routes_for, running_now
        from rstools.trackmap.session import day_of
        try:
            d = day if day is not None else day_of(xml, day_name)
            found = routes_for(xml, train, d, near)
            if not found:
                raise RouteError(f"{train[:4]} is not a train in {os.path.basename(xml)}.")
            pick, when, on = found[0], t, None
            if t is not None and near is None:
                running, on, when = running_now(found, d, t)
                pick = running or pick
            exact = [r for r in found if r.train == train]
            if exact and pick.train != train:
                pick, on = exact[0], None
            self.q.put(("train", (pick, when, xml, follow, on, asked), ""))
        except (RouteError, TrackMapError) as exc:
            self.q.put(("train", None, str(exc)))
        except Exception as exc:          # shown, and in the error log
            from rstools import errorlog
            self.q.put(("train", None, errorlog.describe(exc)))
    workers.start(work)


def _train_in(self: MapPage, value, error: str) -> None:
    if error:
        self.tell(error)
        return
    route, t, xml, keep, on, asked = value
    if t is not None and self.playing and self._real_time():
        t += int(time.monotonic() - asked)
    self._end_compare()
    self.follow(route, t, xml, keep, day=on)


def follow(self: MapPage, route, t: Optional[int] = None, xml: Optional[str] = None, keep: bool = True,
           day: Optional[int] = None) -> None:
    from rstools.trackmap.route import RouteError, follow_target, follow_when
    if xml and xml != self.xml.text().strip():
        self.xml.blockSignals(True)
        self.xml.setText(xml)
        self.xml.blockSignals(False)
        self._read_places(then_show=False)
    xml = "" if self._route_only() else self.xml.text().strip()
    shown = self.day.currentIndex()
    day, t = follow_when(route, shown, self.t, t, day)
    self._day_chosen = True
    if self.day.currentIndex() != day:
        self.day.setCurrentIndex(day)
        self._read_places(then_show=False)
    if self.mode.currentText() == style.NIGHT_MODE:
        self.mode.setCurrentText(style.DAY_MODE)
        self._controls_state()
    try:
        place = follow_target(xml, route, t)[0]
    except RouteError as exc:
        self.status.setText(str(exc))
        return
    self.following = route if keep else None
    self.stop_button.setEnabled(keep)
    if keep:
        self.follow_box.setCurrentText(route.label())
        self.follow_label.setText(f"Following {route.label()}: {route.describe(t)}")
    self.t = playclock.clamp(t)
    if self.network_shown() and self.compare is None:   # (the network: it moves to the train and marks it there; its
        self._follow_place = ""                      # place's page is found if the network is left)
        if keep and self.mode.currentText() == style.NIGHT_MODE:
            self.mode.setCurrentText(style.DAY_MODE)
        self.set_time(self.t)
        self.network.when_made(lambda: self._train_on_network(route, keep))
        return
    self._follow_place = place
    v = self.view
    if v is not None and not v.night and v.day == day and place == self.place.currentText().strip():
        self.set_time(self.t)
        from rstools.trackmap.panel import index_of
        i = index_of(self.scene, route.train)
        if i is not None and not keep:
            self.pick(i)
        return
    self._want = route.train
    self.place.setCurrentText(place)
    self.show_place()


def _train_on_network(self: MapPage, route, keep: bool) -> None:
    """A train of the plan shown on the network: glided to and picked, and with `keep` followed as the time moves;
    why it cannot be seen is said."""
    from rstools.trackmap.find import not_drawn
    from rstools.trackmap.follow import index_in
    net = self.network
    if keep and self.following is not route or not self.network_shown():   # (let go, or the network left, since)
        return
    i = index_in(net.net.routes, route)
    if i < 0:                                        # (another day's trains are being read: found once they are in)
        return
    if keep:
        net.follow_train(i)
    else:
        net.follow_train(None)
        net.show_train(i)
    unseen = not_drawn(net.net, i, net.hidden_routes())
    if unseen:
        self.status.setText(unseen)


def _follow_on_network(self: MapPage) -> None:
    """The train followed found again on the network: opened while one is followed, or its trains read again."""
    if self.following is not None and self.compare is None and self.network is not None:
        route = self.following
        self.network.when_made(lambda: self._train_on_network(route, True))


def find_on_network(self: MapPage, text: str) -> None:
    """Find on the network (rstools.trackmap.find.find_on_network): the train, unit diagram or place glided to, the
    time moved to when the train runs."""
    from rstools.trackmap.find import find_on_network as find
    net = self.network
    got = find(net.net, text, self.t, net.hidden_routes(), self._live_running())
    if got.kind == "unit":
        self.show_unit_day(got.unit)                 # (it says what the diagram works)
        return
    if got.kind == "train":
        if self.following is not None:               # (another train asked for: the one followed is let go)
            self.stop_following()
        if got.when is not None:
            self.set_time(got.when)
        net.show_train(got.index)
    elif got.kind == "place":
        net.fly_to_place(got.place)
    self.status.setText(got.text)


def _follow_check(self: MapPage) -> None:
    r = self.following
    if r is None or self.mode.currentText() == style.NIGHT_MODE:
        return
    from rstools.trackmap.follow import lead
    from rstools.trackmap.route import RouteError, follow_target
    xml = "" if self._route_only() else self.xml.text().strip()
    r, xml = lead(self.compare, r, xml, self.t)
    self.following = r
    try:
        place = follow_target(xml, r, self.t)[0]
    except RouteError:
        return
    self.follow_label.setText(self._follow_text())
    if place != self._follow_place and self.show_ticks["moving"].isChecked() and self.view is not None and \
            not self.view.night and self._locate(r) is not None:
        return
    if place != self._follow_place:
        self._follow_place = place
        self._want = r.train
        self.place.setCurrentText(place)
        self.show_place()


def stop_following(self: MapPage) -> None:
    self.following = None
    self._follow_place = ""
    self.compare = self.ghost = None
    self._play_when_shown = False
    self.stop_button.setText("Stop following")
    self.stop_button.setEnabled(False)
    self.follow_label.setText("")
    if self.network is not None:
        self.network.follow_train(None)
    if self.view is not None:
        self._draw_units()


def _end_compare(self: MapPage) -> None:
    if self.compare is not None:
        self.compare = self.ghost = None
        self.stop_button.setText("Stop following")


def _follow_text(self: MapPage) -> str:
    from rstools.trackmap.follow import follow_text
    return follow_text(self.following, self.compare, self.t)

# ================================================================================================ comparing

def compare_train(self: MapPage, xml_a: str, xml_b: str, train: str, day: Optional[int] = None,
                  near: Optional[int] = None, names: Tuple[str, str] = ("Original", "Updated"),
                  notes: Sequence[str] = ()) -> None:
    missing = [p for p in (xml_a, xml_b) if not os.path.isfile(p)]
    if missing:
        self.tell(f"Both Attune XMLs are needed to compare a train on the map. The file could not be found: "
                  f"{missing[0]}")
        return
    self.status.setText(f"Reading {train[:4]} from both plans...")
    day_name = self._day_name()

    def work() -> None:
        from rstools.trackmap.pdfmap import TrackMapError
        from rstools.trackmap.route import RouteError, compare_for, headcode_in
        from rstools.trackmap.session import day_of
        try:
            d = day if day is not None else day_of(xml_b, day_name)
            code = headcode_in(train) or train[:4]
            cmp = compare_for(xml_a, xml_b, code, d, near, train if len(train) > 4 else "", names, notes)
            self.q.put(("compare", (cmp, d), ""))
        except (RouteError, TrackMapError) as exc:
            self.q.put(("train", None, str(exc)))
        except Exception as exc:          # shown, and in the error log
            from rstools import errorlog
            self.q.put(("train", None, errorlog.describe(exc)))
    workers.start(work)


def compare_versions(self: MapPage, a, b, day: Optional[int] = None, names: Tuple[str, str] = ("Original", "Updated"),
                     notes: Sequence[str] = ()) -> None:
    from rstools.trackmap.route import RouteError, compare_trains
    try:
        cmp = compare_trains(a, b, names, notes)
    except RouteError as exc:
        self.tell(str(exc))
        return
    lead = cmp.b or cmp.a
    if lead is not None and day is not None and not lead.runs(day):
        day = None
    self.start_compare(cmp, day if day is not None else (min(lead.days) if lead is not None and lead.days
                                                          else None))


def _compare_in(self: MapPage, value, error: str) -> None:
    self.start_compare(*value)


def start_compare(self: MapPage, cmp, day: Optional[int] = None) -> None:
    self._turning = None
    if self.playing:
        self.toggle_play()
    if self._real_time():
        self.speed.setCurrentText("5 min / s")
    lead_route = cmp.b or cmp.a
    if day is not None and day in lead_route.days and self.day.currentIndex() != day:
        self.day.setCurrentIndex(day)
        self._day_chosen = True
    self.compare, self.ghost = cmp, None
    t = max(0, cmp.start - 120)
    lead, _xml = cmp.lead(t)
    self._play_when_shown = True
    self._follow_place = ""
    self.follow(lead or lead_route, t, cmp.xml_b, keep=True)
    if self.compare is not cmp:
        return
    self.stop_button.setText("Stop comparing")
    self.follow_label.setText(self._follow_text())
    if self.view is not None and self._want is None:
        self.show_place()


def _ghost_trains(self: MapPage) -> List[tuple]:
    from rstools.trackmap.follow import ghost_trains
    if self.compare is None:
        return []
    return ghost_trains(self.compare, self.ghost, self.view, self.scene, self.t, self._show_flags())

# ======================================================================================== trains on their way

def _view_places(self: MapPage):
    from rstools.trackmap.running import Places, book_of, graph_of
    v = self.view
    if v is None:
        return None
    if self._run_places is None or self._run_places[0] is not v:
        self._run_places = (v, Places(v.page, graph_of(v.page), v.roads, {}, book_of(v.map_name)))
        self._run_seen, self._ends = {}, {}
    return self._run_places[1]


def _locate(self: MapPage, r, linger: int = 0):
    v = self.view
    if v is None or v.night or r is None:
        return None
    from rstools.trackmap.running import locate, places_of, stand_ends
    places = self._view_places()
    if id(r) not in self._run_seen:
        self._run_seen[id(r)] = r
        for loc, place in places_of(r.points).items():
            places.places.setdefault(loc, place)
    kept = self._ends.get(id(r))
    if kept is None or kept[0] is not r:
        kept = self._ends[id(r)] = (r, stand_ends(v, places, r))
    try:
        return locate(r, self.t + self.part, places, linger=linger, ends=kept[1])
    except (ValueError, IndexError) as exc:
        from rstools import errorlog
        errorlog.note_once("Track map: a train could not be placed between stations", exc)
        return None


def _page_trains(self: MapPage) -> list:
    v = self.view
    routes = self._routes + self._late + self._other_routes
    if v is None or v.night or not routes:
        return []
    if self._page_routes is None or self._page_routes[0] is not v or self._page_routes[1] != len(routes):
        places = self._view_places()
        mine = [r for r in routes if places is not None and places.touches(r)]
        self._page_routes = (v, len(routes), mine)
    from rstools.trackmap.follow import OTHER_LINGER
    return [r for r in self._page_routes[2] if r.start - (OTHER_LINGER if r.operator else 0) <= self.t
            <= r.end + (OTHER_LINGER if r.operator else 0)]


def _runs(self: MapPage, ghosts_drawn: bool) -> List[tuple]:
    v = self.view
    if v is None or v.night:
        return []
    from rstools.trackmap.follow import runs
    from rstools.trackmap.panel import index_of
    moving = self.show_ticks["moving"].isChecked()
    theirs = self.show_ticks["otherops"].isChecked()
    others = [r for r in self._page_trains() if (theirs if r.operator else moving)] if moving or theirs else []
    if self._hidden_ops:
        from rstools.trackmap.operators import route_key
        others = [r for r in others if route_key(r) not in self._hidden_ops]
    return runs(self.compare, self.following, self._route_only(), ghosts_drawn, moving,
                self.show_ticks["operators"].isChecked(), self._locate,
                lambda train: index_of(self.scene, train) is not None, style.UNIT[0], style.PICKED,
                others=others, op_colours=self._other_colours,
                standing=[tr.path or [tr.a, tr.b] for tr in self.scene.trains] if self.scene else ())


def _keep_in_sight(self: MapPage, runs: List[tuple]) -> bool:
    lead = next((x[0] for x in runs if x[1] == "run"), next((x[0] for x in runs if x[1] == "ghost"), None))
    if lead is None or self.following is None:
        return False
    cw, ch = self.map.width(), self.map.height()
    if cw < 50 or ch < 50:
        return False
    x, y = self._xy(lead.front)
    m = min(80, cw / 5, ch / 5)
    if m <= x <= cw - m and m <= y <= ch - m:
        return False
    k = self.map.scale_
    self.map.set_view(k, cw / 2 - lead.front[0] * k, ch / 2 - lead.front[1] * k)
    return True
