"""Names the dead-code check (vulture, tests/test_hygiene.py::test_no_dead_code) is told are used, though it
cannot see the use: Qt's and Python's own methods (mousePressEvent, updatePaintNode, handle_starttag...) that the
library calls, openpyxl and ctypes fields that are only written, dispatchers kept on a window so Python keeps them,
settings and dataclass fields read by name, and the small hooks the window tests drive. Add a name here only when
it is used in one of those ways; anything else it reports is dead code to remove."""
# ruff: noqa: F821, B018, E501
# fmt: off

_._bg_dispatcher  # attribute: tpt_qt/trackmap/network.py
_._dispatch  # attribute: tpt_qt/widgets.py
_._ending  # attribute: tpt_qt/trackmap/scene.py
_._hyperlinks  # attribute: cwn_compare/writer.py
_._works  # attribute: tpt_qt/trackmap/window.py
_.about_label  # attribute: tpt_qt/trackmap/window.py
_.book_box  # attribute: tpt_qt/stock/tab.py
_.compress_type  # attribute: packaging/make_portable.py
_.creator  # attribute: cwn_compare/report.py, rstools/berthing/writer.py, rstools/stationbook.py, rstools/timetable/xlstyle.py
_.data_dispatcher  # attribute: tpt_qt/data_window.py
_.days_dispatcher  # attribute: tpt_qt/sidebyside/tab.py
_.delays_dispatcher  # attribute: tpt_qt/trackmap/window.py
_.dispatcher  # attribute: tpt_qt/data_window.py, tpt_qt/sidebyside/route.py, tpt_qt/sidebyside/tab.py, tpt_qt/settings_window.py, tpt_qt/statspack/tab.py, tpt_qt/stock/locations.py, tpt_qt/stock/tab.py, tpt_qt/timing/tab.py, tpt_qt/trackmap/live.py, tpt_qt/trackmap/window.py, tpt_qt/update_window.py
_.displayAlignment  # attribute: tpt_qt/widgets.py
_.dwSize  # attribute: rstools/console.py, rstools/install.py
_.LimitFlags  # attribute: packaging/cli_launcher.py
_.error_log_win  # attribute: tpt_qt/dialogs.py
_.check_pc_win  # attribute: tpt_qt/checkpc.py (the one window, as error_log_win)
_.external_attr  # attribute: packaging/make_portable.py
_.fitToHeight  # attribute: rstools/berthing/summary.py, rstools/berthing/writer.py, rstools/timetable/xlstyle.py
_.fitToPage  # attribute: rstools/berthing/summary.py, rstools/berthing/writer.py
_.fitToWidth  # attribute: rstools/berthing/summary.py, rstools/berthing/writer.py, rstools/timetable/xlstyle.py
_.freeze_panes  # attribute: cwn_compare/report.py, rstools/associations/tracker.py, rstools/berthing/summary.py, rstools/berthing/writer.py, rstools/stationbook.py, rstools/timetable/tovr.py, rstools/timetable/xlstyle.py, rstools/trackmap/engine.py
_.fullCalcOnLoad  # attribute: rstools/berthing/writer.py
_.guide_win  # attribute: tpt_qt/dialogs.py
_.lastModifiedBy  # attribute: cwn_compare/report.py, rstools/berthing/writer.py, rstools/stationbook.py, rstools/timetable/xlstyle.py
_.maps_dispatcher  # attribute: tpt_qt/trackmap/window.py
_.modified  # attribute: rstools/xlsave.py
_.nodes_made  # attribute: tpt_qt/trackmap/scene.py
_.paperSize  # attribute: rstools/berthing/summary.py, rstools/berthing/writer.py, rstools/timetable/xlstyle.py
_.print_area  # attribute: rstools/berthing/summary.py, rstools/berthing/writer.py
_.print_title_cols  # attribute: rstools/timetable/xlstyle.py
_.print_title_rows  # attribute: rstools/berthing/summary.py, rstools/berthing/writer.py, rstools/timetable/xlstyle.py
_.tabSelected  # attribute: cwn_compare/datesplit.py, cwn_compare/engine.py, rstools/associations/tracker.py
_.update_dispatcher  # attribute: tpt_qt/update_window.py
_evidence  # function: rstools/timetable/base.py
data_files  # function: packaging/app_data.py, called by packaging/TrainPlanningTools.spec (not a .py file)
is_dark  # function: tpt_qt/theme.py
mnemonic_clashes  # function: tpt_qt/widgets.py
QPersistentModelIndex  # import: tpt_qt/sidebyside/trains.py
_.clear_floods  # method: tpt_qt/trackmap/window.py
_.clear_works  # method: tpt_qt/trackmap/window.py
_.dragMoveEvent  # method: tpt_qt/shell.py, tpt_qt/trackmap/scene.py, tpt_qt/trackmap/window.py, tpt_qt/widgets.py
_.dropEvent  # method: tpt_qt/shell.py, tpt_qt/trackmap/scene.py, tpt_qt/trackmap/window.py, tpt_qt/widgets.py
_.readable  # method: rstools/network/bplan.py (io.BufferedReader asks it)
_.expandingDirections  # method: tpt_qt/trackmap/opkey.py
_.handle_data  # method: rstools/livefeed/sclass.py
_.handle_endtag  # method: rstools/livefeed/sclass.py
_.handle_starttag  # method: rstools/livefeed/sclass.py
_.headerData  # method: tpt_qt/sidebyside/trains.py
_.hoverLeaveEvent  # method: tpt_qt/trackmap/hud.py, tpt_qt/trackmap/scene.py
_.hoverMoveEvent  # method: tpt_qt/trackmap/hud.py, tpt_qt/trackmap/scene.py
_.https_open  # method: rstools/livefeed/hsp.py
_.lessThan  # method: tpt_qt/widgets.py
_.mouseDoubleClickEvent  # method: tpt_qt/trackmap/scene.py
_.mouseMoveEvent  # method: tpt_qt/trackmap/hud.py, tpt_qt/trackmap/scene.py
_.mousePressEvent  # method: tpt_qt/sidebyside/route.py, tpt_qt/trackmap/hud.py, tpt_qt/trackmap/scene.py
_.mouseReleaseEvent  # method: tpt_qt/trackmap/hud.py, tpt_qt/trackmap/scene.py
_.redirect_request  # method: rstools/updater.py
_.releaseResources  # method: tpt_qt/trackmap/scene.py
_.set_operator  # method: tpt_qt/settings_window.py
_.updatePaintNode  # method: tpt_qt/trackmap/sample.py, tpt_qt/trackmap/scene.py
_.wheelEvent  # method: tpt_qt/trackmap/scene.py
_._tracks_on  # property: tpt_qt/trackmap/network.py
_._get_default_metavar_for_optional  # method (argparse calls it): rstools/commands/base.py
_.financial_year  # property: rstools/raildate.py
_.tids  # property: rstools/timetable/tovr.py
bridges  # variable: rstools/network/model.py
CARS  # variable: rstools/statspack/loadings.py
comments  # variable: rstools/livefeed/tsr.py
county  # variable: rstools/mapdata/floods.py
dest_time  # variable: rstools/timetable/vpt.py
in_line  # variable: cwn_compare/model.py
in_place  # variable: rstools/updater.py
LIST_PAGES  # variable: rstools/list_pages.py
PAUSED  # variable: rstools/taskbar.py
sents  # variable: rstools/timetable/tprcompare.py
STOCK_TASKS  # variable: cwn_compare/stock_specs.py
STYLE_RULES  # variable: rstools/trackmap/pdfmap.py
trackmap_others  # variable: cwn_compare/options.py
TRACKMAP_VIEWS  # variable: rstools/guide.py
UNLINKED  # variable: rstools/sidebyside/crosslinks.py
_.write_row  # method: rstools/xlrows.py (openpyxl calls it)
_._writer  # attribute: rstools/xlrows.py (openpyxl reads it)
