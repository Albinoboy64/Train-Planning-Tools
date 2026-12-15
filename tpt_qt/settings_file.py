"""The window's settings: settings.json in the app's data folder (cwn_compare.options, rstools.branding.settings_dir),
the same file every version of Train Planning Tools has used."""
from __future__ import annotations


from cwn_compare.options import Options

def path() -> str:
    return Options.settings_path()


def load() -> Options:
    """The settings (settings.json, read with all its checks), or the defaults."""
    return Options.load()


def save(opts: Options) -> bool:
    try:
        return bool(opts.save())
    except OSError:
        return False
