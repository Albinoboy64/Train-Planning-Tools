"""The base of the main window's mixins (`gui_shell`, `gui_saved`, `gui_dialogs`, `stock_tab`, `stock_berth`,
`stock_book`): the attributes they share, declared once so each mixin can be type-checked on its own. The values are
set when the window is built (`gui.App.__init__` and the `_build...` methods)."""
from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING, Any, Callable

from .options import Options


class AppBase(tk.Tk):
    # Stats Pack, Timing Tools and Live View are built the first time they are needed (shown, or asked for by any
    # code through these properties): start-up builds only the tab shown (gui.App._make_tab).
    _made: dict
    _TAB_ORDER = ("stats", "timing", "live")            # notebook pages 1, 2 and 3

    def _make_tab(self, name: str) -> Any:
        raise NotImplementedError

    def show_page(self, index: int) -> None:
        raise NotImplementedError

    def _built(self, name: str) -> Any:
        made = self.__dict__.get("_made") or {}
        return made[name] if name in made else self._make_tab(name)

    @property
    def stats_tab(self) -> Any:
        return self._built("stats")

    @property
    def tt_tab(self) -> Any:
        return self._built("timing")

    @property
    def live_tab(self) -> Any:
        return self._built("live")

    @property
    def live_window(self) -> Any:
        return self._built("live").window

    def built_tabs(self) -> list:
        """The tabs built so far, besides Stock Tools (for work that need not build the others)."""
        return list((self.__dict__.get("_made") or {}).values())

    auto_update_var: Any
    available_days: Any
    berth_add: Any
    berth_counts: Any
    berth_counts_cb: Any
    berth_edit_btn: Any
    berth_frame: Any
    berth_issue: Any
    berth_issue_entry: Any
    berth_issue_lbl: Any
    berth_leave_out: Any
    berth_notes: Any
    berth_notes_btn: Any
    berth_notes_cb: Any
    berth_op_frame: Any
    berth_op_lbl: Any
    berth_operator: Any
    berth_summary: Any
    berth_summary_cb: Any
    berth_places_btn: Any
    berth_places_lbl: Any
    berth_rows: Any
    berth_timetable: Any
    berth_tt_entry: Any
    berth_tt_lbl: Any
    berth_vars: Any
    book_day_vars: Any
    book_frame: Any
    book_group: Any
    book_hidden_ops: Any
    book_note: Any
    _book_ops: Any
    _book_ops_after: Any
    book_ops_button: Any
    book_ops_menu: Any
    _book_ops_token: Any
    book_ops_vars: Any
    book_station_box: Any
    _book_stations: Any
    _book_token: Any
    book_vars: Any
    cat_vars: Any
    cats_frame: Any
    cmp_frame: Any
    colour: Any
    colour_lbl: Any
    compact: Any
    _compare_only: Any
    cwn_days: Any
    day_btns: Any
    day_cbs: Any
    day_note: Any
    day_vars: Any
    _days_after: Any
    _days_token: Any
    _dnd: Any
    _dnd_on: Any
    dpi: Any
    _dpi_after: Any
    dpi_scale: Any
    _error_log_win: Any
    full_path_var: Any
    rail: Any
    banner: Any
    keep_imported_var: Any
    _head: Any
    _icons: Any
    _last_berth: Any
    _last_compare: Any
    _last_mode: Any
    _last_util: Any
    links_var: Any
    live_page: Any
    log: Any
    _logo: Any
    _logo_label: Any
    loose_var: Any
    merge_bdiag_var: Any
    merge_berth_var: Any
    merge_diag_var: Any
    merge_subs: Any
    merge_var: Any
    mode: Any
    name_box: Any
    name_hint: Any
    notebook: Any
    notify_var: Any
    open_cwn: Any
    open_dir: Any
    open_rep: Any
    open_var: Any
    opts: Options
    order_frame: Any
    orig: Any
    orig_entry: Any
    orig_lbl: Any
    out_dir: Any
    out_frame: Any
    out_name: Any
    out_type: Any
    outer: Any
    _outputs_at: Any
    _pairs_token: Any
    palette: Any
    _pending_days: Any
    _pending_release: Any
    pending_update: Any
    prev_info: Any
    prev_info_token: Any
    prog: Any
    progress: Any
    pump: Any
    q: Any
    report_fmt: Any
    report_var: Any
    _rescale_guard: Any
    result: Any
    rules_note: Any
    run_btn: Any
    run_frame: Any
    _run_task: Any
    _run_when_days_known: Any
    running: Any
    saved_menu: Any
    _scale: Any
    cat_grid: Any
    size_var: Any
    stats_page: Any
    status: Any
    status_bar: Any
    status_dir: Any
    status_open: Any
    _status_paths: Any
    status_text: Any
    stop_btn: Any
    swap_btn: Any
    tabs_var: Any
    task_box: Any
    _theme_id: Any
    theme_var: Any
    tt_page: Any
    ui_scale: Any
    upd: Any
    upd_browse: Any
    upd_entry: Any
    upd_lbl: Any
    update_note: Any
    _update_win: Any
    use_others: Any
    use_others_cb: Any
    util: Any
    util_entry: Any
    util_frame: Any
    util_lbl: Any
    variant_order: Any

    if TYPE_CHECKING:           # defined by one mixin or the window itself, called from another mixin
        _about: Callable[..., Any]
        _fill_saved_menu: Callable[..., Any]
        _licences: Callable[..., Any]
        _open_error_log: Callable[..., Any]
        _measure_drawing: Callable[..., Any]
        _pick_section: Callable[..., Any]
        _shortcuts: Callable[..., Any]
        _update_name_hint: Callable[..., Any]
        check_for_updates: Callable[..., Any]
        clear_remembered: Callable[..., Any]
        open_guide: Callable[..., Any]
        open_settings: Callable[..., Any]

    if TYPE_CHECKING:           # defined by the Stock Tools mixin (`stock_tab`), used by the ones below it
        def _start(self) -> None: ...

        def _set_mode(self, mode: str) -> None: ...

        def clear_inputs(self) -> None: ...
