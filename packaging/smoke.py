"""The built app's smoke tests: every subcommand and major mode run once with the real exe, each checked for its
exit code and the files it saves. The release workflow and build_windows.bat both run this list:

    python packaging/smoke.py dist\\TrainPlanningTools [--workers N]
    python packaging/smoke.py --source [--workers N]      the same runs from the source (packaging/prepush.py)

The inputs are made first, in this process, from the test modules' own helpers (synthetic data only). Then one run
makes the app's data folder beside the exe, and the rest run side by side (N at once: the PC's cores, at most 8): a
run waits only for the earlier runs whose files it reads, and for one saving under the same name in the same folder.
Run one by one (95 starts of the exe) they took 99 seconds of every build. A run is stopped after 5 minutes (a crash
in the windowed exe can wait on a dialog for ever). The console exe's own checks (TrainPlanningTools-cli.exe: piped
output, exit codes, no options) run last.

A new subcommand or mode needs a Run here (CLAUDE.md)."""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TIMEOUT = 300                       # seconds one run of the exe may take


@dataclass
class Run:
    args: List[str]                 # the exe's arguments (paths relative to the repository: smoke\\...)
    outs: List[str]                 # files it must save
    what: str                       # what it does, for the message when it does not
    fails: int = 0                  # it must refuse with this exit code (2: a usage error, 1: an Error: line),
    #                                 say `says` and save nothing (no `outs`, nothing named as its --name)
    says: str = ""                   # words of the refusal it must print
    count: Optional[Tuple[str, str, str, int]] = None   # (folder, pattern, pattern left out, how many files)
    needs: List[int] = field(default_factory=list)      # earlier runs it waits for (worked out by order_runs)
    after: List[str] = field(default_factory=list)      # files it reads that are not in its arguments (a data
    #                                                     folder file an earlier run saves)


# the smoke tests' inputs, made with the test modules' helpers (run in this order, in the repository folder)
FIXTURES: Tuple[str, ...] = (
    "import os; os.makedirs('smoke/books', exist_ok=True); os.makedirs('smoke/ttcheck', exist_ok=True)",  # (several
    #                                    station books at once go in books; a timetable set's checks in ttcheck)
    (
        "import test_compare as t, os; d=os.path.abspath('smoke'); "
        "os.makedirs(d, exist_ok=True); t.make(os.path.join(d,'a.xlsx'), t.BTN_ORIG, t.VIC_ORIG); b,v=t._upd_rows(); "
        "t.make(os.path.join(d,'b.xlsx'), b, v)"
    ),
    (
        "import test_statspack as t; "                    # (the earlier plan is a file of its own, with a train
        "t.write_xml('smoke/sp.xml'); t.write_docx('smoke/sp.docx', t.plan_lines()); "    # retimed, other units and
        "x=open('smoke/sp.xml', encoding='utf-8').read(); "                       # more miles: a comparison finds them)
        "open('smoke/sp_before.xml', 'w', encoding='utf-8').write(x.replace('05:40:00', '05:38:00')); "
        "t.write_docx('smoke/sp_before.docx', "
        "[s.replace('377/4', '377/1').replace('05.40', '05.38') for s in t.plan_lines(12.0)])"
    ),
    "import test_stationbook as t; t.write_xml('smoke/swb.xml')",
    "import test_bookchanges as t; t.write_pair('smoke')",
    "import test_schedulecheck as t; t.make_smoke('smoke')",
    "import os; import test_timetable as t; t._books(os.path.abspath('smoke'))",
    (
        "from rstools.docexport import Section as S, write_pdf, write_docx; h=['Location','Arr','Dep']; "
        "write_pdf('smoke/p1.pdf', 'P', [S('Train 1A00  UID C12340  SX', h, [['Brighton','','0500'],['London Bridge"
        "','0553','']])]); "
        "write_docx('smoke/p2.docx', 'P', [S('Train 1A00  UID C12340  SX', h, [['Brighton','','0502'],['London Brid"
        "ge','0555','']])])"
    ),
    (
        "import test_timetable as t; t.write_attune_pdf('smoke/attune.pdf'); "
        "t._gtr_from(t.ATTUNE[:1], 'smoke/tt_check.xlsx')"
    ),
    (
        "import test_timetable as t; "
        "t.write_vpt('smoke/v1.vpt',[t.vpt_1h05()]); t.write_vpt('smoke/v2.vpt',[t.vpt_1h05(HYWRDSH_plat='5')])"
    ),
    (
        "import os; import test_timetable as t; "
        "t.write_rule_docs(os.path.abspath('smoke')); t.write_s4_xml('smoke/s4plan.xml')"
    ),
    (
        "import test_stationbook as t; t.write_late_xml('smoke/late.xml'); "
        "t.write_late_xml('smoke/other.xml', operator='XC')"
    ),
    (
        "import os; import test_compare as t; "
        "[os.makedirs(f'smoke/{d}', exist_ok=True) for d in ('bo', 'bu', 'bout')]; b, v = t._upd_rows(); "
        "[t.make(f'smoke/bo/{n} Proof 1.xlsx', t.BTN_ORIG, t.VIC_ORIG) or t.make(f'smoke/bu/{n} Proof 2.xlsx', b, v"
        ") for n in ('BTN', 'VIC')]"
    ),
    "import test_compare as t; t.make_multi_day('smoke/multi.xlsx')",
    (
        "import test_berthing as t; tr, dg = t.base_plan(); "
        "[open(f'smoke/{n}.xml', 'w').write(t.xml(tr, dg)) for n in ('berth', 'berth_new')]; "
        "t.make_chart('smoke/berth_layout.xlsx')"
    ),
    "import test_nextday as t; t.make_smoke('smoke')",
    "import workings_fixture as w; w.make_smoke('smoke')",
    (
        "open('smoke/l1.csv','w').write('Headcode,UID,Days,Origin,Origin Dep,Destination,Class\\n1A00,C10000,SX,Brig"
        "hton,0600,Bedford,377\\n1A01,C10001,SX,Brighton,0610,Bedford,377\\n'); "
        "open('smoke/l2.csv','w',encoding='cp1252').write('Headcode,UID,Days,Origin,Origin Dep,Destination,Class\\n1"
        "A00,C10000,SX,Brighton,0603,Bedford \\u00a3,377\\n')"
    ),
    (
        "import test_berthing as t; "
        "open('smoke/tlgn.xml', 'w').write(t.tlgn_xml())"
    ),
    "import others_fixture as f; f.southeastern_cif('smoke/se.cif')",
    "import test_associations as t; t.make_smoke('smoke')",
    "import test_tovr as t; t.make_smoke('smoke')",
    "import test_daymerge as t; t.make_smoke('smoke')",
    "import test_cwn_build as t; t.make_smoke('smoke')",
    "import test_cwn_periods as t; t.make_smoke('smoke')",
    "import test_delay_check as t; t.make_smoke('smoke')",
    "import test_changesummary as t; t.write_pair('smoke/cs')",
    "import test_changecheck as t; t.make_smoke('smoke')",
    "import test_crowding as t; t.make_smoke('smoke')",
    "import test_robust as t; t.make_smoke('smoke')",
    "import test_restrictions as t; t.make_smoke('smoke')",
    "import test_signal_waits as t; t.make_smoke('smoke')",
    "import test_tprstations as t; t.make_smoke('smoke')",
    "import test_workload as t; t.make_smoke('smoke')",
    "import test_rsid as t; t.make_smoke('smoke')",
    "import test_sclass_solve as t; t.make_smoke('smoke')",
    (
        "import test_consists as c, test_loadings as l; "
        "c.write_archive('smoke/passenger-consist-20261026.log.gz'); l.write_book('smoke/loads.xlsx')"
    ),
    (
        "import test_crew_prints as t; "
        "t.compendium_docx('smoke/crew.docx', t.BOOK); t.docx('smoke/crew-print.docx', t.SNGX); "
        "t.docx('smoke/crew-relief.docx', t.RELIEF)"
    ),
)

RUNS: Tuple[Run, ...] = (
    Run(
        ['cwn-build', 'smoke\\cwnbuild.xml', '--vpt', 'smoke\\cwnbuild.vpt', '--week', '2026-12-14', '--out', 'smoke',
         '--name', 'cwnbuild'],
        ['smoke\\cwnbuild.xlsx'],
        'exe did not produce a CWN made from the XML',
    ),
    Run(
        ['cwn-periods', 'smoke\\periods-may.xlsx', 'smoke\\periods-sep.xlsx', '--out', 'smoke', '--name', 'periods'],
        ['smoke\\periods.xlsx'],
        'exe did not combine the CWNs of two timetable periods',
    ),
    Run(
        ['--original', 'smoke\\a.xlsx', '--updated', 'smoke\\b.xlsx', '--out', 'smoke', '--name', 'smoke'],
        ['smoke\\smoke.xlsx'],
        'exe did not produce output',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'sp'],
        ['smoke\\sp.xlsx'],
        'exe did not produce a stats pack',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'sp', '--format', 'pdf'],
        ['smoke\\sp.pdf'],
        'exe did not produce a PDF stats pack',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'units', '--unit-reports', 'washes,cets,depots,captive,fuel', '--unit-period', 'days', '--format',
         'docx'],
        ['smoke\\units.docx'],
        'exe did not produce a Word unit report',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'seats', '--capacity-corridor', 'Brighton Main Line (East Croydon - Brighton)',
         '--corridor-direction', 'reverse', '--between', '06:00-09:00', '--at', 'East Croydon', '--direction', 'both'],
        ['smoke\\seats.xlsx'],
        'exe did not produce a capacity report',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--old-xml', 'smoke\\sp_before.xml',
         '--old-trent', 'smoke\\sp_before.docx', '--days', 'MO,TO', '--out', 'smoke', '--name', 'units_cmp',
         '--unit-reports', 'washes,depots'],
        ['smoke\\units_cmp.xlsx'],
        'exe did not produce a unit report comparison',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'units_week', '--unit-reports', 'washes,cets,fuel', '--possible', 'over'],
        ['smoke\\units_week.xlsx'],
        'exe did not produce a whole-week unit report with the possible-slot option',
    ),
    Run(
        ['stationbook', '--xml', 'smoke\\swb.xml', '--station', 'Alpha', '--out', 'smoke', '--name', 'swb'],
        ['smoke\\swb.xlsx'],
        'exe did not produce a station working book',
    ),
    Run(
        ['timetable', '--gtr', 'smoke\\gtr.xlsx', '--nr', 'smoke\\nr.xlsx', '--out', 'smoke'],
        ['smoke\\K_D26 Consolidated Timetable Comparison.xlsx'],
        'exe did not produce a timetable comparison',
    ),
    Run(
        ['timetable', '--prints', 'smoke\\p1.pdf', '--vs', 'smoke\\p2.docx', '--out', 'smoke', '--name', 'prints'],
        ['smoke\\prints.xlsx'],
        'exe did not produce a train print comparison',
    ),
    Run(
        ['timetable', '--reference', 'smoke\\attune.pdf', '--check', 'smoke\\tt_check.xlsx', '--out', 'smoke',
         '--name', 'print_tt'],
        ['smoke\\print_tt.xlsx'],
        'exe did not produce a print-against-timetable comparison',
    ),
    Run(
        ['timetable', '--prints', 'smoke\\p1.pdf', '--vs', 'smoke\\p2.docx', '--passenger-only', '--out', 'smoke',
         '--name', 'prints_pax'],
        ['smoke\\prints_pax.xlsx'],
        'exe did not produce a passenger-times-only print comparison',
    ),
    Run(
        ['timetable', '--prints', 'smoke\\v1.vpt', '--vs', 'smoke\\v2.vpt', '--out', 'smoke', '--name', 'vpt_cmp'],
        ['smoke\\vpt_cmp.xlsx'],
        'exe did not compare two VPT exports',
    ),
    Run(
        ['timetable', '--s4', 'smoke\\s4_old.pdf', '--vs-s4', 'smoke\\s4_new.pdf', '--highlight-pdfs', '--out',
         'smoke', '--name', 's4cmp'],
        ['smoke\\s4cmp.xlsx', 'smoke\\s4_new – highlighted.pdf'],
        'exe did not save the highlighted Section 4 PDFs',
    ),
    Run(
        ['timetable', '--tpr', 'smoke\\tpr_old.pdf', '--vs-tpr', 'smoke\\tpr_new.pdf', '--out', 'smoke', '--name',
         'tprcmp'],
        ['smoke\\tprcmp.xlsx'],
        'exe did not compare two sets of TPR documents',
    ),
    Run(
        ['timetable', '--tpr-check', 'smoke\\s4plan.xml', '--tpr-pdf', 'smoke\\tpr_new.pdf', '--out', 'smoke',
         '--name', 'tprcheck'],
        ['smoke\\tprcheck.xlsx'],
        'exe did not check an XML against the TPRs',
    ),
    Run(
        ['section4', '--xml', 'smoke\\s4plan.xml', '--pdf', 'smoke\\s4_old.pdf', '--out', 'smoke', '--name',
         's4check'],
        ['smoke\\s4check.xlsx'],
        'exe did not run the Section 4 check',
    ),
    Run(
        ['section4', '--xml', 'smoke\\s4plan.xml', '--pdf', 'smoke\\s4_old.pdf', '--vpt', 'smoke\\v1.vpt',
         '--other-vpt', 'smoke\\v2.vpt', '--out', 'smoke', '--name', 's4check_vpt'],
        ['smoke\\s4check_vpt.xlsx'],
        'exe did not run the Section 4 check with VPTs',
    ),
    Run(
        ['section4', '--xml', 'smoke\\s4plan.xml', '--pdf', 'smoke\\s4_old.pdf', '--vpt', 'smoke\\v1.vpt', '--out',
         'smoke', '--name', 's4sub'],
        ['smoke\\s4sub.xlsx'],
        'exe did not run the section4 subcommand',
    ),
    Run(
        ['stationbook', '--xml', 'smoke\\late.xml', '--station', 'Alpha', '--merge', 'smoke\\other.xml', '--out',
         'smoke', '--name', 'swb_merged'],
        ['smoke\\swb_merged.xlsx'],
        'exe did not make a station book with another operator merged in',
    ),
    Run(
        ['stationbook', '--xml', 'smoke\\swb.xml', '--station', 'Alpha', '--book-operator', 'SNGX', '--merge',
         'smoke\\attune.pdf', '--other-operators', 'SN', '--out', 'smoke', '--name', 'swb_sngx'],
        ['smoke\\swb_sngx.xlsx'],
        'exe did not make an SNGX station book with an F3 print merged in',
    ),
    Run(
        ['section4', '--xml', 'smoke\\s4plan.xml', '--pdf', 'smoke\\s4_old.pdf', '--other-vpt', 'smoke\\attune.pdf',
         '--out', 'smoke', '--name', 's4check_f3'],
        ['smoke\\s4check_f3.xlsx'],
        'exe did not run the Section 4 check with an F3 print for another operator',
    ),
    Run(
        ['selftest', 'smoke\\attune.pdf'],
        [],
        'the exe could not read an Attune print with PDFium, find its built-in Section 4 rules or berthing layout, '
        'or open its window with every tool',
    ),
    Run(
        ['--original-folder', 'smoke\\bo', '--updated', 'smoke\\bu', '--out', 'smoke\\bout'],
        [],
        'exe batch comparison did not produce two CWNs',
        count=('smoke\\bout', '*Proof*.xlsx', '*Change Report*', 2),
    ),
    Run(
        ['reorder', 'smoke\\multi.xlsx', '--out', 'smoke', '--name', 'reordered'],
        ['smoke\\reordered.xlsx'],
        'exe did not put day variants in order',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--layout', 'smoke\\berth_layout.xlsx', '--issue', 'Smoke',
         '--out', 'smoke', '--name', 'berth'],
        ['smoke\\berth.xlsx'],
        'exe did not make a berthing chart',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--counts', '--issue', 'Smoke', '--out', 'smoke', '--name',
         'berth_default'],
        ['smoke\\berth_default.xlsx'],
        'exe did not make a berthing chart in its built-in layout',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--period', '2027-01-01:2027-01-10', '--sheets', 'both', '--out',
         'smoke', '--name', 'berth_dated', '--summary', '--mark-activities', '--mark-rules'],
        ['smoke\\berth_dated.xlsx'],
        'exe did not make a berthing chart for chosen dates',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--no-notes', '--out', 'smoke', '--name', 'berth_nonotes'],
        ['smoke\\berth_nonotes.xlsx'],
        'exe did not make a berthing chart without notes',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--next-list', '--next-day', 'berths', '--out', 'smoke', '--name',
         'berth_next'],
        ['smoke\\berth_next.xlsx'],
        'exe did not make the next-day diagram numbers list',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\split.xml', '--split-dates', '--next-day', 'berths', '--out', 'smoke',
         '--name', 'berth_split'],
        ['smoke\\berth_split.xlsx'],
        'exe did not make a berthing chart split by date',
    ),
    Run(
        ['date-splits', 'smoke\\split.xml', '--out', 'smoke', '--name', 'date_splits'],
        ['smoke\\date_splits.xlsx'],
        'exe did not check the date splits',
    ),
    Run(
        ['merge-check', 'smoke\\split.xml', '--out', 'smoke', '--name', 'merge_check'],
        ['smoke\\merge_check.xlsx'],
        'exe did not check for merges',
    ),
    Run(
        ['cwn-split', 'smoke\\split_cwn.xlsx', '--xml', 'smoke\\split.xml', '--out', 'smoke', '--name', 'cwn_split'],
        ['smoke\\cwn_split.xlsx'],
        'exe did not split a CWN by date',
    ),
    Run(
        ['cwn-periods', 'smoke\\split_cwn.xlsx', '--xml', 'smoke\\split.xml', '--layout', 'own', '--calendar',
         '--only-changed', '--short-weeks', '--out', 'smoke', '--name', 'cwn_own_tabs'],
        ['smoke\\cwn_own_tabs.xlsx'],
        "exe did not split a CWN's own tabs by date",
    ),
    Run(
        ['berthing', '--compare', 'smoke\\berth_layout.xlsx', 'smoke\\berth.xlsx', '--out', 'smoke', '--name',
         'berth_cmp'],
        ['smoke\\berth_cmp – Change Report.xlsx'],
        'exe did not compare two berthing charts',
    ),
    Run(
        ['berthing', '--blank', '--leave-out', 'Barnham', '--issue', 'Smoke', '--out', 'smoke', '--name',
         'berth_blank'],
        ['smoke\\berth_blank.xlsx'],
        'exe did not make a blank SNGX berthing chart',
    ),
    Run(
        ['berthing', '--blank', '--chart-operator', 'TLGN', '--add', 'Brighton', '--timetable', 'May 2027', '--out',
         'smoke', '--name', 'berth_blank_tlgn'],
        ['smoke\\berth_blank_tlgn.xlsx'],
        'exe did not make a blank TLGN berthing chart',
    ),
    Run(
        ['workings-check', 'smoke\\wk_a.xlsx', '--out', 'smoke', '--name', 'wk_check'],
        ['smoke\\wk_check.xlsx'],
        'exe did not check platform workings',
    ),
    Run(
        ['workings-berthing', '--workings', 'smoke\\wk_a.xlsx', '--out', 'smoke', '--name', 'wk_berth'],
        ['smoke\\wk_berth.xlsx'],
        'exe did not add berthing arrangements to platform workings',
    ),
    Run(
        ['--original', 'smoke\\wk_a.xlsx', '--updated', 'smoke\\wk_b.xlsx', '--out', 'smoke', '--name', 'wk_cmp'],
        ['smoke\\wk_cmp – Change Report.xlsx'],
        'exe did not compare two platform workings',
    ),
    Run(
        ['timetable', '--lists', 'smoke\\l1.csv', '--vs', 'smoke\\l2.csv', '--out', 'smoke', '--name', 'lists'],
        ['smoke\\lists.xlsx'],
        'compare two train lists',
    ),
    Run(
        ['timetable', '--reference', 'smoke\\l1.csv', '--check', 'smoke\\tt_check.xlsx', '--out', 'smoke', '--name',
         'base_list'],
        ['smoke\\base_list.xlsx'],
        'check a timetable against a train list',
    ),
    Run(
        ['--previous', 'smoke\\smoke.xlsx', '--updated', 'smoke\\b.xlsx', '--out', 'smoke', '--name', 'cumulative'],
        ['smoke\\cumulative.xlsx'],
        'add a round to a comparison CWN',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO', '--out', 'smoke',
         '--name', 'sp_mo'],
        ['smoke\\sp_mo.xlsx'],
        'make a one-day stats pack',
    ),
    Run(
        ['reorder', 'smoke\\multi.xlsx', '--by-time', '--out', 'smoke', '--name', 'reordered_time'],
        ['smoke\\reordered_time.xlsx'],
        'put day variants in time order',
    ),
    Run(
        ['--original', 'smoke\\a.xlsx', '--updated', 'smoke\\b.xlsx', '--days', 'MO,FO', '--report-format', 'pdf',
         '--out', 'smoke', '--name', 'cmp_pdf'],
        ['smoke\\cmp_pdf – Change Report.pdf'],
        'compare chosen days with a PDF change report',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--output', 'totals',
         '--out', 'smoke', '--name', 'sp_totals'],
        ['smoke\\sp_totals.xlsx'],
        'make a stats pack of totals only',
    ),
    Run(
        ['statspack', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--unit-reports', 'washes,depots', '--out',
         'smoke', '--name', 'units_noxml'],
        ['smoke\\units_noxml.xlsx'],
        'make unit reports from the TRENT print alone',
    ),
    Run(
        ['statspack', '--old-pack', 'smoke\\sp.xlsx', '--new-pack', 'smoke\\sp_mo.xlsx', '--out', 'smoke', '--name',
         'packs'],
        ['smoke\\packs.xlsx'],
        'compare two stats packs',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--timetable-summary', '--days', 'MO,TO', '--out', 'smoke', '--name',
         'tt_summary'],
        ['smoke\\tt_summary.xlsx'],
        'make a timetable summary',
    ),
    Run(
        ['statspack', '--old-xml', 'smoke\\sp_before.xml', '--xml', 'smoke\\sp.xml', '--timetable-summary', '--days',
         'MO', '--out', 'smoke', '--name', 'tt_summary_cmp'],
        ['smoke\\tt_summary_cmp.xlsx'],
        'compare two timetable summaries',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--mileage-period', 'timetable',
         '--out', 'smoke', '--name', 'sp_tt'],
        ['smoke\\sp_tt.xlsx'],
        'make the mileage for the whole timetable',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--mileage-period', 'month', '--month',
         '2027-01', '--out', 'smoke', '--name', 'sp_month'],
        ['smoke\\sp_month.xlsx'],
        'make the mileage for one month',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--mileage-period', 'custom',
         '--period-from', '14/12/2026', '--period-to', '20/12/2026', '--out', 'smoke', '--name', 'sp_custom'],
        ['smoke\\sp_custom.xlsx'],
        'make the mileage for a custom period',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'cap_group', '--capacity-group', '1A'],
        ['smoke\\cap_group.xlsx'],
        'make a service group capacity report',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--out', 'smoke',
         '--name', 'cap_ft', '--capacity-from', 'Brighton', '--capacity-to', 'East Croydon'],
        ['smoke\\cap_ft.xlsx'],
        'make a from-to capacity report',
    ),
    Run(
        ['berthing', '--chart', 'smoke\\berth.xlsx', '--original', 'smoke\\berth.xml', '--updated',
         'smoke\\berth_new.xml', '--out', 'smoke', '--name', 'berth_round'],
        ['smoke\\berth_round.xlsx'],
        'add a round to a berthing chart',
    ),
    Run(
        ['workings-berthing', '--workings', 'smoke\\wk_a.xlsx', '--xml', 'smoke\\berth.xml', '--out', 'smoke',
         '--name', 'wk_xml'],
        ['smoke\\wk_xml.xlsx'],
        'add berthing arrangements with siding roads from an XML',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\tlgn.xml', '--chart-operator', 'TLGN', '--issue', 'Final', '--out', 'smoke',
         '--name', 'berth_tlgn'],
        ['smoke\\berth_tlgn.xlsx'],
        'make a TLGN berthing chart',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\tlgn.xml', '--leave-out', 'Hove Yard', '--add', 'Bedford', '--out', 'smoke',
         '--name', 'berth_places'],
        ['smoke\\berth_places.xlsx'],
        'make a berthing chart with locations left out and added',
    ),
    Run(
        ['other-trains', '--file', 'smoke\\wk_a.xlsx', '--others', 'smoke\\se.cif', '--out', 'smoke', '--name',
         'wk_others'],
        ['smoke\\wk_others.xlsx'],
        'add other operators trains to platform workings',
    ),
    Run(
        ['workings-berthing', '--workings', 'smoke\\wk_a.xlsx', '--others', 'smoke\\se.cif', '--out', 'smoke',
         '--name', 'wk_berth_others'],
        ['smoke\\wk_berth_others.xlsx'],
        'add berthing arrangements with other operators',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--others', 'smoke\\se.cif', '--out', 'smoke', '--name',
         'berth_others'],
        ['smoke\\berth_others.xlsx'],
        'make a berthing chart with other operators',
    ),
    Run(
        ['associations', '--base', 'smoke\\assoc_base.xlsx', '--xml', 'smoke\\assoc.xml', '--vpt',
         'smoke\\assoc.vpt', '--out', 'smoke', '--name', 'assoc'],
        ['smoke\\assoc.xlsx'],
        'check associations and RSIDs against a tracker',
    ),
    Run(
        ['changes-sheet', '--report', 'smoke\\changes.pdf', '--vpt', 'smoke\\changes.vpt', '--trains',
         'smoke\\changes.vpt', '--out', 'smoke', '--name', 'tovr'],
        ['smoke\\tovr.xlsx'],
        'make a changes sheet from an Attune changes report',
    ),
    Run(
        ['merge-check', 'smoke\\daymerge.xml', '--vpt', 'smoke\\daymerge.vpt', '--out', 'smoke', '--name',
         'merge_vpt'],
        ['smoke\\merge_vpt.xlsx'],
        'check for merges with the VPT of the same plan',
    ),
    Run(
        ['delays', 'smoke\\swb.xml', '--trains', '1A02', '--dates', '2026-11-02:2026-11-02', '--source', 'live',
         '--records', 'smoke\\delay_records', '--sections', '--dwells', '--every-run', '--platforms', '--out', 'smoke',
         '--name', 'delays'],
        ['smoke\\delays.xlsx'],
        'check delays for chosen services from Live records',
    ),
    Run(
        ['trains-at', 'smoke\\swb.xml', '--places', 'AAA; BBB', '--dates', '2026-11-02', '--compare-date',
         '2026-11-03', '--out', 'smoke', '--name', 'trains_at'],
        ['smoke\\trains_at.xlsx'],
        'list the trains at chosen locations, compared with another date',
    ),
    Run(
        ['crew-rules', 'smoke\\crew.docx'],
        ['dist\\TrainPlanningTools\\TrainPlanningTools-data\\crew_rules\\full_berth.csv'],
        'read a crew diagram compendium into the data folder',
    ),
    Run(
        ['live-learn', '--work-out', '--recordings', 'smoke\\rec', '--no-keep', '--out', 'smoke', '--name',
         'learned'],
        ['smoke\\learned.csv'],
        'work out the signalling from a recording',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--old-xml', 'smoke\\sp_before.xml',
         '--old-trent', 'smoke\\sp_before.docx', '--days', 'MO,TO', '--out', 'smoke', '--name', 'sp_cmp'],
        ['smoke\\sp_cmp.xlsx'],
        'compare two plans',
    ),
    Run(
        ['reorder', 'smoke\\multi.xlsx', '--merge', '--out', 'smoke', '--name', 'reordered_merged'],
        ['smoke\\reordered_merged.xlsx'],
        'merge day variants',
    ),
    Run(
        ['berthing', '--blank', '--xml', 'smoke\\berth.xml', '--out', 'smoke', '--name', 'berth_blank_xml'],
        ['smoke\\berth_blank_xml.xlsx'],
        'make a blank berthing chart from an XML',
    ),
    Run(
        ['--original', 'smoke\\a.xlsx', '--updated', 'smoke\\b.xlsx', '--acwn', '--out', 'smoke', '--name',
         'cwn_acwn'],
        ['smoke\\cwn_acwn.xlsx'],
        'output amended trains only',
    ),
    Run(
        ['--original', 'smoke\\a.xlsx', '--updated', 'smoke\\b.xlsx', '--highlight-only', '--exclude', 'PLATFORM',
         '--keep-links', '--out', 'smoke', '--name', 'cwn_hl'],
        ['smoke\\cwn_hl.xlsx'],
        'highlight changes only, without platforms, keeping links',
    ),
    Run(
        ['berthing', '--xml', 'smoke\\berth.xml', '--summary', '--out', 'smoke', '--name', 'berth_summary'],
        ['smoke\\berth_summary.xlsx'],
        'make a berthing chart with its summary page',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--mileage-period', 'rail_period',
         '--rail-period', '2026-27 P10', '--out', 'smoke', '--name', 'sp_rp'],
        ['smoke\\sp_rp.xlsx'],
        'make the mileage for a rail period',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--unit-reports',
         'ran', '--consists', 'smoke\\passenger-consist-20261026.log.gz', '--out', 'smoke', '--name', 'units_ran'],
        ['smoke\\units_ran.xlsx'],
        'compare the diagrams run with the plan',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--days', 'MO,TO', '--capacity-group',
         '1A', '--loadings', 'smoke\\loads.xlsx', '--consists', 'smoke\\passenger-consist-20261026.log.gz', '--out',
         'smoke', '--name', 'cap_loads'],
        ['smoke\\cap_loads.xlsx'],
        'add loads and formations run to a capacity report',
    ),
    Run(
        ['statspack', '--xml', 'smoke\\sp.xml', '--trent', 'smoke\\sp.docx', '--unit-reports', 'washes,depots',
         '--unit-period', 'timetable', '--out', 'smoke', '--name', 'units_tt'],
        ['smoke\\units_tt.xlsx'],
        'make unit reports for the whole timetable',
    ),
    Run(
        ['section4', '--xml', 'smoke\\s4plan.xml', '--out', 'smoke', '--name', 's4builtin'],
        ['smoke\\s4builtin.xlsx'],
        'run the Section 4 check with its built-in rules',
    ),
    Run(
        ['section4', '--xml', 'smoke\\s4plan.xml', '--pdf', 'smoke\\s4_old.pdf', '--format', 'pdf', '--out', 'smoke',
         '--name', 's4pdf'],
        ['smoke\\s4pdf.pdf'],
        'save the Section 4 check as a PDF',
    ),
    Run(
        ['timetable', '--s4', 'smoke\\s4_old.pdf', '--vs-s4', 'smoke\\s4_new.pdf', '--format', 'docx', '--out',
         'smoke', '--name', 's4cmp_docx'],
        ['smoke\\s4cmp_docx.docx'],
        'save a Section 4 comparison as Word',
    ),
    Run(
        ['stationbook', '--xml', 'smoke\\swb.xml', '--station', 'Alpha; Beta; Gamma; Alpha [1-2]', '--out',
         'smoke\\books'],
        [],
        'exe did not make four station books at once',
        count=('smoke\\books', '*.xlsx', '', 4),
    ),
    Run(
        ['stp-macro', '--check'],
        [],
        'the STP macro workbook\'s modules are not inside the exe',
    ),
    Run(
        ['--original', 'smoke\\a.xlsx', '--updated', 'smoke\\b.xlsx', '--acwn', '--highlight-only', '--out', 'smoke',
         '--name', 'acwn_highlight'],
        [],
        'exe did not refuse --acwn with --highlight-only',
        fails=2, says='cannot be used together',
    ),
    Run(
        ['timetable-set', 'save', 'Smoke set', '--xml', 'smoke\\robust\\new.xml', '--crew-prints',
         'smoke\\crew-print.docx'],
        ['dist\\TrainPlanningTools\\TrainPlanningTools-data\\timetable_sets.json'],
        'make a timetable set and work out its date split parts',
    ),
    Run(
        ['timetable-set', 'check', 'Smoke set', '--out', 'smoke\\ttcheck'],
        [],
        'check everything for a timetable set',
        count=('smoke\\ttcheck', 'Smoke set – checks *', '', 1),
        after=['dist\\TrainPlanningTools\\TrainPlanningTools-data\\timetable_sets.json'],
    ),
    Run(
        ['exchange', 'list'],
        [],
        'exchange list did not refuse while the file exchange is not set up',
        fails=2, says='set up the file exchange first',
    ),
    Run(
        ['change-summary', '--old', 'smoke\\cs\\old.xml', '--new', 'smoke\\cs\\new.xml', '--no-real-running',
         '--out', 'smoke', '--name', 'change_summary'],
        ['smoke\\change_summary.docx'],
        'exe did not summarise the changes between two timetables',
    ),
    Run(
        ['change-summary', '--old', 'smoke\\cs\\old.xml', '--new', 'smoke\\cs\\new.xml', '--no-real-running',
         '--passenger-only', '--simple', '--by-service-group', '--out', 'smoke', '--name', 'change_summary_simple'],
        ['smoke\\change_summary_simple.docx'],
        'exe did not make the simple change summary',
    ),
    Run(
        ['change-check', '--summary', 'smoke\\cc\\filled.docx', '--old', 'smoke\\cc\\in\\old.xml', '--new',
         'smoke\\cc\\in\\new.xml', '--before', '2026-09-07:2026-11-27', '--after', '2027-01-04:2027-03-26',
         '--days', 'SX', '--source', 'live', '--records', 'smoke\\cc\\records', '--out', 'smoke', '--name',
         'change_check'],
        ['smoke\\change_check.docx'],
        'exe did not check whether the changes worked',
    ),
    Run(
        ['crowding', '--xml', 'smoke\\crowd\\plan.xml', '--loadings', 'smoke\\crowd\\loads.xlsx', '--source', 'none',
         '--out', 'smoke', '--name', 'crowding'],
        ['smoke\\crowding.docx', 'smoke\\crowding.xlsx'],
        'exe did not check crowding and performance',
    ),
    Run(
        ['timetable-work', 'smoke\\work\\May 27.xml', 'smoke\\work\\May 26.xml', 'smoke\\work\\Dec 26.xml',
         '--weights', 'trains=1, diagrams=2', '--out', 'smoke', '--name', 'timetable_work'],
        ['smoke\\timetable_work.xlsx'],
        'exe did not measure the work of each timetable change',
    ),
    Run(
        ['timetable-work', 'smoke\\work\\May 26.xml', 'smoke\\work\\Dec 26.xml', 'smoke\\work\\Dec 26 proof 1.xml',
         '--rework', '--cut-off', '01/09/2026', '--out', 'smoke', '--name', 'timetable_rework'],
        ['smoke\\timetable_rework.xlsx'],
        'exe did not count the rework between proofs',
    ),
    Run(
        ['rsid-check', 'smoke\\rsids.csv', '--earlier', 'smoke\\rsids_before.csv', '--out', 'smoke', '--name',
         'rsid_check'],
        ['smoke\\rsid_check.xlsx'],
        'exe did not check the RSIDs',
    ),
    Run(
        ['rsid-check', 'smoke\\rsids.vpt', '--earlier', 'smoke\\rsids_before.csv', '--fill-in', '--out', 'smoke',
         '--name', 'rsid_fill'],
        ['smoke\\rsid_fill.xlsx', 'smoke\\rsids – RSIDs filled in.vpt'],
        'exe did not fill in the RSIDs on a copy of the VPT',
    ),
    Run(
        ['robustness', '--check', 'turnarounds', '--xml', 'smoke\\robust\\plan.xml', '--new', 'smoke\\robust\\new.xml',
         '--running', '2026-12-14:2026-12-18', '--records', 'smoke\\robust\\records', '--out', 'smoke', '--name',
         'robust_turns'],
        ['smoke\\robust_turns.docx', 'smoke\\robust_turns.xlsx'],
        'exe did not check tight turnarounds',
    ),
    Run(
        ['robustness', '--check', 'replay', '--xml', 'smoke\\robust\\plan.xml', '--running', '2026-12-14:2026-12-18',
         '--records', 'smoke\\robust\\records', '--out', 'smoke', '--name', 'robust_replay'],
        ['smoke\\robust_replay.docx', 'smoke\\robust_replay.xlsx'],
        'exe did not replay the delays',
    ),
    Run(
        ['crew-changes', '--old', 'smoke\\robust\\plan.xml', '--new', 'smoke\\robust\\new.xml', '--prints',
         'smoke\\crew-print.docx', '--out', 'smoke', '--name', 'crew_changes'],
        ['smoke\\crew_changes.xlsx'],
        'exe did not compare two timetables from the crew side',
    ),
    Run(
        ['crew-rules', '--prints', 'smoke\\crew-relief.docx', '--xml', 'smoke\\robust\\plan.xml'],
        ['dist\\TrainPlanningTools\\TrainPlanningTools-data\\crew_rules\\relief_points.csv'],
        'exe did not work out the relief points from a crew print',
        after=['dist\\TrainPlanningTools\\TrainPlanningTools-data\\crew_rules\\full_berth.csv'],
    ),
    Run(
        ['crew-reliefs', '--xml', 'smoke\\robust\\plan.xml', '--out', 'smoke', '--name', 'crew_reliefs'],
        ['smoke\\crew_reliefs.xlsx'],
        'exe did not list the crew reliefs',
        after=['dist\\TrainPlanningTools\\TrainPlanningTools-data\\crew_rules\\relief_points.csv'],
    ),
    Run(
        ['crew-cancellations', '--dates', '2026-12-14:2026-12-18', '--out', 'smoke', '--name', 'crew_cancels'],
        ['smoke\\crew_cancels.xlsx'],
        'exe did not list the crew cancellations',
    ),
    Run(
        ['timetable', '--tpr-check', 'smoke\\stations.xml', '--tpr-pdf', 'smoke\\stations_tpr.pdf',
         '--station-checks', '--out', 'smoke', '--name', 'tprstations'],
        ['smoke\\tprstations.xlsx'],
        "exe did not check turnarounds, platforms and train lengths against the TPRs",
    ),
    Run(
        ['late-running', '--records', 'smoke\\robust\\records', '--out', 'smoke', '--name', 'late_running'],
        ['smoke\\late_running.xlsx'],
        'exe did not save the late running report',
    ),
    Run(
        ['stretch-seats', '--xml', 'smoke\\crowd\\plan.xml', '--from', 'Brighton', '--to', 'HYWRDSH', '--between',
         '07:00-09:59', '--out', 'smoke', '--name', 'stretch_seats'],
        ['smoke\\stretch_seats.xlsx'],
        'exe did not save the seats on a stretch',
    ),
    Run(
        ['crew-check', '--xml', 'smoke\\robust\\new.xml', '--prints', 'smoke\\crew-relief.docx', '--out', 'smoke',
         '--name', 'crew_check'],
        ['smoke\\crew_check.xlsx'],
        'exe did not check the crew prints against the timetable',
    ),
    Run(
        ['map-coverage', '--xml', 'smoke\\crowd\\plan.xml', '--out', 'smoke', '--name', 'map_coverage'],
        [],
        'exe did not say that no track map has been added',
        fails=1, says='No track map has been added yet',
    ),
    Run(
        ['cwn-check', 'smoke\\cwncheck.xlsx', 'smoke\\cwnbuild.xml', '--vpt', 'smoke\\cwnbuild.vpt', '--out', 'smoke',
         '--name', 'cwn_check'],
        ['smoke\\cwn_check.xlsx'],
        'exe did not check a CWN against the Attune XML',
    ),
    Run(
        ['schedule-check', '--xml', 'smoke\\nrcheck.xml', '--schedule', 'smoke\\nrcheck.json.gz', '--date',
         '2027-05-19', '--out', 'smoke', '--name', 'schedule_check'],
        ['smoke\\schedule_check.xlsx'],
        "exe did not check the XML against Network Rail's timetable",
    ),
    Run(
        ['speed-restrictions', '--xml', 'smoke\\crowd\\plan.xml', '--restrictions', 'smoke\\slow\\tsr.json', '--out',
         'smoke', '--name', 'speed_restrictions'],
        ['smoke\\speed_restrictions.xlsx'],
        'exe did not list the trains passing speed restrictions',
    ),
    Run(
        ['signal-waits', '--xml', 'smoke\\crowd\\plan.xml', '--recordings', 'smoke\\waits\\td-recordings', '--out',
         'smoke', '--name', 'signal_waits'],
        ['smoke\\signal_waits.xlsx'],
        'exe did not save where trains wait at signals',
    ),
    Run(
        ['stationbook', '--xml', 'smoke\\swb_after.xml', '--earlier', 'smoke\\swb_before.xml', '--station', 'Alpha',
         '--book-operator', 'GTR', '--out', 'smoke', '--name', 'swb_changes'],
        ['smoke\\swb_changes.xlsx'],
        'exe did not mark what changed in a station working book',
    ),
)


def _key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path.strip('"')))


def order_runs(runs: Sequence[Run]) -> List[Run]:
    """Each run with the earlier runs it must wait for: the first run (it makes the app's data folder), every run
    whose files it reads, and one saving under the same name in the same folder (its file names would clash)."""
    out: List[Run] = []
    made: Dict[str, int] = {}
    named: Dict[Tuple[str, str], int] = {}
    for k, run in enumerate(runs):
        args = [_key(a) for a in run.args]
        needs = {0} if k else set()
        needs |= {made[a] for a in args + [_key(p) for p in run.after] if a in made}
        if "--name" in run.args and "--out" in run.args:
            spot = (_key(run.args[run.args.index("--out") + 1]), run.args[run.args.index("--name") + 1])
            if spot in named:
                needs.add(named[spot])
            named[spot] = k
        out.append(Run(run.args, run.outs, run.what, run.fails, run.says, run.count, sorted(needs), run.after))
        for path in run.outs:
            made[_key(path)] = k
        if run.count:
            made[_key(run.count[0])] = k
    return out


def make_inputs() -> None:
    """The smoke folder emptied and the inputs made in it (in the repository folder, where the runs find them)."""
    import shutil
    folder = os.path.join(ROOT, "smoke")
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    os.chdir(ROOT)
    tests = os.path.join(ROOT, "tests")         # the fixtures use the test modules' helpers
    if tests not in sys.path:
        sys.path.insert(0, tests)
    for code in FIXTURES:
        exec(compile(code, "<smoke input>", "exec"), {"__name__": "smoke_input"})    # our own text


def _count(folder: str, pattern: str, left_out: str) -> int:
    try:
        names = os.listdir(os.path.join(ROOT, folder))
    except OSError:
        return 0
    return sum(1 for n in names if fnmatch.fnmatch(n, pattern) and not (left_out and fnmatch.fnmatch(n, left_out)))


def check_run(cmd: Sequence[str], run: Run) -> str:
    """One run of the exe: '' when it did what it should, else what went wrong."""
    for path in run.outs:
        if os.path.exists(os.path.join(ROOT, path)):
            os.remove(os.path.join(ROOT, path))
    start = time.monotonic()
    named = _named(run.args)
    before = set(_files_named(*named)) if named else set()
    pipe = subprocess.PIPE if run.fails else subprocess.DEVNULL
    try:
        done = subprocess.run([*cmd, *run.args], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=pipe,
                              stderr=subprocess.STDOUT if run.fails else subprocess.DEVNULL, timeout=TIMEOUT,
                              check=False)
    except subprocess.TimeoutExpired:
        return f"timed out after {TIMEOUT // 60} minutes"
    took = time.monotonic() - start
    if run.fails:                                 # (a crash also exits 1: the words tell a refusal from it)
        said = (done.stdout or b"").decode("utf-8", "replace")
        if done.returncode == 0:
            return f"was accepted ({run.what})"
        if done.returncode != run.fails or run.says not in said:
            last = said.strip().splitlines()[-1:] or [""]
            return f"exited with {done.returncode}, not {run.fails} with its refusal: {last[0]} ({run.what})"
        made = [p for p in run.outs if os.path.exists(os.path.join(ROOT, p))]
        made += sorted(set(_files_named(*named)) - before) if named else []
        return f"refused but saved {', '.join(made)} ({run.what})" if made else ""
    if done.returncode != 0:
        return f"exited with {done.returncode} after {took:.1f} s ({run.what})"
    missing = [p for p in run.outs if not os.path.exists(os.path.join(ROOT, p))]
    if missing:
        return f"saved no {', '.join(missing)} ({run.what})"
    if run.count and _count(*run.count[:3]) != run.count[3]:
        return f"made {_count(*run.count[:3])} files in {run.count[0]}, not {run.count[3]} ({run.what})"
    return ""


def _named(args: Sequence[str]) -> Optional[Tuple[str, str]]:
    """(folder, name) a run's --out and --name give, or None without a --name."""
    got = {a: args[k + 1] for k, a in enumerate(args[:-1]) if a in ("--out", "--name")}
    return (got.get("--out", ""), got["--name"]) if "--name" in got else None


def _files_named(folder: str, name: str) -> List[str]:
    where = os.path.join(ROOT, folder)
    try:
        return [f for f in os.listdir(where) if f.startswith(name)]
    except OSError:
        return []


def run_all(cmd: Sequence[str], workers: int, runs_: Sequence[Run] = ()) -> List[str]:
    """Every run (of `runs_`, else RUNS), side by side where they do not depend on each other: the failures, as lines
    to print. `cmd` starts the app: the exe, or Python and TrainPlanningTools.py."""
    runs = order_runs(runs_ or RUNS)
    failed: List[str] = []
    done: Dict[int, bool] = {}
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        going: Dict[Future, int] = {}
        waiting = list(range(len(runs)))
        while waiting or going:
            for k in [k for k in waiting if all(n in done for n in runs[k].needs)]:
                waiting.remove(k)
                if all(done[n] for n in runs[k].needs):
                    going[pool.submit(check_run, cmd, runs[k])] = k
                else:
                    done[k] = False                        # (an earlier run it needs failed: not run)
                    failed.append(f"not run (an earlier run failed): {' '.join(runs[k].args)}")
            if not going:
                continue
            finished, _ = wait(list(going), return_when=FIRST_COMPLETED)
            for f in finished:
                k = going.pop(f)
                problem = f.result()
                with lock:
                    done[k] = not problem
                if problem:
                    failed.append(f"{problem}: {' '.join(runs[k].args)}")
    return failed


def check_console(cli: str) -> List[str]:
    """TrainPlanningTools-cli.exe: its output piped here, its exit code kept, and its options shown with none."""
    def run(*args: str, to_file: bool = False) -> Tuple[int, str]:
        if to_file:                                      # (as `> file 2>&1`: a file, not a pipe)
            path = os.path.join(ROOT, "smoke", "cli.txt")
            with open(path, "wb") as fh:
                code = subprocess.run([cli, *args], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=fh,
                                      stderr=subprocess.STDOUT, timeout=TIMEOUT, check=False).returncode
            with open(path, "rb") as fh:
                return code, fh.read().decode("cp1252", errors="replace")
        done = subprocess.run([cli, *args], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT,
                              check=False)
        text = (done.stdout + done.stderr).decode(sys.getfilesystemencoding() or "utf-8", errors="replace")
        return done.returncode, text
    failed = []
    code, out = run("--original", r"smoke\a.xlsx", "--updated", r"smoke\b.xlsx", "--acwn", "--highlight-only",
                    to_file=True)
    if code != 2 or "cannot be used together" not in out:
        failed.append(f"a wrong command sent to a file gave exit code {code} (not 2) or no error: {out}")
    code, out = run("--version", to_file=True)
    if code != 0 or not re.search(r"Train Planning Tools \d+\.\d+\.\d+", out):
        failed.append(f"--version sent to a file gave exit code {code}: {out}")
    code, out = run("--original", r"smoke\a.xlsx", "--updated", r"smoke\b.xlsx", "--acwn", "--highlight-only")
    if code != 2 or "cannot be used together" not in out:
        failed.append(f"a wrong command gave exit code {code} (not 2) or no error: {out}")
    code, out = run("berthing", "--blank", "--out", "smoke", "--name", "berth_blank_cli")
    if code != 0 or not os.path.exists(os.path.join(ROOT, "smoke", "berth_blank_cli.xlsx")) or "Saved:" not in out:
        failed.append(f"a blank chart: exit code {code}, output: {out}")
    # (delays between two stations, HSP, needs the web and a key, so only its checks are run: the same station twice
    # is refused; and running, its earlier name)
    for name in ("delays", "running"):
        code, out = run(name, "--from", "BTN", "--to", "BTN", "--times", "0700-1000", "--dates",
                        "2026-11-02:2026-11-06")
        if code != 2 or "two different stations" not in out:
            failed.append(f"{name} with the same station twice: exit code {code}, output: {out}")
    code, out = run("--version")
    if code != 0 or not re.search(r"Train Planning Tools \d+\.\d+\.\d+", out):
        failed.append(f"--version gave exit code {code}: {out}")
    code, out = run()
    if code != 0 or "--original" not in out:
        failed.append(f"with no options it did not show them (exit code {code}): {out}")
    return [f"TrainPlanningTools-cli.exe: {line}" for line in failed]


def check_samples(cli) -> List[str]:
    """`check-pc --samples-only` with the built exe: the sample files built into the app run through every tool and
    compared with their expected results (rstools/checkpc), the same set Help > Check this PC... runs on a work PC.
    Its data folder is a temporary one, never the owner's."""
    import tempfile
    data = tempfile.mkdtemp(prefix="tpt-smoke-samples-")
    try:
        env = dict(os.environ, APPDATA=data, LOCALAPPDATA=data, TPT_DATA_DIR=data)
        command = [cli] if isinstance(cli, str) else list(cli)
        done = subprocess.run([*command, "check-pc", "--samples-only"], cwd=data, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=TIMEOUT, check=False)
        text = (done.stdout + done.stderr).decode(sys.getfilesystemencoding() or "utf-8", errors="replace")
        if done.returncode != 0:
            return [f"check-pc --samples-only gave exit code {done.returncode} (after a change to what a tool "
                    f"writes, run packaging/make_samples.py): {text[-3000:]}"]
        return []
    finally:
        shutil.rmtree(data, ignore_errors=True)


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    workers = min(os.cpu_count() or 1, 8)
    if "--workers" in args:
        i = args.index("--workers")
        workers = max(1, int(args[i + 1]))
        del args[i:i + 2]
    if args == ["--source"]:
        return from_source(workers)
    if len(args) != 1:
        raise SystemExit(__doc__)
    folder = os.path.abspath(args[0])
    exe = os.path.join(folder, "TrainPlanningTools.exe")
    cli = os.path.join(folder, "TrainPlanningTools-cli.exe")
    if not os.path.isfile(exe) or not os.path.isfile(cli):
        raise SystemExit(f"Error: {folder} has no built app (TrainPlanningTools.exe and TrainPlanningTools-cli.exe).")
    start = time.monotonic()
    sys.path.insert(0, ROOT)
    make_inputs()
    made = time.monotonic()
    failed = run_all([exe], workers) + check_console(cli) + check_samples(cli)
    end = time.monotonic()
    print(f"Smoke tests: {len(FIXTURES)} inputs made in {made - start:.0f} s; {len(RUNS)} runs of the exe and the "
          f"console exe's checks in {end - made:.0f} s ({workers} at once).")
    for line in failed:
        print(f"Error: {line}")
    return 1 if failed else 0


def from_source(workers: int) -> int:
    """The same runs from the source (Python and TrainPlanningTools.py), so a fault the exe's smoke tests would find
    shows before a push. Its own data folder, never the owner's; selftest (it opens the window on this screen) and
    the console exe's own checks (the exe's launcher) are left to the build."""
    import tempfile
    data = tempfile.mkdtemp(prefix="tpt-smoke-data-")
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = data
    start = time.monotonic()
    sys.path.insert(0, ROOT)
    make_inputs()
    beside_exe = os.path.join("dist", "TrainPlanningTools", "TrainPlanningTools-data") + os.sep
    own = os.path.join(data, "TrainPlanningTools") + os.sep           # the data folder from source (rstools.branding)

    def here(path: str) -> str:
        return own + path[len(beside_exe):] if path.startswith(beside_exe) else path
    runs = [Run(r.args, [here(o) for o in r.outs], r.what, r.fails, r.says, r.count, after=[here(o) for o in r.after])
            for r in RUNS if r.args[:1] != ["selftest"]]
    failed = run_all([sys.executable, os.path.join(ROOT, "TrainPlanningTools.py")], workers, runs)
    failed += check_samples([sys.executable, os.path.join(ROOT, "TrainPlanningTools.py")])
    print(f"Smoke tests from source: {len(runs)} runs and the sample files in {time.monotonic() - start:.0f} s "
          f"({workers} at once).")
    for line in failed:
        print(f"Error: {line}")
    import shutil
    shutil.rmtree(data, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    from heavylock import run_held
    sys.exit(run_held("exe smoke tests", "SUITE", lambda: main(sys.argv[1:])))
