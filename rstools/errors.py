"""The errors the app's readers and engines raise with a message meant for the user (a file that cannot be read, a
choice that does not fit, a web service that could not be reached). The window shows these as they are; anything
else is an unexpected error, written to the error log (errorlog.describe). The classes are imported only when asked
for, so the window opens quickly."""
from __future__ import annotations

from typing import Tuple


class SideError(ValueError):
    """A Side by side comparison that cannot be shown, with the reason (raised by rstools.sidebyside.adapters)."""


def user_errors() -> Tuple[type, ...]:
    """Every error class whose message is written for the user."""
    from cwn_compare.batch import BatchError
    from cwn_compare.datesplit import SplitError
    from cwn_compare.fromxml import BuildError
    from cwn_compare.periods import PeriodsError
    from cwn_compare.engine import RunError
    from cwn_compare.loader import LoadError
    from cwn_compare.other_trains import OtherTrainsError
    from cwn_compare.reorder import ReorderError
    from cwn_compare.workings_berthing import WorkingsError
    from rstools.associations.find import AssociationsError
    from rstools.associations.tracker import TrackerError
    from rstools.exchange import ExchangeError
    from rstools.install import InstallError
    from rstools.livefeed.hsp import HspError
    from rstools.livefeed.solve import SignallingError
    from rstools.mapdata.delays import DelayFileError
    from rstools.mapdata.floods import FloodError
    from rstools.mapdata.kb import KbError
    from rstools.mapdata.metoffice import WeatherError
    from rstools.mapdata.seats import StretchError
    from rstools.mapdata.usage import UsageError
    from rstools.others import OthersError
    from rstools.timetable.cif import CifError
    from rstools.updater import UpdateError
    from rstools.berthing.xmlread import BerthingError
    from rstools.berthing.dated import DatedError
    from rstools.placelist import PlaceListError
    from rstools.stationbook import StationBookError
    from rstools.stpmacro import MacroError
    from rstools.statspack.compare import PackReadError
    from rstools.statspack.engine import StatsPackError
    from rstools.livefeed.delays import DelayError
    from rstools.livefeed.report import LateRunningError
    from rstools.livefeed.waits import WaitsError
    from rstools.restrictions import RestrictionsError
    from rstools.statspack.merges import MergeError
    from rstools.changesummary import SummaryError
    from rstools.changecheck import CheckError
    from cwn_compare.xmlcheck import CwnCheckError
    from rstools.crewchanges import CrewChangesError
    from rstools.crew.compendium import CompendiumError
    from rstools.crew.prints import PrintError as CrewPrintError
    from rstools.workload import WorkError
    from rstools.crewcancels import CrewCancelsError
    from rstools.crewcheck import CrewCheckError
    from rstools.crewstands import CrewStandsError
    from rstools.schedulecheck import ScheduleCheckError
    from rstools.crowding import CrowdingError
    from rstools.robust import RobustError
    from rstools.rsid import RsidError
    from rstools.statspack.trent import TrentFormatError
    from rstools.timetable.engine import TimetableRunError
    from rstools.timetable.parse import TimetableError
    from rstools.timetable.prints import PrintError
    from rstools.timetable.section4 import Section4Error
    from rstools.timetable.tpr import TPRError
    from rstools.timetable.tprcheck import TPRCheckError
    from rstools.timetable.trainlist import TrainListError
    from rstools.trackmap.pdfmap import TrackMapError
    from rstools.trackmap.route import RouteError
    from rstools.ttset import SetError
    return (RunError, LoadError, TimetableError, TimetableRunError, PrintError, TrainListError, StatsPackError,
            PackReadError, TrentFormatError, Section4Error, TPRError, BerthingError, StationBookError, SideError,
            HspError, ReorderError, OtherTrainsError, OthersError, UpdateError, CifError, BatchError, AssociationsError,
            TrackerError, SignallingError, SplitError, BuildError, PeriodsError,
            WorkingsError, FloodError, KbError, WeatherError,
            UsageError,
            DelayFileError, TrackMapError, RouteError, TPRCheckError, InstallError,
            MergeError, DelayError, ExchangeError, SummaryError, CheckError, CrowdingError, RobustError,
            CwnCheckError, CrewChangesError, CrewStandsError, CrewCheckError, CrewCancelsError, SetError,
            DatedError, PlaceListError, RsidError, LateRunningError, StretchError, MacroError, WorkError,
            RestrictionsError, WaitsError,
            ScheduleCheckError,
            CompendiumError, CrewPrintError)


def file_and_web_words() -> Tuple[type, ...]:
    """The app's own file and web checks (own_words). Looked at first: these few modules load at once, the domain
    errors' some 360, which held up the first message of a session by up to 3 s on a busy PC."""
    from rstools.fsutil import UnsafeFileError
    from rstools.isolate import ReaderCrashed
    from rstools.limits import TooLargeError
    from rstools.livefeed.download import GiveUp
    from rstools.safexml import UnsafeXMLError
    return UnsafeFileError, TooLargeError, ReaderCrashed, UnsafeXMLError, GiveUp


def own_words() -> Tuple[type, ...]:
    """Every error whose words are written for the user: the domain errors above and the app's own file and web
    checks, which are OSErrors (too large, unsafe, a PDF reader stopped, Network Rail not reached or refusing the
    account). The window (tpt_qt.workers.problem) and the tools' rules (timetable.choices.readable_error) share this
    one list."""
    return user_errors() + file_and_web_words()
