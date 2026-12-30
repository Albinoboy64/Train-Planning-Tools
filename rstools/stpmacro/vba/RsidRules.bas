Attribute VB_Name = "RsidRules"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 6: check RSIDs, as the app's Timing Tools task Check every
' passenger train's RSID does (rstools/rsid.py; keep the two the same). Reads an Attune VPT export or an RSID list
' (CSV or Excel, with a Full RSID column) and checks every passenger train's RSID against GTR's RSID rules: one for
' each train, of its own brand, the portion code as the business sector says, used once a day (or by an
' association's portions 01 and 02, or a Q path and its base path), odd or even as the headcode, in its service
' group's range and starting and ending at its stations, the same on other days and in other date ranges, and the
' STP rules (a change keeps its LTP train's RSID, a train in place of a cancelled one takes its RSID, a new one its
' LTP twin's or an STP number). With an earlier timetable: RSIDs changed since, and new ones against the time
' bands. The ranges, service codes, service groups and stations are those the app wrote on the Data sheet. Saves a
' new workbook.
' Lists are put in order and walked (not Scripting.Dictionary: LibreOffice, where packaging/macro_check_fn6.py runs
' this, cannot change one's values).

Private Const R_ERROR As String = "Error"
Private Const R_CHECK As String = "Check"
Private Const NEAR As Long = 300                   ' comparable trains on other days leave within this (seconds)
Private Const EARLIER_NEAR As Long = 600
Private Const SUN As Long = 6

' the trains: set 0 the file checked, set 1 the earlier timetable's
Private tSet() As Long, tTrain() As String, tUid() As String, tDays() As Long, tFirst() As Date, tLast() As Date
Private tPlan() As String, tOrigin() As String, tDest() As String, tDep() As Long, tService() As String
Private tCat() As String, tQ() As Boolean, tNumber() As String, tPortion() As String, tFull() As String
Private tSector() As String, tHasSector() As Boolean, tBrand() As String, tRef() As String, nT As Long
Private tPos() As Long                             ' each train's place in the file's trains put in order
Private tArr() As Long, tPath() As String, tJoinKnown() As Boolean, tJoins() As Boolean
Private tOC() As String, tDC() As String           ' its origin and destination as CRS codes (rsid.Context.at)
Private mWas() As Long, mHow() As String           ' its match in the earlier timetable (rsid.match_earlier)
Private order() As Long, nOrder As Long            ' the file's trains, in order
Private cC() As Long, cO() As Long, nC As Long     ' each cancellation and the LTP train it cancels
Private cdAll() As Date, cdAt() As Long            ' and the dates it does: cdAll(cdAt(j) To cdAt(j + 1) - 1)
Private plText(255) As String, plCode(255) As String   ' places looked up already (PlaceHeld)
Private plc As Collection                          ' the places on the Data sheet (rsid_place)
Private gLo() As Long, gHi() As Long, gName() As String, gSt() As String, nG As Long   ' the service groups
Private uidOrder() As Long, uidAt() As Long        ' the trains by UID, and each train's place there
' the issues
Private iLevel() As String, iKind() As String, iTrain() As Long, iText() As String, nI As Long
' the ranges from the Data sheet
Private rLo() As Long, rHi() As Long, rBrands() As String, rDays() As String, rKind() As String, rName() As String
Private rFreq() As Long
Private nR As Long
Private rdFile As Integer, rdNear As String        ' the text file being read, and the copy of it on this PC (OpenText)
Private unknownBrands As Long
Private noDates(1) As String, nNoDates(1) As Long  ' the rows left out as a date could not be read: the first five and
Private noDays(1) As String, nNoDays(1) As Long    ' how many (0: the file checked, 1: the earlier timetable's); and those
                                                   ' with no day code that could be read

Public Sub CheckRsids()
    ' The front sheet's button: the VPT or RSID list named on it (row 11), checked and saved as a new workbook.
    Dim path As String, made As String
    If Busy("Check RSIDs") Then Exit Sub
    On Error GoTo Stopped
    path = ChosenFile(11, "your VPT or RSID list", "Check RSIDs")
    If path = "" Then Exit Sub
    Ready "Check RSIDs"
    made = RsidCheck(path, "", "")
    RunDone "Check RSIDs"
    Tell made, "Check RSIDs"
    Exit Sub
Stopped:                                             ' (never left with Excel's calculation off)
    Halted "Check RSIDs", Err.Description
End Sub

Public Function RsidCheck(path As String, earlier As String, outPath As String) As String
    ' Check the RSIDs of one VPT or RSID list (with an earlier timetable's, if named) and save the workbook as
    ' `outPath` (blank: beside it, '... (RSID check).xlsx'). Returns the summary and where it was saved, or what
    ' went wrong.
    Dim said As String, summary As String, saved As String, why As String, look As String, i As Long
    On Error GoTo Failed
    If earlier <> "" And LCase$(path) = LCase$(earlier) Then
        RsidCheck = "The timetable and the earlier timetable are the same file, so there is nothing to compare."
        Exit Function
    End If
    For i = 0 To 1
        noDates(i) = ""
        nNoDates(i) = 0
        noDays(i) = ""
        nNoDays(i) = 0
    Next i
    rdFile = 0
    rdNear = ""
    nT = 0
    nI = 0
    ReDim tSet(0 To 0)
    ReDim tTrain(0 To 0), tUid(0 To 0), tDays(0 To 0), tFirst(0 To 0), tLast(0 To 0), tPlan(0 To 0)
    ReDim tOrigin(0 To 0), tDest(0 To 0), tDep(0 To 0), tService(0 To 0), tCat(0 To 0), tQ(0 To 0)
    ReDim tNumber(0 To 0), tPortion(0 To 0), tFull(0 To 0), tSector(0 To 0), tHasSector(0 To 0), tBrand(0 To 0)
    ReDim tRef(0 To 0), tArr(0 To 0), tPath(0 To 0), tJoinKnown(0 To 0), tJoins(0 To 0)
    ReDim iLevel(0 To 0)
    ReDim iKind(0 To 0)
    ReDim iTrain(0 To 0)
    ReDim iText(0 To 0)
    Progress "reading the trains"
    said = ReadTrains(path, 0)
    If said = "" And nT = 0 Then said = "No trains were found in '" & FileNameOf(path) & "'." & _
                                        IIf(nNoDates(0) > 0, " " & Unread(0, True), "")
    If said = "" And earlier <> "" Then said = ReadTrains(earlier, 1)
    If said <> "" Then
        RsidCheck = said
        Exit Function
    End If
    Progress "checking the RSIDs"
    LoadRanges
    LoadGroups
    LoadPlaces
    GiveBrands
    CheckAll
    summary = SummaryText()
    look = ToLookAt()
    saved = outPath
    If saved = "" Then saved = NewPath(path, "RSID check")
    Progress "writing the workbook"
    WriteBook saved, path, earlier, summary, look
    RsidCheck = summary & vbLf & look & "Saved: " & saved
    Exit Function
Failed:
    why = Err.Description
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    CloseText
    RsidCheck = CouldNot("The RSIDs could not be checked", why)
End Function

Private Sub LeftOut(list() As String, count() As Long, ByVal setNo As Long, ByVal ref As String)
    ' One more row whose dates or day code could not be read: the first five are named.
    count(setNo) = count(setNo) + 1
    If count(setNo) <= 5 Then list(setNo) = list(setNo) & IIf(list(setNo) = "", "", ", ") & ref
End Sub

Private Function Unread(ByVal setNo As Long, ByVal dates As Boolean) As String
    ' What to say of the rows whose dates (or day codes) could not be read, '' when there are none
    ' (rstools.rsid.unread_words).
    Dim n As Long, refs As String
    If dates Then n = nNoDates(setNo) Else n = nNoDays(setNo)
    If n = 0 Then Exit Function
    If dates Then refs = noDates(setNo) Else refs = noDays(setNo)
    If n > 5 Then refs = refs & " and " & (n - 5) & " more"
    Unread = Counted(n, "train", "trains") & IIf(setNo = 1, " in the earlier timetable", "") & _
             IIf(n = 1, " has ", " have ") & IIf(dates, "dates", "a day code") & " the app cannot read (" & refs & _
             "), so " & IIf(n = 1, "it is ", "they are ") & _
             IIf(dates, "not checked", "not checked against other trains") & "."
End Function

Private Function ToLookAt() As String
    ' What needs looking at besides the issues, a line each: nothing checked, and the rows that could not be read.
    Dim t As Long, s As Long, any1 As Boolean
    For t = 1 To nT
        If Needs(t) Then any1 = True: Exit For
    Next t
    If Not any1 Then ToLookAt = "Nothing was checked: there is no GTR passenger train in the file." & vbLf
    For s = 0 To 1
        If nNoDates(s) > 0 Then ToLookAt = ToLookAt & Unread(s, True) & vbLf
        If nNoDays(s) > 0 Then ToLookAt = ToLookAt & Unread(s, False) & vbLf
    Next s
End Function

Public Function RsidsLastFindings() As String
    ' The last check's issues, a line each (level, issue, train, days, RSID, what, tab-separated): for
    ' packaging/macro_check_fn6.py, which compares them with the app's.
    Dim i As Long, t As Long, lines() As String
    If nI = 0 Then Exit Function
    ReDim lines(0 To nI)
    For i = 1 To nI
        t = iTrain(i)
        lines(i - 1) = iLevel(i) & vbTab & iKind(i) & vbTab & tTrain(t) & vbTab & DaysWords(tDays(t)) & vbTab & _
                       Code(t) & vbTab & iText(i)
    Next i
    RsidsLastFindings = Join(lines, vbLf)
End Function

Private Sub OpenText(ByVal path As String)
    ' A text file opened to be read (from a copy on this PC when it is on a shared drive): rdFile.
    rdNear = NearCopy(path)
    rdFile = FreeFile
    Open rdNear For Input As #rdFile
End Sub

Private Sub CloseText()
    ' The text file closed, however the reading ended.
    On Error Resume Next
    If rdFile > 0 Then Close #rdFile
    rdFile = 0
    If rdNear <> "" Then DropLocal rdNear
    rdNear = ""
    On Error GoTo 0
End Sub

' ------------------------------------------------------------------------------------------------ reading the files
Private Function ReadTrains(path As String, setNo As Long) As String
    Dim low As String
    low = LCase$(path)
    If Len(Dir$(path)) = 0 Then
        ReadTrains = NoFile(path)
    ElseIf Right$(low, 4) = ".vpt" Then
        ReadTrains = ReadVpt(path, setNo)
    ElseIf Right$(low, 4) = ".csv" Or Right$(low, 5) = ".xlsx" Or Right$(low, 5) = ".xlsm" Then
        ReadTrains = ReadList(path, setNo)
    Else
        ReadTrains = "'" & FileNameOf(path) & "' is not a VPT export or an RSID list (.vpt, .csv or .xlsx)."
    End If
End Function

Private Function Field(h As Variant, i As Long) As String
    If i <= UBound(h) Then Field = Trim$(CStr(h(i)))
End Function

Private Function ReadVpt(path As String, setNo As Long) As String
    ' Every train header (01 line) of an Attune VPT export, as rstools.rsid.read_vpt reads them.
    Dim f As Integer, line As String, h As Variant, n As Long, first As Date, last As Date, bits As Long, d As Long
    Dim days As Long, dep As Long, arr As Long, started As Boolean, joined As New Collection, t As Long, x As String
    Dim firstNew As Long, plan As String
    firstNew = nT + 1
    OpenText path
    f = rdFile
    Do While Not EOF(f)
        Line Input #f, line
        If Not started Then
            started = True
            If Left$(line, 25) <> "00,VoyagerPlanTrainExport" Then
                CloseText
                ReadVpt = "'" & FileNameOf(path) & "' is not an Attune Voyager plan train export (.vpt)."
                Exit Function
            End If
        ElseIf Left$(line, 3) = "01," Then
            h = Split(line, ",")
            If UBound(h) > 46 Then
                n = n + 1
                Tick n, 0
                If ParseDate(Field(h, 2), first) And ParseDate(Field(h, 12), last) Then
                    bits = CLng(Val(Field(h, 13)))
                    days = 0
                    For d = 0 To 6                   ' (the VPT's Sunday is 1, Monday 2... Saturday 64)
                        If bits And 2 ^ ((d + 1) Mod 7) Then days = days Or 2 ^ d
                    Next d
                    dep = -1
                    If Field(h, 20) <> "" And IsNumeric(Field(h, 20)) Then dep = CLng(Field(h, 20))
                    arr = -1
                    If Field(h, 22) <> "" And IsNumeric(Field(h, 22)) Then arr = CLng(Field(h, 22))
                    plan = Field(h, 3)
                    If Left$(UCase$(Field(h, 48)), 2) = "CA" Then plan = "C"      ' (cancelled)
                    AddTrain setNo, Field(h, 1), Field(h, 16), days, first, last, plan, _
                             IIf(Field(h, 19) <> "", Field(h, 19), Field(h, 8)), _
                             IIf(Field(h, 21) <> "", Field(h, 21), Field(h, 9)), dep, Field(h, 36), Field(h, 34), _
                             InStr(UCase$(Field(h, 43)), "Q") > 0, Field(h, 35), Field(h, 44), "", "", False, _
                             "train " & n, arr, True
                    tPath(nT) = CStr(h(6))
                Else
                    LeftOut noDates, nNoDates, setNo, "train " & n
                End If
            End If
        ElseIf Left$(line, 3) = "04," Then
            h = Array()                              ' (most of the file: split only where it can say -U or -D)
            If InStr(line, "-U") > 0 Or InStr(line, "-D") > 0 Then h = Split(line, ",")
            If UBound(h) > 25 Then
                If JoinsAt(CStr(h(20))) Then
                    On Error Resume Next             ' (a path twice: kept once)
                    joined.Add True, "k" & CStr(h(1))
                    On Error GoTo 0
                End If
            End If
        End If
    Loop
    CloseText
    For t = firstNew To nT                               ' (a train attaches or detaches where its path has -U or -D)
        x = ""
        On Error Resume Next
        x = CStr(joined.Item("k" & tPath(t)))
        On Error GoTo 0
        tJoins(t) = (x <> "")
    Next t
End Function

Private Function JoinsAt(activity As String) As Boolean
    ' An activity with -U or -D not followed by a letter, digit or underscore (rsid.read_vpt's -[UD]\b).
    Dim i As Long, nxt As String
    For i = 1 To Len(activity) - 1
        If Mid$(activity, i, 2) = "-U" Or Mid$(activity, i, 2) = "-D" Then
            nxt = Mid$(activity, i + 2, 1)
            If nxt = "" Then JoinsAt = True: Exit Function
            If Not (IsDigitAt(nxt, 1) Or nxt = "_" Or (UCase$(nxt) >= "A" And UCase$(nxt) <= "Z")) Then
                JoinsAt = True
                Exit Function
            End If
        End If
    Next i
End Function

Private Function CsvCells(line As String) As Variant
    ' One CSV line's cells, with quoted cells (commas and doubled quotes inside) as Python's csv module reads them.
    Dim out() As String, n As Long, i As Long, ch As String, cur As String, inQ As Boolean
    If InStr(line, """") = 0 Then
        CsvCells = Split(line, ",")
        Exit Function
    End If
    ReDim out(0 To 0)
    For i = 1 To Len(line)
        ch = Mid$(line, i, 1)
        If inQ Then
            If ch = """" Then
                If Mid$(line, i + 1, 1) = """" Then
                    cur = cur & """"
                    i = i + 1
                Else
                    inQ = False
                End If
            Else
                cur = cur & ch
            End If
        ElseIf ch = """" Then
            inQ = True
        ElseIf ch = "," Then
            If n + 1 > UBound(out) Then
                ReDim Preserve out(0 To 2 * n + 16)
            End If
            out(n) = cur
            n = n + 1
            cur = ""
        Else
            cur = cur & ch
        End If
    Next i
    out(n) = cur
    ReDim Preserve out(0 To n)
    CsvCells = out
End Function

Private Function ListCell(v As Variant) As String
    ' An Excel cell as the app reads the list's cells: a date dd/mm/yyyy, a time HH:MM, anything else as text.
    ' Excel gives a cell shown as a time as a plain number (a date as a date), so one between 0 and 1 is a time.
    If IsError(v) Or IsEmpty(v) Then Exit Function
    If VarType(v) = vbDouble Then
        If v > 0 And v < 1 Then
            ListCell = Right$("0" & Hour(CDate(v)), 2) & ":" & Right$("0" & Minute(CDate(v)), 2)
            Exit Function
        End If
    End If
    If VarType(v) = vbDate Then
        If CDbl(v) < 1 Then
            ListCell = Right$("0" & Hour(v), 2) & ":" & Right$("0" & Minute(v), 2)
        Else
            ListCell = DateText(CDate(v))
        End If
    Else
        ListCell = CStr(v)
    End If
End Function

Private Function SheetRow(v As Variant, r As Long) As Variant
    ' Row r of a sheet's values as text, in an array of its own.
    Dim out() As String, c As Long
    ReDim out(0 To UBound(v, 2) - 1)
    For c = 1 To UBound(v, 2)
        out(c - 1) = ListCell(v(r, c))
    Next c
    SheetRow = out
End Function

Private Function ReadList(path As String, setNo As Long) As String
    ' Every train row of an RSID list (CSV, or the first sheet of a workbook with a Headcode or Train ID heading),
    ' as rstools.rsid.read_list reads them.
    Dim rows() As Variant, nRows As Long, f As Integer, line As String, more As String, wb As Workbook
    Dim ws As Worksheet, v As Variant, r As Long, c As Long, found As Boolean, x As String
    Dim top As Long, last As Long
    ReDim rows(0 To 0)
    If LCase$(Right$(path, 4)) = ".csv" Then
        OpenText path
        f = rdFile
        Do While Not EOF(f)
            Line Input #f, line
            If nRows = 0 And Left$(line, 3) = Chr$(239) & Chr$(187) & Chr$(191) Then line = Mid$(line, 4)
            Do While (Len(line) - Len(Replace(line, """", ""))) Mod 2 = 1 And Not EOF(f)
                Line Input #f, more                  ' (a quoted cell with a line break in it)
                line = line & vbLf & more
            Loop
            If Len(line) > 0 Then                    ' (blank lines are left out, as Python's csv module does)
                If nRows > UBound(rows) Then
                    ReDim Preserve rows(0 To 2 * nRows)
                End If
                rows(nRows) = CsvCells(line)
                Tick nRows, 0
                nRows = nRows + 1
            End If
        Loop
        CloseText
    Else
        Application.ScreenUpdating = False
        Set wb = OpenInput(path, True)            ' (its own macros off)
        For Each ws In wb.Worksheets
            top = ws.UsedRange.Row
            last = LastTextRow(ws)
            c = ws.UsedRange.Columns.Count
            If last > 0 And (c > 1 Or ws.UsedRange.Rows.Count > 1) Then
                ReadGrid ws, last, ws.UsedRange.Column + c - 1, v
                For r = top To last
                    If Not found And r - top >= 20 Then Exit For
                    If Not found Then
                        For c = 1 To UBound(v, 2)
                            x = LCase$(Trim$(ListCell(v(r, c))))
                            If x = "headcode" Or x = "train id" Then found = True
                        Next c
                    End If
                    If found Then
                        If nRows > UBound(rows) Then
                            ReDim Preserve rows(0 To 2 * nRows)
                        End If
                        rows(nRows) = SheetRow(v, r)     ' (a new array each row: LibreOffice keeps a reference)
                        nRows = nRows + 1
                    End If
                Next r
            End If
            If found Then Exit For
        Next ws
        wb.Close False
        Application.ScreenUpdating = True
    End If
    If nRows = 0 Then
        ReadList = "No RSID list was found in '" & FileNameOf(path) & "'. Expected a heading row with Headcode, " & _
                   "Days, From, To and Full RSID columns."
        Exit Function
    End If
    ReadList = ListTrains(rows, nRows, path, setNo)
End Function

Private Function ListTrains(rows() As Variant, nRows As Long, path As String, setNo As Long) As String
    Dim roles As Variant, names As Variant, heads() As String, col(16) As Long, i As Long, j As Long, w As Long
    Dim week(6) As Long, haveWeek As Boolean, n As Long, row As Variant, train As String
    Dim first As Date, last As Date, days As Long, full As String, number As String, sector As String
    Dim status As String, stp As String, plan As String, portion As String, d As Long, x As String, used As String
    Dim weekNames As Variant, lack As String
    ' the roles in rstools.rsid.COLUMNS' order, each with its headings (lower case)
    roles = Array("full", "number", "sector", "train", "uid", "days", "first", "last", "origin", "dest", "dep", _
                  "arr", "service", "category", "chars", "status", "stp")
    names = Array(Array("full rsid", "rsid (full)", "retail service id"), Array("rsid headcode", "rsid"), _
                  Array("business sector", "portion", "red star"), Array("headcode", "train id", "train"), _
                  Array("tsdb uid", "uid", "train uid"), Array("days", "days run"), _
                  Array("from", "valid from", "start date"), Array("to", "valid to", "end date"), _
                  Array("origin"), Array("destination"), Array("work dep", "dep", "departure"), _
                  Array("work arr", "arr", "arrival"), Array("service", "service code"), Array("train category", "category"), _
                  Array("operating chars", "operating characteristics"), Array("bid/offer status", "status"), _
                  Array("stp indicator", "stp", "plan type"))
    row = rows(0)
    ReDim heads(0 To UBound(row))
    For i = 0 To UBound(row)
        heads(i) = LCase$(OneSpaced(CStr(row(i))))
    Next i
    used = "|"
    For j = 0 To 16
        col(j) = -1
        For w = 0 To UBound(names(j))
            For i = 0 To UBound(heads)
                If heads(i) = names(j)(w) And InStr(used, "|" & i & "|") = 0 Then
                    col(j) = i
                    used = used & i & "|"
                    Exit For
                End If
            Next i
            If col(j) >= 0 Then Exit For
        Next w
    Next j
    haveWeek = True
    weekNames = Split("monday tuesday wednesday thursday friday saturday sunday", " ")
    For d = 0 To 6
        week(d) = -1
        For i = 0 To UBound(heads)
            If heads(i) = weekNames(d) Then
                week(d) = i
                Exit For
            End If
        Next i
        If week(d) < 0 Then haveWeek = False
    Next d
    If col(3) < 0 Then lack = lack & " or Headcode"
    If col(6) < 0 Then lack = lack & " or From"
    If col(7) < 0 Then lack = lack & " or To"
    If col(5) < 0 And Not haveWeek Then lack = lack & " or Days"
    If col(0) < 0 And col(1) < 0 Then lack = lack & " or Full RSID"
    If lack <> "" Then
        ListTrains = "'" & FileNameOf(path) & "' has no " & Mid$(lack, 5) & " column, so its RSIDs could not " & _
                     "be checked. Export the RSID list with its Headcode, Days, From, To and Full RSID columns."
        Exit Function
    End If
    For n = 1 To nRows - 1
        row = rows(n)
        train = RowCell(row, col(3))
        If train = "" Then
        ElseIf Not (ParseDate(RowCell(row, col(6)), first) And ParseDate(RowCell(row, col(7)), last)) Then
            LeftOut noDates, nNoDates, setNo, "row " & (n + 1)
        Else
            days = 0
            If haveWeek Then
                For d = 0 To 6
                    x = LCase$(RowCell(row, week(d)))
                    If x = "y" Or x = "yes" Or x = "1" Or x = "true" Then days = days Or 2 ^ d
                Next d
            End If
            If days = 0 Then days = DaysOfCode(RowCell(row, col(5)))   ' (every day column can be 'n' on a MTWO train)
            If days = 0 Then LeftOut noDays, nNoDays, setNo, "row " & (n + 1)
            full = UCase$(Replace(RowCell(row, col(0)), " ", ""))
            number = RowCell(row, col(1))
            If FullShape(full) Then
                number = Mid$(full, 3, 4)
            ElseIf AllDigits(number) And Len(number) <= 4 Then
                number = Right$("0000" & number, 4)
            End If
            sector = RowCell(row, col(2))
            status = UCase$(RowCell(row, col(15)))
            stp = UCase$(Left$(RowCell(row, col(16)), 1))
            If Left$(status, 2) = "CA" Or stp = "C" Then
                plan = "C"
            ElseIf stp <> "" And InStr("LP", stp) = 0 Then
                plan = stp
            Else
                plan = "L"
            End If
            portion = ""
            If FullShape(full) Then
                If Mid$(full, 7, 2) = "01" Then portion = "1"
                If Mid$(full, 7, 2) = "02" Then portion = "2"
            ElseIf full = "" Then
                portion = sector
            End If
            x = " " & UCase$(Replace(RowCell(row, col(14)), vbTab, " ")) & " "
            AddTrain setNo, train, RowCell(row, col(4)), days, first, last, plan, RowCell(row, col(8)), _
                     RowCell(row, col(9)), TimeOf(RowCell(row, col(10))), RowCell(row, col(12)), _
                     UCase$(RowCell(row, col(13))), InStr(x, " Q ") > 0, number, portion, full, sector, _
                     col(2) >= 0, "row " & (n + 1), TimeOf(RowCell(row, col(11))), False
        End If
    Next n
End Function

Private Function OneSpaced(ByVal s As String) As String
    ' Runs of spaces, tabs and line breaks as one space, trimmed (Python's ' '.join(s.split())).
    s = Replace(Replace(Replace(s, vbCr, " "), vbLf, " "), vbTab, " ")
    Do While InStr(s, "  ") > 0
        s = Replace(s, "  ", " ")
    Loop
    OneSpaced = Trim$(s)
End Function

Private Function RowCell(row As Variant, i As Long) As String
    If i >= 0 Then
        If i <= UBound(row) Then RowCell = Trim$(CStr(row(i)))
    End If
End Function

Private Sub AddTrain(setNo As Long, train As String, uid As String, days As Long, first As Date, last As Date, _
                     plan As String, origin As String, dest As String, dep As Long, service As String, cat As String, _
                     q As Boolean, number As String, portion As String, full As String, sector As String, _
                     hasSector As Boolean, ref As String, arr As Long, joinKnown As Boolean)
    Dim m As Long
    nT = nT + 1
    If nT > UBound(tSet) Then
        m = 2 * nT
        ReDim Preserve tSet(0 To m)
        ReDim Preserve tTrain(0 To m)
        ReDim Preserve tUid(0 To m)
        ReDim Preserve tDays(0 To m)
        ReDim Preserve tFirst(0 To m)
        ReDim Preserve tLast(0 To m)
        ReDim Preserve tPlan(0 To m)
        ReDim Preserve tOrigin(0 To m)
        ReDim Preserve tDest(0 To m)
        ReDim Preserve tDep(0 To m)
        ReDim Preserve tService(0 To m)
        ReDim Preserve tCat(0 To m)
        ReDim Preserve tQ(0 To m)
        ReDim Preserve tNumber(0 To m)
        ReDim Preserve tPortion(0 To m)
        ReDim Preserve tFull(0 To m)
        ReDim Preserve tSector(0 To m)
        ReDim Preserve tHasSector(0 To m)
        ReDim Preserve tBrand(0 To m)
        ReDim Preserve tRef(0 To m)
        ReDim Preserve tArr(0 To m)
        ReDim Preserve tPath(0 To m)
        ReDim Preserve tJoinKnown(0 To m)
        ReDim Preserve tJoins(0 To m)
    End If
    tSet(nT) = setNo
    tTrain(nT) = train
    tUid(nT) = uid
    tDays(nT) = days
    tFirst(nT) = first
    tLast(nT) = last
    tPlan(nT) = plan
    tOrigin(nT) = origin
    tDest(nT) = dest
    tDep(nT) = dep
    tService(nT) = service
    tCat(nT) = cat
    tQ(nT) = q
    tNumber(nT) = number
    tPortion(nT) = portion
    tFull(nT) = full
    tSector(nT) = sector
    tHasSector(nT) = hasSector
    tBrand(nT) = ""
    tRef(nT) = ref
    tArr(nT) = arr
    tPath(nT) = ""
    tJoinKnown(nT) = joinKnown
    tJoins(nT) = False
End Sub

' ------------------------------------------------------------------------------------------------ small readers
Private Function AllDigits(s As String) As Boolean
    Dim i As Long
    If s = "" Then Exit Function
    For i = 1 To Len(s)
        If Not IsDigitAt(s, i) Then Exit Function
    Next i
    AllDigits = True
End Function

Private Function FullShape(s As String) As Boolean
    ' Two capital letters and six digits.
    If Len(s) <> 8 Then Exit Function
    If Mid$(s, 1, 1) < "A" Or Mid$(s, 1, 1) > "Z" Or Mid$(s, 2, 1) < "A" Or Mid$(s, 2, 1) > "Z" Then Exit Function
    FullShape = AllDigits(Mid$(s, 3))
End Function

Private Function ParseDate(ByVal s As String, d As Date) As Boolean
    ' yyyymmdd, dd/mm/yyyy, yyyy-mm-dd, dd/mm/yy, dd-mmm-yyyy, dd mmm yyyy or dd-mmm-yy, a midnight after it left out
    ' (rstools.rsid._date).
    Dim p As Variant, y As Long, m As Long, dd As Long, spaced As Boolean
    s = Trim$(s)
    On Error GoTo Nope
    m = InStr(s, "00:00")
    If m > 2 Then
        If (Mid$(s, m - 1, 1) = " " Or Mid$(s, m - 1, 1) = "T") And (Mid$(s, m) = "00:00" Or Mid$(s, m) = "00:00:00" _
           Or (Left$(Mid$(s, m), 9) = "00:00:00." And Replace(Mid$(s, m + 9), "0", "") = "")) Then
            s = Left$(s, m - 2)
        End If
        m = 0
    End If
    p = Split(Replace(OneSpaced(s), "-", " "), " ")
    If UBound(p) = 2 And InStr(s, "/") = 0 Then
        If Len(p(1)) = 3 And Not AllDigits(CStr(p(1))) Then       ' (the month in letters)
            m = InStr("jan feb mar apr may jun jul aug sep oct nov dec", LCase$(p(1)))
            spaced = (InStr(s, "-") = 0)
            If m = 0 Or Not AllDigits(CStr(p(0))) Or Not AllDigits(CStr(p(2))) Then Exit Function
            If Len(p(0)) > 2 Or Not (Len(p(2)) = 4 Or (Len(p(2)) = 2 And Not spaced)) Then Exit Function
            dd = CLng(p(0)): m = (m + 3) \ 4: y = CLng(p(2))
            If Len(p(2)) = 2 Then y = y + IIf(y < 69, 2000, 1900)
            If dd < 1 Or dd > 31 Then Exit Function
            d = DateSerial(y, m, dd)
            If Day(d) = dd Then ParseDate = True
            Exit Function
        End If
    End If
    If Len(s) = 8 And AllDigits(s) Then
        y = CLng(Left$(s, 4)): m = CLng(Mid$(s, 5, 2)): dd = CLng(Right$(s, 2))
    ElseIf InStr(s, "/") > 0 Then
        p = Split(s, "/")
        If UBound(p) <> 2 Then Exit Function
        If Not AllDigits(CStr(p(0))) Or Not AllDigits(CStr(p(1))) Or Not AllDigits(CStr(p(2))) Then Exit Function
        If Len(p(0)) > 2 Or Len(p(1)) > 2 Then Exit Function
        dd = CLng(p(0)): m = CLng(p(1)): y = CLng(p(2))
        If Len(p(2)) = 2 Then
            y = y + IIf(y < 69, 2000, 1900)
        ElseIf Len(p(2)) <> 4 Then
            Exit Function
        End If
    ElseIf InStr(s, "-") > 0 Then
        p = Split(s, "-")
        If UBound(p) <> 2 Then Exit Function
        If Not AllDigits(CStr(p(0))) Or Not AllDigits(CStr(p(1))) Or Not AllDigits(CStr(p(2))) Then Exit Function
        If Len(p(0)) <> 4 Or Len(p(1)) > 2 Or Len(p(2)) > 2 Then Exit Function
        y = CLng(p(0)): m = CLng(p(1)): dd = CLng(p(2))
    Else
        Exit Function
    End If
    If m < 1 Or m > 12 Or dd < 1 Or dd > 31 Then Exit Function
    d = DateSerial(y, m, dd)
    If Day(d) <> dd Then Exit Function
    ParseDate = True
    Exit Function
Nope:
    ParseDate = False
End Function

Private Function TimeOf(ByVal s As String) As Long
    ' Seconds after midnight of '06:00', '0600', '06:00:30' or '0600H' (a half minute); -1 when not a time.
    Dim half As Long, p As Variant, h As String, m As String, sec As String
    TimeOf = -1
    s = Trim$(s)
    If s = "" Then Exit Function
    If s = "0" Then s = "00:00"                      ' (midnight in a cell Excel keeps as a time)
    If UCase$(Right$(s, 1)) = "H" Or Right$(s, 1) = ChrW(189) Then
        half = 30
        s = Left$(s, Len(s) - 1)
    End If
    If InStr(s, ":") > 0 Then
        p = Split(s, ":")
        If UBound(p) > 2 Then Exit Function
        h = p(0): m = p(1)
        If UBound(p) = 2 Then sec = p(2)
        If UBound(p) = 1 And Len(m) = 4 Then sec = Right$(m, 2): m = Left$(m, 2)
    ElseIf Len(s) = 3 Or Len(s) = 4 Then
        h = Left$(s, Len(s) - 2): m = Right$(s, 2)
    ElseIf Len(s) = 5 Or Len(s) = 6 Then
        h = Left$(s, Len(s) - 4): m = Mid$(s, Len(s) - 3, 2): sec = Right$(s, 2)
    Else
        Exit Function
    End If
    If Not AllDigits(h) Or Len(h) > 2 Or Not AllDigits(m) Or Len(m) <> 2 Then Exit Function
    If sec <> "" Then
        If Not AllDigits(sec) Or Len(sec) <> 2 Then Exit Function
    End If
    TimeOf = CLng(h) * 3600 + CLng(m) * 60 + Val(sec) + half
End Function

Private Function DaysOfCode(ByVal code As String) As Long
    ' A days-run code (SX, SO, Su, FSX, MSX, MO, TWThO...) as a day mask, bit 0 Monday (rstools.days.days_of_code).
    Dim suffix As String, body As String, i As Long, two As String, one As String, days As Long
    code = Trim$(code)
    If code = "" Then Exit Function
    If LCase$(code) = "su" Or LCase$(code) = "suo" Then
        DaysOfCode = 2 ^ SUN
        Exit Function
    End If
    body = code
    If Len(code) > 1 And InStr("OXox", Right$(code, 1)) > 0 Then
        suffix = UCase$(Right$(code, 1))
        body = Left$(code, Len(code) - 1)
    End If
    i = 1
    Do While i <= Len(body)
        two = LCase$(Mid$(body, i, 2))
        one = LCase$(Mid$(body, i, 1))
        If two = "su" Then
            days = days Or 2 ^ 6: i = i + 2
        ElseIf two = "sa" Then
            days = days Or 2 ^ 5: i = i + 2
        ElseIf two = "th" Then
            days = days Or 2 ^ 3: i = i + 2
        ElseIf two = "tu" Then
            days = days Or 2 ^ 1: i = i + 2
        ElseIf one = "m" Then
            days = days Or 2 ^ 0: i = i + 1
        ElseIf one = "t" Then
            days = days Or 2 ^ 1: i = i + 1
        ElseIf one = "w" Then
            days = days Or 2 ^ 2: i = i + 1
        ElseIf one = "f" Then
            days = days Or 2 ^ 4: i = i + 1
        ElseIf one = "s" Then
            days = days Or 2 ^ 5: i = i + 1
        Else
            Exit Function                            ' (not a days code: no days)
        End If
    Loop
    If days = 0 Then Exit Function
    If suffix = "X" Then days = 63 And Not days
    DaysOfCode = days
End Function

Private Function DayCount(days As Long) As Long
    Dim d As Long
    For d = 0 To 6
        If days And 2 ^ d Then DayCount = DayCount + 1
    Next d
End Function

Private Function Letters(days As Long) As String
    Dim d As Long, l As Variant
    l = Array("M", "T", "W", "Th", "F", "S", "Su")
    For d = 0 To 6
        If days And 2 ^ d Then Letters = Letters & l(d)
    Next d
End Function

Private Function DaysWords(days As Long) As String
    ' The days as planners write them: SX, SO, Su, FSX, MSX, MO, SuX, Daily (rstools.rsid.days_words).
    Dim rest As Long
    If days = 0 Then
        DaysWords = "no days"
    ElseIf days = 127 Then
        DaysWords = "Daily"
    ElseIf days = 2 ^ SUN Then
        DaysWords = "Su"
    ElseIf days = 63 Then
        DaysWords = "SuX"
    ElseIf days And 2 ^ SUN Then
        DaysWords = Letters(days) & "O"
    Else
        rest = 63 And Not days
        If DayCount(days) <= DayCount(rest) Then DaysWords = Letters(days) & "O" Else DaysWords = Letters(rest) & "X"
    End If
End Function

Private Function Thousands(ByVal n As Long) As String
    ' 4419 as '4,419' (Format's separator follows the PC's settings).
    Dim s As String, out As String
    s = CStr(n)
    Do While Len(s) > 3
        out = "," & Right$(s, 3) & out
        s = Left$(s, Len(s) - 3)
    Loop
    Thousands = s & out
End Function

Private Function Counted(n As Long, one As String, many As String) As String
    If n = 1 Then Counted = "1 " & one Else Counted = Thousands(n) & " " & many
End Function

' ------------------------------------------------------------------------------------------------ brands and ranges
Private Function BrandName(b As String) As String
    Select Case b
        Case "SN": BrandName = "Southern"
        Case "GX": BrandName = "Gatwick Express"
        Case "TL": BrandName = "Thameslink"
        Case "GN": BrandName = "Great Northern"
    End Select
End Function

Private Function Known(b As String) As Boolean
    Known = (b = "" Or BrandName(b) <> "")
End Function

Private Sub LoadRanges()
    Dim rows As Variant, i As Long
    rows = DataRows("rsid_range")
    nR = UBound(rows) + 1
    If nR = 0 Then Exit Sub
    ReDim rLo(0 To nR - 1), rHi(0 To nR - 1), rBrands(0 To nR - 1), rDays(0 To nR - 1), rKind(0 To nR - 1)
    ReDim rName(0 To nR - 1), rFreq(0 To nR - 1)
    For i = 0 To nR - 1
        rLo(i) = CLng(rows(i)(0))
        rHi(i) = CLng(rows(i)(1))
        rBrands(i) = "/" & rows(i)(2) & "/"
        rDays(i) = rows(i)(3)
        rKind(i) = rows(i)(4)
        rName(i) = rows(i)(5)
    Next i
    rows = DataRows("rsid_freq")                     ' (each range's time-band table, in the same order)
    For i = 0 To UBound(rows)
        If i < nR Then rFreq(i) = CLng(rows(i)(1))
    Next i
End Sub

Private Function RangeOf(n As Long, brand As String) As Long
    ' The first range holding n for the brand (any brand's when not known); -1 when none.
    Dim i As Long
    RangeOf = -1
    For i = 0 To nR - 1
        If rLo(i) <= n And n <= rHi(i) Then
            If brand = "" Or InStr(rBrands(i), "/" & brand & "/") > 0 Then
                RangeOf = i
                Exit Function
            End If
        End If
    Next i
End Function

Private Function Lookup(c As Collection, k As String) As String
    On Error GoTo Nope
    Lookup = CStr(c.Item("k" & k))
    Exit Function
Nope:
    Lookup = ""
End Function

Private Sub GiveBrands()
    ' Each train's brand from its service code (the app's list, on the Data sheet), else from the codes sharing its
    ' first four digits, else from the list's own full RSID (rstools.rsid._brands).
    Dim codes As New Collection, fours As New Collection, x As Variant, i As Long, op As String
    On Error Resume Next                             ' (a key twice: the first kept)
    For Each x In DataRows("rsid_service")
        codes.Add CStr(x(1)), "k" & CStr(x(0))
    Next x
    For Each x In DataRows("rsid_four")
        fours.Add CStr(x(1)), "k" & CStr(x(0))
    Next x
    On Error GoTo 0
    unknownBrands = 0
    For i = 1 To nT
        op = ""
        If tService(i) <> "" Then op = Lookup(codes, tService(i))
        If op = "" And Len(tService(i)) >= 4 Then op = Lookup(fours, Left$(tService(i), 4))
        If op = "" And BrandName(Left$(tFull(i), 2)) <> "" Then op = Left$(tFull(i), 2)
        tBrand(i) = op
        If op = "" And tSet(i) = 0 Then unknownBrands = unknownBrands + 1
    Next i
End Sub

' ------------------------------------------------------------------------------------------------ order
Private Function Cmp(a As String, b As String) As Long
    Cmp = StrComp(a, b, vbBinaryCompare)
End Function

Private Function OrderCmp(a As Long, b As Long) As Long
    ' (headcode, first date, train, place in the file): rstools.rsid._ordered.
    OrderCmp = Cmp(Left$(tTrain(a), 4), Left$(tTrain(b), 4))
    If OrderCmp <> 0 Then Exit Function
    If tFirst(a) < tFirst(b) Then OrderCmp = -1: Exit Function
    If tFirst(a) > tFirst(b) Then OrderCmp = 1: Exit Function
    OrderCmp = Cmp(tTrain(a), tTrain(b))
    If OrderCmp = 0 Then OrderCmp = Cmp(tRef(a), tRef(b))
End Function

Private Function KeyCmp(mode As Long, a As Long, b As Long) As Long
    ' 1: in order; 2: by brand and number, then in order; 3: by brand, headcode, origin and destination, then in
    ' order; 4: by UID; 5: issues by their train's place, errors first, then the issue; 6: by origin and
    ' destination codes, then the file's order.
    Select Case mode
        Case 2
            KeyCmp = Cmp(tBrand(a), tBrand(b))
            If KeyCmp = 0 Then KeyCmp = Cmp(tNumber(a), tNumber(b))
        Case 3
            KeyCmp = Cmp(tBrand(a), tBrand(b))
            If KeyCmp = 0 Then KeyCmp = Cmp(Left$(tTrain(a), 4), Left$(tTrain(b), 4))
            If KeyCmp = 0 Then KeyCmp = Cmp(tOrigin(a), tOrigin(b))
            If KeyCmp = 0 Then KeyCmp = Cmp(tDest(a), tDest(b))
        Case 4
            KeyCmp = Cmp(tUid(a), tUid(b))
            Exit Function
        Case 6
            KeyCmp = Cmp(tOC(a) & "|" & tDC(a), tOC(b) & "|" & tDC(b))
            If KeyCmp = 0 Then KeyCmp = Sgn(a - b)
            Exit Function
        Case 5
            KeyCmp = Sgn(tPos(iTrain(a)) - tPos(iTrain(b)))
            If KeyCmp = 0 Then KeyCmp = Sgn(IIf(iLevel(a) = R_ERROR, 0, 1) - IIf(iLevel(b) = R_ERROR, 0, 1))
            If KeyCmp = 0 Then KeyCmp = Cmp(iKind(a), iKind(b))
            Exit Function
    End Select
    If KeyCmp = 0 Then KeyCmp = OrderCmp(a, b)
End Function

Private Sub SortBy(mode As Long, idx() As Long, n As Long)
    ' idx(1 To n) put in order by KeyCmp, keeping equals in their order (a merge sort).
    Dim tmp() As Long, width As Long, lo As Long, mid_ As Long, hi As Long, i As Long, j As Long, k As Long
    If n < 2 Then Exit Sub
    ReDim tmp(1 To n)
    width = 1
    Do While width < n
        lo = 1
        Do While lo <= n
            mid_ = lo + width - 1
            If mid_ > n Then mid_ = n
            hi = lo + 2 * width - 1
            If hi > n Then hi = n
            i = lo: j = mid_ + 1: k = lo
            Do While i <= mid_ And j <= hi
                If KeyCmp(mode, idx(j), idx(i)) < 0 Then
                    tmp(k) = idx(j): j = j + 1
                Else
                    tmp(k) = idx(i): i = i + 1
                End If
                k = k + 1
            Loop
            Do While i <= mid_
                tmp(k) = idx(i): i = i + 1: k = k + 1
            Loop
            Do While j <= hi
                tmp(k) = idx(j): j = j + 1: k = k + 1
            Loop
            lo = lo + 2 * width
        Loop
        For i = 1 To n
            idx(i) = tmp(i)
        Next i
        width = width * 2
    Loop
End Sub

' ------------------------------------------------------------------------------------------------ which trains run
Private Function Ltp(t As Long) As Boolean
    Ltp = (tPlan(t) = "L" Or tPlan(t) = "D" Or tPlan(t) = "")
End Function

Private Function Wd(d As Date) As Long
    ' The day of the week, 0 Monday (the date's serial number: 1 January 1900 was a Monday).
    Wd = (CLng(d) + 5) Mod 7
End Function

Private Function RunsOn(t As Long, d As Date) As Boolean
    If d < tFirst(t) Or d > tLast(t) Then Exit Function
    RunsOn = (tDays(t) And 2 ^ Wd(d)) <> 0
End Function

Private Function OnDay(t As Long, d As Date) As Boolean
    ' Whether train t runs on d: an STP record of its UID (a new train, overlay or cancellation) takes the LTP
    ' record's place on its dates.
    Dim i As Long, o As Long
    If tPlan(t) = "C" Or Not RunsOn(t, d) Then Exit Function
    If Ltp(t) And tUid(t) <> "" Then
        For i = uidAt(t) - 1 To 1 Step -1
            o = uidOrder(i)
            If tUid(o) <> tUid(t) Then Exit For
            If Not Ltp(o) And RunsOn(o, d) Then Exit Function
        Next i
        For i = uidAt(t) + 1 To UBound(uidOrder)
            o = uidOrder(i)
            If tUid(o) <> tUid(t) Then Exit For
            If Not Ltp(o) And RunsOn(o, d) Then Exit Function
        Next i
    End If
    OnDay = True
End Function

Private Function DayName3(d As Date) As String
    DayName3 = Choose(Wd(d) + 1, "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
End Function

Private Function FirstDates(dates() As Date, n As Long) As String
    ' 'Mon 14/12/2026, Tue 15/12/2026 and 20 more dates'.
    Dim i As Long
    For i = 1 To IIf(n < 2, n, 2)
        FirstDates = FirstDates & IIf(i > 1, ", ", "") & DayName3(dates(i)) & " " & DateText(dates(i))
    Next i
    If n > 2 Then FirstDates = FirstDates & " and " & Counted(n - 2, "more date", "more dates")
End Function

' ------------------------------------------------------------------------------------------------ the checks
Private Sub AddIssue(level As String, kind As String, t As Long, text As String)
    nI = nI + 1
    If nI > UBound(iLevel) Then
        ReDim Preserve iLevel(0 To 2 * nI)
        ReDim Preserve iKind(0 To 2 * nI)
        ReDim Preserve iTrain(0 To 2 * nI)
        ReDim Preserve iText(0 To 2 * nI)
    End If
    iLevel(nI) = level
    iKind(nI) = kind
    iTrain(nI) = t
    iText(nI) = text
End Sub

Private Function Passenger(t As Long) As Boolean
    ' A category starting O or X, or with none a headcode of class 1, 2 or 9.
    If tCat(t) <> "" Then
        Passenger = (Left$(tCat(t), 1) = "O" Or Left$(tCat(t), 1) = "X")
    Else
        Passenger = (InStr("129", Left$(tTrain(t), 1)) > 0 And Left$(tTrain(t), 1) <> "")
    End If
End Function

Private Function Needs(t As Long) As Boolean
    ' A train of the file checked that needs an RSID.
    Needs = (tSet(t) = 0 And tPlan(t) <> "C" And Passenger(t) And Known(tBrand(t)))
End Function

Private Function PortionCode(p As String) As String
    Select Case p
        Case "": PortionCode = "00"
        Case "1": PortionCode = "01"
        Case "2": PortionCode = "02"
        Case Else: PortionCode = "??"
    End Select
End Function

Private Function Code(t As Long) As String
    ' The full RSID as written: the list's own, else the brand, number and portion code.
    If tFull(t) <> "" Then
        Code = tFull(t)
    ElseIf tNumber(t) <> "" Then
        Code = IIf(tBrand(t) = "", "??", tBrand(t)) & tNumber(t) & PortionCode(tPortion(t))
    End If
End Function

Private Function ValidFull(s As String) As Boolean
    ' Two capital letters, four digits and 00, 01 or 02.
    ValidFull = FullShape(s)
    If ValidFull Then ValidFull = (Mid$(s, 7, 1) = "0" And InStr("012", Mid$(s, 8, 1)) > 0)
End Function

Private Sub CheckAll()
    Dim n As Long, i As Long, t As Long, valid() As Long, nV As Long, was As Long, text As String, before As Boolean
    Dim issues() As Long, sortedLevel() As String, sortedKind() As String, sortedTrain() As Long
    Dim sortedText() As String
    ' each train's place in the file's trains put in order, and the UIDs
    ReDim order(1 To nT)
    For t = 1 To nT
        If tSet(t) = 0 Then
            n = n + 1
            order(n) = t
        End If
    Next t
    SortBy 1, order, n
    nOrder = n
    ReDim tOC(0 To nT), tDC(0 To nT)
    For t = 1 To nT
        tOC(t) = PlaceHeld(tOrigin(t))
        tDC(t) = PlaceHeld(tDest(t))
    Next t
    ReDim tPos(0 To nT)
    For i = 1 To n
        tPos(order(i)) = i
    Next i
    ReDim uidOrder(1 To n), uidAt(0 To nT)
    For i = 1 To n
        uidOrder(i) = order(i)
    Next i
    SortBy 4, uidOrder, n
    For i = 1 To n
        uidAt(uidOrder(i)) = i
    Next i
    MatchEarlier
    FindCancelled
    before = HasEarlier()
    ReDim valid(1 To n + 1)
    For i = 1 To n
        t = order(i)
        If Needs(t) Then
            If tNumber(t) = "" And tFull(t) = "" Then
                was = mWas(t)
                text = "No RSID"
                If was > 0 Then
                    If tNumber(was) <> "" Then text = text & " (the earlier timetable has " & Code(was) & ")"
                End If
                AddIssue R_ERROR, "No RSID", t, text & "."
            ElseIf tFull(t) <> "" And Not ValidFull(tFull(t)) Then
                AddIssue R_ERROR, "Not valid", t, tFull(t) & " is not two letters, four digits and 00, 01 or 02."
            ElseIf Len(tNumber(t)) <> 4 Or Not AllDigits(tNumber(t)) Or PortionCode(tPortion(t)) = "??" Then
                AddIssue R_ERROR, "Not valid", t, "RSID " & IIf(tNumber(t) = "", "-", tNumber(t)) & " portion " & _
                         IIf(tPortion(t) = "", "-", tPortion(t)) & ": the RSID needs four digits and the portion " & _
                         "1, 2 or none."
            Else
                If tFull(t) <> "" And BrandName(tBrand(t)) <> "" And Left$(tFull(t), 2) <> tBrand(t) Then
                    AddIssue R_ERROR, "Wrong brand", t, tFull(t) & " starts " & Left$(tFull(t), 2) & _
                             ", but service code " & tService(t) & " is " & BrandName(tBrand(t)) & " (" & _
                             tBrand(t) & ")."
                End If
                If tFull(t) <> "" And tHasSector(t) Then
                    If IIf(PortionCode(tSector(t)) = "??", "", PortionCode(tSector(t))) <> Mid$(tFull(t), 7) Then
                        AddIssue R_ERROR, "Portion", t, tFull(t) & " ends " & Mid$(tFull(t), 7) & _
                                 ", but its business sector is " & IIf(tSector(t) = "", "blank", tSector(t)) & _
                                 " (blank 00, 1 01, 2 02)."
                    End If
                End If
                nV = nV + 1
                valid(nV) = t
            End If
        End If
    Next i
    CheckNumbers valid, nV
    For i = 1 To nV
        Tick i, nV
        CheckShape valid(i)
        CheckGroup valid(i)
    Next i
    CheckOtherDays valid, nV
    CheckAssociations valid, nV
    CheckQPaths valid, nV
    CheckStp valid, nV
    CheckReused valid, nV
    For i = 1 To nV
        t = valid(i)
        was = mWas(t)
        If was > 0 And tNumber(was) <> "" And Not SameNumber(was, t) Then
            AddIssue R_CHECK, "Changed", t, "Was " & Code(was) & " in the earlier timetable (" & tTrain(was) & " " & _
                     DaysWords(tDays(was)) & "); an RSID is kept from one timetable to the next wherever possible, " & _
                     "even when the train is retimed or its headcode changes."
        ElseIf before And was = 0 Then
            CheckBand t
        ElseIf before And tNumber(was) = "" Then
            CheckBand t
        End If
    Next i
    ' every issue in its train's order, errors first
    If nI = 0 Then Exit Sub
    ReDim issues(1 To nI)
    For i = 1 To nI
        issues(i) = i
    Next i
    SortBy 5, issues, nI
    ReDim sortedLevel(0 To nI), sortedKind(0 To nI), sortedTrain(0 To nI), sortedText(0 To nI)
    For i = 1 To nI
        sortedLevel(i) = iLevel(issues(i))
        sortedKind(i) = iKind(issues(i))
        sortedTrain(i) = iTrain(issues(i))
        sortedText(i) = iText(issues(i))
    Next i
    For i = 1 To nI
        iLevel(i) = sortedLevel(i)
        iKind(i) = sortedKind(i)
        iTrain(i) = sortedTrain(i)
        iText(i) = sortedText(i)
    Next i
End Sub

Private Function HasEarlier() As Boolean
    Dim t As Long
    For t = 1 To nT
        If tSet(t) = 1 Then
            HasEarlier = True
            Exit Function
        End If
    Next t
End Function

Private Function SharedDates(a As Long, b As Long, dates() As Date) As Long
    ' The dates both run on, in dates(1 To the count returned).
    Dim d As Date, lo As Date, hi As Date, n As Long, k As Long
    lo = tFirst(a)
    If tFirst(b) > lo Then lo = tFirst(b)
    hi = tLast(a)
    If tLast(b) < hi Then hi = tLast(b)
    If lo > hi Or (tDays(a) And tDays(b)) = 0 Then Exit Function
    ReDim dates(1 To CLng(hi - lo) + 1)
    For k = CLng(lo) To CLng(hi)
        d = CDate(k)
        If OnDay(a, d) Then
            If OnDay(b, d) Then
                n = n + 1
                dates(n) = d
            End If
        End If
    Next k
    SharedDates = n
End Function

Private Function AfterMidnight(a As Long, b As Long) As Boolean
    ' b leaves after midnight in the night a, which left before it, is still running (rsid._after_midnight).
    If tDep(a) < 0 Or tArr(a) < 0 Or tDep(b) < 0 Then Exit Function
    AfterMidnight = (tDep(b) Mod 86400) <= (tArr(a) Mod 86400) And (tArr(a) Mod 86400) < (tDep(a) Mod 86400)
End Function

Private Function PartnerOn(a As Long, b As Long, d As Date, first As Date, last As Date) As Boolean
    ' The other portion b runs with a on this date or across midnight; a night outside the file's dates is not missed.
    PartnerOn = True
    If OnDay(b, d) Then Exit Function
    If AfterMidnight(a, b) Then
        If d + 1 > last Then Exit Function
        If OnDay(b, d + 1) Then Exit Function
    End If
    If AfterMidnight(b, a) Then
        If d - 1 < first Then Exit Function
        If OnDay(b, d - 1) Then Exit Function
    End If
    PartnerOn = False
End Function

Private Sub CheckNumbers(valid() As Long, nV As Long)
    ' Each number used once a day by a brand, or by an association's portions 1 and 2, each portion with its
    ' partner on every day it runs. A Q path shares its base path's number.
    Dim idx() As Long, i As Long, lo As Long, hi As Long, j As Long, k As Long, a As Long, b As Long, x As Long
    Dim dates() As Date, n As Long, q As Boolean, other As String, d As Date, partner As Boolean, s As Long
    Dim first As Date, last As Date
    If nV = 0 Then Exit Sub
    ReDim idx(1 To nV)
    first = tFirst(valid(1))
    last = tLast(valid(1))
    For i = 1 To nV
        idx(i) = valid(i)
        If tFirst(idx(i)) < first Then first = tFirst(idx(i))
        If tLast(idx(i)) > last Then last = tLast(idx(i))
    Next i
    SortBy 2, idx, nV
    lo = 1
    Do While lo <= nV
        hi = lo
        Do While hi < nV
            If tBrand(idx(hi + 1)) <> tBrand(idx(lo)) Or tNumber(idx(hi + 1)) <> tNumber(idx(lo)) Then Exit Do
            hi = hi + 1
        Loop
        For j = lo To hi
            For k = j + 1 To hi
                a = idx(j)
                b = idx(k)
                If Not (tUid(a) <> "" And tUid(a) = tUid(b)) And _
                   Not ((tPortion(a) = "1" And tPortion(b) = "2") Or (tPortion(a) = "2" And tPortion(b) = "1")) And _
                   Not (tQ(a) And IsBase(a, b)) And Not (tQ(b) And IsBase(b, a)) Then
                    n = SharedDates(a, b, dates)
                    If n > 0 Then
                        q = tQ(a) Or tQ(b)
                        If tQ(a) And Not tQ(b) Then
                            x = a: a = b: b = x      ' (listed on the Q path, the one that may share)
                        End If
                        AddIssue IIf(q, R_CHECK, R_ERROR), "Used twice", b, Code(b) & " is also on " & tTrain(a) & _
                                 " (" & DaysWords(tDays(a)) & ", " & tRef(a) & ") on " & FirstDates(dates, n) & _
                                 IIf(q, "; a Q path shares only its base path's RSID.", ".")
                    End If
                End If
            Next k
        Next j
        For j = lo To hi
            a = idx(j)
            If tPortion(a) = "1" Or tPortion(a) = "2" Then
                other = IIf(tPortion(a) = "1", "2", "1")
                n = 0
                ReDim dates(1 To CLng(tLast(a) - tFirst(a)) + 1)
                For s = CLng(tFirst(a)) To CLng(tLast(a))
                    d = CDate(s)
                    If OnDay(a, d) Then
                        partner = False
                        For k = lo To hi
                            b = idx(k)
                            If b <> a And tPortion(b) = other Then
                                If PartnerOn(a, b, d, first, last) Then
                                    partner = True
                                    Exit For
                                End If
                            End If
                        Next k
                        If Not partner Then
                            n = n + 1
                            dates(n) = d
                        End If
                    End If
                Next s
                If n > 0 Then
                    AddIssue R_ERROR, "Portion", a, Code(a) & " is portion " & tPortion(a) & _
                             ", but no train has portion " & other & " of " & tNumber(a) & " on " & _
                             FirstDates(dates, n) & "."
                End If
            End If
        Next j
        lo = hi + 1
    Loop
End Sub

Private Sub CheckShape(t As Long)
    ' The number against the headcode's odd or even, and against its brand's ranges.
    Dim n As Long, last As String, r As Long, whose As String
    n = CLng(tNumber(t))
    last = Mid$(tTrain(t), 4, 1)
    If Len(tTrain(t)) < 4 Then last = Right$(tTrain(t), 1)
    If last >= "0" And last <= "9" And last <> "" Then
        If (n Mod 2) <> (CLng(last) Mod 2) Then
            AddIssue R_CHECK, "Odd or even", t, "RSID " & tNumber(t) & " is " & IIf(n Mod 2 = 1, "odd", "even") & _
                     ", but headcode " & Left$(tTrain(t), 4) & " is " & IIf(CLng(last) Mod 2 = 1, "odd", "even") & "."
        End If
    End If
    r = RangeOf(n, tBrand(t))
    If r < 0 Then
        whose = BrandName(tBrand(t))
        If whose = "" Then whose = "any GTR brand"
        AddIssue R_CHECK, "Range", t, tNumber(t) & " is in no range for " & whose & "."
        Exit Sub
    End If
    If rDays(r) = "sun" And (tDays(t) And 63) <> 0 Then
        AddIssue R_CHECK, "Range", t, tNumber(t) & " is in a Sunday range (" & rName(r) & "), but the train runs " & _
                 DaysWords(tDays(t)) & "."
    ElseIf rDays(r) = "ewd" And (tDays(t) And 2 ^ SUN) <> 0 Then
        AddIssue R_CHECK, "Range", t, tNumber(t) & " is in a Monday to Saturday range (" & rName(r) & _
                 "), but the train runs on Sunday."
    ElseIf rDays(r) = "monfri" And (tDays(t) And 96) <> 0 Then
        AddIssue R_CHECK, "Range", t, tNumber(t) & " is in a Monday to Friday range (" & rName(r) & _
                 "), but the train runs " & DaysWords(tDays(t)) & "."
    End If
    If rKind(r) <> "ltp" And Ltp(t) Then
        AddIssue R_CHECK, "Range", t, tNumber(t) & " is in the range " & KindWords(rKind(r)) & " (" & _
                 Right$("000" & rLo(r), 4) & " to " & Right$("000" & rHi(r), 4) & "), but this is an LTP train."
    End If
End Sub

Private Function KindWords(kind As String) As String
    Select Case kind
        Case "stp": KindWords = "kept for STP"
        Case "spare": KindWords = "kept spare for future LTP services"
        Case "reserve": KindWords = "the long-term reserve"
    End Select
End Function

Private Function SameNumber(a As Long, b As Long) As Boolean
    ' The numbers match, a Sunday range's matching another's when its last three digits do.
    Dim ra As Long, rb As Long, sa As Boolean, sb As Boolean
    If tNumber(a) = tNumber(b) Then
        SameNumber = True
        Exit Function
    End If
    If Not AllDigits(tNumber(a)) Or Not AllDigits(tNumber(b)) Then Exit Function
    ra = RangeOf(CLng(tNumber(a)), tBrand(a))
    rb = RangeOf(CLng(tNumber(b)), tBrand(b))
    If ra >= 0 Then sa = (rDays(ra) = "sun")
    If rb >= 0 Then sb = (rDays(rb) = "sun")
    SameNumber = (sa <> sb) And Mid$(tNumber(a), 2) = Mid$(tNumber(b), 2)
End Function

Private Sub CheckOtherDays(valid() As Long, nV As Long)
    ' Comparable trains on other days or in other date ranges (same headcode, origin and destination, leaving within
    ' five minutes) share their RSID number; an STP train is the STP check's.
    Dim idx() As Long, i As Long, lo As Long, hi As Long, j As Long, k As Long, a As Long, b As Long
    If nV = 0 Then Exit Sub
    ReDim idx(1 To nV)
    For i = 1 To nV
        idx(i) = valid(i)
    Next i
    SortBy 3, idx, nV
    lo = 1
    Do While lo <= nV
        hi = lo
        Do While hi < nV
            a = idx(hi + 1)
            b = idx(lo)
            If tBrand(a) <> tBrand(b) Or Left$(tTrain(a), 4) <> Left$(tTrain(b), 4) Or tOrigin(a) <> tOrigin(b) Or _
               tDest(a) <> tDest(b) Then Exit Do
            hi = hi + 1
        Loop
        For j = lo + 1 To hi
            b = idx(j)
            For k = lo To j - 1
                a = idx(k)
                If Not Overlap(a, b) And tDep(a) >= 0 And tDep(b) >= 0 Then
                    If Abs(tDep(a) - tDep(b)) <= NEAR And Ltp(a) = Ltp(b) Then
                        If Not SameNumber(a, b) Then
                            AddIssue R_CHECK, "Other days", b, tTrain(b) & " " & DaysWords(tDays(b)) & " has " & _
                                     Code(b) & ", but " & tTrain(a) & " " & When(a, b) & _
                                     " (the same journey) has " & Code(a) & ": comparable trains keep the same " & _
                                     "RSID on every day and in every date range they run."
                        End If
                        Exit For
                    End If
                End If
            Next k
        Next j
        lo = hi + 1
    Loop
End Sub

' ------------------------------------------------------------------------------------------------ groups and places
Private Sub LoadGroups()
    ' The service group list (rsid_group: lo, hi, name, CRS codes), as rsid.groups gives it.
    Dim rows As Variant, i As Long
    rows = DataRows("rsid_group")
    nG = UBound(rows) + 1
    If nG = 0 Then Exit Sub
    ReDim gLo(0 To nG - 1), gHi(0 To nG - 1), gName(0 To nG - 1), gSt(0 To nG - 1)
    For i = 0 To nG - 1
        gLo(i) = CLng(rows(i)(0))
        gHi(i) = CLng(rows(i)(1))
        gName(i) = rows(i)(2)
        gSt(i) = " " & rows(i)(3) & " "
    Next i
End Sub

Private Function GroupOf(n As Long) As Long
    ' The first service group holding n; -1 when none (rsid.group_of).
    Dim i As Long
    GroupOf = -1
    For i = 0 To nG - 1
        If gLo(i) <= n And n <= gHi(i) Then
            GroupOf = i
            Exit Function
        End If
    Next i
End Function

Private Sub LoadPlaces()
    Dim x As Variant
    Set plc = New Collection
    On Error Resume Next                             ' (a key twice: the first kept)
    For Each x In DataRows("rsid_place")
        plc.Add CStr(x(1)), "k" & CStr(x(0))
    Next x
    On Error GoTo 0
End Sub

Private Function NameKey(ByVal text As String) As String
    ' A station name as rsid.Places.key reads it: '(C)' and a TIPLOC at the end left out, lower case, & as and,
    ' 'st.' as 'st', letters and digits only.
    Dim w As Variant, n As Long, last As String, s As String, i As Long, ch As String
    text = Replace(Replace(text, "(c)", " "), "(C)", " ")
    text = OneSpaced(text)
    If text = "" Then Exit Function
    w = Split(text, " ")
    n = UBound(w)
    last = CStr(w(n))
    If n > 0 And UCase$(last) = last And LCase$(last) <> last And Len(last) >= 4 Then
        ReDim Preserve w(0 To n - 1)
    End If
    s = Replace(Replace(LCase$(Join(w, " ")), "&", "and"), "st.", "st")
    For i = 1 To Len(s)
        ch = Mid$(s, i, 1)
        If (ch >= "a" And ch <= "z") Or (ch >= "0" And ch <= "9") Then NameKey = NameKey & ch
    Next i
End Function

Private Function PlaceOf(ByVal text As String) As String
    ' A place as a CRS code: a CRS code, a TIPLOC's station or a station name's (rsid.Places.of); '' when none.
    Dim w As Variant, k As String
    text = Trim$(text)
    If text = "" Then Exit Function
    If text = UCase$(text) Then                      ' (codes are upper case; the Data sheet's keys are not told
        PlaceOf = Lookup(plc, "c:" & text)           ' apart by case)
        If PlaceOf = "" Then PlaceOf = Lookup(plc, "t:" & text)
        If PlaceOf <> "" Then Exit Function
    End If
    k = NameKey(text)
    If k <> "" Then PlaceOf = Lookup(plc, "n:" & k)
    If PlaceOf <> "" Then Exit Function
    w = Split(OneSpaced(text), " ")
    If UBound(w) > 0 Then
        ReDim Preserve w(0 To UBound(w) - 1)
        k = NameKey(Join(w, " "))
        If k <> "" Then PlaceOf = Lookup(plc, "n:" & k)
    End If
End Function

Private Function PlaceCode(place As String) As String
    PlaceCode = PlaceOf(place)
    If PlaceCode = "" Then PlaceCode = UCase$(Trim$(place))
End Function

Private Function PlaceHeld(place As String) As String
    ' PlaceCode, with the last places asked for kept: a timetable names a few hundred places thousands of times.
    Dim i As Long, h As Long
    If place = "" Then Exit Function
    For i = 1 To Len(place)
        h = (h * 31 + (AscW(Mid$(place, i, 1)) And 65535)) Mod 256
    Next i
    If StrComp(plText(h), place, vbBinaryCompare) <> 0 Then
        plCode(h) = PlaceCode(place)
        plText(h) = place
    End If
    PlaceHeld = plCode(h)
End Function

' ------------------------------------------------------------------------------------------------ the new rules
Private Function Overlap(a As Long, b As Long) As Boolean
    ' Some of the same days, in date ranges that overlap.
    Overlap = (tDays(a) And tDays(b)) <> 0 And tFirst(a) <= tLast(b) And tFirst(b) <= tLast(a)
End Function

Private Function Hc2(t As Long) As String
    ' The headcode's last two characters (9W01: 01).
    Hc2 = Mid$(Left$(tTrain(t), 4), 3)
End Function

Private Function IsBase(q As Long, o As Long) As Boolean
    ' o is the base path the Q path q stands in for (rsid._is_base).
    If tQ(o) Or tBrand(o) <> tBrand(q) Or Hc2(o) <> Hc2(q) Or (tDays(o) And tDays(q)) = 0 Then Exit Function
    IsBase = (tDep(o) < 0 Or tDep(q) < 0 Or Abs(tDep(o) - tDep(q)) <= 5400)
End Function

Private Function SameJourney(a As Long, b As Long, within As Long) As Boolean
    ' b makes the same journey as a (rsid._like).
    If tDep(a) >= 0 And tDep(b) >= 0 Then
        If Abs(tDep(a) - tDep(b)) > within Then Exit Function
    End If
    If tOC(a) = tOC(b) And tDC(a) = tDC(b) Then
        SameJourney = True
    ElseIf Left$(tTrain(a), 4) = Left$(tTrain(b), 4) Then
        SameJourney = (tOC(a) = tOC(b) Or tDC(a) = tDC(b))
    End If
End Function

Private Function InPlaceOf(o As Long, t As Long) As Boolean
    ' t could run in place of o: one end the same, leaving within an hour (rsid._in_place_of).
    If tDep(o) >= 0 And tDep(t) >= 0 Then
        If Abs(tDep(o) - tDep(t)) > 3600 Then Exit Function
    End If
    InPlaceOf = (tOC(o) = tOC(t) Or tDC(o) = tDC(t))
End Function

Private Function CancelledDates(c As Long, o As Long, dates() As Date) As Long
    ' The dates the cancellation c and its LTP train o both run on (RunsOn).
    Dim k As Long, n As Long, lo As Date, hi As Date
    lo = tFirst(c)
    If tFirst(o) > lo Then lo = tFirst(o)
    hi = tLast(c)
    If tLast(o) < hi Then hi = tLast(o)
    If lo > hi Then Exit Function
    ReDim dates(1 To CLng(hi - lo) + 1)
    For k = CLng(lo) To CLng(hi)
        If RunsOn(c, CDate(k)) And RunsOn(o, CDate(k)) Then
            n = n + 1
            dates(n) = CDate(k)
        End If
    Next k
    CancelledDates = n
End Function

Private Sub FindCancelled()
    ' Each cancellation with the LTP train of its UID it cancels (rsid._cancelled).
    Dim i As Long, j As Long, c As Long, o As Long, n As Long, m As Long, cd() As Date
    nC = 0
    ReDim cC(0 To nOrder), cO(0 To nOrder)
    For i = 1 To nOrder
        c = order(i)
        If tPlan(c) = "C" And tUid(c) <> "" Then
            For j = UidStart(c) To nOrder                ' (its UID's trains, in order)
                o = uidOrder(j)
                If tUid(o) <> tUid(c) Then Exit For
                If Ltp(o) Then
                    If Overlap(o, c) Then
                        nC = nC + 1
                        cC(nC) = c
                        cO(nC) = o
                        Exit For
                    End If
                End If
            Next j
        End If
    Next i
    ' the dates each one runs on, worked out once: CheckStp and CheckReused ask for them for train after train
    ReDim cdAt(0 To nC + 1)
    ReDim cdAll(0 To 255)
    n = 0
    For i = 1 To nC
        cdAt(i) = n
        m = CancelledDates(cC(i), cO(i), cd)
        If n + m > UBound(cdAll) Then
            ReDim Preserve cdAll(0 To 2 * (n + m))
        End If
        For j = 1 To m
            cdAll(n + j - 1) = cd(j)
        Next j
        n = n + m
    Next i
    cdAt(nC + 1) = n
End Sub

Private Function UidStart(t As Long) As Long
    ' The place in uidOrder of the first train with t's UID.
    Dim i As Long
    i = uidAt(t)
    Do While i > 1
        If tUid(uidOrder(i - 1)) <> tUid(t) Then Exit Do
        i = i - 1
    Loop
    UidStart = i
End Function

Private Sub CheckGroup(t As Long)
    ' The train starts and ends at stations of its range's service group (rsid._group).
    Dim n As Long, r As Long, g As Long, offO As Boolean, offD As Boolean, names As String, verb As String
    n = CLng(tNumber(t))
    r = RangeOf(n, tBrand(t))
    If r < 0 Then Exit Sub
    If rKind(r) <> "ltp" Then Exit Sub
    g = GroupOf(n)
    If g < 0 Then Exit Sub
    If Len(tOC(t)) <> 3 Or Len(tDC(t)) <> 3 Then Exit Sub
    offO = (InStr(gSt(g), " " & tOC(t) & " ") = 0)
    offD = (InStr(gSt(g), " " & tDC(t) & " ") = 0)
    If Not offO And Not offD Then Exit Sub
    verb = "is"
    If offO And offD Then
        names = tOrigin(t)
        If tDest(t) <> tOrigin(t) Then names = names & " and " & tDest(t)
        If tDest(t) <> tOrigin(t) Or tDC(t) <> tOC(t) Then verb = "are"
    ElseIf offO Then
        names = tOrigin(t)
    Else
        names = tDest(t)
    End If
    AddIssue R_CHECK, "Service group", t, tNumber(t) & " is in the range for " & gName(g) & " (" & _
             Right$("000" & gLo(g), 4) & " to " & Right$("000" & gHi(g), 4) & "), but " & names & " " & verb & _
             " not among that service group's stations in the service group list."
End Sub

Private Sub CheckAssociations(valid() As Long, nV As Long)
    ' An association's portions attach or detach somewhere; a train that does has a portion (rsid._associations).
    Dim idx() As Long, n As Long, i As Long, lo As Long, hi As Long, j As Long, allNo As Boolean, t As Long
    ReDim idx(1 To nV + 1)
    For i = 1 To nV
        If tPortion(valid(i)) = "1" Or tPortion(valid(i)) = "2" Then
            n = n + 1
            idx(n) = valid(i)
        End If
    Next i
    SortBy 2, idx, n
    lo = 1
    Do While lo <= n
        hi = lo
        Do While hi < n
            If tBrand(idx(hi + 1)) <> tBrand(idx(lo)) Or tNumber(idx(hi + 1)) <> tNumber(idx(lo)) Then Exit Do
            hi = hi + 1
        Loop
        allNo = True
        For j = lo To hi
            If Not tJoinKnown(idx(j)) Or tJoins(idx(j)) Then allNo = False
        Next j
        If allNo Then
            t = idx(lo)
            AddIssue R_CHECK, "Association", t, Code(t) & " is portion " & tPortion(t) & " of an association, but " & _
                     "no train with RSID " & tNumber(t) & " attaches or detaches in the plan (no -U or -D)."
        End If
        lo = hi + 1
    Loop
    For i = 1 To nV
        t = valid(i)
        If tJoinKnown(t) And tJoins(t) And tPortion(t) = "" Then
            AddIssue R_CHECK, "Association", t, tTrain(t) & " attaches or detaches in the plan (-U or -D), but " & _
                     Code(t) & " has no portion: the trains of an attach or divide share a number, with portions " & _
                     "01 and 02 (business sector 1 and 2)."
        End If
    Next i
End Sub

Private Sub CheckQPaths(valid() As Long, nV As Long)
    ' A Q path carries its base path's RSID (rsid._q_paths).
    Dim i As Long, j As Long, q As Long, o As Long, best As Long, found As Boolean, same As Boolean, gap As Long
    Dim bestGap As Long
    For i = 1 To nV
        q = valid(i)
        If tQ(q) Then
            found = False
            same = False
            best = 0
            For j = 1 To nV
                o = valid(j)
                If Not tQ(o) Then
                    If IsBase(q, o) Then
                        found = True
                        If tNumber(o) = tNumber(q) Then same = True
                        gap = Abs(IIf(tDep(o) < 0, 0, tDep(o)) - IIf(tDep(q) < 0, 0, tDep(q)))
                        If best = 0 Or gap < bestGap Then
                            best = o
                            bestGap = gap
                        End If
                    End If
                End If
            Next j
            If found And Not same Then
                AddIssue R_CHECK, "Q path", q, tTrain(q) & " is a Q path of " & tTrain(best) & " (" & _
                         DaysWords(tDays(best)) & "), which has " & Code(best) & ": a Q path carries its base " & _
                         "path's RSID."
            End If
        End If
    Next i
End Sub

Private Sub CheckStp(valid() As Long, nV As Long)
    ' An STP change keeps its LTP train's RSID; a train in place of a cancelled one takes its RSID; another new one
    ' its LTP twin's, or an STP or spare number when it is genuinely new (rsid._stp).
    Dim i As Long, j As Long, t As Long, o As Long, own As Long, k As Long
    Dim both() As Date, ns As Long, firstO As Long, firstShared() As Date
    Dim firstN As Long, anySame As Boolean, r As Long, s As Long, where As String, likeO As Long
    For i = 1 To nV
        t = valid(i)
        If Not Ltp(t) Then
            own = 0
            If tUid(t) <> "" Then
                For j = UidStart(t) To nOrder
                    o = uidOrder(j)
                    If tUid(o) <> tUid(t) Then Exit For
                    If Ltp(o) And Passenger(o) Then
                        If Overlap(o, t) Then
                            own = o
                            Exit For
                        End If
                    End If
                Next j
            End If
            If own > 0 Then
                If tNumber(own) <> "" And Not SameNumber(own, t) Then
                    AddIssue R_CHECK, "STP", t, Code(t) & ", but the LTP train it changes (" & tTrain(own) & " " & _
                             DaysWords(tDays(own)) & ", " & tRef(own) & ") has " & Code(own) & ": an STP change " & _
                             "keeps the LTP train's RSID."
                End If
            Else
                firstO = 0
                anySame = False
                For j = 1 To nC
                    o = cO(j)
                    If tNumber(o) <> "" And InPlaceOf(o, t) Then
                        ns = 0
                        ReDim both(0 To cdAt(j + 1) - cdAt(j))
                        For k = cdAt(j) To cdAt(j + 1) - 1
                            If OnDay(t, cdAll(k)) Then
                                ns = ns + 1
                                both(ns) = cdAll(k)
                            End If
                        Next k
                        If ns > 0 Then
                            If tNumber(o) = tNumber(t) Then anySame = True
                            If firstO = 0 Then
                                firstO = o
                                ReDim firstShared(0 To ns)
                                For k = 1 To ns
                                    firstShared(k) = both(k)
                                Next k
                                firstN = ns
                            End If
                        End If
                    End If
                Next j
                If firstO > 0 Then
                    If Not anySame Then
                        AddIssue R_CHECK, "STP", t, Code(t) & ", but it runs in place of " & tTrain(firstO) & " (" & _
                                 Code(firstO) & "), cancelled on " & FirstDates(firstShared, firstN) & ": a train " & _
                                 "added in place of a cancelled one takes its RSID."
                    End If
                Else
                    likeO = 0
                    anySame = False
                    For j = 1 To nV
                        o = valid(j)
                        If Ltp(o) And tBrand(o) = tBrand(t) Then
                            If SameJourney(o, t, EARLIER_NEAR) Then
                                If likeO = 0 Then likeO = o
                                If SameNumber(o, t) Then anySame = True
                            End If
                        End If
                    Next j
                    If likeO > 0 Then
                        If Not anySame Then
                            AddIssue R_CHECK, "STP", t, Code(t) & ", but it makes the same journey as LTP train " & _
                                     tTrain(likeO) & " (" & DaysWords(tDays(likeO)) & "), which has " & _
                                     Code(likeO) & ": an STP train takes the RSID of the LTP train it matches."
                        End If
                    Else
                        r = RangeOf(CLng(tNumber(t)), tBrand(t))
                        If r >= 0 Then
                            If rKind(r) = "ltp" Then
                                where = "an STP range"
                                For s = 0 To nR - 1
                                    If rKind(s) = "stp" And InStr(rBrands(s), "/" & tBrand(t) & "/") > 0 Then
                                        where = "the STP range (" & Right$("000" & rLo(s), 4) & " to " & _
                                                Right$("000" & rHi(s), 4) & ") or a spare range"
                                        Exit For
                                    End If
                                Next s
                                AddIssue R_CHECK, "STP", t, tNumber(t) & " is in the LTP range for " & rName(r) & _
                                         ", but no LTP train makes this journey: a genuinely new STP train takes a " & _
                                         "number from " & where & "."
                            End If
                        End If
                    End If
                End If
            End If
        End If
    Next i
End Sub

Private Sub CheckReused(valid() As Long, nV As Long)
    ' A cancelled train's RSID is not used by another train on its cancelled dates, other than by one running in
    ' its place (rsid._reused).
    Dim j As Long, i As Long, c As Long, o As Long, t As Long, number As String
    Dim onD() As Date, n As Long, k As Long, keys() As String, idx() As Long, want As String, lo As Long, hi As Long
    If nC = 0 Or nV = 0 Then Exit Sub
    ReDim keys(0 To nV)
    ReDim idx(0 To nV)
    For i = 1 To nV
        keys(i - 1) = tBrand(valid(i)) & Chr$(1) & tNumber(valid(i))
    Next i
    SortKeys keys, idx, nV
    For j = 1 To nC
        c = cC(j)
        o = cO(j)
        number = tNumber(c)
        If number = "" Then number = tNumber(o)
        want = tBrand(o) & Chr$(1) & number
        lo = 0: hi = nV                              ' (the first train of this brand and number, if any)
        Do While lo < hi
            i = (lo + hi) \ 2
            If Cmp(keys(idx(i)), want) < 0 Then lo = i + 1 Else hi = i
        Loop
        For i = lo To nV - 1
            If keys(idx(i)) <> want Then Exit For
            t = valid(idx(i) + 1)
            If t <> o And Not (tUid(t) <> "" And tUid(t) = tUid(o)) Then
                If Not InPlaceOf(o, t) Then
                    n = 0
                    ReDim onD(0 To cdAt(j + 1) - cdAt(j))
                    For k = cdAt(j) To cdAt(j + 1) - 1
                        If OnDay(t, cdAll(k)) Then
                            n = n + 1
                            onD(n) = cdAll(k)
                        End If
                    Next k
                    If n > 0 Then
                        AddIssue R_CHECK, "Reused", t, Code(t) & " is " & tTrain(o) & "'s RSID, and " & tTrain(o) & _
                                 " is cancelled on " & FirstDates(onD, n) & ": a cancelled train's RSID is not used " & _
                                 "again on its day other than by the train running in its place."
                    End If
                End If
            End If
        Next i
    Next j
End Sub

Private Sub MatchEarlier()
    ' Each passenger train's match in the earlier timetable (rsid.match_earlier): the same headcode between the
    ' same ends leaving within ten minutes ('same', or 'retimed' a minute or more away), else another headcode on
    ' the same path leaving within two minutes ('headcode'); the nearest first, one with an RSID before one without, then
    ' the one of the same dates (a train in two date ranges at the same time), then the one with its RSID.
    Dim ea() As Long, nE As Long, t As Long, i As Long, lo As Long, hi As Long, mid_ As Long, e As Long
    Dim key As String, gap As Long, best As Long, bestGap As Long, bestPath As Long, pathGap As Long, k As Long
    ReDim mWas(0 To nT), mHow(0 To nT)
    ReDim ea(1 To nT + 1)
    For t = 1 To nT
        If tSet(t) = 1 And tPlan(t) <> "C" And Passenger(t) Then
            nE = nE + 1
            ea(nE) = t
        End If
    Next t
    If nE = 0 Then Exit Sub
    SortBy 6, ea, nE
    For i = 1 To nOrder
        t = order(i)
        If tPlan(t) <> "C" And Passenger(t) Then
            key = tOC(t) & "|" & tDC(t)
            lo = 1: hi = nE                          ' (the first with this key)
            Do While lo < hi
                mid_ = (lo + hi) \ 2
                If Cmp(tOC(ea(mid_)) & "|" & tDC(ea(mid_)), key) < 0 Then lo = mid_ + 1 Else hi = mid_
            Loop
            best = 0: bestPath = 0
            For k = lo To nE
                e = ea(k)
                If tOC(e) & "|" & tDC(e) <> key Then Exit For
                If (tDays(e) And tDays(t)) <> 0 And (tBrand(e) = "" Or tBrand(t) = "" Or tBrand(e) = tBrand(t)) Then
                    gap = 0
                    If tDep(t) >= 0 And tDep(e) >= 0 Then gap = Abs(tDep(t) - tDep(e))
                    If Left$(tTrain(e), 4) = Left$(tTrain(t), 4) And gap <= EARLIER_NEAR Then
                        If Better(t, e, gap, best, bestGap) Then best = e: bestGap = gap
                    End If
                    If gap <= 120 Then
                        If Better(t, e, gap, bestPath, pathGap) Then bestPath = e: pathGap = gap
                    End If
                End If
            Next k
            If best > 0 Then
                mWas(t) = best
                mHow(t) = IIf(bestGap < 60, "same", "retimed")
            ElseIf bestPath > 0 Then
                mWas(t) = bestPath
                mHow(t) = "headcode"
            End If
        End If
    Next i
End Sub

Private Function Better(t As Long, e As Long, gap As Long, best As Long, bestGap As Long) As Boolean
    ' e before best as t's match: nearer, or as near and ranked higher (the first of equals kept).
    If best = 0 Then
        Better = True
    ElseIf gap <> bestGap Then
        Better = gap < bestGap
    Else
        Better = Nearness(t, e) > Nearness(t, best)
    End If
End Function

Private Function Nearness(t As Long, e As Long) As Long
    ' How well an earlier record leaving as near as another fits t: an RSID, then t's own dates, then t's RSID.
    If tNumber(e) <> "" Then Nearness = 4
    If tFirst(e) = tFirst(t) And tLast(e) = tLast(t) Then Nearness = Nearness + 2
    If tNumber(e) <> "" And tNumber(t) <> "" Then
        If SameNumber(e, t) Then Nearness = Nearness + 1
    End If
End Function

Private Function BandNumber(secs As Long, freq As Long, odd As Boolean) As Long
    ' The appendix's time-band number for a time (rsid.band_number).
    Dim m As Long, even As Long
    m = ((secs \ 60 - 120) Mod 1440 + 1440) Mod 1440
    If freq = 30 Then
        even = 2 + 2 * (m \ 30)
        BandNumber = IIf(odd, even - 1, even)
    Else
        If m < 180 Then even = 2 * (m \ 30) Else even = 12 + 2 * ((m - 180) \ 15)
        BandNumber = IIf(odd, even + 1, even)
    End If
End Function

Private Sub CheckBand(t As Long)
    ' A new RSID's number against the time band of its departure or arrival, one band either way (rsid._band).
    Dim n As Long, r As Long, f1 As Long, f2 As Long, has1 As Boolean, has2 As Boolean, want As String
    n = CLng(tNumber(t))
    r = RangeOf(n, tBrand(t))
    If r < 0 Then Exit Sub
    If rKind(r) <> "ltp" Or rFreq(r) = 0 Then Exit Sub
    If tDep(t) >= 0 Then
        has1 = True
        f1 = BandNumber(tDep(t), rFreq(r), n Mod 2 = 1)
        If Abs((n - rLo(r)) - f1) <= 2 Then Exit Sub
    End If
    If tArr(t) >= 0 Then
        has2 = True
        f2 = BandNumber(tArr(t), rFreq(r), n Mod 2 = 1)
        If Abs((n - rLo(r)) - f2) <= 2 Then Exit Sub
    End If
    If Not has1 And Not has2 Then Exit Sub
    If has1 Then want = Right$("000" & (rLo(r) + f1), 4)
    If has2 Then
        If Not has1 Then
            want = Right$("000" & (rLo(r) + f2), 4)
        ElseIf f2 <> f1 Then
            want = want & " or " & Right$("000" & (rLo(r) + f2), 4)
        End If
    End If
    AddIssue R_CHECK, "Time band", t, tNumber(t) & " is new since the earlier timetable, and the time bands for " & _
             rName(r) & " give " & want & " for its departure or arrival time. A new RSID follows the time band " & _
             "where practical."
End Sub

Private Function When(a As Long, b As Long) As String
    ' a's days, or its dates when it runs on some of b's days (another date range).
    If (tDays(a) And tDays(b)) = 0 Then
        When = DaysWords(tDays(a))
    Else
        When = DateText(tFirst(a)) & " to " & DateText(tLast(a))
    End If
End Function

' ------------------------------------------------------------------------------------------------ the results
Private Function SummaryText() As String
    ' 'X of N passenger trains have an RSID; E errors, C to check.' (rstools.rsid.summary)
    Dim need As Long, absent As Long, errors As Long, checks As Long, t As Long, i As Long, parts As String
    For t = 1 To nT
        If Needs(t) Then need = need + 1
    Next t
    For i = 1 To nI
        If iKind(i) = "No RSID" Then absent = absent + 1
        If iLevel(i) = R_ERROR Then errors = errors + 1 Else checks = checks + 1
    Next i
    SummaryText = Thousands(need - absent) & " of " & Counted(need, "passenger train", "passenger trains") & _
                  " have an RSID"
    If errors > 0 Then parts = Counted(errors, "error", "errors")
    If checks > 0 Then parts = parts & IIf(parts = "", "", ", ") & Thousands(checks) & " to check"
    If parts = "" Then parts = "no errors found"
    SummaryText = SummaryText & "; " & parts & "."
End Function

Private Sub WriteBook(saved As String, path As String, earlier As String, summary As String, look As String)
    ' A new workbook: Summary (what was checked) and RSID Issues, the app's layout.
    Dim wb As Workbook, ws As Worksheet, sm As Worksheet, heads As Variant, c As Long, i As Long, t As Long, r As Long
    Dim n As Long, d As String, src As String, vals As Variant, trains As Variant, dates As Variant, more As Variant
    Dim x As Variant
    Application.ScreenUpdating = False
    On Error GoTo Tidy
    Set wb = Workbooks.Add
    Set ws = wb.Worksheets(1)
    ws.Name = "RSID Issues"
    ws.Cells(1, 1).Value = "RSID issues"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 13
    ws.Cells(2, 1).Value = "Error: breaks the RSID rules (a passenger train with no RSID, one used twice on a day, " & _
        "a portion with no partner, the wrong brand). Check: against the allocation rules, which an RSID kept from " & _
        "before may outweigh."
    ws.Cells(2, 1).Font.Italic = True
    heads = Array("Level", "Issue", "Train", "Days", "From", "To", "Origin", "Departs", "Destination", "RSID", "What")
    For c = 0 To 10
        ws.Cells(3, c + 1).Value = heads(c)
        ws.Cells(3, c + 1).Font.Bold = True
    Next c
    If nI = 0 Then ws.Cells(4, 1).Value = "None identified"
    ReDim vals(1 To nI + 1, 1 To 2)                  ' (the level and issue, the train and days, the dates, the rest)
    ReDim trains(1 To nI + 1, 1 To 2)
    ReDim dates(1 To nI + 1, 1 To 2)
    ReDim more(1 To nI + 1, 1 To 5)
    For i = 1 To nI
        t = iTrain(i)
        vals(i, 1) = iLevel(i)
        vals(i, 2) = iKind(i)
        trains(i, 1) = tTrain(t)
        trains(i, 2) = DaysWords(tDays(t))
        dates(i, 1) = tFirst(t)
        dates(i, 2) = tLast(t)
        more(i, 1) = tOrigin(t)
        If tDep(t) >= 0 Then more(i, 2) = Right$("0" & (tDep(t) \ 3600), 2) & ":" & _
                                          Right$("0" & ((tDep(t) Mod 3600) \ 60), 2)
        more(i, 3) = tDest(t)
        more(i, 4) = Code(t)
        more(i, 5) = iText(i)
    Next i
    PutBlock ws, 4, 1, vals, nI, 2, False
    PutBlock ws, 4, 3, trains, nI, 2
    If nI > 0 Then ws.Range(ws.Cells(4, 5), ws.Cells(nI + 3, 6)).NumberFormat = "dd/mm/yyyy"
    PutBlock ws, 4, 5, dates, nI, 2, False
    PutBlock ws, 4, 7, more, nI, 5
    i = 1
    Do While i <= nI                                 ' (rows of one colour filled together)
        r = i
        Do While r < nI
            If iLevel(r + 1) <> iLevel(i) Then Exit Do
            r = r + 1
        Loop
        ws.Range(ws.Cells(i + 3, 1), ws.Cells(r + 3, 11)).Interior.Color = _
            HexColour(IIf(iLevel(i) = R_ERROR, "FFC7CE", "FFEB9C"))
        i = r + 1
    Loop
    ws.Columns(1).ColumnWidth = 8
    ws.Columns(2).ColumnWidth = 12
    ws.Columns(5).ColumnWidth = 11
    ws.Columns(6).ColumnWidth = 11
    ws.Columns(7).ColumnWidth = 22
    ws.Columns(9).ColumnWidth = 22
    ws.Columns(10).ColumnWidth = 12
    ws.Columns(11).ColumnWidth = 90
    Set sm = wb.Worksheets.Add(Before:=ws)
    sm.Name = "Summary"
    sm.Cells(1, 1).Value = "What was checked"
    sm.Cells(1, 1).Font.Bold = True
    sm.Cells(1, 1).Font.Size = 13
    r = 3
    PutText sm.Cells(r, 1), "Checked: " & FileNameOf(path)
    If earlier <> "" Then
        r = r + 1
        PutText sm.Cells(r, 1), "Earlier timetable: " & FileNameOf(earlier)
    End If
    sm.Cells(r + 1, 1).Value = "Found: " & summary
    sm.Cells(r + 2, 1).Value = "The rules are those of the Revised RSID Process from the December 2027 timetable. " & _
        "Until then only trains in an attach or divide need an RSID, so trains with none are expected in earlier " & _
        "timetables."
    For Each x In Split(look, vbLf)
        If x <> "" Then
            r = r + 1
            sm.Cells(r + 2, 1).Value = x
        End If
    Next x
    If unknownBrands > 0 Then
        sm.Cells(r + 3, 1).Value = Counted(unknownBrands, "train", "trains") & " had a service code the app does " & _
            "not know, so their brand was not known: their RSIDs are checked against every GTR range."
    End If
    ws.Activate
    SaveNew wb, saved                                ' (never over a file)
    Set wb = Nothing
    Application.ScreenUpdating = True
    Exit Sub
Tidy:                                                ' (the half-made workbook closed, the error passed on)
    n = Err.Number: d = Err.Description: src = Err.Source
    On Error Resume Next
    If Not wb Is Nothing Then wb.Close False
    Application.DisplayAlerts = True
    Application.ScreenUpdating = True
    On Error GoTo 0
    Err.Raise n, src, d
End Sub

Public Sub ReadyRsidRules()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
