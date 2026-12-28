Attribute VB_Name = "Platforms"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 5: check platform workings, as the app's Stock Tools task
' Check platform workings does (cwn_compare/workings_check.py; keep the two the same). For each day tab and
' platform, from each train's arrival (Due) to its departure: clashes, trains leaving or arriving past another in a
' shared platform, trains too long for the platform and arrivals inside the platform re-occupation margin. The
' lengths, margins and unit lengths are those the app wrote on the Data sheet. Saves a new marked copy.

Private Const CLASH As String = "Clash"
Private Const PAST As String = "Leaves past a train"
Private Const ARRIVES_PAST As String = "Arrives past a train"
Private Const TOO_LONG As String = "Too long"
Private Const MARGIN As String = "Re-occupation"
Private Const CAR_M As Double = 20.4

' A train in a platform, as a Variant array (UDT arrays do not copy the same way in every VBA host):
Private Const S_TRAIN As Long = 0, S_PLAT As Long = 1, S_NO As Long = 2, S_FRONT As Long = 3, S_ARR As Long = 4
Private Const S_LEAVE As Long = 5, S_START As Long = 6, S_END As Long = 7, S_IN As Long = 8, S_M As Long = 9
Private Const S_ROW As Long = 10      ' (0: a train of the day before's tab, still there at the start of this day)
Private Const S_ACROSS As Long = 11   ' it stays across 03:00: when it leaves on the next day's tab's clock (-1: no)
' A finding, the same way:
Private Const F_DAY As Long = 0, F_TAB As Long = 1, F_PLAT As Long = 2, F_TIME As Long = 3, F_KIND As Long = 4
Private Const F_TRAIN As Long = 5, F_OTHER As Long = 6, F_DETAIL As Long = 7, F_ROW As Long = 8, F_COL As Long = 9

Private found() As Variant
Private nFound As Long
Private lengthKey(1 To 200) As String, lengthM(1 To 200) As Double, nLengths As Long   ' (UnitMetres)
Private locked As String, nLocked As Long        ' day tabs protected with a password: listed, not marked

Public Sub CheckPlatformWorkings()
    ' The front sheet's button: the platform workings named on it, checked and saved as a new marked copy.
    Dim path As String, made As String
    If Busy("Check platform workings") Then Exit Sub
    On Error GoTo Stopped
    path = ChosenFile(5, "your platform workings", "Check platform workings")
    If path = "" Then Exit Sub
    Ready "Check platform workings"
    made = CheckWorkings(path, "")
    RunDone "Check platform workings"
    Tell made, "Check platform workings"
    Exit Sub
Stopped:                                             ' (never left with Excel's calculation off)
    Halted "Check platform workings", Err.Description
End Sub

Public Function CheckWorkings(path As String, outPath As String) As String
    ' Check one platform workings file; save the marked copy as `outPath` (blank: beside it, '... (platform
    ' checks).xlsx'). Returns the summary, or what went wrong.
    Dim wb As Workbook, ws As Worksheet, lay As Layout, station As String, tabs As Long, saved As String
    Dim stays() As Variant, n As Long, i As Long, counts(4) As Long, summary As String, d As Long
    Dim haveTab(0 To 6) As Boolean, notes As String, trains As Long
    Dim every() As Variant, nEvery As Long, dayAt(0 To 6) As Long, dayN(0 To 6) As Long   ' each day's stays, one
    Dim dayTab(0 To 6) As String, dayCol(0 To 6) As Long, p As Long, today() As Variant     ' after the other
    On Error GoTo Failed
    CheckWorkings = OpenAlready(path)
    If CheckWorkings <> "" Then Exit Function
    Application.ScreenUpdating = False
    Progress "reading the workings"
    Set wb = OpenInput(path, True)
    station = StationOf(wb)
    nFound = 0
    nLengths = 0
    locked = ""
    nLocked = 0
    ReDim found(0 To 0)
    ReDim every(0 To 0)
    For Each ws In wb.Worksheets                     ' the first tab of each day with a cars column (day_tabs)
        d = DayOfTab(ws.Name)
        If d >= 0 Then
            If Not haveTab(d) Then
                If FindLayout(ws, lay) Then
                    If lay.cCars > 0 Then
                        haveTab(d) = True
                        tabs = tabs + 1
                        n = ReadStays(ws, lay, stays)
                        trains = trains + n
                        dayAt(d) = nEvery                 ' (item by item: an array assigned whole is shared in
                        dayN(d) = n                       ' LibreOffice and copied in Excel)
                        ReDim Preserve every(0 To nEvery + n)
                        For i = 1 To n
                            every(nEvery + i) = stays(i)
                        Next i
                        nEvery = nEvery + n
                        dayTab(d) = ws.Name
                        dayCol(d) = lay.cPlat
                    End If
                End If
            End If
        End If
    Next ws
    For d = 0 To 6                                   ' each day with the day before's trains that stay across 03:00
        If haveTab(d) Then                           ' (workings_check.carried_over)
            Progress "checking the trains: " & dayTab(d)
            p = (d + 6) Mod 7
            n = dayN(d)
            ReDim today(0 To n + IIf(haveTab(p) And p <> d, dayN(p), 0))
            For i = 1 To n
                today(i) = every(dayAt(d) + i)
            Next i
            If haveTab(p) And p <> d Then
                For i = 1 To dayN(p)
                    If every(dayAt(p) + i)(S_ACROSS) >= 0 Then
                        n = n + 1
                        today(n) = CarriedStay(every(dayAt(p) + i))
                    End If
                Next i
            End If
            CheckTab d, dayTab(d), dayCol(d), today, n, station
        End If
    Next d
    If tabs = 0 Then
        wb.Close False
        Application.ScreenUpdating = True
        CheckWorkings = "No platform workings day tabs (MO, TO, WO, ThO, FO, SO, SuO) were found in " & _
                        FileNameOf(path) & "."
        Exit Function
    End If
    Progress "marking the copy"
    SortFindings
    MarkCells wb
    WriteList wb, station
    saved = outPath
    If saved = "" Then saved = NewPath(path, "platform checks")
    SaveNew wb, saved                                ' (a new file: the planner's own is opened read-only)
    Application.ScreenUpdating = True
    For i = 1 To nFound
        Select Case found(i)(F_KIND)
            Case CLASH: counts(0) = counts(0) + 1
            Case PAST: counts(1) = counts(1) + 1
            Case ARRIVES_PAST: counts(2) = counts(2) + 1
            Case TOO_LONG: counts(3) = counts(3) + 1
            Case MARGIN: counts(4) = counts(4) + 1
        End Select
    Next i
    summary = Join(Parts(counts), ", ")
    If summary = "" Then summary = "nothing found"
    If trains = 0 Then notes = vbLf & "Nothing was checked: no train on the day tabs has a platform and times."
    If DataValue("length", station, "", 4, "") = "" Then     ' (the app's notes, workings_check.run)
        notes = notes & vbLf & "Note: no platform lengths are kept for " & station & ", so lengths were not checked."
    End If
    If DataValue("margin", station, "", 4, "") = "" And DataValue("unread", station, "", 4, "") <> "" Then
        notes = notes & vbLf & "Note: this workbook was made without the TPRs' re-occupation margins for " & _
                station & ", so " & Minutes(Val(CStr(DataValue("setting", "default_margin", "", 3, 3)))) & _
                " was used. Ask whoever makes it to add the TPR to the app again, then make the workbook again."
    ElseIf DataValue("margin", station, "", 4, "") = "" Then
        notes = notes & vbLf & "Note: the TPRs kept give no platform re-occupation margin for " & station & ", so " & _
                Minutes(Val(CStr(DataValue("setting", "default_margin", "", 3, 3)))) & " was used."
    End If
    If nLocked > 0 Then
        notes = notes & vbLf & LockedSaid("The", locked, "marked") & " The Platform Checks sheet lists every finding."
    End If
    CheckWorkings = "Checked " & Plural(tabs, "day tab") & " of the " & station & " workings: " & summary & "." & _
                    notes & vbLf & "Saved: " & saved
    Exit Function
Failed:
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    CheckWorkings = CouldNot("The platform workings could not be checked", Err.Description)
    CloseQuietly wb
End Function

Private Function Parts(counts() As Long) As Variant
    Dim out() As String, n As Long, words As Variant, i As Long
    words = Array(Array("clash", "clashes"), Array("train leaving past another", "trains leaving past another"), _
                  Array("train arriving past another", "trains arriving past another"), _
                  Array("platform too short", "platforms too short"), _
                  Array("arrival inside the re-occupation margin", "arrivals inside the re-occupation margin"))
    ReDim out(0 To 4)
    For i = 0 To 4
        If counts(i) > 0 Then
            out(n) = Plural(counts(i), CStr(words(i)(0)), CStr(words(i)(1)))
            n = n + 1
        End If
    Next i
    If n = 0 Then
        Parts = Array()
    Else
        ReDim Preserve out(0 To n - 1)
        Parts = out
    End If
End Function

Private Function Roll(t As Long) As Long
    If t >= 0 And t < DAY_FROM Then Roll = t + 1440 Else Roll = t
End Function

Private Function UnitMetres(ByVal cls As String, ByVal cars As Long) As Double
    ' LengthOf, each class and number of cars worked out once a run (the Data sheet is searched for each).
    Dim i As Long, key As String
    key = cls & "|" & cars
    For i = 1 To nLengths
        If lengthKey(i) = key Then
            UnitMetres = lengthM(i)
            Exit Function
        End If
    Next i
    UnitMetres = LengthOf(cls, cars)
    If nLengths = UBound(lengthKey) Then Exit Function
    nLengths = nLengths + 1
    lengthKey(nLengths) = key
    lengthM(nLengths) = UnitMetres
End Function

Private Function LengthOf(cls As String, cars As Long) As Double
    ' A unit's length: the fleet data's for its class (per car where the fleet's car count differs), else its
    ' cars at 20.4 m (workings_check._unit_metres).
    Dim key As Variant, m As Variant, fc As Variant
    For Each key In Array(cls, Left$(cls, 3))
        m = DataValue("fleet", CStr(key), "", 3, 0)
        If Val(CStr(m)) > 0 Then
            fc = DataValue("fleet", CStr(key), "", 4, 0)
            If Val(CStr(fc)) <= 0 Then fc = cars
            If Val(CStr(fc)) <= 0 Then fc = 1
            If cars > 0 Then
                LengthOf = Val(CStr(m)) / Val(CStr(fc)) * cars
            Else
                LengthOf = Val(CStr(m))
            End If
            Exit Function
        End If
    Next key
    If cars > 0 Then LengthOf = cars * CAR_M Else LengthOf = 4 * CAR_M
End Function

Private Function ReadStays(ws As Worksheet, lay As Layout, stays() As Variant) As Long
    ' The trains of one day tab in their platforms (workings_check.stays), grouped into blocks as the app groups
    ' a tab's rows (model.build_sheet).
    Dim r As Long, last As Long, n As Long, outId As String, dest As String, berthRow As Boolean
    Dim mainRow As Long, isBerth As Boolean, fromBerth As Boolean, metres As Double
    Dim grid As Variant
    ReDim stays(0 To 0)
    last = LastTextRow(ws)
    ReadGrid ws, last, lay.lastCol, grid
    mainRow = 0
    For r = lay.headRow + 1 To last + 1
        If r > last Then
            If mainRow > 0 Then AddStay grid, lay, stays, n, mainRow, isBerth, fromBerth, metres
            Exit For
        End If
        If IsFooterStart(grid, r, lay) Then
            If mainRow > 0 Then AddStay grid, lay, stays, n, mainRow, isBerth, fromBerth, metres
            mainRow = 0
            Exit For
        End If
        If RowHasData(grid, r, lay) Then
            outId = GridText(grid, r, lay.cId)
            dest = LCase$(GridText(grid, r, lay.cDest))
            berthRow = (outId = "" And Left$(dest, 5) = "berth")
            If outId <> "" Or mainRow = 0 Or (berthRow And (GridText(grid, r, lay.cInId) <> "" Or Not isBerth)) Then
                If mainRow > 0 Then AddStay grid, lay, stays, n, mainRow, isBerth, fromBerth, metres
                mainRow = r
                isBerth = (outId = "")
                fromBerth = False
                metres = 0
            End If
            If GridText(grid, r, lay.cUnit) <> "" Then
                metres = metres + UnitMetres(UnitClass(GridText(grid, r, lay.cUnit)), FirstNumber(GridText(grid, r, lay.cCars)))
                If LCase$(GridText(grid, r, lay.cFrom)) = "berth" Then fromBerth = True
            ElseIf r = mainRow And LCase$(GridText(grid, r, lay.cFrom)) = "berth" Then
                fromBerth = True
            End If
        End If
    Next r
    ReadStays = n
End Function

Private Function TimeAt(grid As Variant, r As Long, c As Long) As Long
    ' A time cell as minutes after midnight, read as the app reads it (rstools.clock.cwn_text, then cwn_minutes:
    ' '0550' and '2359' typed as text, and midnight kept as the number 0, are times); -1 when there is none.
    TimeAt = -1
    If c > 0 Then TimeAt = TimeMinutes(DfTimeText(grid(r, c), "."))
End Function

Private Sub AddStay(grid As Variant, lay As Layout, stays() As Variant, n As Long, mainRow As Long, _
                    isBerth As Boolean, fromBerth As Boolean, metres As Double)
    Dim plat As String, num As String, due As Long, leaves As Long, s(0 To 11) As Variant
    s(S_ACROSS) = -1
    plat = UCase$(GridText(grid, mainRow, lay.cPlat))
    num = LeadingNumber(plat)
    If num = "" Or Len(num) > 2 Then Exit Sub
    due = Roll(TimeAt(grid, mainRow, lay.cDue))
    leaves = Roll(TimeAt(grid, mainRow, lay.cTime))
    If isBerth Then
        If due < 0 Then Exit Sub
        s(S_ARR) = due
        s(S_LEAVE) = DAY_TO
    Else
        If leaves < 0 Then Exit Sub
        If fromBerth Then
            s(S_ARR) = DAY_FROM
        ElseIf due >= 0 Then
            s(S_ARR) = due
        Else
            s(S_ARR) = leaves
        End If
        s(S_LEAVE) = leaves
        If s(S_LEAVE) < s(S_ARR) Then s(S_LEAVE) = s(S_ARR)
        If Not fromBerth And due >= 1440 And leaves < due Then   ' due after midnight, leaving after 03:00: there to
            s(S_ACROSS) = leaves                                 ' the end of its day, and at the start of the next
            s(S_LEAVE) = DAY_TO
        End If
    End If
    s(S_TRAIN) = UCase$(GridText(grid, mainRow, lay.cId))
    If s(S_TRAIN) = "" Then s(S_TRAIN) = UCase$(GridText(grid, mainRow, lay.cInId))
    s(S_PLAT) = plat
    s(S_NO) = num
    s(S_FRONT) = (Mid$(plat, Len(num) + 1, 1) = "F")
    s(S_START) = fromBerth And Not isBerth
    s(S_END) = isBerth
    s(S_IN) = LCase$(GridText(grid, mainRow, lay.cInId))
    s(S_M) = Round(metres, 1)
    s(S_ROW) = mainRow
    n = n + 1
    ReDim Preserve stays(0 To n)
    stays(n) = s
End Sub

Private Function CarriedStay(ByVal s As Variant) As Variant
    ' The day before's train that stays across 03:00, as it stands at the start of this day: from the start of the
    ' day until it leaves, with no row on this tab (a copy of its own: the day before's stay is left as it is).
    Dim c(0 To 11) As Variant, i As Long
    For i = 0 To 11
        c(i) = s(i)
    Next i
    c(S_ARR) = DAY_FROM
    c(S_LEAVE) = s(S_ACROSS)
    c(S_START) = True
    c(S_ACROSS) = -1
    c(S_ROW) = 0
    CarriedStay = c
End Function

Private Function TillText(s As Variant) As String
    If s(S_END) Then TillText = "the end of the day" Else TillText = Clock(s(S_LEAVE))
End Function

Private Sub AddFinding(ByVal day As Long, ByVal tabName As String, ByVal platCol As Long, ByVal kind As String, _
                       s As Variant, ByVal other As String, ByVal atTime As Long, ByVal detail As String)
    ' (ByVal: the callers pass a stay's Variant items, which a typed ByRef argument refuses)
    nFound = nFound + 1
    If nFound > UBound(found) Then
        ReDim Preserve found(0 To 2 * nFound)
    End If
    found(nFound) = Array(day, tabName, s(S_PLAT), atTime, kind, s(S_TRAIN), other, detail, s(S_ROW), platCol)
End Sub

Private Function Minutes(m As Double) As String
    If m - Int(m) >= 0.5 Then
        Minutes = CStr(Int(m)) & ChrW(189) & " minutes"
    Else
        Minutes = Plural(CLng(Int(m)), "minute")
    End If
End Function

Private Sub CheckTab(day As Long, tabName As String, platCol As Long, stays() As Variant, n As Long, station As String)
    ' One day tab's findings (workings_check.check_tab): platform by platform, in order of arrival.
    Dim order() As Long, i As Long, j As Long, k As Long, t As Long, g0 As Long, g1 As Long
    Dim a As Variant, b As Variant, back As Variant, fr As Variant, dividing As Boolean
    Dim plen As Double, total As Double, others As String, cnt As Long
    Dim mins As Double, words As String, src As String, best As Long, gap As Long
    If n = 0 Then Exit Sub
    ReDim order(1 To n)
    For i = 1 To n
        order(i) = i
    Next i
    For i = 2 To n                                   ' a stable sort: platform, then arrival, then departure
        t = order(i)
        j = i - 1
        Do While j >= 1
            If SortsBefore(stays(t), stays(order(j))) Then
                order(j + 1) = order(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        order(j + 1) = t
    Next i
    g0 = 1
    Do While g0 <= n
        g1 = g0
        Do While g1 < n
            If stays(order(g1 + 1))(S_NO) <> stays(order(g0))(S_NO) Then Exit Do
            g1 = g1 + 1
        Loop
        For i = g0 To g1
            Tick i, n
            a = stays(order(i))
            For j = i + 1 To g1
                b = stays(order(j))
                If b(S_ARR) < a(S_LEAVE) And Not (a(S_LEAVE) <= b(S_ARR) Or b(S_LEAVE) <= a(S_ARR)) Then
                    dividing = (a(S_IN) <> "" And a(S_IN) = b(S_IN))
                    If a(S_FRONT) = b(S_FRONT) And Not dividing Then
                        AddFinding day, tabName, platCol, CLASH, b, a(S_TRAIN), b(S_ARR), "In platform " & b(S_NO) & " while " & _
                            a(S_TRAIN) & " is there (" & Clock(a(S_ARR)) & " to " & TillText(a) & "), not shown sharing it."
                    ElseIf a(S_FRONT) <> b(S_FRONT) Then
                        If a(S_FRONT) Then
                            back = b: fr = a
                        Else
                            back = a: fr = b
                        End If
                        If fr(S_ARR) < back(S_LEAVE) And back(S_LEAVE) < fr(S_LEAVE) And Not back(S_END) Then
                            AddFinding day, tabName, platCol, PAST, back, fr(S_TRAIN), back(S_LEAVE), "Leaves platform " & back(S_PLAT) & _
                                " at " & Clock(back(S_LEAVE)) & " while " & fr(S_TRAIN) & " stands in front of it in " & _
                                fr(S_PLAT) & " until " & TillText(fr) & "."
                        End If
                        If Not back(S_START) And fr(S_ARR) < back(S_ARR) And back(S_ARR) < fr(S_LEAVE) Then
                            AddFinding day, tabName, platCol, ARRIVES_PAST, back, fr(S_TRAIN), back(S_ARR), "Arrives in platform " & _
                                back(S_PLAT) & " at " & Clock(back(S_ARR)) & " past " & fr(S_TRAIN) & ", already in " & _
                                fr(S_PLAT) & "."
                        End If
                    End If
                End If
            Next j
        Next i
        plen = Val(CStr(DataValue("length", station, stays(order(g0))(S_NO), 4, 0)))
        If plen > 0 Then
            For i = g0 To g1
                b = stays(order(i))
                total = 0: others = "": cnt = 0
                For j = g0 To g1
                    a = stays(order(j))
                    If (a(S_ARR) <= b(S_ARR) And b(S_ARR) < a(S_LEAVE)) Or j = i Then
                        total = total + a(S_M)
                        cnt = cnt + 1
                        If j <> i Then others = others & IIf(others = "", "", ", ") & a(S_TRAIN)
                    End If
                Next j
                If cnt > 1 And total > plen + 0.5 Then
                    AddFinding day, tabName, platCol, TOO_LONG, b, "", b(S_ARR), "With " & others & " the trains in platform " & _
                        b(S_NO) & " are " & Format$(Round(total, 0), "0") & " m long; the platform is " & _
                        Format$(Round(plen, 0), "0") & " m."   ' (Round: half to even, as Python's :.0f)
                End If
            Next i
        End If
        mins = Val(CStr(DataValue("margin", station, stays(order(g0))(S_NO), 4, -1)))
        If mins < 0 Then
            mins = Val(CStr(DataValue("setting", "default_margin", "", 3, 3)))
            src = "the default re-occupation margin"
        Else
            src = "the TPR's re-occupation margin"
        End If
        For i = g0 To g1
            b = stays(order(i))
            If Not b(S_START) Then
                best = 0
                For j = g0 To g1
                    If j <> i Then
                        a = stays(order(j))
                        If Not a(S_END) And a(S_LEAVE) <= b(S_ARR) And Not (a(S_IN) <> "" And a(S_IN) = b(S_IN)) Then
                            If best = 0 Then
                                best = j
                            ElseIf a(S_LEAVE) > stays(order(best))(S_LEAVE) Then
                                best = j
                            End If
                        End If
                    End If
                Next j
                If best > 0 Then
                    a = stays(order(best))
                    gap = b(S_ARR) - a(S_LEAVE)
                    If gap < mins Then
                        AddFinding day, tabName, platCol, MARGIN, b, a(S_TRAIN), b(S_ARR), "Arrives in platform " & b(S_NO) & " " & _
                            Plural(gap, "minute") & " after " & a(S_TRAIN) & " leaves; " & src & " is " & Minutes(mins) & "."
                    End If
                End If
            End If
        Next i
        g0 = g1 + 1
    Loop
End Sub

Private Function SortsBefore(x As Variant, y As Variant) As Boolean
    If x(S_NO) <> y(S_NO) Then
        SortsBefore = (x(S_NO) < y(S_NO))
    ElseIf x(S_ARR) <> y(S_ARR) Then
        SortsBefore = (x(S_ARR) < y(S_ARR))
    Else
        SortsBefore = (x(S_LEAVE) < y(S_LEAVE))
    End If
End Function

Private Sub SortFindings()
    ' In order of day, then time, platform and check (as the app lists them); a stable sort.
    Dim i As Long, keys() As String, idx() As Long, sorted() As Variant
    If nFound < 2 Then Exit Sub
    ReDim keys(0 To nFound - 1)
    ReDim idx(0 To nFound - 1)
    ReDim sorted(0 To nFound)
    For i = 1 To nFound
        keys(i - 1) = NumKey(CLng(found(i)(F_DAY))) & NumKey(CLng(found(i)(F_TIME))) & found(i)(F_PLAT) & Chr$(1) & _
                      found(i)(F_KIND)
    Next i
    SortKeys keys, idx, nFound
    For i = 1 To nFound
        sorted(i) = found(idx(i - 1) + 1)
    Next i
    For i = 1 To nFound
        found(i) = sorted(i)
    Next i
End Sub

Private Function FillOf(kind As String) As Long
    If kind = MARGIN Then FillOf = HexColour("FFEB9C") Else FillOf = HexColour("FFC7CE")
End Function

Private Sub MarkCells(wb As Workbook)
    ' Each train found: its platform cell filled (the first check's colour) with a note of every check on it.
    Dim i As Long, j As Long, text As String, key As String, c As Range, tabKey As String, nextOf() As Long
    Dim firstAt As Long, lastAt As Long, first() As Boolean
    ReDim nextOf(0 To nFound)                        ' the next finding on the same train's cell
    ReDim first(0 To nFound)
    DfMapReset
    firstAt = DfMapNew()
    For i = 1 To nFound
        key = found(i)(F_TAB) & "!" & found(i)(F_ROW)
        lastAt = DfNum(firstAt, key)
        If lastAt = 0 Then first(i) = True Else nextOf(lastAt) = i
        DfPut firstAt, key, i
    Next i
    For i = 1 To nFound
        tabKey = "|" & found(i)(F_TAB) & "|"
        If first(i) And found(i)(F_ROW) > 0 And InStr("|" & Replace(locked, ", ", "|") & "|", tabKey) = 0 Then
            Tick i, nFound
            If Not Writable(wb.Worksheets(found(i)(F_TAB))) Then   ' (protected with a password: listed only)
                locked = locked & IIf(locked = "", "", ", ") & found(i)(F_TAB)
                nLocked = nLocked + 1
            Else
                text = ""
                j = i
                Do While j > 0
                    text = text & IIf(text = "", "", vbLf) & found(j)(F_KIND) & ": " & found(j)(F_DETAIL)
                    j = nextOf(j)
                Loop
                Set c = wb.Worksheets(found(i)(F_TAB)).Cells(found(i)(F_ROW), found(i)(F_COL))
                c.Interior.Color = FillOf(CStr(found(i)(F_KIND)))
                Note c, text
            End If
        End If
    Next i
End Sub

Private Sub WriteList(wb As Workbook, station As String)
    ' The Platform Checks sheet: a heading, a note, then a row for each finding (the app's layout).
    Dim ws As Worksheet, i As Long, heads As Variant, c As Long, vals As Variant
    ReDim vals(1 To nFound + 1, 1 To 7)
    If wb.ProtectStructure Then                      ' (a book whose sheets are locked without a password)
        On Error Resume Next
        wb.Unprotect ""
        On Error GoTo 0
    End If
    Set ws = wb.Worksheets.Add(After:=wb.Worksheets(wb.Worksheets.Count))
    ws.Name = FreeSheetName(wb, "Platform Checks")  ' (a checked copy checked again keeps its first list)
    PutText ws.Cells(1, 1), station & " platform workings " & ChrW(8211) & " platform checks"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 13
    ws.Cells(2, 1).Value = "Clashes, trains leaving or arriving past another, trains too long for the platform and " & _
        "arrivals inside the platform re-occupation margin. Each train is marked on its platform cell, with a note " & _
        "saying why."
    ws.Cells(2, 1).Font.Italic = True
    heads = Array("Day", "Platform", "Time", "Check", "Train", "Other train", "Details")
    For c = 0 To 6
        ws.Cells(3, c + 1).Value = heads(c)
        ws.Cells(3, c + 1).Font.Bold = True
    Next c
    If nFound = 0 Then ws.Cells(4, 1).Value = "None identified"
    For i = 1 To nFound
        vals(i, 1) = DayName(CLng(found(i)(F_DAY)))
        vals(i, 2) = CStr(found(i)(F_PLAT))
        vals(i, 3) = Clock(CLng(found(i)(F_TIME)))
        vals(i, 4) = CStr(found(i)(F_KIND))
        vals(i, 5) = CStr(found(i)(F_TRAIN))         ' (text from the workings: never a formula or number)
        vals(i, 6) = CStr(found(i)(F_OTHER))
        vals(i, 7) = CStr(found(i)(F_DETAIL))
    Next i
    PutBlock ws, 4, 1, vals, nFound, 7
    i = 1
    Do While i <= nFound                             ' (rows of one colour filled together)
        c = i
        Do While c < nFound
            If FillOf(CStr(found(c + 1)(F_KIND))) <> FillOf(CStr(found(i)(F_KIND))) Then Exit Do
            c = c + 1
        Loop
        ws.Range(ws.Cells(i + 3, 1), ws.Cells(c + 3, 7)).Interior.Color = FillOf(CStr(found(i)(F_KIND)))
        i = c + 1
    Loop
    ws.Columns(1).ColumnWidth = 12
    ws.Columns(4).ColumnWidth = 20
    ws.Columns(7).ColumnWidth = 90
End Sub

Public Function PlatformsLastFindings() As String
    ' The last check's findings, a line each (day, platform, time, check, train, other train, details, the tab and
    ' row of the cell marked, tab-separated): for packaging/macro_check_fn5.py, which compares them with the app's.
    Dim i As Long, out As String
    For i = 1 To nFound
        out = out & DayName(found(i)(F_DAY)) & vbTab & found(i)(F_PLAT) & vbTab & Clock(found(i)(F_TIME)) & vbTab & _
              found(i)(F_KIND) & vbTab & found(i)(F_TRAIN) & vbTab & found(i)(F_OTHER) & vbTab & _
              found(i)(F_DETAIL) & vbTab & found(i)(F_TAB) & vbTab & found(i)(F_ROW) & vbLf
    Next i
    PlatformsLastFindings = out
End Function

Public Sub ReadyPlatforms()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
