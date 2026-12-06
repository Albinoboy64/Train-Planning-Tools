"""The Qt window's own settings file, settings-qt.json, in the app's data folder (rstools.branding.settings_dir):
the preview keeps its window settings apart, so trying it never changes how the Tk app opens. On its first start it
begins as a copy of the Tk app's settings.json. The lists, track maps and imported files beside them are shared:
they are written atomically, so both windows can use them."""
from __future__ import annotations

import os

from cwn_compare.options import Options

NAME = "settings-qt.json"


def path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), NAME)


def load() -> Options:
    """The preview's settings; the first time, the Tk app's settings (or the defaults) saved as its own."""
    own = path()
    if not os.path.exists(own):
        first = Options.load()                 # settings.json, read with all its checks (or the defaults)
        try:
            first.save(own)
        except OSError:
            pass
        return first
    return Options.load(own)


def save(opts: Options) -> bool:
    try:
        opts.save(path())
        return True
    except OSError:
        return False
