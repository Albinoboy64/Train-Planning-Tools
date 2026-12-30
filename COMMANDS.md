# Train Planning Tools – the command line

Every command and option. The README's [Command line](README.md#command-line-optional) says how to run them, their exit codes and which options go together. `TrainPlanningTools-cli COMMAND --help` lists a command's options too.

## Compare CWNs (no command name)

```
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx [--acwn] [--name NAME] [--out FOLDER]
               [--colour Yellow|RRGGBB] [--highlight-only] [--exclude PLATFORM,BERTHING] [--no-report] [--keep-links]
               [--exact-text] [--report-format xlsx|pdf|docx] [--only-changed] [--count-diagrams]
```

`--only-changed`: only the changed words marked, bold in a darker shade, in place of filling the cell. `--count-diagrams`: a change to a unit's diagram number is a change too (19 and 19A are the same diagram).

```
TrainPlanningTools-cli --previous EARLIER_COMPARISON.xlsx --updated NEWEST.xlsx --colour 92D050
```

```
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx --days MO,FO
```

Monday and Friday trains only.

```
TrainPlanningTools-cli --original-folder OLD_CWNS --updated NEW_CWNS [--out FOLDER]
```

Batch: every pair of CWNs in two folders.

```
TrainPlanningTools-cli --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx
```

Platform workings are compared like CWNs.

## reorder

```
TrainPlanningTools-cli reorder CWN.xlsx [--by-time] [--merge [--merge-diagrams] [--merge-berths [--merge-berth-diagrams]]] [--name NAME] [--out FOLDER]
```

Day variants in order.

## cwn-build

```
TrainPlanningTools-cli cwn-build PLAN.xml [--vpt PLAN.vpt] [--learn-from EARLIER_CWN.xlsx] [--days SX|SO|SU] [--week YYYY-MM-DD] [--title NAME] [--name NAME] [--out FOLDER]
```

A CWN made from the XML for one week, in TRENT's layout; the VPT gives reversals, attaching and detaching; an earlier CWN gives names, tabs, route lines, the AM column and the letters after diagram numbers.

## cwn-check

```
TrainPlanningTools-cli cwn-check CWN.xlsx PLAN.xml [--vpt PLAN.vpt] [--name NAME] [--out FOLDER]
```

A CWN checked against the Attune XML: the CWN is made again from the XML and the differences are listed by train and by location, on the days the XML has unit diagrams for. The AM column, the letters TRENT adds to diagram numbers and notes typed in TRENT are not compared; with the VPT, S, C and P are.

## cwn-periods

```
TrainPlanningTools-cli cwn-periods BASE_CWN.xlsx [LATER_CWN.xlsx ... | --xml PLAN.xml [--vpt PLAN.vpt]] [--all-changes [--vpts BASE.vpt LATER.vpt ...]] [--layout merged|separate] [--changes-only] [--whole-row] [--no-highlight] [--short-notes] [--no-diagrams] [--in-order] [--names NAME ...] [--name NAME] [--out FOLDER]
TrainPlanningTools-cli cwn-periods CWN.xlsx --xml PLAN.xml --layout own [--stp STP.xml] [--colour Yellow|RRGGBB] [--short-weeks] [--each-split] [--calendar] [--only-changed] [--name NAME] [--out FOLDER]
```

The CWNs of timetable periods together, or the XML's date-split parts laid onto the first week's CWN: each later period's changes, added trains and trains that no longer run, day by day; `--all-changes` also marks changes the CWN does not show.

`--layout own` splits one CWN by date: its own tabs, each one a date split changes with a copy for each part beside it, or a copy of the CWN for each part with `--each-split`; names kept in the app are used; short weeks and small splits left out unless `--short-weeks`; `--calendar` adds a Calendar tab of the parts; `--only-changed` marks only the changed words.

## cwn-split

```
TrainPlanningTools-cli cwn-split CWN.xlsx --xml PLAN.xml [STP.xml] [--colour Yellow|RRGGBB] [--name NAME] [--out FOLDER] [--short-weeks] [--each-split] [--calendar] [--only-changed]
```

The earlier name of `cwn-periods --layout own`. It still works for now.

## merge-check

```
TrainPlanningTools-cli merge-check PLAN.xml [--vpt PLAN.vpt] [--after AFTER.xml] [--any-days] [--operators SNGX,TLGN,Other] [--name NAME] [--out FOLDER]
```

Weekday versions of unit diagrams, trains and crew turns that could be one version, with how alike they are, the numbers that differ, which are depot to depot and the timetable period each runs in, a suggested renumbering and the steps for Attune, and the versions one thing apart; `--vpt` compares the trains in full from the same plan's VPT; `--after` checks the XML after the merges runs the same on every date.

## date-splits

```
TrainPlanningTools-cli date-splits PLAN.xml [STP.xml] [--show-staggers] [--operators SNGX,TLGN,Other] [--tabs trains,crew,stations,stock,calendar,groups] [--put-away] [--name NAME] [--out FOLDER]
```

A report of the date splits and what to check; staggered changes are shown in the part they belong to unless `--show-staggers`; `--tabs` adds tabs, none by default; `--put-away` also lists the crew turns that detach, berth, dispose of or immobilise a changed train.

## statspack

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx [--days MO,TO,WO] [--operators SNGX,TLGN]
               [--fleets 377/4,387/3] [--output totals_days|totals|days] [--name NAME] [--out FOLDER]
```

```
TrainPlanningTools-cli statspack --xml NEW.xml --trent NEW.docx --old-xml OLD.xml --old-trent OLD.docx
```

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --capacity-group 1W
               [--capacity-corridor NAME --corridor-direction forward|reverse|both]
               [--capacity-from STATION --capacity-to STATION] [--no-seating] [--no-standing]
               [--between 07:00-10:00 --at "London Victoria" --direction arriving] [--per-day]
               [--loadings "2026-27 P08 GTR Passenger Loading.xlsx" ...]
               [--consists passenger-consist-20261203.log.gz ...]
```

`--loadings`: adds GTR's counted loads, internal use only. `--consists`: adds the formations run, from the PTAC archive. Capacity reports.

```
TrainPlanningTools-cli statspack --old-pack OLD.xlsx --new-pack NEW.xlsx
               [--no-summary] [--changed-tabs-only] [--changed-rows-only] [--only-changed] [--flag-miles 10] [--format xlsx|pdf|docx]
```

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports washes,cets,depots,captive,fuel,allowances,prep [--possible every|over|off] [--wash-carry] [--depot-acts]
```

```
TrainPlanningTools-cli statspack --trent "TLGN_SX.docx;TLGN_SO.docx;TLGN_SU.docx" --unit-reports washes,depots,captive
               [--unit-period week|days|timetable] [--format xlsx|pdf|docx]
```

No XML needed.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports ran --consists passenger-consist-20261203.log.gz ...
```

Which unit worked each diagram, from the PTAC archive.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --mileage-period timetable|month|rail_period|custom
               [--month 2027-01] [--rail-period "2026-27 P10"] [--period-from 14/12/2026 --period-to 20/12/2026]
```

Mileage over a period.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --timetable-summary [--days MO,WO,SO,SU]
```

No TRENT print needed.

```
TrainPlanningTools-cli statspack --old-xml OLD.xml --xml NEW.xml --timetable-summary [--days WO]
```

What changed.

## timetable

```
TrainPlanningTools-cli timetable --gtr GTR.xlsx --nr NR.xlsx [--format xlsx|pdf|docx] [--name NAME] [--out FOLDER]
```

```
TrainPlanningTools-cli timetable --prints OLD.pdf [OLD2.docx ...] --vs NEW.pdf [NEW2.docx ...]
```

```
TrainPlanningTools-cli timetable --lists OLD.xlsx --vs NEW.xlsx
```

```
TrainPlanningTools-cli timetable --reference PRINT.pdf [PRINT2.pdf ...]|ATTUNE_LIST.xlsx --check TIMETABLE.xlsx
```

The reference is train prints or one Attune train list. `--base-prints` and `--base-list`, its names up to 5.0.47, still work for now and say so.

```
TrainPlanningTools-cli timetable --prints OLD.pdf --vs NEW.pdf --passenger-only
```

```
TrainPlanningTools-cli timetable --s4 OLD_S4.pdf [...] --vs-s4 NEW_S4.pdf [...]
```

Two sets of Section 4 PDFs.

```
TrainPlanningTools-cli timetable --tpr OLD_TPR.pdf [...] --vs-tpr NEW_TPR.pdf [...]
               [--highlight-pdfs]
```

Two sets of TPRs. `--highlight-pdfs`: also save the PDFs with the changes marked.

```
TrainPlanningTools-cli timetable --tpr-check PLAN.xml --tpr-pdf TPR.pdf [...]
               [--station-checks]
```

TPR headways and BPLAN running times. `--station-checks`: also turnarounds, platform re-occupation and train lengths, from the TPRs' station pages.

## section4

```
TrainPlanningTools-cli section4 --xml PLAN.xml [--pdf SECTION4.pdf ...] [--vpt OURS.vpt] [--other-vpt OTHER.vpt|F3.pdf ...]
               [--out FOLDER] [--name NAME] [--format xlsx|pdf|docx]
```

Section 4 check.

## stationbook

```
TrainPlanningTools-cli stationbook --xml PLAN.xml --station "London Kings Cross" [--book-operator TLGN|SNGX|GTR]
               [--platforms 10-15] [--sheets SX,SO,Su] [--label NAME] [--title-operator TITLE] [--timetable Dec26]
               [--services TEXT] [--merge OTHER_OPERATOR.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]
               [--cell-notes units trains] [--earlier EARLIER.xml [--colour COLOUR]]
```

`--cell-notes`: a hover note on each train: its unit diagrams and units, and the train each works next.

`--earlier`: what changed since an earlier timetable: the changed words in bold in a darker shade of `--colour` (Yellow unless given), and a *Changes* tab with every train changed, added or removed.

```
TrainPlanningTools-cli stationbook --xml PLAN.xml --station "Cambridge; London Bridge [10-15]"
```

A book each, on several cores.

## berthing

```
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--summary] [--no-notes] [--issue "Proof 2"]
               [--chart-operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--others OTHER.cif ...]
               [--name NAME] [--out FOLDER] [--maint]
               [--next-day attune|berths] [--split-dates [--mark-splits [--mark-all-splits]]] [--mark-activities]
               [--mark-rules [--rules TPR.pdf RULEBOOK.docx ...]] [--short-weeks] [--each-split]
               [--calendar]
               [--cell-notes units acts trains] [--only-changed]
               [--colour-key]
               [--depot-acts]
               [--rows full|capacity|shown]
```

Make a berthing chart; `--maint` shows MAINT units. `--next-day`: next-day workings checked against, or worked out from, the berths; a tab per date split, its changes filled in its colour; units missing STABLD, CET, wash, attach or detach filled. `--mark-rules`: units that break a berthing rule filled: the chart's own notes and capacities, and each TPR or rule book given. `--calendar`: with `--split-dates`: a Calendar tab after the cover, every date in its part's colour. `--cell-notes`: a hover note on each unit's cells: its units and next-day diagram, activities, trains in and out. `--only-changed`, with `--mark-splits`: only the changed words marked. `--colour-key`: a key beside each sheet to the colours used on it. `--depot-acts`: with `--mark-activities`: no CET or wash problem at the major depots. `--rows`: each berth's rows: as built, a row per 4 cars, or only those its units need.

```
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml ...] [NEXT_TT.xml ...] --period FIRST:LAST [--sheets whole|weekly|both]
```

A dated chart; also `--others`, `--summary`, `--mark-activities`, `--mark-rules`.

```
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] --next-list [--next-day berths|attune] [--split-dates] [--short-weeks] [--each-split] [--rules FILE ...]
               [--operators SNGX,TLGN,Other] [--cell-notes units acts trains]
```

The next-day diagram numbers list, with the berthing rules broken. `--operators`: only those operators' units. `--cell-notes`: a hover note on each row.

```
TrainPlanningTools-cli berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]
```

A blank chart to fill in.

```
TrainPlanningTools-cli berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts] [--summary] [--next-day attune|berths]
               [--cell-notes units acts trains] [--only-changed] [--colour-key]
```

Add a round of changes. `--cell-notes`: hover notes as above. `--only-changed`: only the changed words marked, bold in a darker shade, in place of filling the cell. `--colour-key`: a colour key beside each sheet.

```
TrainPlanningTools-cli berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB] [--summary] [--only-changed] [--colour-key]
```

Compare two charts. `--summary`, with any of these or `--blank`: a front page with each location's counts, as Excel formulas.

## workings-berthing

```
TrainPlanningTools-cli workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME] [--cell-notes units trains]
```

Berthing arrangements for platform workings; a hover note on each platform's line.

## other-trains

```
TrainPlanningTools-cli other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]
```

Add other operators' trains.

## associations

```
TrainPlanningTools-cli associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out FOLDER] [--name NAME]
```

Associations, RSIDs and split dwells against the tracker; the output is the next base.

## changes-sheet

```
TrainPlanningTools-cli changes-sheet --report CHANGES.pdf [--vpt PLAN.vpt] [--xml PLAN.xml [--operators Southern,Thameslink] [--operator-column]] [--trains LIST.xlsx] [--previous OLD.xml [OLD.vpt ...]] [--tracker TRACKER.xlsx] [--merge-hours] [--other TEXT] [--out FOLDER] [--name NAME]
```

A changes sheet, once the TOVR sheet, from Attune's changes report printed to PDF; the VPT of the same plan adds detail and checks every train in it has an entry; `--xml` finds each train's operator from its units and `--operators` keeps those operators' rows only; `--operator-column` adds an Operator column; `--previous` takes the plan Network Rail already have (Attune XML, VPT, train prints or CIF) and lists trains changed back to it; `--trains` checks a list of the trains meant to change (.xlsx, .xlsm, .csv, .txt or a .vpt of them) for a row on the sheet and, with `--xml` or `--vpt`, a place in Attune; `--tracker` adds the rows to a copy of an existing tracker, keeping all it has; `--merge-hours` puts trains with the same change at a standard interval on one row; `--other` puts your own words in every row's Other information.

## delays

```
TrainPlanningTools-cli delays PLAN.xml --trains "1F23, 2H" --dates 2026-11-02:2026-11-27 [--days SX] [--source both|hsp|live] [--late-daily] [--sections]
               [--dwells] [--every-run] [--platforms] [--compare FIRST:LAST] [--records FOLDER] [--operators SNGX,TLGN,Other] [--out FOLDER] [--name NAME]
TrainPlanningTools-cli delays --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 [--days SX] [--operators GX,SN] [--late-daily] [--sections]
               [--dwells] [--every-run] [--out FOLDER] [--name NAME]
```

Delays for chosen trains (headcodes, service groups or corridors) on past days: On Time, Time to 3 and 15, PPM and CaSL, minutes lost by section and delay reasons, from HSP and Live records; HSP needs the key in Settings > Accounts and keys; `--records` reads Live records from another folder. `--from`, `--to` and `--times` take every train between two stations from HSP alone, with no XML (`--operators` is then Darwin's codes). `--dwells` adds the time stood at each stop and `--every-run` each run's stops with their booked and actual times. `--platforms` (with an XML and Live records) adds how often each booked platform was used and the trains regularly at another.

## late-running

```
TrainPlanningTools-cli late-running [--dates FIRST:LAST] [--days SX] [--records FOLDER] [--out FOLDER] [--name NAME]
```

How late trains ran at each location and by hour, train, service group and day of the week, from the real times kept on this PC while Live trains was on: every day kept, or only those between two dates. The track map's *Reports > Late running report* saves the same for every day.

## running

```
TrainPlanningTools-cli running --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 [--days weekday|saturday|sunday]
               [--operators GX,SN] [--out FOLDER] [--name NAME]
```

The earlier name of `delays` between two stations, with `--dwells`. It still works for now; use `delays --from`.

## trains-at

```
TrainPlanningTools-cli trains-at PLAN.xml [PLAN_STP.xml OTHER.vpt ...] --places "Brighton; HHE" --dates FIRST[:LAST] [--days SX] [--show calls,stops,passes,ecs]
               [--operators SNGX,TLGN,Other] [--compare [NEW.xml ...]] [--compare-date DATE] [--real both|hsp|live] [--records FOLDER] [--out FOLDER] [--name NAME]
```

The trains at each location on a date or dates, a tab each; `--compare` / `--compare-date` pair them with another timetable or date; `--real` adds real dwells.

## map-coverage

```
TrainPlanningTools-cli map-coverage --xml PLAN.xml [--day Mon] [--out FOLDER] [--name NAME]
```

The track map's *Reports > Track map coverage report*: each location units stand at on the day, the page of the track maps added that shows it, and the platforms and roads it does not show.

## stretch-seats

```
TrainPlanningTools-cli stretch-seats --xml PLAN.xml [OTHER.xml ...] --from Brighton --to "Haywards Heath" [--day Mon] [--between 07:00-09:59] [--format xlsx|pdf|docx] [--out FOLDER] [--name NAME]
```

The track map's *Reports > Seats on a stretch...*: the trains, seats and standing room each hour each way between two locations, and each train. A location is its name in the XML, its TIPLOC or its CRS code; `--between` takes the trains passing the first location they reach in those times. Other operators' trains shown on the map are not counted.

## speed-restrictions

```
TrainPlanningTools-cli speed-restrictions --xml PLAN.xml [--restrictions FILE] [--out FOLDER] [--name NAME]
```

The track map's *Reports > Trains passing speed restrictions*: the trains of an Attune XML planned to pass each temporary speed restriction Live trains holds and in force within the timetable's dates, the restrictions each train passes, and those no train could be matched with and why. A restriction whose mileages are held is matched by them, otherwise by its two locations. The most a train would lose is given where the restriction's mileages and the line speed there are both held, and left blank otherwise. `--restrictions` reads another `tsr.json` kept by Live trains.

## signal-waits

```
TrainPlanningTools-cli signal-waits --xml PLAN.xml [--dates FIRST:LAST] [--days SX] [--recordings FOLDER] [--out FOLDER] [--name NAME]
```

The track map's *Reports > Where trains wait at signals*: the signals trains were held at a minute or more over the usual time, by hour, on the routes an Attune XML's trains run over, from the train describer recordings kept on this PC while Live trains was on. Berths with a station in them are left out, and the report says how much of the railway it covers and warns when it is made from fewer than 10 days. It takes a few seconds for each day kept. `--recordings` reads another Live trains folder's `td-recordings`.

## change-summary

```
TrainPlanningTools-cli change-summary --old OLD.xml [OLD_STP.xml ...] [OLD.vpt] --new NEW.xml [NEW_STP.xml ...] [NEW.vpt] [--old-tprs TPR.pdf ... --new-tprs TPR.pdf ...]
               [--old-s4 S4.pdf ... --new-s4 S4.pdf ...] [--loadings LOADINGS.xlsx ...] [--reasons-from SUMMARY.docx ...] [--no-real-running] [--operators SNGX,TLGN] [--passenger-only] [--major-only] [--service-groups 1A,2H] [--simple] [--by-service-group] [--put-away] [--out FOLDER] [--name NAME]
```

A Word document of the changes, grouped and followed through to the unit diagrams, with evidence and a Reason line per group; `--reasons-from` suggests earlier reasons; `--put-away` also lists the crew turns that detach, berth, dispose of or immobilise a changed train.

## change-check

```
TrainPlanningTools-cli change-check --summary SUMMARY.docx --old OLD.xml [OLD_STP.xml ...] --new NEW.xml [NEW_STP.xml ...] --before FIRST:LAST --after FIRST:LAST
               [--days SX] [--source both|hsp|live] [--records FOLDER] [--old-loadings LOADINGS.xlsx ... --new-loadings LOADINGS.xlsx ...] [--out FOLDER] [--name NAME]
```

Whether the changes a change summary gives reasons for worked: each reason's verdict, improved, worse, no clear change or not enough data yet, against similar unchanged trains before and after the change, from HSP and Live records; HSP needs the key in Settings > Accounts and keys.

## robustness

```
TrainPlanningTools-cli robustness --check turnarounds|connections|platforms|replay|crew --xml PLAN.xml [PLAN_STP.xml ...] [--new NEW.xml ...] [--days SX]
               [--source live|hsp|both] [--running FIRST:LAST] [--records FOLDER] [--operators SNGX,TLGN,Other] [--tpr TPR.pdf ...] [--out FOLDER] [--name NAME]
```

Where the plan is fragile, from real running: tight unit turnarounds, connections at the stations in the data folder's robustness_rules interchanges list, platform use against the plan, last rail period's first-cause delays replayed through the unit diagrams and crew reliefs, or the crew changeovers in the crew prints read under Settings > Crew rules that the arriving train most often misses; `--new` also shows how a new plan would cope; `--tpr` gives each station's minimum turnaround, else 4 minutes; platforms and replay take Live records only, and HSP is asked about the 100 tightest turnarounds or connections; the running is the last 28 days, or for the replay the last complete rail period, unless `--running` gives others; a Word report and a workbook.

## workings-check

```
TrainPlanningTools-cli workings-check WORKINGS.xlsx [--margin MINUTES] [--out FOLDER] [--name NAME]
```

## schedule-check

```
TrainPlanningTools-cli schedule-check --xml PLAN.xml [STP.xml ...] [--date 2027-06-16] [--stp] [--schedule SCHEDULE.json.gz] [--out FOLDER] [--name NAME]
```

An Attune XML against Network Rail's own timetable on one date: the trains only one of them has, and those with other times, routes, stops, platforms or headcodes. `--schedule` is the file Live trains keeps on this PC unless given, and `--date` the first Wednesday both cover. `--stp` compares the date with both sides' short-term changes, in place of the long-term timetables. Short-notice (VSTP) trains are not in the file, and a date before the file's own is refused.

## timetable-work

```
TrainPlanningTools-cli timetable-work OLD.xml NEW.xml [MORE.xml ...] [--prints CREW.docx ...] [--periods "NAME: FIRST-LAST; ..."] [--weights trains=1,diagrams=4,crew=3] [--rework] [--cut-off 01/09/2026 ...] [--operators SNGX,TLGN,Other] [--out FOLDER] [--name NAME]
```

The work of each timetable change. `--rework` also sets each proof of a timetable against the one before: XMLs with the same dates are its proofs, in the order they were exported. `--cut-off` counts the changes made after a date, from the last proof exported on or before it to the last proof.

## rsid-check

```
TrainPlanningTools-cli rsid-check PLAN.vpt|RSIDS.csv|RSIDS.xlsx [--earlier EARLIER.vpt] [--fill-in] [--out FOLDER] [--name NAME]
```

Every passenger train's RSID against the RSID rules. `--fill-in` also saves a copy of the VPT with every passenger train's RSID filled in: the earlier timetable's where the train is there, else a new one by its time band; only the RSID and business sector change.

## crowding

```
TrainPlanningTools-cli crowding --xml PLAN.xml [PLAN_STP.xml ...] --loadings LOADINGS.xlsx [LOADINGS.xlsx ...] [--days SX] [--source live|hsp|both|none]
               [--running FIRST:LAST] [--records FOLDER] [--operators SNGX,TLGN,Other] [--tpr TPR.pdf ...] [--out FOLDER] [--name NAME]
```

The worst trains for crowding, delays and runs with no arrival recorded, the reasons the evidence suggests and fixes checked against the plan and the rules confirmed in the data folder's crowding_rules lists; `--tpr` gives the fixes each place's headway and minimum turn-round from the TPRs, else 3 and 4 minutes, and the report lists the places that used them; a Word report and a workbook; HSP needs the key in Settings > Accounts and keys.

## crew-changes

```
TrainPlanningTools-cli crew-changes --old OLD.xml [OLD_STP.xml ...] --new NEW.xml [NEW_STP.xml ...] [--prints PRINT.docx ...] [--operators SNGX,TLGN] [--put-away] [--out FOLDER] [--name NAME]
```

The changes between two timetables from the crew side, as a workbook by depot: the turns each changed train touches, connections and breaks cut, sign-on and sign-off moved, trains sent where a depot's turns do not go or given a unit type they do not use; the turns are the crew prints read under Settings > Crew rules, or `--prints` for this run only. `--put-away` also lists the turns that detach, berth, dispose of or immobilise a changed train.

## crew-rules

```
TrainPlanningTools-cli crew-rules COMPENDIUM.docx [TAXI_TIMES.docx WALKING_TIMES.docx ...]
```

Read crew diagram compendiums into the crew rules lists on this PC; a compendium only in PDF gives its walking times; with no files, list what is kept.

```
TrainPlanningTools-cli crew-rules --prints PRINT.docx [PRINT.docx ...] [--xml PLAN.xml]
```

Work out the relief points list from TRENT crew prints, linked to the XML's locations.

## crew-reliefs

```
TrainPlanningTools-cli crew-reliefs --xml PLAN.xml [STP.xml ...] [--days SX] [--least 5] [--operators SNGX,TLGN] [--out FOLDER] [--name NAME]
```

Where units stand long enough for a crew change at the relief points, by station and hour, with the walk between platforms and to signing on: the compendium's walking times, else estimated from the map (15 minutes at most to signing on). Where there is no depot or walk, how the crew travels is read from the turns.

## crew-cancellations

```
TrainPlanningTools-cli crew-cancellations --dates FIRST:LAST [--days SX] [--out FOLDER] [--name NAME]
```

Trains cancelled for a crew reason in the running record kept while Live was on, traced to the crew prints' turns and depots, by turn, depot, day and hour.

## crew-check

```
TrainPlanningTools-cli crew-check --xml PLAN.xml --prints PRINT.docx [PRINT.docx ...] [--out FOLDER] [--name NAME]
```

A timetable's TRENT crew prints against its Attune XML, on the dates both cover: the trains no driver's turn works (empty ones on a tab of their own, and by route on lines mostly worked by other crews), and the trains in the prints that are not in the XML or are timed differently there. Trains without a turn need the drivers' prints.

## live-learn

```
TrainPlanningTools-cli live-learn --hours HOURS [--no-record]
```

Live trains' signalling: listen with the saved account, learning and recording.

```
TrainPlanningTools-cli live-learn --work-out [--recordings FOLDER] [--areas TB,XA] [--no-keep] [--out FOLDER] [--name NAME]
```

Work every bit out from the recordings; a CSV report.

## selftest

```
TrainPlanningTools-cli selftest ATTUNE_PRINT.pdf
```

Checks a built exe: PDF reader, built-in rules and layout, the window with every tool, a map scene and a helper process.

## check-pc

```
TrainPlanningTools-cli check-pc [--samples-only] [--no-office] [--xml PLAN.xml] [--vpt PLAN.vpt] [--trent VL29.docx] [--cwn A.xlsx B.xlsx] [--out FOLDER]
```

Help > Check this PC...: the built-in sample files through every tool against their expected results, the outputs opened in Excel and Word, start-up, save and network checked, in a report with no names or paths; `--samples-only` checks the samples alone, exit code 1 if any differ.

```
TrainPlanningTools-cli check-pc --compare FIRST.txt SECOND.txt
```

The outputs whose fingerprints differ between two reports; exit code 1 if any do.

## stp-macro

```
TrainPlanningTools-cli stp-macro [--out FOLDER] [--name NAME] [--check]
```

Stock Tools > Create the STP macro workbook; needs Excel.

## timetable-set

```
TrainPlanningTools-cli timetable-set save NAME [--xml ...] [--vpt ...] [--trent ...] [--crew-prints ...] [--cwn ...] [--section4 ...] [--stp-xml ...] [--compendiums ...] [--loadings ...] [--tracker ...] [--tpr ...] [--platform-workings ...] [--berthing-chart ...] [--changes-report ...] [--earlier SET] [--rename NEW] [--checks CHECK ...] ...
```

A period's files chosen once, its date split parts worked out once; `--checks`: the checks Check everything runs for it; `--help` lists every kind.

```
TrainPlanningTools-cli timetable-set list | show NAME | remove NAME | check NAME [--checks CHECK ...] [--out FOLDER]
```

Check: every chosen check the set's files allow, into a new folder with one checklist; CHECK is date-splits, merges, section4, associations, change-summary, crew-changes, rsids, next-day, berthing-rules, activities or tprs (`rsids` is off until it is named, here or for the set).

## exchange

```
TrainPlanningTools-cli exchange send FILE [FILE ...]
```

The file exchange set up in Settings > Accounts and keys: files encrypted on this PC and sent to your other PC through your private GitHub repository.

```
TrainPlanningTools-cli exchange get [--delete] [--out FOLDER]
```

The files your other PC sent, decrypted under their own names into From my other PC beside the outputs; `--delete` removes them from GitHub once fetched.

```
TrainPlanningTools-cli exchange list
```

How many files wait for this PC, and how many this PC sent that are not fetched yet.
