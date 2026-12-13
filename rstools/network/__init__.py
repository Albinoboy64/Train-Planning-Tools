"""The network view: every place the timetable's trains call at, at its real place on the map of Great Britain,
joined along the routes they take, and every train of the day on its way at the time shown (no window code)."""


# What release() frees: each module's data read from the shipped files, or worked out from them, that is read or
# worked out again when next needed. The stations, railway lines and BPLAN running lines stay (the track maps and
# a network made use them).
_KEPT_FOR_A_WHILE = {"basemap": ("_CACHE",), "infra": ("_CACHE",), "linespeed": ("_LOOKUP",),
                     "mileage": ("_CACHE",), "model": ("_DETAIL", "_TRACK_INDEX", "_OVERVIEW"),
                     "osm": ("_CACHE",), "overview": ("_CACHE",), "overlays": ("_LAYERS",), "tps": ("_CACHE", "_GRID")}


def release() -> int:
    """Let go of the network view's larger data (about 400 MB once Live's tracks, the background map, the
    railway's details and the tracks' index have been read), for while no map is in use. Call it only while nothing
    is using them (no helper thread, Live off). Returns how many tables were emptied."""
    import sys
    emptied = 0
    for module, names in _KEPT_FOR_A_WHILE.items():
        mod = sys.modules.get(f"{__name__}.{module}")    # (a module never loaded holds nothing)
        for name in names:
            table = getattr(mod, name, None) if mod is not None else None
            if isinstance(table, dict) and table:
                table.clear()
                emptied += 1
    return emptied
