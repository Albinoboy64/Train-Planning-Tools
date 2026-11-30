"""The base of the Live View tab's mixins (`tab_layout`, `tab_map`, `tab_review`): the attributes they share,
declared once so each mixin can be type-checked on its own. The values are set when the tab is built
(`gui_tab.LiveTab.__init__` and `tab_layout._build`)."""
from __future__ import annotations

from tkinter import ttk
from typing import TYPE_CHECKING, Any


class LiveBase(ttk.Frame):
    _again: Any
    app: Any
    auto_var: Any
    _autosave_after: Any
    bigger_btn: Any
    changed_only: Any
    check_var: Any
    clear_btns: Any
    confirm_btn: Any
    confirmed: Any
    count_lbl: Any
    day_btns: Any
    day_cbs: Any
    day_vars: Any
    days_frame: Any
    _days_known: Any
    days_note: Any
    detail: Any
    _detail_chars: Any
    _details_iid: Any
    display_ratio: Any
    _dnd: Any
    export_btn: Any
    files_frame: Any
    _fill_gen: Any
    filter_box: Any
    find_entry: Any
    fresh: Any
    full_btn: Any
    hdr_cb: Any
    hdr_var: Any
    head: Any
    ignore_cb: Any
    ignore_var: Any
    _item_notes: Any
    items: Any
    layout_box: Any
    layout_var: Any
    left: Any
    legend: Any
    list_hidden: Any
    _list_menu_w: Any
    listv: Any
    _live_font: Any
    main: Any
    map_btn: Any
    mode_box: Any
    mode_names: Any
    _mode_now: Any
    notes: Any
    other: Any
    out_holder: Any
    pane: Any
    pax_cb: Any
    pax_var: Any
    _pending_change: Any
    pop_btn: Any
    pop_prog: Any
    pop_status: Any
    pop_stop: Any
    pop_strip: Any
    prog: Any
    progress: Any
    _progress_for: Any
    progress_lbl: Any
    q: Any
    raw: Any
    reopened: Any
    result: Any
    _result_files: Any
    right: Any
    route_cb: Any
    route_pane: Any
    route_var: Any
    rows: Any
    _rows: Any
    run_btn: Any
    running: Any
    _save_loaded: Any
    _saver: Any
    search: Any
    _search_after: Any
    smaller_btn: Any
    _started: Any
    status: Any
    stop_btn: Any
    _swatches: Any
    _ticks_for: Any
    tim_cb: Any
    tim_var: Any
    toolbar: Any
    top_cb: Any
    vars: Any
    watch: Any
    _watch_id: Any
    window: Any
    zoom: Any

    if TYPE_CHECKING:           # defined by the tab itself (`gui_tab.LiveTab`), used by its mixins
        def mode(self) -> str: ...

        def get_state(self) -> dict: ...
