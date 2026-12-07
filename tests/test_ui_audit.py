"""The UI audit of 3.42.96 (UI-1 to UI-11, B1 to B14, C1 to C18): what the window shows and says. Synthetic only."""


def test_update_notes_show_only_whats_new_as_plain_text():
    """UI-6: the update window shows the version's own notes, without the release page's introduction or markdown."""
    from rstools.updater import whats_new
    body = ("Download **TrainPlanningTools.exe** below.\r\n\r\nSHA-256: `abc`\r\n\r\n## What's new in 9.9.9\r\n\r\n"
            "* **Faster** reading of *big* files\r\n* Fixed `Stop`\r\n")
    assert whats_new(body) == "\u2022 Faster reading of big files\n\u2022 Fixed Stop"
    assert whats_new("notes") == "notes"
    assert whats_new("") == ""


def test_file_names_read_as_words():
    """B9: Settings shows where a layout came from as words, not as a raw file name."""
    from rstools.naming import plain_file_name
    assert plain_file_name("SNGX_Berthing_Char_Traffic_Dec_26_Proof__2.xlsx") == \
        "SNGX Berthing Char Traffic Dec 26 Proof 2"
    assert plain_file_name(r"C:\Charts\TLGN chart.xlsx") == "TLGN chart"
    assert plain_file_name("edited in Settings") == "edited in Settings"
    assert plain_file_name("v1.2 notes") == "v1.2 notes"


def test_guide_bullets_start_with_a_bold_name():
    """C13: a bullet's short name before its colon is shown in bold; a long sentence with a colon is not."""
    from rstools.guide import BULLET, lead_in
    assert lead_in(BULLET + "Station: the station to make") == (BULLET + "Station:", " the station to make")
    long = BULLET + "Choose the file that the original timetable was exported to: then press Compare"
    assert lead_in(long) == ("", long)
    assert lead_in("Plain text: not a bullet") == ("", "Plain text: not a bullet")


def test_run_summaries_leave_out_zero_counts():
    """C15: a run summary lists only the counts that are not zero."""
    from rstools.naming import nonzero
    assert nonzero([(3, "new"), (0, "removed"), (1, lambda n: "change" + "s" * (n != 1))]) == "3 new, 1 change"
    assert nonzero([(0, "new")], "no changes") == "no changes"
    assert nonzero([(1200, "added")]) == "1,200 added"


def test_counts_in_messages_read_as_words(capsys, tmp_path):
    """Messages count in words ('1 train', '2 trains'), not '(s)'; the command line says which option is refused."""
    import TrainPlanningTools as cli
    import pytest
    with pytest.raises(SystemExit):
        cli.main(["stationbook", "--xml", str(tmp_path / "x.xml"), "--station", "Brighton; Lewes", "--name", "n"])
    err = capsys.readouterr().err
    assert "--name applies to one station only" in err
    with pytest.raises(SystemExit):
        cli.main(["stationbook", "--xml", str(tmp_path / "x.xml"), "--station", "Brighton; Lewes", "--name", "n",
                  "--platforms", "1"])
    assert "--name and --platforms apply to one station only" in capsys.readouterr().err


def _flat(layout):
    for name, opts in layout:
        yield name, opts
        yield from _flat(opts.get("children", []))
