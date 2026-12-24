Attribute VB_Name = "Berthing"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 2: berthing arrangements at the bottom of each day tab of
' platform workings, as the app's Stock Tools task Add berthing to platform workings does it
' (cwn_compare/workings_berthing.py; keep the two the same). Platforms: the units berthed there, added up by the
' train they work next and checked against the next day's tab. Sidings: the units standing there at the end of the
' day, carried through the week, each with the next train that takes it out; the road comes from an STP XML when
' one is chosen, else the roads are filled in order. Saves a new copy; the planner's own file is never changed.

' a block of rows (one train, or the units berthed by one train)
Private Const B_BERTH As Long = 0, B_PLAT As Long = 1, B_TIME As Long = 2, B_DEST As Long = 3, B_ID As Long = 4
Private Const B_OP As Long = 5, B_START As Long = 6, B_END As Long = 7, B_UNITS As Long = 8, B_NW As Long = 9
' a unit row of a block
Private Const U_ROW As Long = 0, U_UNIT As Long = 1, U_CARS As Long = 2, U_OP As Long = 3, U_FROM As Long = 4
Private Const U_DEP As Long = 5, U_PORTION As Long = 6
' a unit in a section line
Private Const N_CARS As Long = 0, N_CLS As Long = 1, N_OP As Long = 2, N_TIME As Long = 3, N_DAY As Long = 4
Private Const N_MIN As Long = 5, N_RP As Long = 6, N_SRC As Long = 7
' a move into or out of a siding
Private Const M_MIN As Long = 0, M_ARR As Long = 1, M_SID As Long = 2, M_CLS As Long = 3, M_OP As Long = 4
Private Const M_CARS As Long = 5, M_TIME As Long = 6

Private Const SEP As String = "|"
Private Const TOO_MANY As String = "TOO MANY"

' the station's layout (workings_berthing.LAYOUTS)
Private stName As String, stPlats As Variant, stSidLoc As Variant, stSidTip As Variant, stSidRoads As Variant
Private stLabelCol As Long, stTextCol As Long, stSidTextCol As Long, stMergeA As Long, stMergeB As Long
Private stSidTextTo As Long, stGapBefore As Long, stGapBetween As Long, stSunday As String, stTlk As Boolean
Private stJoiner As String

' the day tabs (index = day, 0 Monday): what was read of each
Private tabName(6) As String, tabBlocks(6) As Variant, tabFooter(6) As Variant, tabHead(6) As Long
Private tabMaxCol(6) As Long, tabLastRow(6) As Long, tabFirstRow(6) As Long, haveTab(6) As Boolean
Private tabOrder() As Long, nTabs As Long

' the last run's lines to check and section lines, a line each (module Collections do not last from one call to
' the next in LibreOffice)
Private logText As String, logCount As Long, madeText As String
Private checksSheet As String          ' the sheet of the saved copy every CHECK, Note and DIFFERENT line is on
Private xdAll() As Variant, xdN As Long  ' the XML's unit diagrams (ReadDiagram), while the roads are worked out
Private roads As Long                  ' a map: road key -> road index (0: no XML)
Private guessed As Long, nGuessed As Long  ' a map: 'day|siding road' -> the units put there by guess; how many units
Private Const GUESS_NOTE As String = "Check the road"  ' how a guessed road's note starts (workings_berthing.GUESS_NOTE)

' Maps (key -> value, in the order the keys were first added), for these functions only. Excel's
' Scripting.Dictionary is not used: LibreOffice, where packaging/macro_check_fn2.py runs these macros, cannot
' store arrays in one or change one of its values. Each key is found through a table of chains by a hash of it.
Private Const BUCKETS As Long = 4093
Private gBucket() As Long, gChain() As Long, gMapOf() As Long
Private gKey() As String, gVal() As Variant, gNext() As Long, gSlots As Long, gNB As Long   ' gNB: the table's size (MapsGrow)
Private gHead() As Long, gTail() As Long, gCount() As Long, gMaps As Long

Public Sub AddBerthingInfo()
    ' The front sheet's button: the platform workings (row 5) and, for the siding roads, the STP XML (row 9).
    Dim path As String, xmlPath As String, said As String
    If Busy("Add berthing to platform workings") Then Exit Sub
    On Error GoTo Stopped
    path = ChosenFile(5, "your platform workings", "Add berthing to platform workings")
    If path = "" Then Exit Sub
    xmlPath = FrontPath(9)
    If xmlPath <> "" And Not Exists(xmlPath) Then
        Tell NoFile(xmlPath), "Add berthing to platform workings"
        Exit Sub
    End If
    Ready "Add berthing to platform workings"
    said = BerthingFor(path, xmlPath, "")
    RunDone "Add berthing to platform workings"
    If logCount > 0 Then said = said & vbLf & vbLf & Checks()
    Tell said, "Add berthing to platform workings"
    Exit Sub
Stopped:                                             ' (never left with Excel's calculation off)
    Halted "Add berthing to platform workings", Err.Description
End Sub

Private Function Checks() As String
    ' The lines to check, as the app's log gives them: the first few in the message (Excel cuts a message at about
    ' 1,000 characters), every one on the checks sheet of the saved copy.
    Dim i As Long, out As String, lines As Variant
    lines = Split(logText, vbLf)
    For i = 0 To logCount - 1
        If i >= 8 Or Len(out) + Len(lines(i)) > 600 Then
            out = out & vbLf & "(" & Plural(logCount - i, "more line")
            If checksSheet <> "" Then out = out & ": every line is on the " & checksSheet & " sheet of the saved copy"
            out = out & ".)"
            Exit For
        End If
        out = out & IIf(out = "", "", vbLf) & lines(i)
    Next i
    Checks = out
End Function

Private Sub WriteChecks(wb As Workbook)
    ' Every CHECK, Note and DIFFERENT line on a sheet of its own at the end of the saved copy (checksSheet), as the
    ' app's log lists them. Left out where the book's structure is protected with a password.
    Dim ws As Worksheet, lines As Variant, i As Long, vals As Variant
    checksSheet = ""
    If logCount = 0 Then Exit Sub
    If wb.ProtectStructure Then
        On Error Resume Next
        wb.Unprotect ""
        On Error GoTo 0
        If wb.ProtectStructure Then Exit Sub
    End If
    lines = Split(logText, vbLf)
    Set ws = wb.Worksheets.Add(After:=wb.Worksheets(wb.Worksheets.Count))
    ws.Name = FreeSheetName(wb, "Berthing checks")
    ws.Cells(1, 1).Value = "Lines to check"
    ws.Cells(1, 1).Font.Bold = True
    ReDim vals(1 To logCount, 1 To 1)
    For i = 0 To logCount - 1
        vals(i + 1, 1) = CStr(lines(i))
    Next i
    PutBlock ws, 2, 1, vals, logCount, 1
    ws.Columns(1).ColumnWidth = 120
    checksSheet = ws.Name
End Sub

Public Function BerthingLastLog() As String
    ' The last run's CHECK, Note and DIFFERENT lines, a line each (for packaging/macro_check_fn2.py).
    BerthingLastLog = logText
End Function

Public Function BerthingLastSections() As String
    ' The last run's section lines as written (tab, row, label column, label, text column, text and
    ' its note; tab-separated).
    BerthingLastSections = madeText
End Function

Private Sub MapsReset()
    gSlots = 0
    gMaps = 0
    gNB = BUCKETS
    ReDim gBucket(0 To gNB - 1)
    ReDim gChain(0 To 255)
    ReDim gMapOf(0 To 255)
    ReDim gKey(0 To 255)
    ReDim gVal(0 To 255)
    ReDim gNext(0 To 255)
    ReDim gHead(0 To 31)
    ReDim gTail(0 To 31)
    ReDim gCount(0 To 31)
End Sub

Private Function MapNew() As Long
    gMaps = gMaps + 1
    If gMaps > UBound(gHead) Then
        ReDim Preserve gHead(0 To 2 * gMaps)
        ReDim Preserve gTail(0 To 2 * gMaps)
        ReDim Preserve gCount(0 To 2 * gMaps)
    End If
    gHead(gMaps) = 0
    gTail(gMaps) = 0
    gCount(gMaps) = 0
    MapNew = gMaps
End Function

Private Function HashOf(m As Long, key As String) As Long
    Dim i As Long, h As Long
    h = m Mod gNB
    For i = 1 To Len(key)
        h = (h * 31 + (AscW(Mid$(key, i, 1)) And 65535)) Mod gNB
    Next i
    HashOf = h
End Function

Private Function MapSlot(m As Long, key As String) As Long
    Dim n As Long
    n = gBucket(HashOf(m, key))
    Do While n > 0
        If gMapOf(n) = m Then
            If StrComp(gKey(n), key, vbBinaryCompare) = 0 Then
                MapSlot = n
                Exit Function
            End If
        End If
        n = gChain(n)
    Loop
End Function

Private Function MapHas(m As Long, key As String) As Boolean
    MapHas = (MapSlot(m, key) > 0)
End Function

Private Function MapGet(m As Long, key As String, Optional fallback As Variant) As Variant
    Dim n As Long
    n = MapSlot(m, key)
    If n > 0 Then MapGet = gVal(n) Else MapGet = fallback
End Function

Private Function MapNewSlot(m As Long, key As String) As Long
    Dim h As Long
    gSlots = gSlots + 1
    If gSlots > UBound(gKey) Then
        ReDim Preserve gKey(0 To 2 * gSlots)
        ReDim Preserve gVal(0 To 2 * gSlots)
        ReDim Preserve gNext(0 To 2 * gSlots)
        ReDim Preserve gChain(0 To 2 * gSlots)
        ReDim Preserve gMapOf(0 To 2 * gSlots)
    End If
    gKey(gSlots) = key
    gNext(gSlots) = 0
    gMapOf(gSlots) = m
    h = HashOf(m, key)
    gChain(gSlots) = gBucket(h)
    gBucket(h) = gSlots
    If gTail(m) > 0 Then gNext(gTail(m)) = gSlots Else gHead(m) = gSlots
    gTail(m) = gSlots
    gCount(m) = gCount(m) + 1
    MapNewSlot = gSlots
    If gSlots > 2 * gNB Then MapsGrow
End Function

Private Sub MapsGrow()
    ' A larger table once there are twice as many entries as places (5.0.6), so lookups stay quick on large
    ' workings, as DiffRead's maps do (MpGrow).
    Dim n As Long, h As Long
    gNB = 2 * gNB + 1
    ReDim gBucket(0 To gNB - 1)
    For n = 1 To gSlots
        h = HashOf(gMapOf(n), gKey(n))
        gChain(n) = gBucket(h)
        gBucket(h) = n
    Next n
End Sub

Private Sub MapSet(m As Long, key As String, v As Variant)
    Dim n As Long
    n = MapSlot(m, key)
    If n = 0 Then n = MapNewSlot(m, key)
    gVal(n) = v
End Sub

Private Sub MapSum(m As Long, key As String, v As Long)
    ' A number added to the key's value (0 to start with).
    Dim n As Long
    n = MapSlot(m, key)
    If n = 0 Then
        n = MapNewSlot(m, key)
        gVal(n) = 0
    End If
    gVal(n) = gVal(n) + v
End Sub

Private Sub MapPush(m As Long, key As String, item As Variant)
    ' An item added to the end of the key's list.
    Dim n As Long, items As Variant
    n = MapSlot(m, key)
    If n = 0 Then
        n = MapNewSlot(m, key)
        items = Array()
    Else
        items = gVal(n)
    End If
    ReDim Preserve items(0 To UBound(items) + 1)
    items(UBound(items)) = item
    gVal(n) = items
End Sub

Private Function MapCount(m As Long) As Long
    MapCount = gCount(m)
End Function

Private Function MapKeys(m As Long) As Variant
    ' The keys, in the order they were added (an empty array for none).
    Dim out() As Variant, n As Long, i As Long
    If gCount(m) = 0 Then
        MapKeys = Array()
        Exit Function
    End If
    ReDim out(0 To gCount(m) - 1)
    n = gHead(m)
    Do While n > 0
        out(i) = gKey(n)
        i = i + 1
        n = gNext(n)
    Loop
    MapKeys = out
End Function

Private Function MapItems(m As Long) As Variant
    Dim out() As Variant, n As Long, i As Long
    If gCount(m) = 0 Then
        MapItems = Array()
        Exit Function
    End If
    ReDim out(0 To gCount(m) - 1)
    n = gHead(m)
    Do While n > 0
        out(i) = gVal(n)
        i = i + 1
        n = gNext(n)
    Loop
    MapItems = out
End Function

Private Sub Say(text As String)
    logText = logText & text & vbLf
    logCount = logCount + 1
End Sub

Public Function BerthingFor(workingsPath As String, xmlPath As String, outPath As String) As String
    ' Add each day tab's berthing arrangements to a copy of the platform workings and save it as `outPath` (blank:
    ' beside them, '... (berthing added).xlsx'). Returns the summary, or what went wrong.
    Dim wb As Workbook, ws As Worksheet, d As Long, i As Long, sections(6) As Variant, saved As String
    Dim differ As Long, problem As String, seen As Long, first As Long, locked As String, nLocked As Long
    Dim look As String
    logText = ""
    logCount = 0
    madeText = ""
    checksSheet = ""
    MapsReset
    roads = 0
    guessed = MapNew()
    nGuessed = 0
    On Error GoTo Failed
    BerthingFor = OpenAlready(workingsPath)
    If BerthingFor <> "" Then Exit Function
    Application.ScreenUpdating = False
    Progress "reading the workings"
    Set wb = OpenInput(workingsPath, True)
    ReadTabs wb
    If nTabs = 0 Then
        wb.Close False
        Application.ScreenUpdating = True
        BerthingFor = "No platform workings day tabs (MO, TO, WO, ThO, FO, SO, SuO) were found in " & _
                      FileNameOf(workingsPath) & "."
        Exit Function
    End If
    first = tabOrder(0)
    seen = MapNew()
    For i = 0 To nTabs - 1
        d = tabOrder(i)
        SeenBerthPlats tabBlocks(d), seen
    Next i
    PickLayout CellText(wb.Worksheets(tabName(first)).Cells(1, 1).Value), tabFooter(first), seen
    If xmlPath <> "" And UBound(stSidLoc) >= 0 Then
        Progress "reading the XML"
        If Not RoadsFromXml(xmlPath, problem) Then
            wb.Close False
            Application.ScreenUpdating = True
            BerthingFor = problem
            Exit Function
        End If
    ElseIf xmlPath <> "" Then
        Say "Note: " & stName & " has no sidings in its section, so the XML is not needed"
    End If
    Progress "working out the berths"
    i = Len(logText)
    BuildSections sections
    look = ToLookAt(Mid$(logText, i + 1))
    Progress "writing the berthing arrangements"
    For i = 0 To nTabs - 1
        d = tabOrder(i)
        If Writable(wb.Worksheets(tabName(d))) Then
            differ = differ + WriteSection(wb.Worksheets(tabName(d)), d, sections(d))
        Else                                         ' (protected with a password: left as it is)
            locked = locked & IIf(locked = "", "", ", ") & Trim$(tabName(d))
            nLocked = nLocked + 1
        End If
    Next i
    WriteChecks wb
    saved = outPath
    If saved = "" Then saved = NewPath(workingsPath, "berthing added")
    SaveNew wb, saved                                ' (a new file: the planner's own is opened read-only)
    Application.ScreenUpdating = True
    BerthingFor = "Berthing arrangements added to " & Plural(nTabs - nLocked, "day tab") & " of the " & stName & _
                  " workings"
    If differ > 0 Then
        BerthingFor = BerthingFor & "; " & Plural(differ, "line") & " " & IIf(differ = 1, "differs", "differ") & _
                      " from the section that was there (listed below)."
    Else
        BerthingFor = BerthingFor & "."
    End If
    If look <> "" Then BerthingFor = BerthingFor & vbLf & look
    If nLocked > 0 Then
        BerthingFor = BerthingFor & vbLf & LockedSaid("The", locked, "changed")
    End If
    BerthingFor = BerthingFor & vbLf & "Saved: " & saved
    Exit Function
Failed:
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    BerthingFor = CouldNot("The berthing arrangements could not be added", Err.Description)
    XmlForget
    CloseQuietly wb
End Function

' ------------------------------------------------------------------------------------------ reading the tabs
Private Function ToLookAt(ByVal lines As String) As String
    ' What needs looking at, before the lines themselves (add_berthing's look): the units put on a road by guess, and
    ' how many other CHECK lines there are.
    Dim l As Variant, others As Long
    For Each l In Split(lines, vbLf)
        If Left$(l, 7) = "CHECK: " Then others = others + 1
    Next l
    others = others - nGuessed
    If nGuessed > 0 Then
        ToLookAt = Plural(nGuessed, "unit") & IIf(nGuessed = 1, " was", " were") & " put on a siding road by guess. " & _
                   "Check the roads: they are amber on the day tabs, with a note."
    End If
    If others > 0 Then
        ToLookAt = ToLookAt & IIf(nGuessed > 0, " ", "") & Plural(others, IIf(nGuessed > 0, "other line", "line")) & _
                   " to check, marked CHECK below."
    End If
End Function

Private Sub ClearGuesses(ws As Worksheet, ByVal first As Long, ByVal last As Long)
    ' Takes an earlier run's guessed-road marks (the app's or this macro's) off the section about to be written again.
    Dim r As Long, c As Variant
    For r = first To last
        For Each c In Array(stTextCol, stSidTextCol)
            If Left$(NoteText(ws.Cells(r, c)), Len(GUESS_NOTE)) = GUESS_NOTE Then
                ws.Cells(r, c).ClearComments
                ws.Cells(r, c).MergeArea.Interior.ColorIndex = -4142       ' (none)
            End If
        Next c
    Next r
End Sub

Private Function NoteText(c As Range) As String
    ' A cell's hover note, '' when it has none (or LibreOffice, which does not read a note that came with the file).
    On Error Resume Next
    NoteText = c.Comment.Text
    On Error GoTo 0
End Function

Private Sub ReadTabs(wb As Workbook)
    ' The workings' day tabs (the first tab of each day, in the book's order), each read into blocks of rows as the
    ' app reads them (cwn_compare.model.parse_sheet / build_sheet), with the berthing section under them.
    Dim ws As Worksheet, d As Long, lay As Layout
    nTabs = 0
    ReDim tabOrder(0 To 6)
    For d = 0 To 6
        haveTab(d) = False
    Next d
    For Each ws In wb.Worksheets
        d = DayOfTab(ws.Name)
        If d >= 0 Then
            If Not haveTab(d) Then
                If FindLayout(ws, lay) Then
                    If lay.cCars > 0 Then
                        haveTab(d) = True
                        tabName(d) = ws.Name
                        tabOrder(nTabs) = d
                        nTabs = nTabs + 1
                        ReadTab ws, lay, d
                    End If
                End If
            End If
        End If
    Next ws
End Sub

Private Function TimeShown(v As Variant, emptyMove As Boolean) As String
    ' A time cell as the workings write it (rstools.clock.cwn_text): HH.MM, or HH+MM for an empty move.
    Dim t As String, s As String, i As Long, h As String, mins As Long, sepChar As String
    If emptyMove Then s = "+" Else s = "."
    If VarType(v) = vbDate Then                      ' (an Excel time, or a date and time: its time, rounded up from
        If CDbl(v) >= 0 Then                         ' 30 seconds, as cwn_text rounds a time)
            mins = ((CLng(Int((CDbl(v) - Int(CDbl(v))) * 86400 + 0.5)) + 30) \ 60) Mod 1440
            TimeShown = Clock(mins, s)
            Exit Function
        End If
    ElseIf VarType(v) = vbDouble Then                ' (a plain number: rounded half to even, as Python's round)
        If CDbl(v) >= 0 And CDbl(v) < 1 Then
            mins = CLng(Round(CDbl(v) * 1440)) Mod 1440
            TimeShown = Clock(mins, s)
            Exit Function
        End If
    End If
    t = CellText(v)
    If Len(t) = 4 And IsNumeric(t) And InStr(t, ".") = 0 And InStr(t, "+") = 0 And InStr(t, "-") = 0 Then
        If CLng(Left$(t, 2)) < 24 And CLng(Right$(t, 2)) < 60 Then
            TimeShown = Left$(t, 2) & s & Right$(t, 2)
            Exit Function
        End If
    End If
    i = 1
    Do While i <= Len(t) And i <= 2 And IsDigitAt(t, i)
        h = h & Mid$(t, i, 1)
        i = i + 1
    Loop
    If Len(h) > 0 Then
        Do While i <= Len(t) And Mid$(t, i, 1) = " "
            i = i + 1
        Loop
        sepChar = Mid$(t, i, 1)
        If sepChar <> "" And InStr(".+/:hH", sepChar) > 0 Then
            i = i + 1
            Do While i <= Len(t) And Mid$(t, i, 1) = " "
                i = i + 1
            Loop
            If IsDigitAt(t, i) And IsDigitAt(t, i + 1) Then
                If InStr(":hH", sepChar) > 0 Then sepChar = s
                TimeShown = Right$("0" & h, 2) & sepChar & Mid$(t, i, 2) & Trim$(Mid$(t, i + 2))
                Exit Function
            End If
        End If
    End If
    TimeShown = t
End Function

Private Function IsLetter(c As String) As Boolean
    IsLetter = (c >= "a" And c <= "z") Or (c >= "A" And c <= "Z")
End Function

Private Sub ReadTab(ws As Worksheet, lay As Layout, d As Long)
    ' One day tab's blocks and its berthing section (the 'Berthing Arrangements' lines below the trains).
    Dim r As Long, last As Long, blocks() As Variant, nb As Long, cur As Variant, inFooter As Boolean
    Dim outId As String, dest As String, isBerthRow As Boolean, foot() As Variant, nf As Long
    Dim rowsOf() As Long, nr As Long, grid As Variant
    ReDim blocks(0 To 0)
    ReDim foot(0 To 0)
    ReDim rowsOf(0 To 0)
    last = LastTextRow(ws)
    ReadGrid ws, last, lay.lastCol, grid
    tabHead(d) = lay.headRow
    tabMaxCol(d) = lay.lastCol
    For r = lay.headRow + 1 To last
        If Not inFooter Then inFooter = IsFooterStart(grid, r, lay)
        If inFooter Then
            AddFooter grid, r, lay.lastCol, foot, nf
        ElseIf RowHasData(grid, r, lay) Then
            outId = GridText(grid, r, lay.cId)
            dest = GridText(grid, r, lay.cDest)
            isBerthRow = (outId = "" And LCase$(Left$(dest, 5)) = "berth")
            If outId <> "" Or nr = 0 Then
                If nr > 0 Then FinishBlock grid, lay, rowsOf, nr, blocks, nb
                nr = 0
            ElseIf isBerthRow And (GridText(grid, r, lay.cInId) <> "" Or Not IsBerthBlock(grid, lay, rowsOf(1))) Then
                FinishBlock grid, lay, rowsOf, nr, blocks, nb
                nr = 0
            End If
            nr = nr + 1
            ReDim Preserve rowsOf(0 To nr)
            rowsOf(nr) = r
        End If
    Next r
    If nr > 0 Then FinishBlock grid, lay, rowsOf, nr, blocks, nb
    tabBlocks(d) = Shrink(blocks, nb)
    tabFooter(d) = Shrink(foot, nf)
    If nb > 0 Then
        tabFirstRow(d) = blocks(1)(B_START)
        tabLastRow(d) = blocks(nb)(B_END)
    Else
        tabFirstRow(d) = lay.headRow + 1
        tabLastRow(d) = lay.headRow
    End If
End Sub

Private Function Shrink(items() As Variant, n As Long) As Variant
    ' items(1..n) as a 0-based array (an empty array for none).
    Dim out() As Variant, i As Long
    If n = 0 Then
        Shrink = Array()
        Exit Function
    End If
    ReDim out(0 To n - 1)
    For i = 1 To n
        out(i - 1) = items(i)
    Next i
    Shrink = out
End Function

Private Function IsBerthBlock(grid As Variant, lay As Layout, firstRow As Long) As Boolean
    IsBerthBlock = (GridText(grid, firstRow, lay.cId) = "")
End Function

Private Sub AddFooter(grid As Variant, r As Long, maxCol As Long, foot() As Variant, nf As Long)
    ' One line of the berthing section already there: its label and text, with their columns (model._footer_entry).
    Dim c As Long, t As String, labelText As String, lc As Long, tc As Long, rest As String
    For c = 1 To maxCol
        t = GridText(grid, r, c)
        If t <> "" Then
            If lc = 0 Then
                lc = c
                labelText = t
            Else
                If tc = 0 Then tc = c
                rest = rest & IIf(rest = "", "", " ") & t
            End If
        End If
    Next c
    If lc = 0 Then Exit Sub
    If tc = 0 Then tc = lc + 1
    nf = nf + 1
    ReDim Preserve foot(0 To nf)
    foot(nf) = Array(r, labelText, lc, tc, rest)
End Sub

Private Sub FinishBlock(grid As Variant, lay As Layout, rowsOf() As Long, nr As Long, blocks() As Variant, _
                        nb As Long)
    ' A block of rows as model._build_block makes it: its main row's details, its unit rows and its next-day
    ' working lines.
    Dim b As Variant, units() As Variant, nu As Long, nws() As Variant, nn As Long, i As Long, r As Long
    Dim outEcs As Boolean, inEcs As Boolean, dest As String, destIsNw As Boolean, u As Variant
    Dim inId As String, unitText As String, note As String, c As Variant
    ReDim units(0 To 0)
    ReDim nws(0 To 0)
    b = Array(False, "", "", "", "", "", 0, 0, Empty, Empty)
    r = rowsOf(1)
    outEcs = Ecs(GridText(grid, r, lay.cId))
    b(B_BERTH) = (GridText(grid, r, lay.cId) = "")
    b(B_PLAT) = GridText(grid, r, lay.cPlat)
    If lay.cTime > 0 Then b(B_TIME) = TimeShown(grid(r, lay.cTime), outEcs) Else b(B_TIME) = ""
    b(B_DEST) = GridText(grid, r, lay.cDest)
    b(B_ID) = GridText(grid, r, lay.cId)
    If b(B_ID) = "" Then b(B_ID) = GridText(grid, r, lay.cInId)
    b(B_OP) = GridText(grid, r, lay.cOp)
    b(B_START) = r
    b(B_END) = rowsOf(nr)
    If IsNextWorking(CStr(b(B_DEST))) Then
        nn = nn + 1
        ReDim Preserve nws(0 To nn)
        nws(nn) = Array(r, b(B_DEST))
    End If
    For i = 1 To nr
        r = rowsOf(i)
        dest = GridText(grid, r, lay.cDest)
        destIsNw = False
        If i > 1 And IsNextWorking(dest) Then
            nn = nn + 1
            ReDim Preserve nws(0 To nn)
            nws(nn) = Array(r, dest)
            destIsNw = True
        End If
        unitText = GridText(grid, r, lay.cUnit)
        If unitText <> "" Then
            inId = GridText(grid, r, lay.cInId)
            If inId <> "" Then inEcs = Ecs(inId) Else inEcs = outEcs
            u = Array(r, unitText, GridText(grid, r, lay.cCars), GridText(grid, r, lay.cOp), GridText(grid, r, lay.cFrom), "", _
                      (i > 1 And Not destIsNw And dest <> ""))   ' (a new array each time: LibreOffice shares one)
            If lay.cDep > 0 Then u(U_DEP) = TimeShown(grid(r, lay.cDep), inEcs)
            nu = nu + 1
            ReDim Preserve units(0 To nu)
            units(nu) = u
        ElseIf i > 1 And Not destIsNw Then
            note = dest
            If note = "" Then
                For Each c In Array(lay.cId, lay.cTime, lay.cLine, lay.cPlat, lay.cDest, lay.cCars, lay.cUnit, _
                                    lay.cOp, lay.cDep, lay.cFrom, lay.cPos, lay.cInLine, lay.cDue, lay.cInId)
                    If c > 0 Then
                        If GridText(grid, r, CLng(c)) <> "" Then note = note & IIf(note = "", "", " ") & GridText(grid, r, CLng(c))
                    End If
                Next c
            End If
            If IsNextWorking(note) Then
                nn = nn + 1
                ReDim Preserve nws(0 To nn)
                nws(nn) = Array(r, note)
            End If
        End If
    Next i
    b(B_UNITS) = Shrink(units, nu)
    b(B_NW) = Shrink(nws, nn)
    nb = nb + 1
    ReDim Preserve blocks(0 To nb)
    blocks(nb) = b
End Sub

' ------------------------------------------------------------------------------------------ the station
Private Sub SeenBerthPlats(blocks As Variant, seen As Long)
    Dim i As Long, p As String
    For i = 0 To UBound(blocks)
        If blocks(i)(B_BERTH) Then
            p = LeadingPlat(CStr(blocks(i)(B_PLAT)))
            If p <> "" Then MapSet seen, p, True
        End If
    Next i
End Sub

Private Function LeadingPlat(t As String) As String
    ' The platform number a platform cell starts with ('15F' -> '15'), after any spaces (workings_berthing._plat).
    LeadingPlat = LeadingNumber(LTrim$(t))
End Function

Private Sub PickLayout(title As String, foot As Variant, seen As Long)
    ' The station's own layout, from the name on the first day tab; else one made from its platforms.
    Dim key As String, plats As Long, i As Long, t As String, p As String, k As Variant
    key = LCase$(title)
    key = Replace(key, "london victoria", "victoria")
    Do While InStr(key, "  ") > 0
        key = Replace(key, "  ", " ")
    Loop
    key = Trim$(key)
    stSidLoc = Array()
    stSidTip = Array()
    stSidRoads = Array()
    stLabelCol = 1: stTextCol = 3: stSidTextCol = 3: stMergeA = 0: stMergeB = 0: stSidTextTo = 0
    stGapBefore = 1: stGapBetween = 0: stSunday = "SuO": stTlk = False: stJoiner = "  "
    If Left$(key, 8) = "victoria" Then
        stName = "Victoria"
        stPlats = NumberRange(9, 19)
        stSidLoc = Array("Victoria C.H.S.", "Battersea Pier C.H.S.")
        stSidTip = Array("VICTCS", "BATRPHS")
        stSidRoads = Array(Array(Array("NO 1 CARRIAGE SIDING", "S1"), Array("NO 2 CARRIAGE SIDING", "S2")), _
                           Array(Array("BATTERSEA PIER NO 1 SIDING", "S1"), Array("BATTERSEA PIER NO 2 SIDING", "S2")))
        stSidTextCol = 5: stMergeA = 1: stMergeB = 4: stSidTextTo = 10: stGapBetween = 1: stSunday = "SUN"
    ElseIf Left$(key, 13) = "london bridge" Then
        stName = "London Bridge"
        stPlats = NumberRange(10, 15)
        stTlk = True: stJoiner = " & "
    ElseIf Left$(key, 8) = "brighton" Then
        stName = "Brighton"
        stPlats = NumberRange(1, 8)
        stSidLoc = Array("Brighton Wall Siding")
        stSidTip = Array("BRGHWS")
        stSidRoads = Array(Array(Array("Wall Sdg Rec", "REC"), Array("Wall Sdg 2", "S2")))
        stLabelCol = 2: stTextCol = 4: stSidTextCol = 4: stGapBefore = 2
    Else
        If title <> "" Then stName = title Else stName = "Station"
        plats = MapNew()
        For i = 0 To UBound(foot)
            t = CStr(foot(i)(1))
            If LCase$(Left$(t, 8)) = "platform" Then
                p = LeadingNumber(LTrim$(Mid$(t, 9)))
                If p <> "" And Len(Mid$(t, 9)) > Len(LTrim$(Mid$(t, 9))) Then MapSet plats, p, True
            End If
        Next i
        If MapCount(plats) = 0 Then
            For Each k In MapKeys(seen)
                MapSet plats, CStr(k), True
            Next k
        End If
        stPlats = SortedPlats(MapKeys(plats))
    End If
End Sub

Private Function NumberRange(a As Long, b As Long) As Variant
    Dim out() As Variant, i As Long
    ReDim out(0 To b - a)
    For i = a To b
        out(i - a) = CStr(i)
    Next i
    NumberRange = out
End Function

Private Function PlatBefore(x As String, y As String) As Boolean
    ' Platforms in order: numbers first, by value, then any other name (workings_berthing._plat_order).
    Dim nx As Boolean, ny As Boolean
    nx = (x <> "" And LeadingNumber(x) = x)
    ny = (y <> "" And LeadingNumber(y) = y)
    If nx <> ny Then
        PlatBefore = nx
    ElseIf nx Then
        If CDbl(x) <> CDbl(y) Then PlatBefore = CDbl(x) < CDbl(y) Else PlatBefore = StrComp(x, y, vbBinaryCompare) < 0
    Else
        PlatBefore = StrComp(x, y, vbBinaryCompare) < 0
    End If
End Function

Private Function SortedPlats(keys As Variant) As Variant
    Dim out() As Variant, i As Long, j As Long, t As String, n As Long
    n = 0
    For i = LBound(keys) To UBound(keys)
        n = n + 1
    Next i
    If n = 0 Then
        SortedPlats = Array()
        Exit Function
    End If
    ReDim out(0 To n - 1)
    j = 0
    For i = LBound(keys) To UBound(keys)
        out(j) = CStr(keys(i))
        j = j + 1
    Next i
    For i = 1 To n - 1
        t = out(i)
        j = i - 1
        Do While j >= 0
            If PlatBefore(t, CStr(out(j))) Then
                out(j + 1) = out(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        out(j + 1) = t
    Next i
    SortedPlats = out
End Function

' ------------------------------------------------------------------------------------------ small readers
Private Function ClassOf(t As String) As String
    ' A unit class without brackets or spaces ('(377' -> '377').
    ClassOf = Replace(Replace(Replace(t, "(", ""), ")", ""), " ", "")
End Function

Private Function HasCars(t As String) As Boolean
    ' A car count is there once its brackets are taken off (model.norm_bracket).
    Dim s As String
    s = t
    Do While Len(s) > 0 And InStr("()[] ", Left$(s, 1)) > 0
        s = Mid$(s, 2)
    Loop
    Do While Len(s) > 0 And InStr("()[] ", Right$(s, 1)) > 0
        s = Left$(s, Len(s) - 1)
    Loop
    HasCars = (s <> "")
End Function

Private Function CarsOf(t As String) As Long
    CarsOf = FirstNumber(t)
End Function

Private Function OtherOperator(unitText As String, carsText As String) As Boolean
    ' Another operator's unit added from its own file: the operator code as the stock and no car count.
    Dim s As String, i As Long
    s = Trim$(unitText)
    If Len(s) < 2 Or Len(s) > 4 Or Trim$(carsText) <> "" Then Exit Function
    For i = 1 To Len(s)
        If Not IsLetter(Mid$(s, i, 1)) Then Exit Function
    Next i
    OtherOperator = True
End Function

Private Function CodeDay(code As String) As Long
    Select Case UCase$(code)
        Case "MO": CodeDay = 0
        Case "TO": CodeDay = 1
        Case "WO": CodeDay = 2
        Case "THO": CodeDay = 3
        Case "FO": CodeDay = 4
        Case "SO": CodeDay = 5
        Case "SUO", "SU", "SUN": CodeDay = 6
        Case Else: CodeDay = -1
    End Select
End Function

Private Function DayCode(d As Long) As String
    DayCode = Array("MO", "TO", "WO", "ThO", "FO", "SO", "SuO")(d)
End Function

Private Function NextWorking(t As String, tm As String, nd As Long) As Boolean
    ' The train a berthed unit works next ('Berth BI56 05.05TO' -> '05.05', Tuesday; workings_berthing._NEXT).
    Dim s As String
    s = Trim$(t)
    If LCase$(Left$(s, 5)) = "berth" Then
        Dim i As Long
        i = 6
        If i <= Len(s) And IsSpace(Mid$(s, i, 1)) Then
            Do While i <= Len(s) And IsSpace(Mid$(s, i, 1))
                i = i + 1
            Loop
            If NextFrom(s, i, tm, nd) Then NextWorking = True: Exit Function
        End If
    End If
    NextWorking = NextFrom(s, 1, tm, nd)
End Function

Private Function NextFrom(s As String, start As Long, tm As String, nd As Long) As Boolean
    Dim i As Long, n As Long, h As String, sepChar As String, code As String, ok As Boolean
    i = start
    n = 0
    Do While i <= Len(s) And IsLetter(Mid$(s, i, 1))      ' a diagram: letters then figures ('BI56')
        i = i + 1
        n = n + 1
    Loop
    If n >= 1 And n <= 4 Then
        n = 0
        Do While IsDigitAt(s, i)
            i = i + 1
            n = n + 1
        Loop
        ok = (n >= 1 And n <= 4)
    End If
    If Not ok Then                                        ' or a headcode ('1T05')
        i = start
        If IsDigitAt(s, i) And IsLetter(Mid$(s, i + 1, 1)) And IsDigitAt(s, i + 2) And IsDigitAt(s, i + 3) Then
            i = i + 4
            ok = True
        End If
    End If
    If Not ok Then Exit Function
    n = 0
    Do While i <= Len(s) And IsSpace(Mid$(s, i, 1))
        i = i + 1
        n = n + 1
    Loop
    If n = 0 Then Exit Function
    Do While IsDigitAt(s, i) And Len(h) < 3
        h = h & Mid$(s, i, 1)
        i = i + 1
    Loop
    If Len(h) < 1 Or Len(h) > 2 Then Exit Function
    sepChar = Mid$(s, i, 1)
    If sepChar = "" Or InStr(".+:", sepChar) = 0 Then Exit Function
    If Not (IsDigitAt(s, i + 1) And IsDigitAt(s, i + 2)) Then Exit Function
    tm = Right$("0" & h, 2) & sepChar & Mid$(s, i + 1, 2)
    i = i + 3
    Do While i <= Len(s) And IsSpace(Mid$(s, i, 1))
        i = i + 1
    Loop
    Do While i <= Len(s) And IsLetter(Mid$(s, i, 1)) And Len(code) < 4
        code = code & Mid$(s, i, 1)
        i = i + 1
    Loop
    nd = CodeDay(code)
    NextFrom = (nd >= 0)
End Function

Private Function Tt(t As String) As String
    ' A time as the section writes it: passenger times 'HH MM', empty moves 'HH+MM' (workings_berthing._tt).
    Dim s As String, i As Long, h As String
    s = Trim$(t)
    i = 1
    Do While IsDigitAt(s, i) And i <= 2
        h = h & Mid$(s, i, 1)
        i = i + 1
    Loop
    If Len(h) >= 1 And Mid$(s, i, 1) = "." And IsDigitAt(s, i + 1) And IsDigitAt(s, i + 2) Then
        Tt = Right$("0" & h, 2) & " " & Mid$(s, i + 1, 2) & Mid$(s, i + 3)
    Else
        Tt = s
    End If
End Function

Private Function MinutesOf(t As String) As Long
    ' A time's minutes, a day on where the text says '+1' (workings_berthing._minutes).
    Dim n As Long, s As String
    n = TimeMinutes(t)
    If n < 0 Then Exit Function
    s = Replace(t, " ", "")
    s = Mid$(s, IIf(IsDigitAt(s, 2), 6, 5))
    If InStr(s, "+1") > 0 Then n = n + 1440
    MinutesOf = n
End Function

Private Function SameTime(ByVal t As String) As String
    ' A time however it is written ('05.05', '05+05', '5.05'), for matching (workings_berthing._same_time).
    Dim n As Long
    n = TimeMinutes(t)
    If n < 0 Then
        SameTime = Trim$(t)
    Else
        SameTime = Right$("0" & n \ 60, 2) & "." & Right$("0" & n Mod 60, 2)
    End If
End Function

Private Function ByTime(deps As Long) As Long
    ' BerthDepartures' map with each time as SameTime gives it (_by_time).
    Dim m As Long, k As Variant, parts As Variant, f As Variant
    m = MapNew()
    For Each k In MapKeys(deps)
        parts = Split(CStr(k), SEP)
        For Each f In MapGet(deps, CStr(k))
            MapPush m, parts(0) & SEP & SameTime(CStr(parts(1))), f
        Next f
    Next k
    ByTime = m
End Function

Private Function InDayOrder(ByVal n As Long) As Long
    ' A time in the workings' day, which starts at 03:00: 01+30 comes after 22+00 (rstools.clock.cwn_day_minutes).
    If n < DAY_FROM Then InDayOrder = n + 1440 Else InDayOrder = n
End Function

Private Function Stamp(dayFrom As Long, nd As Long, mins As Long) As Long
    Stamp = (((nd - dayFrom) Mod 7 + 7) Mod 7) * 2880 + mins
End Function

Private Function UnitOp(b As Variant, u As Variant) As String
    If CStr(u(U_OP)) <> "" Then UnitOp = UCase$(u(U_OP)) Else UnitOp = UCase$(b(B_OP))
End Function

' ------------------------------------------------------------------------------------------ platforms
Private Function NwOfRow(b As Variant, r As Long, found As Boolean) As String
    ' The next-day working line on row r of a block ('' and found False when the row has none).
    Dim i As Long
    For i = UBound(b(B_NW)) To 0 Step -1
        If b(B_NW)(i)(0) = r Then
            NwOfRow = b(B_NW)(i)(1)
            found = True
            Exit Function
        End If
    Next i
End Function

Private Sub PlatformUnits(d As Long, got As Long)
    ' {platform|class|operator|time|day: cars} berthed at the platforms on this tab (platform_units), and the
    ' units that cannot be placed in the log.
    Dim blocks As Variant, i As Long, j As Long, b As Variant, u As Variant, plat As String, tm As String
    Dim nd As Long, only As Boolean, onlyTm As String, onlyNd As Long, found As Boolean, has As Boolean
    Dim k As String, nwText As String, distinct As Long
    blocks = tabBlocks(d)
    For i = 0 To UBound(blocks)
        b = blocks(i)
        If b(B_BERTH) Then
            plat = LeadingPlat(CStr(b(B_PLAT)))
            distinct = MapNew()
            For j = 0 To UBound(b(B_NW))
                MapSet distinct, CStr(b(B_NW)(j)(0)), b(B_NW)(j)(1)
            Next j
            only = False
            If MapCount(distinct) = 1 Then
                only = NextWorking(CStr(MapItems(distinct)(0)), onlyTm, onlyNd)
            End If
            For j = 0 To UBound(b(B_UNITS))
                u = b(B_UNITS)(j)
                found = False
                nwText = NwOfRow(b, CLng(u(U_ROW)), found)
                If found Then
                    has = NextWorking(nwText, tm, nd)
                ElseIf MapCount(distinct) = 1 Then
                    has = only
                    tm = onlyTm
                    nd = onlyNd
                Else
                    has = False
                End If
                If plat = "" Or Not has Or Not (HasCars(CStr(u(U_CARS))) Or _
                                                 OtherOperator(CStr(u(U_UNIT)), CStr(u(U_CARS)))) Then
                    Say "CHECK: " & Trim$(tabName(d)) & ": a berthed unit (" & b(B_DEST) & ") has no platform, " & _
                        "cars or next working and is left out " & ChrW(8211) & " check it"
                Else
                    k = plat & SEP & ClassOf(CStr(u(U_UNIT))) & SEP & UnitOp(b, u) & SEP & tm & SEP & nd
                    MapSum got, k, CarsOf(CStr(u(U_CARS)))
                End If
            Next j
        End If
    Next i
End Sub

Private Sub BerthDepartures(d As Long, deps As Long, withProblems As Boolean)
    ' {platform|time: [(cars, class, operator, rear portion, train)]}: trains that leave a platform with a unit that
    ' was berthed there (berth_departures).
    Dim blocks As Variant, i As Long, j As Long, b As Variant, u As Variant, frm As String, dep As String
    Dim berthed() As Boolean, anyBerthed As Boolean, rear As Boolean, plat As String, by As Long
    Dim k As Variant, parts As Variant, firstFrom As String, nU As Long, kk As String, items As Variant
    blocks = tabBlocks(d)
    For i = 0 To UBound(blocks)
        b = blocks(i)
        If Not b(B_BERTH) Then
            nU = UBound(b(B_UNITS)) + 1
            If nU > 0 Then
                ReDim berthed(0 To nU - 1)
                anyBerthed = False
                frm = ""
                For j = 0 To nU - 1
                    u = b(B_UNITS)(j)
                    If Trim$(u(U_FROM)) <> "" Then frm = LCase$(CellText(u(U_FROM)))
                    If j = 0 Then firstFrom = frm
                    berthed(j) = (frm = "berth")
                    If berthed(j) Then anyBerthed = True
                Next j
                If anyBerthed Then
                    rear = (firstFrom <> "berth")
                    plat = LeadingPlat(CStr(b(B_PLAT)))
                    If plat = "" Then
                        If withProblems Then
                            Say "CHECK: " & Trim$(tabName(d)) & ": " & UCase$(b(B_ID)) & " leaves a berth with no " & _
                                "platform number and is left out " & ChrW(8211) & " check it"
                        End If
                    Else
                        by = MapNew()
                        For j = 0 To nU - 1
                            If berthed(j) Then
                                u = b(B_UNITS)(j)
                                kk = ClassOf(CStr(u(U_UNIT))) & SEP & UnitOp(b, u)
                                MapSum by, kk, CarsOf(CStr(u(U_CARS)))
                            End If
                        Next j
                        For Each k In MapKeys(by)
                            parts = Split(CStr(k), SEP)
                            MapPush deps, plat & SEP & b(B_TIME), Array(CLng(MapGet(by, CStr(k))), parts(0), _
                                                                        parts(1), rear, UCase$(b(B_ID)))
                        Next k
                    End If
                End If
            End If
        End If
    Next i
End Sub

Private Function NewUnit(cars As Long, c As String, op As String, tm As String, nd As Long, mins As Long, _
                        rp As Boolean, src As String) As Variant
    NewUnit = Array(cars, c, op, tm, nd, mins, rp, src)
End Function

Private Sub BuildSections(sections() As Variant)
    ' Each day tab's lines (label, text), in order (build_sections).
    Dim byDay(6) As Long, departs(6) As Long, unitsAt(6) As Long, i As Long, d As Long, nd As Long
    Dim k As Variant, parts As Variant, plat As String, c As String, op As String, tm As String, cars As Long
    Dim u As Variant, found As Variant, there As Long, j As Long, rp As Boolean, f As Variant, hit As Boolean
    Dim p As Variant, outRows() As Variant, nr As Long, sidingLines(6) As Variant, extra As Long
    Dim have As Boolean, fl As Variant, leaving(6) As Long
    For i = 0 To nTabs - 1
        d = tabOrder(i)
        byDay(d) = MapNew()
        departs(d) = MapNew()
        unitsAt(d) = MapNew()
        PlatformUnits d, byDay(d)
        BerthDepartures d, departs(d), True
        leaving(d) = ByTime(departs(d))              ' (a berth note's 05.05 and the empty train's 05+05 are one time)
    Next i
    For i = 0 To nTabs - 1                           ' platforms, checked against the next day's tab
        d = tabOrder(i)
        For Each k In MapKeys(byDay(d))
            parts = Split(CStr(k), SEP)
            plat = parts(0): c = parts(1): op = parts(2): tm = parts(3): nd = CLng(parts(4))
            cars = MapGet(byDay(d), CStr(k))
            u = NewUnit(cars, c, op, tm, nd, Stamp(d, nd, MinutesOf(tm)), False, "")
            If Not haveTab(nd) Then
                Say "CHECK: " & DayName(d) & " platform " & plat & ": " & cars & " " & c & " for " & Tt(tm) & " " & _
                    DayCode(nd) & ", but the " & DayCode(nd) & " tab is not in these workings, so it could not be " & _
                    "checked"
            Else
                there = 0
                hit = False
                rp = False
                f = Empty
                If MapHas(leaving(nd), plat & SEP & SameTime(tm)) Then
                    found = MapGet(leaving(nd), plat & SEP & SameTime(tm))
                    For j = 0 To UBound(found)
                        If found(j)(1) = c Then
                            If Not hit Then f = found(j)
                            hit = True
                            there = there + found(j)(0)
                            If found(j)(3) Then rp = True
                        End If
                    Next j
                End If
                If hit Then
                    u(N_RP) = rp
                    If there <> cars Then
                        Say "CHECK: " & DayName(d) & " platform " & plat & ": " & cars & " " & c & " berthed for " & _
                            Tt(tm) & " " & DayCode(nd) & ", but " & there & " leave on that train (" & f(4) & ")"
                    End If
                Else
                    AnywhereElse d, nd, plat, tm, c, departs(nd)
                End If
            End If
            MapPush unitsAt(d), plat, u
        Next k
    Next i
    For i = 0 To nTabs - 1                           ' units berthed for more than a night: on the tab before only
        nd = tabOrder(i)
        d = (nd + 6) Mod 7
        If haveTab(d) Then
            For Each k In MapKeys(departs(nd))
                parts = Split(CStr(k), SEP)
                plat = parts(0): tm = parts(1)
                fl = MapGet(departs(nd), CStr(k))
                For j = 0 To UBound(fl)
                    f = fl(j)
                    have = False
                    If MapHas(unitsAt(d), plat) Then
                        For Each p In MapGet(unitsAt(d), plat)
                            If SameTime(CStr(p(N_TIME))) = SameTime(tm) And p(N_DAY) = nd And _
                               p(N_CLS) = f(1) Then have = True
                        Next p
                    End If
                    If Not have And f(0) <> 0 Then
                        MapPush unitsAt(d), plat, NewUnit(CLng(f(0)), CStr(f(1)), CStr(f(2)), tm, nd, _
                                                        Stamp(d, nd, MinutesOf(tm)), CBool(f(3)), "next day")
                        Say "Note: " & DayName(d) & " platform " & plat & ": " & f(0) & " " & f(1) & " for " & _
                            Tt(tm) & " " & DayCode(nd) & " added from the " & DayCode(nd) & " tab (" & f(4) & _
                            " leaves a berth there)"
                    End If
                Next j
            Next k
        End If
    Next i
    SidingUnits sidingLines
    For i = 0 To nTabs - 1
        d = tabOrder(i)
        nr = 0
        ReDim outRows(0 To 0)
        For j = 0 To UBound(stPlats)
            nr = nr + 1
            ReDim Preserve outRows(0 To nr)
            If MapHas(unitsAt(d), CStr(stPlats(j))) Then
                outRows(nr) = Array("Platform " & stPlats(j), JoinUnits(MapGet(unitsAt(d), CStr(stPlats(j)))))
            Else
                outRows(nr) = Array("Platform " & stPlats(j), "EMPTY")
            End If
        Next j
        extra = MapNew()
        For Each k In MapKeys(unitsAt(d))
            hit = False
            For j = 0 To UBound(stPlats)
                If CStr(stPlats(j)) = CStr(k) Then hit = True
            Next j
            If Not hit Then MapSet extra, CStr(k), True
        Next k
        If MapCount(extra) > 0 Then
            For Each p In SortedPlats(MapKeys(extra))
                nr = nr + 1
                ReDim Preserve outRows(0 To nr)
                outRows(nr) = Array("Platform " & p, JoinUnits(MapGet(unitsAt(d), CStr(p))))
                Say "Note: " & DayName(d) & " platform " & p & " is not in the " & stName & " layout; it is added at " & _
                    "the end of the platforms"
            Next p
        End If
        If Not IsEmpty(sidingLines(d)) Then
            For j = 0 To UBound(sidingLines(d))
                nr = nr + 1
                ReDim Preserve outRows(0 To nr)
                outRows(nr) = sidingLines(d)(j)
            Next j
        End If
        sections(d) = Shrink(outRows, nr)
    Next i
End Sub

Private Sub AnywhereElse(d As Long, nd As Long, plat As String, tm As String, c As String, deps As Long)
    ' No train takes the unit from its platform: say whether it leaves from another one.
    Dim k As Variant, parts As Variant, fl As Variant, j As Long
    For Each k In MapKeys(deps)
        parts = Split(CStr(k), SEP)
        If SameTime(CStr(parts(1))) = SameTime(tm) Then
            fl = MapGet(deps, CStr(k))
            For j = 0 To UBound(fl)
                If fl(j)(1) = c Then
                    Say "CHECK: " & DayName(d) & " platform " & plat & ": the " & Tt(tm) & " " & DayCode(nd) & _
                        " train (" & fl(j)(4) & ") leaves from platform " & parts(0) & ", not " & plat
                    Exit Sub
                End If
            Next j
        End If
    Next k
    Say "CHECK: " & DayName(d) & " platform " & plat & ": no train leaves a berth at " & Tt(tm) & " on " & DayCode(nd)
End Sub

Private Function UnitText(u As Variant) As String
    Dim code As String, lbl As String
    If u(N_DAY) = 6 Then code = stSunday Else code = DayCode(CLng(u(N_DAY)))
    If stTlk And u(N_OP) = "TLK" Then lbl = u(N_CLS) & " TLK" Else lbl = u(N_CLS)
    If u(N_CARS) <> 0 Then UnitText = u(N_CARS) & " "
    UnitText = UnitText & lbl & " for " & IIf(u(N_RP), "RP ", "") & Tt(CStr(u(N_TIME))) & " " & code
End Function

Private Function JoinUnits(units As Variant) As String
    ' A line's units: those for the same train added together, the latest first (workings_berthing._join).
    Dim merged As Long, keyOrder As Variant, i As Long, j As Long, k As String, u As Variant, out() As Variant
    Dim n As Long, t As Variant
    If UBound(units) < 0 Then
        JoinUnits = "EMPTY"
        Exit Function
    End If
    merged = MapNew()
    For i = 0 To UBound(units)
        u = units(i)
        k = u(N_CLS) & SEP & u(N_OP) & SEP & u(N_TIME) & SEP & u(N_DAY) & SEP & u(N_RP)
        If MapHas(merged, k) Then
            t = MapGet(merged, k)
            t(N_CARS) = t(N_CARS) + u(N_CARS)
            MapSet merged, k, t
        Else
            MapSet merged, k, u
        End If
    Next i
    n = MapCount(merged)
    ReDim out(0 To n - 1)
    j = 0
    For Each t In MapItems(merged)
        out(j) = t
        j = j + 1
    Next t
    For i = 1 To n - 1                               ' latest first; equal ones keep their order
        t = out(i)
        j = i - 1
        Do While j >= 0
            If LaterUnit(t, out(j)) Then
                out(j + 1) = out(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        out(j + 1) = t
    Next i
    For i = 0 To n - 1
        JoinUnits = JoinUnits & IIf(i = 0, "", stJoiner) & UnitText(out(i))
    Next i
End Function

Private Function LaterUnit(x As Variant, y As Variant) As Boolean
    ' x sorts before y in (minutes, class) order, latest first.
    If x(N_MIN) <> y(N_MIN) Then
        LaterUnit = x(N_MIN) > y(N_MIN)
    Else
        LaterUnit = StrComp(CStr(x(N_CLS)), CStr(y(N_CLS)), vbBinaryCompare) > 0
    End If
End Function

' ------------------------------------------------------------------------------------------ sidings
Private Function SidingIndex(t As String) As Long
    Dim s As String, i As Long
    s = LCase$(CellText(t))
    SidingIndex = -1
    For i = 0 To UBound(stSidLoc)
        If LCase$(CellText(stSidLoc(i))) = s Then SidingIndex = i: Exit Function
    Next i
End Function

Private Function SidingEvents(d As Long) As Variant
    ' The moves into and out of the sidings on this tab, in time order (siding_events).
    Dim blocks As Variant, i As Long, j As Long, b As Variant, u As Variant, si As Long, out() As Variant
    Dim n As Long, frm As String, dep As String, t As Variant, x As Long
    ReDim out(0 To 0)
    blocks = tabBlocks(d)
    For i = 0 To UBound(blocks)
        b = blocks(i)
        If Not b(B_BERTH) Then
            si = SidingIndex(CStr(b(B_DEST)))
            If si >= 0 Then
                For j = 0 To UBound(b(B_UNITS))
                    u = b(B_UNITS)(j)
                    If Not u(U_PORTION) And HasCars(CStr(u(U_CARS))) Then
                        n = n + 1
                        ReDim Preserve out(0 To n)
                        out(n) = Array(InDayOrder(MinutesOf(CStr(b(B_TIME)))), True, si, ClassOf(CStr(u(U_UNIT))), UnitOp(b, u), _
                                       CarsOf(CStr(u(U_CARS))), b(B_TIME))
                    End If
                Next j
            End If
            frm = "": dep = ""
            For j = 0 To UBound(b(B_UNITS))
                u = b(B_UNITS)(j)
                If Trim$(u(U_FROM)) <> "" Then
                    frm = u(U_FROM)
                    dep = u(U_DEP)
                End If
                si = SidingIndex(frm)
                If si >= 0 And HasCars(CStr(u(U_CARS))) Then
                    n = n + 1
                    ReDim Preserve out(0 To n)
                    out(n) = Array(InDayOrder(MinutesOf(dep)), False, si, ClassOf(CStr(u(U_UNIT))), UnitOp(b, u), _
                                   CarsOf(CStr(u(U_CARS))), dep)
                End If
            Next j
        End If
    Next i
    For i = 2 To n                                   ' by time, a departure before an arrival at the same time
        t = out(i)
        x = i - 1
        Do While x >= 1
            If MoveBefore(t, out(x)) Then
                out(x + 1) = out(x)
                x = x - 1
            Else
                Exit Do
            End If
        Loop
        out(x + 1) = t
    Next i
    SidingEvents = Shrink(out, n)
End Function

Private Function MoveBefore(a As Variant, b As Variant) As Boolean
    If a(M_MIN) <> b(M_MIN) Then
        MoveBefore = a(M_MIN) < b(M_MIN)
    Else
        MoveBefore = (Not a(M_ARR)) And b(M_ARR)
    End If
End Function

Private Sub SidingUnits(lines() As Variant)
    ' Each day's siding lines: stock carried through the week, matched to the next trains out (_siding_units).
    Dim events(6) As Variant, i As Long, d As Long, si As Long, classes As Long, e As Variant, j As Long
    Dim keys As Variant, kx As Long, runTotal As Long, low As Long, flow(6) As Long, endStock(6) As Long
    Dim parts As Variant, groups As Variant, got As Variant, k As Long
    If UBound(stSidLoc) < 0 Then Exit Sub
    For i = 0 To nTabs - 1
        d = tabOrder(i)
        events(d) = SidingEvents(d)
    Next i
    For si = 0 To UBound(stSidLoc)
        classes = MapNew()
        For d = 0 To 6
            If haveTab(d) Then
                For j = 0 To UBound(events(d))
                    e = events(d)(j)
                    If e(M_SID) = si Then MapSet classes, e(M_CLS) & SEP & e(M_OP), True
                Next j
            End If
        Next d
        For d = 0 To 6
            endStock(d) = MapNew()
        Next d
        If MapCount(classes) > 0 Then
            keys = SortedKeys(MapKeys(classes))
            For kx = 0 To UBound(keys)
                runTotal = 0
                low = 0
                For d = 0 To 6
                    If haveTab(d) Then
                        For j = 0 To UBound(events(d))
                            e = events(d)(j)
                            If e(M_SID) = si And e(M_CLS) & SEP & e(M_OP) = keys(kx) Then
                                If e(M_ARR) Then runTotal = runTotal + e(M_CARS) Else runTotal = runTotal - e(M_CARS)
                                If runTotal < low Then low = runTotal
                            End If
                        Next j
                        flow(d) = runTotal
                    End If
                Next d
                If runTotal <> 0 Then
                    parts = Split(CStr(keys(kx)), SEP)
                    Say "CHECK: " & stSidLoc(si) & ": " & parts(0) & " cars arriving and leaving over the week " & _
                        "differ by " & runTotal & "; the siding lines may be wrong " & ChrW(8211) & " check them"
                End If
                For d = 0 To 6
                    If haveTab(d) Then MapSet endStock(d), CStr(keys(kx)), flow(d) - low
                Next d
            Next kx
        End If
        For d = 0 To 6
            If haveTab(d) Then
                groups = NextOut(d, events, endStock(d), si)
                got = AssignRoads(d, si, groups)
                For k = 0 To UBound(got)
                    If IsEmpty(lines(d)) Then lines(d) = Array()
                    AddTo lines(d), got(k)
                Next k
            End If
        Next d
    Next si
End Sub

Private Sub AddTo(arr As Variant, item As Variant)
    Dim t As Variant
    t = arr
    ReDim Preserve t(0 To UBound(t) + 1)
    t(UBound(t)) = item
    arr = t
End Sub

Private Function SortedKeys(keys As Variant) As Variant
    ' Keys in binary order (class, then operator, as Python sorts the pairs).
    Dim out() As Variant, i As Long, j As Long, t As Variant, n As Long
    n = UBound(keys) - LBound(keys) + 1
    ReDim out(0 To n - 1)
    For i = 0 To n - 1
        out(i) = keys(LBound(keys) + i)
    Next i
    For i = 1 To n - 1
        t = out(i)
        j = i - 1
        Do While j >= 0
            If PairBefore(CStr(t), CStr(out(j))) Then
                out(j + 1) = out(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        out(j + 1) = t
    Next i
    SortedKeys = out
End Function

Private Function PairBefore(a As String, b As String) As Boolean
    Dim pa As Variant, pb As Variant, c As Long
    pa = Split(a, SEP)
    pb = Split(b, SEP)
    c = StrComp(CStr(pa(0)), CStr(pb(0)), vbBinaryCompare)
    If c = 0 Then c = StrComp(CStr(pa(1)), CStr(pb(1)), vbBinaryCompare)
    PairBefore = (c < 0)
End Function

Private Function NextOut(d As Long, events() As Variant, stock As Long, si As Long) As Variant
    ' The units standing in the siding at the end of day d, each with the first train that takes it out (_next_out).
    Dim groups() As Variant, ng As Long, k As Variant, cars As Long, qCars() As Long, qOld() As Boolean
    Dim nq As Long, kk As Long, x As Long, j As Long, e As Variant, n As Long, take As Long, parts As Variant
    Dim i As Long, anyOld As Boolean, leftCars As Long
    ReDim groups(0 To 0)
    For Each k In MapKeys(stock)
        cars = MapGet(stock, CStr(k))
        If cars > 0 Then
            parts = Split(CStr(k), SEP)
            nq = 1
            ReDim qCars(1 To 1)
            ReDim qOld(1 To 1)
            qCars(1) = cars
            qOld(1) = True
            For kk = 1 To 7
                x = (d + kk) Mod 7
                If haveTab(x) Then
                    For j = 0 To UBound(events(x))
                        e = events(x)(j)
                        If e(M_SID) = si And e(M_CLS) & SEP & e(M_OP) = CStr(k) Then
                            If e(M_ARR) Then
                                nq = nq + 1
                                ReDim Preserve qCars(1 To nq)
                                ReDim Preserve qOld(1 To nq)
                                qCars(nq) = e(M_CARS)
                                qOld(nq) = False
                            Else
                                n = e(M_CARS)
                                Do While n > 0 And nq > 0
                                    take = qCars(1)
                                    If n < take Then take = n
                                    If qOld(1) Then
                                        ng = ng + 1
                                        ReDim Preserve groups(0 To ng)
                                        groups(ng) = NewUnit(take, CStr(parts(0)), CStr(parts(1)), CStr(e(M_TIME)), x, _
                                                             Stamp(d, x, CLng(e(M_MIN))), False, "")
                                    End If
                                    qCars(1) = qCars(1) - take
                                    n = n - take
                                    If qCars(1) = 0 Then
                                        For i = 1 To nq - 1
                                            qCars(i) = qCars(i + 1)
                                            qOld(i) = qOld(i + 1)
                                        Next i
                                        nq = nq - 1
                                        If nq > 0 Then
                                            ReDim Preserve qCars(1 To nq)
                                            ReDim Preserve qOld(1 To nq)
                                        End If
                                    End If
                                Loop
                            End If
                        End If
                    Next j
                End If
                anyOld = False
                For i = 1 To nq
                    If qOld(i) Then anyOld = True
                Next i
                If Not anyOld Then Exit For
            Next kk
            anyOld = False
            leftCars = 0
            For i = 1 To nq
                If qOld(i) Then
                    anyOld = True
                    leftCars = leftCars + qCars(i)
                End If
            Next i
            If anyOld Then
                ng = ng + 1
                ReDim Preserve groups(0 To ng)
                groups(ng) = NewUnit(leftCars, CStr(parts(0)), CStr(parts(1)), "", d, 0, False, "no train")
            End If
        End If
    Next k
    NextOut = Shrink(groups, ng)
End Function

Private Function AssignRoads(d As Long, si As Long, groups As Variant) As Variant
    ' Each siding road's line: the units leaving on one train stand together; the road from the XML, else the
    ' roads in order (_assign_roads).
    Dim one As Long, i As Long, j As Long, u As Variant, k As String, t As Variant, ordered() As Variant
    Dim n As Long, road As Long, byRoad() As Variant, out() As Variant, sroads As Variant, rk As String
    sroads = stSidRoads(si)
    one = MapNew()
    For i = 0 To UBound(groups)
        u = groups(i)
        k = u(N_CLS) & SEP & u(N_OP) & SEP & u(N_TIME) & SEP & u(N_DAY) & SEP & u(N_SRC)
        If MapHas(one, k) Then
            t = MapGet(one, k)
            t(N_CARS) = t(N_CARS) + u(N_CARS)
            MapSet one, k, t
        Else
            MapSet one, k, u
        End If
    Next i
    ReDim byRoad(0 To UBound(sroads))
    For j = 0 To UBound(sroads)
        byRoad(j) = Array()
    Next j
    n = MapCount(one)
    If n > 0 Then
        ReDim ordered(0 To n - 1)
        j = 0
        For Each t In MapItems(one)
            ordered(j) = t
            j = j + 1
        Next t
        For i = 1 To n - 1
            t = ordered(i)
            j = i - 1
            Do While j >= 0
                If GroupBefore(t, ordered(j)) Then
                    ordered(j + 1) = ordered(j)
                    j = j - 1
                Else
                    Exit Do
                End If
            Loop
            ordered(j + 1) = t
        Next i
        For i = 0 To n - 1
            u = ordered(i)
            If u(N_SRC) = "no train" Then
                Say "CHECK: " & DayName(d) & " " & stSidLoc(si) & ": " & u(N_CARS) & " " & u(N_CLS) & " stand there " & _
                    "at the end of the day but no train takes them out within the week"
            Else
                road = -1
                If roads > 0 Then
                    If MapCount(roads) > 0 Then
                        rk = d & SEP & u(N_DAY) & SEP & Part(CStr(u(N_CLS)), "/", 0) & SEP & (u(N_MIN) Mod 1440)
                        If MapHas(roads, rk) Then road = MapGet(roads, rk)
                    End If
                End If
                If road < 0 Then
                    road = i
                    If road > UBound(sroads) Then road = UBound(sroads)
                    Say "CHECK: " & DayName(d) & " " & stSidLoc(si) & ": " & u(N_CARS) & " " & u(N_CLS) & " for " & _
                        Tt(CStr(u(N_TIME))) & " " & DayCode(CLng(u(N_DAY))) & " is put on " & sroads(road)(0) & _
                        " " & ChrW(8211) & " check the road" & IIf(roads = 0, "", " (the XML does not give it)")
                    nGuessed = nGuessed + 1
                    rk = d & SEP & sroads(road)(0)
                    k = u(N_CARS) & " " & u(N_CLS) & " for " & Tt(CStr(u(N_TIME))) & " " & DayCode(CLng(u(N_DAY)))
                    If MapHas(guessed, rk) Then k = MapGet(guessed, rk) & ", " & k
                    MapSet guessed, rk, k
                End If
                AddTo byRoad(road), u
            End If
        Next i
    End If
    ReDim out(0 To UBound(sroads))
    For j = 0 To UBound(sroads)
        out(j) = Array(sroads(j)(0), JoinUnits(byRoad(j)))
    Next j
    AssignRoads = out
End Function

Private Function GroupBefore(a As Variant, b As Variant) As Boolean
    ' (minutes, class, operator, time, day, source) order.
    Dim c As Long
    If a(N_MIN) <> b(N_MIN) Then GroupBefore = a(N_MIN) < b(N_MIN): Exit Function
    c = StrComp(CStr(a(N_CLS)), CStr(b(N_CLS)), vbBinaryCompare)
    If c = 0 Then c = StrComp(CStr(a(N_OP)), CStr(b(N_OP)), vbBinaryCompare)
    If c = 0 Then c = StrComp(CStr(a(N_TIME)), CStr(b(N_TIME)), vbBinaryCompare)
    If c = 0 And a(N_DAY) <> b(N_DAY) Then GroupBefore = a(N_DAY) < b(N_DAY): Exit Function
    If c = 0 Then c = StrComp(CStr(a(N_SRC)), CStr(b(N_SRC)), vbBinaryCompare)
    GroupBefore = (c < 0)
End Function

' ------------------------------------------------------------------------------------------ the siding roads
Private Function RoadsFromXml(xmlPath As String, problem As String) As Boolean
    ' {night|next day|class|minutes of the departure: road index}: which siding road each unit stands on, from the
    ' XML's unit diagrams (rstools.berthing.stays.build): a diagram ending at a siding, followed
    ' through its next-day working note to the diagram that takes the unit out.
    Dim doc As Object, el As Object, trains As Long, wanted As Long, some As Boolean, best As Long, shown As String
    Dim d As Long, k As Variant, dg As Variant, keysSorted As Variant, i As Long, j As Long, si As Long
    Dim loc As String, arrPlat As String, at As Long, nights As Long, notes As Variant, nday As Long, nxt As Variant
    Dim depDay As Long, depSecs As Long, hasDepart As Boolean, claimed As Long, target As String
    Dim code As String, hop As Long, g1 As String, g2 As String, ncode As String, road As Long, rk As String
    Dim firstMove As Variant, lastMove As Variant, n As Long, spans As Long, held As String
    shown = FileNameOf(xmlPath)
    Set doc = XmlLoad(xmlPath, problem)
    If doc Is Nothing Then Exit Function
    If LocalName(doc.DocumentElement) <> "diagramExchange" Then
        problem = NotAttune(xmlPath)
        Exit Function
    End If
    If doc.DocumentElement.Attributes.Length = 0 Then   ' (the app takes the plan's details from these)
        problem = NotAttune(xmlPath)
        Exit Function
    End If
    xdN = 0
    ReDim xdAll(0 To 63)
    For Each el In ElementsNamed(doc.DocumentElement, "unitDiagram")
        ReadDiagram el
        Tick xdN, 0
    Next el
    wanted = MapNew()                                    ' the trains the diagrams end with: the only ones looked up
    For i = 0 To xdN - 1
        n = UBound(xdAll(i)(5))
        If n >= 0 Then MapSet wanted, CStr(xdAll(i)(5)(n)(4)), True
    Next i
    trains = MapNew()
    For Each el In ElementsNamed(doc.DocumentElement, "train")
        ReadTrain el, trains, wanted, some
        j = j + 1
        Tick xdN + j, 0
    Next el
    Set el = Nothing                                     ' (all that is needed is read: the XML's memory given back)
    Set doc = Nothing
    If xdN = 0 Then
        problem = NoDiagrams(xmlPath)
        Exit Function
    End If
    If Not some Then
        problem = NoTrains(xmlPath)
        Exit Function
    End If
    best = MapNew()                                      ' day|diagram -> the version that runs (on_day)
    For d = 0 To 6
        For i = 0 To xdN - 1
            If Mid$(xdAll(i)(1), d + 1, 1) = "1" Then
                k = d & SEP & xdAll(i)(0)
                If Not MapHas(best, CStr(k)) Then
                    MapSet best, CStr(k), i
                ElseIf Stronger(xdAll(i), xdAll(CLng(MapGet(best, CStr(k))))) Then
                    MapSet best, CStr(k), i
                End If
            End If
        Next i
    Next d
    spans = MapNew()                                     ' day|diagram -> every version's dates, start>end;...
    For d = 0 To 6
        For i = 0 To xdN - 1
            If Mid$(xdAll(i)(1), d + 1, 1) = "1" Then
                k = d & SEP & xdAll(i)(0)
                held = Left$(xdAll(i)(7), 10) & ">" & Left$(xdAll(i)(8), 10)
                If MapHas(spans, CStr(k)) Then held = MapGet(spans, CStr(k)) & ";" & held
                MapSet spans, CStr(k), held
            End If
        Next i
    Next d
    keysSorted = StayOrder(best)
    roads = MapNew()
    claimed = MapNew()
    For i = 0 To UBound(keysSorted)
        dg = xdAll(CLng(MapGet(best, CStr(keysSorted(i)))))
        d = CLng(Split(CStr(keysSorted(i)), SEP)(0))
        If UBound(dg(5)) >= 0 Then
            lastMove = dg(5)(UBound(dg(5)))
            loc = lastMove(1)
            arrPlat = PlatformAt(trains, CStr(lastMove(4)), loc, True)
            nights = 0
            at = d
            notes = dg(6)
            hasDepart = False
            nxt = Empty
            For hop = 1 To 7
                If Not NoteMatch(notes, at, g1, g2, ncode, best, loc) Then Exit For
                nday = NextDayOf(at, ncode)
                nights = nights + Gap(at, nday)
                If Not MapHas(best, nday & SEP & g1 & g2) Then
                    nxt = Empty
                    Exit For
                End If
                nxt = xdAll(CLng(MapGet(best, nday & SEP & g1 & g2)))
                If UBound(nxt(5)) >= 0 Then
                    firstMove = nxt(5)(0)
                    depDay = nday
                    depSecs = firstMove(2)
                    hasDepart = True
                    Exit For
                End If
                at = nday
                notes = nxt(6)
                If nights >= 7 Then Exit For
            Next hop
            If hasDepart And Not IsEmpty(nxt) Then
                target = depDay & SEP & nxt(0)
                If MapHas(claimed, target) Then
                    ' (two units cannot form the same diagram: the first keeps it, unless their dates never meet,
                    ' as two split diagrams that form one running the whole timetable)
                    held = CStr(MapGet(claimed, target))
                    If Not DatesApart(CStr(MapGet(spans, held)), CStr(MapGet(spans, CStr(keysSorted(i))))) Then
                        hasDepart = False
                    End If
                Else
                    MapSet claimed, target, CStr(keysSorted(i))
                End If
            End If
            If hasDepart Then
                If nights < 1 Then nights = 1
                If nights > 7 Then nights = 7
                For si = 0 To UBound(stSidLoc)
                    If loc = stSidTip(si) Then
                        road = -1
                        For j = 0 To UBound(stSidRoads(si))
                            If Left$(UCase$(arrPlat), Len(stSidRoads(si)(j)(1))) = stSidRoads(si)(j)(1) Then
                                road = j
                                Exit For
                            End If
                        Next j
                        If road >= 0 Then
                            For n = 0 To nights - 1
                                rk = ((d + n) Mod 7) & SEP & depDay & SEP & Part(CStr(dg(2)), "/", 0) & SEP & _
                                     (((depSecs \ 60) Mod 1440 + 1440) Mod 1440)
                                If Not MapHas(roads, rk) Then MapSet roads, rk, road
                            Next n
                        End If
                    End If
                Next si
            End If
        End If
    Next i
    xdN = 0
    ReDim xdAll(0 To 0)
    RoadsFromXml = True
End Function

Private Function Gap(a As Long, b As Long) As Long
    Gap = ((b - a) Mod 7 + 7) Mod 7
    If Gap = 0 Then Gap = 7
End Function

Private Function DatesApart(a As String, b As String) As Boolean
    ' Whether two lists of dates ("start>end;...", yyyy-mm-dd, blank open) never meet (rstools.coupling.disjoint).
    Dim x As Variant, y As Variant, xs() As String, ys() As String
    For Each x In Split(a, ";")
        xs = Split(CStr(x), ">")
        For Each y In Split(b, ";")
            ys = Split(CStr(y), ">")
            If Not ((xs(1) <> "" And ys(0) <> "" And xs(1) < ys(0)) Or _
                    (ys(1) <> "" And xs(0) <> "" And ys(1) < xs(0))) Then
                Exit Function
            End If
        Next y
    Next x
    DatesApart = True
End Function

Private Function Stronger(a As Variant, b As Variant) As Boolean
    ' The STP or draft version over LTP; of the same plan, the one valid longest (statspack.model.on_day).
    Dim ra As Long, rb As Long
    ra = PlanRank(CStr(a(3)))
    rb = PlanRank(CStr(b(3)))
    If ra <> rb Then
        Stronger = ra > rb
    Else
        Stronger = ValidDays(CStr(a(7)), CStr(a(8))) > ValidDays(CStr(b(7)), CStr(b(8)))
    End If
End Function

Private Function StayOrder(best As Long) As Variant
    ' The chosen diagrams by day, the arrival of their last move, then name (as stays.build walks them).
    Dim keys() As Variant, by() As String, idx() As Long, n As Long, k As Variant, i As Long, out() As Variant
    n = MapCount(best)
    If n = 0 Then
        StayOrder = Array()
        Exit Function
    End If
    ReDim keys(0 To n - 1)
    ReDim out(0 To n - 1)
    ReDim by(0 To n - 1)
    ReDim idx(0 To n - 1)
    For Each k In MapKeys(best)
        keys(i) = k
        by(i) = Part(CStr(k), SEP, 0) & NumKey(LastArrival(xdAll(CLng(MapGet(best, CStr(k)))))) & Part(CStr(k), SEP, 1)
        i = i + 1
    Next k
    SortKeys by, idx, n
    For i = 0 To n - 1
        out(i) = keys(idx(i))
    Next i
    StayOrder = out
End Function

Private Function LastArrival(dg As Variant) As Long
    If UBound(dg(5)) >= 0 Then LastArrival = dg(5)(UBound(dg(5)))(3)
End Function

Private Function NoteMatch(notes As Variant, ByVal at As Long, g1 As String, g2 As String, code As String, _
                           ByVal best As Long, Optional ByVal loc As String = "") As Boolean
    ' stays.next_note: of the next-day working notes ('BI8 05+03TO (R)'; one per day code, e.g. MSX and SO, each on
    ' a line of its own or not), the one whose day comes soonest after day at: its depot, number and day code
    ' (stays._NOTE). Of two for one day, one whose diagram starts at loc (where the unit berths) first, then one
    ' whose day code names it before one with none; and (18 Dec 2026) one whose diagram runs on its day (in best)
    ' before one whose does not.
    Dim i As Long, j As Long, parts As Variant, a As String, b As String, c As String, gap As Long, rank As Long
    Dim least As Long, nk As String, nd As Long
    least = 9999
    For i = 0 To UBound(notes)
        parts = Split(Replace(CStr(notes(i)), vbCr, ""), vbLf)
        For j = 0 To UBound(parts)
            If OneNote(CStr(parts(j)), a, b, c) Then
                gap = (NextDayOf(at, c) - at + 7) Mod 7
                If gap = 0 Then gap = 7
                rank = gap * 4
                If c = "" Then rank = rank + 1
                nk = NextDayOf(at, c) & SEP & a & b
                If Not MapHas(best, nk) Then
                    rank = rank + 100
                ElseIf loc <> "" Then
                    nd = CLng(MapGet(best, nk))
                    If UBound(xdAll(nd)(5)) >= 0 Then
                        If xdAll(nd)(5)(0)(5) <> loc Then rank = rank + 2
                    End If
                End If
                If rank < least Then
                    least = rank
                    g1 = a
                    g2 = b
                    code = c
                    NoteMatch = True
                End If
            End If
        Next j
    Next i
End Function

Private Function OneNote(s As String, g1 As String, g2 As String, code As String) As Boolean
    ' One next-day working note's depot, number and day code.
    Dim p As Long, h As Long
    p = 1
    Do While p <= Len(s) And IsSpace(Mid$(s, p, 1))
        p = p + 1
    Loop
    g1 = ""
    Do While p <= Len(s) And Mid$(s, p, 1) >= "A" And Mid$(s, p, 1) <= "Z" And Len(g1) < 4
        g1 = g1 & Mid$(s, p, 1)
        p = p + 1
    Loop
    If Len(g1) >= 1 Then
        Do While p <= Len(s) And IsSpace(Mid$(s, p, 1))
            p = p + 1
        Loop
        g2 = ""
        Do While IsDigitAt(s, p)
            g2 = g2 & Mid$(s, p, 1)
            p = p + 1
        Loop
        If Len(g2) >= 1 Then
            If p <= Len(s) And Mid$(s, p, 1) >= "A" And Mid$(s, p, 1) <= "Z" Then
                g2 = g2 & Mid$(s, p, 1)
                p = p + 1
            End If
            h = 0
            Do While p <= Len(s) And IsSpace(Mid$(s, p, 1))
                p = p + 1
                h = h + 1
            Loop
            If h > 0 And NoteTime(s, p, code) Then
                OneNote = True
                Exit Function
            End If
        End If
    End If
End Function

Private Function NoteTime(s As String, p As Long, code As String) As Boolean
    ' '05+03TO': a time (1 or 2 figures, ':', '+' or '.', 2 figures) and the letters after it.
    Dim h As Long
    h = 0
    Do While IsDigitAt(s, p)
        p = p + 1
        h = h + 1
    Loop
    If h < 1 Then Exit Function
    If p > Len(s) Or InStr(":+.", Mid$(s, p, 1)) = 0 Then Exit Function
    If Not (IsDigitAt(s, p + 1) And IsDigitAt(s, p + 2)) Then Exit Function
    p = p + 3
    Do While p <= Len(s) And IsSpace(Mid$(s, p, 1))
        p = p + 1
    Loop
    code = ""
    Do While p <= Len(s) And IsLetter(Mid$(s, p, 1))
        code = code & Mid$(s, p, 1)
        p = p + 1
    Loop
    NoteTime = True
End Function

Private Sub ReadTrain(el As Object, trains As Long, wanted As Long, some As Boolean)
    ' A train's calls: (place, platform) for each leg's origin and the last leg's destination
    ' (rstools.stationbook._calls). The later of two with one trainKey is kept. Only a train in `wanted` is kept;
    ' `some` says there was a train at all.
    Dim legs As Collection, leg As Object, lastLeg As Object, prevArr As String, calls() As Variant, n As Long, key As String, p As String
    key = Attr(el, "trainKey")
    If key = "" Then Exit Sub
    Set legs = ElementsNamed(el, "leg")
    If legs.Count = 0 Then Exit Sub
    some = True
    If Not MapHas(wanted, key) Then Exit Sub
    ReDim calls(0 To legs.Count)
    prevArr = ""
    For Each leg In legs
        p = Attr(leg, "depPlat")
        If p = "" Then p = prevArr
        calls(n) = Array(Attr(leg, "origin"), p)
        n = n + 1
        prevArr = Attr(leg, "arrPlat")
    Next leg
    Set lastLeg = legs(legs.Count)
    calls(n) = Array(Attr(lastLeg, "dest"), Attr(lastLeg, "arrPlat"))
    MapSet trains, key, calls
End Sub

Private Function PlatformAt(trains As Long, key As String, loc As String, arriving As Boolean) As String
    ' The platform or road a train uses at a place: its last call there arriving, its first leaving (platform).
    Dim calls As Variant, i As Long
    If Not MapHas(trains, key) Then Exit Function
    calls = MapGet(trains, key)
    If arriving Then
        For i = UBound(calls) To 0 Step -1
            If calls(i)(0) = loc Then PlatformAt = calls(i)(1): Exit Function
        Next i
    Else
        For i = 0 To UBound(calls)
            If calls(i)(0) = loc Then PlatformAt = calls(i)(1): Exit Function
        Next i
    End If
End Function

Private Sub ReadDiagram(el As Object)
    ' A unit diagram as the app reads it (attune_xml.UnitDiagramParser): (key, days, fleet, plan, depot, its timed
    ' moves (train, destination, departure, arrival, trainKey, origin; times continued past midnight), the
    ' notes of where it stands, start, end), into xdAll. Kept when it has a name and days.
    Dim depot As String, fleet As String, moves As Collection, notes As Collection, number As String
    Dim key As String, days As String, mv As Variant, out() As Variant, i As Long, lastT As Long, have As Boolean
    Dim offset As Long, o As Variant, nOut As Long, nt() As Variant
    Set moves = New Collection
    Set notes = New Collection
    WalkDiagram el, 0, False, depot, fleet, moves, notes, Empty
    number = Trim$(Attr(el, "id"))
    key = DiagramKey(depot, number)
    days = MaskDays(Attr(el, "daysrun"))
    If key = "" Or days = "0000000" Then Exit Sub
    ReDim out(0 To 0)
    For Each mv In moves                             ' only moves with both times, continued past 24:00
        If mv(2) >= 0 And mv(3) >= 0 Then
            nOut = nOut + 1
            ReDim Preserve out(0 To nOut)
            o = Array(mv(0), mv(1), Roll(CLng(mv(2)), lastT, offset, have), 0, mv(4), mv(5))
            o(3) = Roll(CLng(mv(3)), lastT, offset, have)
            out(nOut) = o
        End If
    Next mv
    If notes.Count > 0 Then
        ReDim nt(0 To notes.Count - 1)
        For i = 1 To notes.Count
            nt(i - 1) = notes(i)
        Next i
    Else
        nt = Array()
    End If
    If xdN > UBound(xdAll) Then
        ReDim Preserve xdAll(0 To 2 * xdN)
    End If
    xdAll(xdN) = Array(key, days, fleet, Attr(el, "type"), depot, Shrink(out, nOut), nt, _
                       Trim$(Attr(el, "startdate")), Trim$(Attr(el, "enddate")))
    xdN = xdN + 1
End Sub

Private Function Roll(v As Long, lastT As Long, offset As Long, have As Boolean) As Long
    ' A time continued past midnight: more than six hours before the one before it is the next day's
    ' (rstools.clock.unroll, roll_on).
    Roll = v + offset
    If have Then
        Do While Roll < lastT - 21600
            Roll = Roll + 86400
            offset = offset + 86400
        Loop
    End If
    lastT = Roll
    have = True
End Function

Private Sub WalkDiagram(node As Object, depth As Long, inStatic As Boolean, depot As String, fleet As String, _
                        moves As Collection, notes As Collection, mv As Variant)
    ' The diagram's elements in order: its own depot (not a coupled unit's), its first <res>, each <journey>'s
    ' places, times and train, and the <text> of where it stands (<diagStatic>), not inside a <coupled> block.
    Dim ch As Object, tag As String, cur As Variant, own As Boolean, t As String
    For Each ch In node.childNodes
        If ch.nodeType = 1 Then
            tag = ch.nodeName
            If InStr(tag, ":") > 0 Then tag = Mid$(tag, InStr(tag, ":") + 1)
            own = (depth = 0)
            Select Case tag
                Case "journey"
                    cur = Array("", Attr(ch, "dest"), XmlSecs(Attr(ch, "dep")), XmlSecs(Attr(ch, "arr")), "", _
                                Attr(ch, "origin"))
                    WalkDiagram ch, depth, inStatic, depot, fleet, moves, notes, cur
                    moves.Add cur
                Case "coupled"
                    WalkDiagram ch, depth + 1, inStatic, depot, fleet, moves, notes, mv
                Case "diagStatic"
                    WalkDiagram ch, depth, True, depot, fleet, moves, notes, mv
                Case Else
                    WalkDiagram ch, depth, inStatic, depot, fleet, moves, notes, mv
                    Select Case tag
                        Case "depot"
                            If own And depot = "" Then depot = Trim$(Attr(ch, "id"))
                        Case "res"
                            If fleet = "" Then fleet = Trim$(Attr(ch, "id"))
                        Case "activity"
                            If Not IsEmpty(mv) Then
                                If Attr(ch, "trainid") <> "" Then
                                    mv(0) = Attr(ch, "trainid")
                                    mv(4) = Attr(ch, "trainKey")
                                End If
                            End If
                        Case "text"
                            t = Trim$(ch.Text)
                            If own And t <> "" And inStatic Then notes.Add t
                    End Select
            End Select
        End If
    Next ch
End Sub

' ------------------------------------------------------------------------------------------ writing
Private Function IsRoad(label As String, si As Long, ri As Long) As Boolean
    Dim i As Long, j As Long
    For i = 0 To UBound(stSidRoads)
        For j = 0 To UBound(stSidRoads(i))
            If stSidRoads(i)(j)(0) = label Then
                si = i
                ri = j
                IsRoad = True
                Exit Function
            End If
        Next j
    Next i
End Function

Private Function SectionRows(lines As Variant) As Long
    Dim i As Long, seen As Boolean, si As Long, ri As Long, n As Long
    n = 1
    For i = 0 To UBound(lines)
        n = n + 1
        If IsRoad(CStr(lines(i)(0)), si, ri) Then
            If seen And ri = 0 Then
                n = n + stGapBetween
            ElseIf Not seen Then
                n = n + stGapBefore
            End If
            seen = True
        End If
    Next i
    SectionRows = n
End Function

Private Function WriteSection(ws As Worksheet, d As Long, lines As Variant) As Long
    ' Write one tab's section in place of the one it has (if any). Returns the number of lines that differ from the
    ' old section (_write).
    Dim foot As Variant, start As Long, finish As Long, wide As Long, need As Long, below As Long, r As Long
    Dim c As Long, more As Long, sz As Double, i As Long, labelText As String, txt As String, si As Long, ri As Long
    Dim isSiding As Boolean, seenSiding As Boolean, tc As Long, j As Long, was As String, hasOld As Boolean
    Dim rowEnd As Long, fs As Variant, grid As Variant, noted As String
    foot = tabFooter(d)
    If UBound(foot) >= 0 Then
        start = foot(0)(0)
        finish = foot(UBound(foot))(0)
    Else
        start = tabLastRow(d) + 4
        finish = start - 1
    End If
    wide = tabMaxCol(d)
    If wide < 12 Then wide = 12
    If finish >= start Then
        ClearGuesses ws, start, finish
        ws.Range(ws.Cells(start, 1), ws.Cells(finish, wide)).UnMerge
        ws.Range(ws.Cells(start, 1), ws.Cells(finish, wide)).ClearContents
    End If
    need = SectionRows(lines)
    rowEnd = LastTextRow(ws)
    ReadGrid ws, rowEnd, wide, grid
    below = 0
    For r = finish + 1 To rowEnd
        For c = 1 To wide
            If GridText(grid, r, c) <> "" Then below = r: Exit For
        Next c
        If below > 0 Then Exit For
    Next r
    If below > 0 And start + need > below Then       ' never write over what follows the section
        more = start + need - below + 1
        ws.Rows(below & ":" & (below + more - 1)).Insert
    End If
    fs = ws.Cells(tabFirstRow(d), 1).Font.Size       ' (Null where the cell mixes sizes: its first character's)
    If IsNull(fs) Then fs = ws.Cells(tabFirstRow(d), 1).Characters(1, 1).Font.Size
    If IsNumeric(fs) And Not IsNull(fs) Then sz = CDbl(fs)
    If sz <= 0 Then sz = 11
    r = start
    With ws.Cells(r, stLabelCol)
        .Value = DayName(d) & " Berthing Arrangements:-"
        .Font.Name = "Arial"
        .Font.Size = sz
        .Font.Bold = True
        .Font.Underline = 2                       ' (single)
        .VerticalAlignment = -4160                ' (top)
    End With
    For i = 0 To UBound(lines)
        r = r + 1
        labelText = lines(i)(0)
        txt = lines(i)(1)
        isSiding = IsRoad(labelText, si, ri)
        If isSiding Then
            If Not seenSiding Then
                r = r + stGapBefore
            ElseIf ri = 0 Then
                r = r + stGapBetween
            End If
            seenSiding = True
            tc = stSidTextCol
        Else
            tc = stTextCol
        End If
        PutCell ws.Cells(r, stLabelCol), labelText, sz
        PutCell ws.Cells(r, tc), txt, sz
        If isSiding And stMergeA > 0 Then
            ws.Range(ws.Cells(r, stMergeA), ws.Cells(r, stMergeB)).Merge
            If stSidTextTo > 0 Then ws.Range(ws.Cells(r, tc), ws.Cells(r, stSidTextTo)).Merge
        End If
        noted = ""
        If MapHas(guessed, d & SEP & labelText) Then     ' (a road that is only a guess: amber, with a note)
            noted = GUESS_NOTE & ": " & MapGet(guessed, d & SEP & labelText) & ". Filled in order, as " & _
                    IIf(roads = 0, "no Attune XML was given to take the road from", _
                        "the Attune XML does not give the road") & "."
            ws.Cells(r, tc).Interior.Color = HexColour("FFEB9C")
            On Error Resume Next                         ' (a note that cannot be added does not stop the run: the
            Note ws.Cells(r, tc), noted                  ' road is amber and among the lines to check)
            On Error GoTo 0
        End If
        madeText = madeText & Trim$(tabName(d)) & vbTab & r & vbTab & stLabelCol & vbTab & labelText & vbTab & tc & _
                   vbTab & txt & vbTab & noted & vbLf
        If UBound(foot) >= 0 Then
            hasOld = False
            For j = 0 To UBound(foot)
                If LCase$(CStr(foot(j)(1))) = LCase$(labelText) Then
                    was = foot(j)(4)
                    hasOld = True
                End If
            Next j
            If hasOld Then
                If LCase$(CellText(was)) <> LCase$(CellText(txt)) Then
                    WriteSection = WriteSection + 1
                    Say "DIFFERENT: " & DayName(d) & " " & labelText & ": was '" & was & "', now '" & txt & "'"
                End If
            End If
        End If
    Next i
End Function

Private Sub PutCell(c As Range, v As String, sz As Double)
    ' A section line's label or text, kept as text as the app writes it: one that would read as a formula or a
    ' number ('=...', '2E45') goes in with Excel's text mark, so the cell keeps its format.
    Dim t As String
    t = SafeText(v)
    If Len(t) > 0 Then
        If InStr("=+-@", Left$(t, 1)) > 0 Or IsNumeric(t) Then t = "'" & t
    End If
    c.Value = t
    c.Font.Name = "Arial"
    c.Font.Size = sz
    c.Font.Bold = True
    c.VerticalAlignment = -4160
End Sub

Public Sub ReadyBerthing()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
