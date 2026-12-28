"""The commands about the app and this PC: check-pc, exchange and stp-macro."""

import os
import sys

from rstools.commands.base import _fail, _local_out, _parser
from rstools.naming import plural


def check_pc_cli(argv):
    ap = _parser(prog="TrainPlanningTools check-pc",
                 description="Check this PC (as Help > Check this PC... does): the sample files built into the app "
                             "run through every tool and compared with their expected results, the outputs opened "
                             "in Excel and Word, the start-up and a save timed, the network tried and the error log "
                             "summed up, in one dated report with no names or paths")
    ap.add_argument("--samples-only", action="store_true",
                    help="only the sample files, compared with their expected results (exit code 1 if any differ; "
                         "the release build runs this)")
    ap.add_argument("--no-office", action="store_true", help="leave out opening the outputs in Excel and Word")
    ap.add_argument("--xml", default="", help="your own Attune XML of a whole week (optional)")
    ap.add_argument("--vpt", default="", help="the same plan's VPT (optional)")
    ap.add_argument("--trent", default="", help="the same plan's TRENT unit print (optional)")
    ap.add_argument("--cwn", nargs=2, default=[], metavar=("A", "B"), help="two of your CWNs to compare (optional)")
    ap.add_argument("--compare", nargs=2, default=[], metavar=("FIRST", "SECOND"),
                    help="two reports: the outputs whose fingerprints differ (the same files run at work and at "
                         "home)")
    ap.add_argument("--out", default="", help="folder for the report (default: Downloads)")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.checkpc import check
    if a.compare:
        texts = []
        for path in a.compare:
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
            from rstools import limits
            from rstools.fsutil import read_most
            most = limits.get("SETTINGS_MAX_BYTES")       # (5.0.75: any file can be named; a report is a few KB)
            with open(path, "rb") as fh:
                texts.append(read_most(fh, most)[:most].decode("utf-8-sig", "replace").replace("\r\n", "\n"))
        if not check.fingerprints(texts[0]) or not check.fingerprints(texts[1]):
            ap.error("a report holds no fingerprints: give two PC check reports")
        found = check.compare(*texts)
        print("\n".join(found) if found else "Every output has the same fingerprint in both reports.")
        sys.exit(1 if found else 0)
    real = {"xml": a.xml, "vpt": a.vpt, "trent": a.trent, "cwn_a": a.cwn[0] if a.cwn else "",
            "cwn_b": a.cwn[1] if a.cwn else ""}
    for path in [p for p in real.values() if p]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    if a.samples_only and any(real.values()):
        ap.error("--samples-only runs the sample files alone: leave out your own files")
    only = a.samples_only
    opts = check.Options(samples=True, office=not (a.no_office or only), start=not only, network=not only,
                         real={k: v for k, v in real.items() if v}, output_folder=a.out)
    outcome = check.run(opts, say=print)
    text = check.report_text(outcome)
    if only:
        print(text.split("\nSpeed\n")[0])
        bad = [v for v in outcome.samples if v["state"] != "same"]
        sys.exit(1 if bad else 0)
    path = check.save_report(text, a.out)
    print(text)
    print("Saved:", path)


def exchange_cli(argv):
    ap = _parser(prog="TrainPlanningTools exchange",
                 description="The file exchange with your other PC (set it up in Settings > Accounts and keys): files "
                             "are encrypted on this PC and go through your private GitHub repository")
    sub = ap.add_subparsers(dest="action", required=True)
    send = sub.add_parser("send", help="send files to your other PC")
    send.add_argument("files", nargs="+", help="the files to send")
    get = sub.add_parser("get", help="fetch the files your other PC sent, decrypted under their own names")
    get.add_argument("--delete", action="store_true", help="delete them from GitHub once fetched")
    get.add_argument("--out", default="", help="folder to save them in (default: From my other PC beside the "
                                               "outputs)")
    sub.add_parser("list", help="what is waiting for this PC, and what this PC sent that is not fetched yet")
    a = ap.parse_args(argv)
    from rstools import exchange
    setup = exchange.load()
    if not setup.ready():
        ap.error("set up the file exchange first in Settings > Accounts and keys: "
                 f"{', '.join(setup.missing())} still needed")
    try:
        if a.action == "send":
            for path in a.files:
                if not os.path.isfile(path):
                    ap.error(f"this file could not be found: {path}")
            sent = exchange.send(a.files, setup, say=print)
            print(f"Sent {plural(sent, 'file')} to your {setup.other()} PC.")
        elif a.action == "get":
            if a.out:
                a = _local_out(get, a)
            folder = a.out or exchange.received_folder()
            problems: list = []                   # (a file that cannot be opened holds up none of the others)
            try:
                got = exchange.fetch(setup, folder, delete=a.delete, say=print, problems=problems)
            finally:
                exchange.save_state(setup)        # (what was fetched is kept, so it is not fetched again)
            for r in got:
                print("Saved:", r.path)
            print(f"{plural(len(got), 'file')} fetched" + (" and deleted from GitHub." if a.delete and got else "."))
            for text in problems:
                print("Warning:", text)
            if problems:
                sys.exit(1)
            return
        else:
            waiting = exchange.waiting(setup) or []
            old = exchange.stale(setup, days=0)
            print(f"Waiting for this PC: {plural(len(waiting), 'file')}.")
            print(f"Sent from this PC, not fetched yet: {plural(len(old), 'file')}"
                  + (f" (the oldest {max(x.age_days() for x in old):.0f} days)." if old else "."))
        exchange.save(setup)
    except exchange.ExchangeError as exc:
        _fail(exc)


def stp_macro_cli(argv):
    ap = _parser(prog="TrainPlanningTools stp-macro",
                 description="Make the STP macro workbook (.xlsm) for STP planners, who do not have the app: five of "
                             "the app's tasks as Excel macros, with a Trial sheet that checks Excel runs them from the "
                             "shared drive. It is made with "
                             "this PC's Excel, which needs Trust access to the VBA project object model ticked")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsm")
    ap.add_argument("--check", action="store_true",
                    help="only list the macro modules inside the app (no Excel needed; the build runs this)")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import stpmacro
    if a.check:
        found = stpmacro.modules()
        if not found:
            _fail(stpmacro.MacroError("The app's macro modules are missing."))
        print("Macro modules:", ", ".join(os.path.basename(m) for m in found))
        return
    try:
        path = stpmacro.build(a.out, a.name, log=print)
    except stpmacro.MacroError as exc:
        _fail(exc)
    print("Saved:", path)
