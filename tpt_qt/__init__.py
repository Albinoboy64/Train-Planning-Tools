"""Train Planning Tools Qt 6 (preview): the window rebuilt with PySide6 beside the Tk window, calling the same
backend (cwn_compare, rstools). It never imports tkinter or a Tk window module, and the backend never imports it.

Its version is its own (from 0.1), never compared with cwn_compare.__version__: releases to planners stay the Tk app
until the owner says the Qt window is ready."""

__version__ = "0.10"
APP_TITLE = "Train Planning Tools Qt 6 (preview)"
