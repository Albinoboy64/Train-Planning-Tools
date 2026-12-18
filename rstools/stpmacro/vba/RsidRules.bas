Attribute VB_Name = "RsidRules"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 6: check RSIDs, as the app's Timing Tools task Check every
' passenger train's RSID does (rstools/rsid.py; keep the two the same). Reads an Attune VPT export or an RSID list
' (CSV or Excel, with a Full RSID column) and checks every passenger train's RSID against GTR's RSID rules: one for
' each train, of its own brand, the portion code as the business sector says, used once a day (or by an
' association's portions 01 and 02), odd or even as the headcode, in its service group's range and the same on
' other days. The ranges and service codes are those the app wrote on the Data sheet. Saves a new workbook.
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
Private uidOrder() As Long, uidAt() As Long        ' the trains by UID, and each train's place there
' the issues
Private iLevel() As String, iKind() As String, iTrain() As Long, iText() As String, nI As Long
' the ranges from the Data sheet
Private rLo() As Long, rHi() As Long, rBrands() As String, rDays() As String, rKind() As String, rName() As String
Private nR As Long
Private lastFound As String                        ' the last check's issues, a line each (RsidsLastFindings)
Private unknownBrands As Long

Public Sub CheckRsids()
    ' The front sheet's button: the VPT or RSID list named on it (row 11), checked and saved as a new workbook.
    Dim path As String
    path = ChosenFile(11, "your VPT or RSID list", "Check RSIDs")
    If path = "" Then Exit Sub
    MsgBox RsidCheck(path, "", ""), vbInformation, "Check RSIDs"
End Sub

Public Function RsidCheck(path As String, earlier As String, outPath As String) As String
    ' Check the RSIDs of one VPT or RSID list (with an earlier timetable's, if named) and save the workbook as
    ' `outPath` (blank: beside it, '... (RSID check).xlsx'). Returns the summary and where it was saved, or what
    ' went wrong.
    Dim said As String, summary As String, saved As String
    On Error GoTo Failed
    lastFound = ""
    nT = 0
    nI = 0
    ReDim tSet(0 To 0)
    ReDim iLevel(0 To 0)
    ReDim iKind(0 To 0)
    ReDim iTrain(0 To 0)
    ReDim iText(0 To 0)
    said = ReadTrains(path, 0)
    If said = "" And nT = 0 Then said = "No trains were found in '" & FileNameOf(path) & "'."
    If said = "" And earlier <> "" Then said = ReadTrains(earlier, 1)
    If said <> "" Then
        RsidCheck = said
        Exit Function
    End If
    LoadRanges
    GiveBrands
    CheckAll
    summary = SummaryText()
    saved = outPath
    If saved = "" Then saved = NewPath(path, "RSID check")
    WriteBook saved, path, earlier, summary
    RsidCheck = summary & vbLf & "Saved: " & saved
    Exit Function
Failed:
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    RsidCheck = "The RSIDs could not be checked: " & Err.Description
End Function

Public Function RsidsLastFindings() As String
    ' The last check's issues, a line each (level, issue, train, days, RSID, what, tab-separated): for
    ' packaging/macro_check_fn6.py, which compares them with the app's.
    RsidsLastFindings = lastFound
End Function

' ------------------------------------------------------------------------------------------------ reading the files
Private Function ReadTrains(path As String, setNo As Long) As String
    Dim low As String
    low = LCase$(path)
    If Len(Dir$(path)) = 0 Then
        ReadTrains = "This file could not be found:" & vbLf & path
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
    Dim days As Long, dep As Long, started As Boolean
    f = FreeFile
    Open path For Input As #f
    Do While Not EOF(f)
        Line Input #f, line
        If Not started Then
            started = True
            If Left$(line, 25) <> "00,VoyagerPlanTrainExport" Then
                Close #f
                ReadVpt = "'" & FileNameOf(path) & "' is not an Attune Voyager plan train export (.vpt)."
                Exit Function
            End If
        ElseIf Left$(line, 3) = "01," Then
            h = Split(line, ",")
            If UBound(h) > 46 Then
                n = n + 1
                If ParseDate(Field(h, 2), first) And ParseDate(Field(h, 12), last) Then
                    bits = CLng(Val(Field(h, 13)))
                    days = 0
                    For d = 0 To 6                   ' (the VPT's Sunday is 1, Monday 2... Saturday 64)
                        If bits And 2 ^ ((d + 1) Mod 7) Then days = days Or 2 ^ d
                    Next d
                    dep = -1
                    If Field(h, 20) <> "" And IsNumeric(Field(h, 20)) Then dep = CLng(Field(h, 20))
                    AddTrain setNo, Field(h, 1), Field(h, 16), days, first, last, Field(h, 3), _
                             IIf(Field(h, 19) <> "", Field(h, 19), Field(h, 8)), _
                             IIf(Field(h, 21) <> "", Field(h, 21), Field(h, 9)), dep, Field(h, 36), Field(h, 34), _
                             InStr(UCase$(Field(h, 43)), "Q") > 0, Field(h, 35), Field(h, 44), "", "", False, _
                             "train " & n
                End If
            End If
        End If
    Loop
    Close #f
End Function

Private Function CsvCells(line As String) As Variant
    ' One CSV line's cells, with quoted cells (commas and doubled quotes inside) as Python's csv module reads them.
    Dim out() As String, n As Long, i As Long, ch As String, cur As String, inQ As Boolean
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
            ReDim Preserve out(0 To n + 1)
            out(n) = cur
            n = n + 1
            cur = ""
        Else
            cur = cur & ch
        End If
    Next i
    out(n) = cur
    CsvCells = out
End Function

Private Function ListCell(v As Variant) As String
    ' An Excel cell as the app reads the list's cells: a date dd/mm/yyyy, a time HH:MM, anything else as text.
    If IsError(v) Or IsEmpty(v) Then Exit Function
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
    ReDim rows(0 To 0)
    If LCase$(Right$(path, 4)) = ".csv" Then
        f = FreeFile
        Open path For Input As #f
        Do While Not EOF(f)
            Line Input #f, line
            If nRows = 0 And Left$(line, 3) = Chr$(239) & Chr$(187) & Chr$(191) Then line = Mid$(line, 4)
            Do While (Len(line) - Len(Replace(line, """", ""))) Mod 2 = 1 And Not EOF(f)
                Line Input #f, more                  ' (a quoted cell with a line break in it)
                line = line & vbLf & more
            Loop
            If Len(line) > 0 Then                    ' (blank lines are left out, as Python's csv module does)
                ReDim Preserve rows(0 To nRows)
                rows(nRows) = CsvCells(line)
                nRows = nRows + 1
            End If
        Loop
        Close #f
    Else
        Application.ScreenUpdating = False
        Set wb = Workbooks.Open(path, False, True)
        For Each ws In wb.Worksheets
            v = ws.UsedRange.Value
            If IsArray(v) Then
                For r = 1 To UBound(v, 1)
                    If Not found And r > 20 Then Exit For
                    If Not found Then
                        For c = 1 To UBound(v, 2)
                            x = LCase$(Trim$(ListCell(v(r, c))))
                            If x = "headcode" Or x = "train id" Then found = True
                        Next c
                    End If
                    If found Then
                        ReDim Preserve rows(0 To nRows)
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
    Dim roles As Variant, names As Variant, heads() As String, col(15) As Long, i As Long, j As Long, w As Long
    Dim week(6) As Long, haveWeek As Boolean, n As Long, row As Variant, train As String
    Dim first As Date, last As Date, days As Long, full As String, number As String, sector As String
    Dim status As String, stp As String, plan As String, portion As String, d As Long, x As String, used As String
    Dim weekNames As Variant, lack As String
    ' the roles in rstools.rsid.COLUMNS' order, each with its headings (lower case)
    roles = Array("full", "number", "sector", "train", "uid", "days", "first", "last", "origin", "dest", "dep", _
                  "service", "category", "chars", "status", "stp")
    names = Array(Array("full rsid", "rsid (full)", "retail service id"), Array("rsid headcode", "rsid"), _
                  Array("business sector", "portion", "red star"), Array("headcode", "train id", "train"), _
                  Array("tsdb uid", "uid", "train uid"), Array("days", "days run"), _
                  Array("from", "valid from", "start date"), Array("to", "valid to", "end date"), _
                  Array("origin"), Array("destination"), Array("work dep", "dep", "departure"), _
                  Array("service", "service code"), Array("train category", "category"), _
                  Array("operating chars", "operating characteristics"), Array("bid/offer status", "status"), _
                  Array("stp indicator", "stp", "plan type"))
    row = rows(0)
    ReDim heads(0 To UBound(row))
    For i = 0 To UBound(row)
        heads(i) = LCase$(OneSpaced(CStr(row(i))))
    Next i
    used = "|"
    For j = 0 To 15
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
    If col(3) < 0 Then lack = lack & ", train"
    If col(6) < 0 Then lack = lack & ", first"
    If col(7) < 0 Then lack = lack & ", last"
    If col(5) < 0 And Not haveWeek Then lack = lack & ", days"
    If col(0) < 0 And col(1) < 0 Then lack = lack & ", full RSID"
    If lack <> "" Then
        ListTrains = "'" & FileNameOf(path) & "' has no " & Mid$(lack, 3) & " column, so its RSIDs could not " & _
                     "be checked. Export the RSID list with its Headcode, Days, From, To and Full RSID columns."
        Exit Function
    End If
    For n = 1 To nRows - 1
        row = rows(n)
        train = RowCell(row, col(3))
        If train <> "" And ParseDate(RowCell(row, col(6)), first) And ParseDate(RowCell(row, col(7)), last) Then
            days = 0
            If haveWeek Then
                For d = 0 To 6
                    x = LCase$(RowCell(row, week(d)))
                    If x = "y" Or x = "yes" Or x = "1" Or x = "true" Then days = days Or 2 ^ d
                Next d
            Else
                days = DaysOfCode(RowCell(row, col(5)))
            End If
            full = UCase$(Replace(RowCell(row, col(0)), " ", ""))
            number = RowCell(row, col(1))
            If FullShape(full) Then
                number = Mid$(full, 3, 4)
            ElseIf AllDigits(number) And Len(number) <= 4 Then
                number = Right$("0000" & number, 4)
            End If
            sector = RowCell(row, col(2))
            status = UCase$(RowCell(row, col(14)))
            stp = UCase$(Left$(RowCell(row, col(15)), 1))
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
            x = " " & UCase$(Replace(RowCell(row, col(13)), vbTab, " ")) & " "
            AddTrain setNo, train, RowCell(row, col(4)), days, first, last, plan, RowCell(row, col(8)), _
                     RowCell(row, col(9)), TimeOf(RowCell(row, col(10))), RowCell(row, col(11)), _
                     UCase$(RowCell(row, col(12))), InStr(x, " Q ") > 0, number, portion, full, sector, _
                     col(2) >= 0, "row " & (n + 1)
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
                     hasSector As Boolean, ref As String)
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
    ' yyyymmdd, dd/mm/yyyy, yyyy-mm-dd or dd/mm/yy (rstools.rsid._date).
    Dim p As Variant, y As Long, m As Long, dd As Long
    s = Trim$(s)
    On Error GoTo Nope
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
    ReDim rName(0 To nR - 1)
    For i = 0 To nR - 1
        rLo(i) = CLng(rows(i)(0))
        rHi(i) = CLng(rows(i)(1))
        rBrands(i) = "/" & rows(i)(2) & "/"
        rDays(i) = rows(i)(3)
        rKind(i) = rows(i)(4)
        rName(i) = rows(i)(5)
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
    ' order; 4: by UID; 5: issues by their train's place, errors first, then the issue.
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

Private Function EarlierMatch(t As Long) As Long
    ' The earlier timetable's train for t (same headcode, origin, destination, a day in common, leaving within ten
    ' minutes, of the same brand when both are known), one with an RSID first; 0 when none.
    Dim e As Long
    For e = 1 To nT
        If tSet(e) = 1 And tPlan(e) <> "C" Then
            If Left$(tTrain(e), 4) = Left$(tTrain(t), 4) And tOrigin(e) = tOrigin(t) And tDest(e) = tDest(t) And _
               (tDays(e) And tDays(t)) <> 0 Then
                If tBrand(e) = "" Or tBrand(t) = "" Or tBrand(e) = tBrand(t) Then
                    If tDep(t) < 0 Or tDep(e) < 0 Or Abs(tDep(t) - tDep(e)) <= EARLIER_NEAR Then
                        If EarlierMatch = 0 Then
                            EarlierMatch = e
                        ElseIf tNumber(e) <> "" And tNumber(EarlierMatch) = "" Then
                            EarlierMatch = e
                        End If
                    End If
                End If
            End If
        End If
    Next e
End Function

Private Function ValidFull(s As String) As Boolean
    ' Two capital letters, four digits and 00, 01 or 02.
    ValidFull = FullShape(s)
    If ValidFull Then ValidFull = (Mid$(s, 7, 1) = "0" And InStr("012", Mid$(s, 8, 1)) > 0)
End Function

Private Sub CheckAll()
    Dim order() As Long, n As Long, i As Long, t As Long, valid() As Long, nV As Long, was As Long, text As String
    Dim issues() As Long, sortedLevel() As String, sortedKind() As String, sortedTrain() As Long
    Dim sortedText() As String, line As String
    ' each train's place in the file's trains put in order, and the UIDs
    ReDim order(1 To nT)
    For t = 1 To nT
        If tSet(t) = 0 Then
            n = n + 1
            order(n) = t
        End If
    Next t
    SortBy 1, order, n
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
    ReDim valid(1 To n + 1)
    For i = 1 To n
        t = order(i)
        If Needs(t) Then
            If tNumber(t) = "" And tFull(t) = "" Then
                was = EarlierMatch(t)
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
        CheckShape valid(i)
    Next i
    CheckOtherDays valid, nV
    For i = 1 To nV
        t = valid(i)
        If HasEarlier() Then
            was = EarlierMatch(t)
            If was > 0 Then
                If tNumber(was) <> "" And tNumber(was) <> tNumber(t) Then
                    AddIssue R_CHECK, "Changed", t, "Was " & Code(was) & " in the earlier timetable (" & _
                             tTrain(was) & " " & DaysWords(tDays(was)) & "); an RSID is kept from one timetable " & _
                             "to the next wherever possible."
                End If
            End If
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
        t = iTrain(i)
        line = iLevel(i) & vbTab & iKind(i) & vbTab & tTrain(t) & vbTab & DaysWords(tDays(t)) & vbTab & Code(t) & _
               vbTab & iText(i)
        lastFound = lastFound & line & vbLf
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

Private Sub CheckNumbers(valid() As Long, nV As Long)
    ' Each number used once a day by a brand, or by an association's portions 1 and 2, each portion with its
    ' partner on every day it runs.
    Dim idx() As Long, i As Long, lo As Long, hi As Long, j As Long, k As Long, a As Long, b As Long, x As Long
    Dim dates() As Date, n As Long, q As Boolean, other As String, d As Date, partner As Boolean, s As Long
    If nV = 0 Then Exit Sub
    ReDim idx(1 To nV)
    For i = 1 To nV
        idx(i) = valid(i)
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
                   Not ((tPortion(a) = "1" And tPortion(b) = "2") Or (tPortion(a) = "2" And tPortion(b) = "1")) Then
                    n = SharedDates(a, b, dates)
                    If n > 0 Then
                        q = tQ(a) Or tQ(b)
                        If tQ(a) And Not tQ(b) Then
                            x = a: a = b: b = x      ' (listed on the Q path, the one that may share)
                        End If
                        AddIssue IIf(q, R_CHECK, R_ERROR), "Used twice", b, Code(b) & " is also on " & tTrain(a) & _
                                 " (" & DaysWords(tDays(a)) & ", " & tRef(a) & ") on " & FirstDates(dates, n) & _
                                 IIf(q, "; one is a Q path, which may share its base path's RSID.", ".")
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
                                If OnDay(b, d) Then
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
    ra = RangeOf(CLng(tNumber(a)), tBrand(a))
    rb = RangeOf(CLng(tNumber(b)), tBrand(b))
    If ra >= 0 Then sa = (rDays(ra) = "sun")
    If rb >= 0 Then sb = (rDays(rb) = "sun")
    SameNumber = (sa <> sb) And Mid$(tNumber(a), 2) = Mid$(tNumber(b), 2)
End Function

Private Sub CheckOtherDays(valid() As Long, nV As Long)
    ' Comparable trains on other days (same headcode, origin and destination, leaving within five minutes) share
    ' their RSID number.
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
                If (tDays(a) And tDays(b)) = 0 And tDep(a) >= 0 And tDep(b) >= 0 Then
                    If Abs(tDep(a) - tDep(b)) <= NEAR Then
                        If Not SameNumber(a, b) Then
                            AddIssue R_CHECK, "Other days", b, tTrain(b) & " " & DaysWords(tDays(b)) & " has " & _
                                     Code(b) & ", but " & tTrain(a) & " " & DaysWords(tDays(a)) & _
                                     " (the same journey) has " & Code(a) & ": comparable trains keep the same " & _
                                     "RSID on every day they run."
                        End If
                        Exit For
                    End If
                End If
            Next k
        Next j
        lo = hi + 1
    Loop
End Sub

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

Private Sub WriteBook(saved As String, path As String, earlier As String, summary As String)
    ' A new workbook: Summary (what was checked) and RSID Issues, the app's layout.
    Dim wb As Workbook, ws As Worksheet, sm As Worksheet, heads As Variant, c As Long, i As Long, t As Long, r As Long
    Application.ScreenUpdating = False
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
    For i = 1 To nI
        t = iTrain(i)
        r = i + 3
        ws.Cells(r, 1).Value = iLevel(i)
        ws.Cells(r, 2).Value = iKind(i)
        ws.Range(ws.Cells(r, 3), ws.Cells(r, 11)).NumberFormat = "@"
        ws.Cells(r, 3).Value = tTrain(t)
        ws.Cells(r, 4).Value = DaysWords(tDays(t))
        ws.Cells(r, 5).NumberFormat = "dd/mm/yyyy"
        ws.Cells(r, 5).Value = tFirst(t)
        ws.Cells(r, 6).NumberFormat = "dd/mm/yyyy"
        ws.Cells(r, 6).Value = tLast(t)
        ws.Cells(r, 7).Value = tOrigin(t)
        If tDep(t) >= 0 Then ws.Cells(r, 8).Value = Right$("0" & (tDep(t) \ 3600), 2) & ":" & _
                                                    Right$("0" & ((tDep(t) Mod 3600) \ 60), 2)
        ws.Cells(r, 9).Value = tDest(t)
        ws.Cells(r, 10).Value = Code(t)
        ws.Cells(r, 11).Value = iText(i)
        ws.Range(ws.Cells(r, 1), ws.Cells(r, 11)).Interior.Color = _
            HexColour(IIf(iLevel(i) = R_ERROR, "FFC7CE", "FFEB9C"))
    Next i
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
    sm.Cells(r, 1).Value = "Checked: " & FileNameOf(path)
    If earlier <> "" Then
        r = r + 1
        sm.Cells(r, 1).Value = "Earlier timetable: " & FileNameOf(earlier)
    End If
    sm.Cells(r + 1, 1).Value = "Found: " & summary
    sm.Cells(r + 2, 1).Value = "The rules are those of the Revised RSID Process from the December 2027 timetable. " & _
        "Until then only trains in an attach or divide need an RSID, so trains with none are expected in earlier " & _
        "timetables."
    If unknownBrands > 0 Then
        sm.Cells(r + 3, 1).Value = Counted(unknownBrands, "train", "trains") & " had a service code the app does " & _
            "not know, so their brand was not known: their RSIDs are checked against every GTR range."
    End If
    ws.Activate
    Application.DisplayAlerts = False
    wb.SaveAs saved, 51
    Application.DisplayAlerts = True
    wb.Close False
    Application.ScreenUpdating = True
End Sub
