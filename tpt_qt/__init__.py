"""Train Planning Tools' window (Qt 6, PySide6), calling the backend (cwn_compare, rstools). The backend never
imports it. Train Planning Tools Classic (the tk-classic branch) keeps the Tk window it replaced in 4.0."""
from cwn_compare import __version__

APP_TITLE = "Train Planning Tools"
__all__ = ["APP_TITLE", "__version__"]
