"""The window's settings: settings.json in the app's data folder (cwn_compare.options, rstools.branding.settings_dir),
the same file every version of Train Planning Tools has used. The Qt preview (0.x) kept its own copy,
settings-qt.json: it is read once when there is no settings.json yet, then never again."""
from __future__ import annotations

import os

from cwn_compare.options import Options

PREVIEW_NAME = "settings-qt.json"


def path() -> str:
    return Options.settings_path()


def load() -> Options:
    """The settings (settings.json, read with all its checks), or a preview copy's the first time there is none,
    or the defaults."""
    own = path()
    if not os.path.exists(own):
        preview = os.path.join(os.path.dirname(own), PREVIEW_NAME)
        if os.path.exists(preview):
            opts = Options.load(preview)
            save(opts)
            return opts
    return Options.load()


def save(opts: Options) -> bool:
    try:
        opts.save()
        return True
    except OSError:
        return False
