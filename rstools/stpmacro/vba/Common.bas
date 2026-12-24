Attribute VB_Name = "Common"
Option Explicit

' Train Planning Tools - the STP macro workbook: what every function shares. Reading CWNs and platform workings as
' the app reads them (cwn_compare/model.py: the heading row, train blocks, times), the Data sheet the app writes
' (rstools/stpmacro: TPR lengths and margins, the fleet, the berth list and the chart's facilities) and saving a
' new marked copy beside the input, never over a file.

Public Const DAY_FROM As Long = 180              ' the workings' day starts at 03:00 (workings_check.DAY_FROM)
Public Const DAY_TO As Long = 1620
Public Const FRONT_SHEET As String = "STP macros"
Public Const DATA_SHEET As String = "Data"

Private dataGrid As Variant, dataN As Long, dataCols As Long, dataHeld As Boolean   ' the Data sheet (DataRead)
Private dataIdx As Collection                   ' 'kind|key|key2' and 'kind|key|*' -> the first row (DataRead)
Private pgOn As Boolean, pgHeld As Boolean, pgCalc As Long, pgStart As Double, pgAt As Double   ' a run (Progress)
Private pgStep As String, pgN As Long, pgName() As String, pgSecs() As Double

' A tab's heading row and columns, as model.find_header finds them for platform workings.
Public Type Layout
    headRow As Long
    cId As Long
    cTime As Long
    cLine As Long
    cPlat As Long
    cDest As Long
    cCars As Long
    cUnit As Long
    cOp As Long
    cDep As Long
    cFrom As Long
    cPos As Long
    cInLine As Long
    cDue As Long
    cInId As Long
    lastCol As Long
End Type

Public Function CellText(v As Variant) As String
    ' A cell's text as the app reads it (rstools.cells.cell_text, through DiffRead.DfText): spaces, tabs and line
    ' breaks collapsed, the day-variant marker left out, a time kept as a number read as HH.MM.
    CellText = DfText(v)
End Function

Public Function Clock(ByVal minutes As Long, Optional sep As String = ":") As String
    ' 'HH:MM' for minutes after midnight (VBA's Format is not used: it reads differently in other spreadsheets).
    minutes = ((minutes Mod 1440) + 1440) Mod 1440
    Clock = Right$("0" & CStr(minutes \ 60), 2) & sep & Right$("0" & CStr(minutes Mod 60), 2)
End Function

Public Function TimeMinutes(v As Variant) As Long
    ' A CWN time ('05.34', '05+34', '5/34', '05:34', anything after) as minutes after midnight; -1 for anything
    ' else (rstools.clock.cwn_minutes).
    Dim s As String, i As Long, h As String, m As String, sep As String
    TimeMinutes = -1
    s = CellText(v)
    i = 1
    Do While i <= Len(s) And i <= 2 And IsDigitAt(s, i)
        h = h & Mid$(s, i, 1)
        i = i + 1
    Loop
    If Len(h) = 0 Then Exit Function
    Do While i <= Len(s) And Mid$(s, i, 1) = " "
        i = i + 1
    Loop
    If i > Len(s) Then Exit Function
    sep = Mid$(s, i, 1)
    If InStr(".+/:hH", sep) = 0 Then Exit Function
    i = i + 1
    Do While i <= Len(s) And Mid$(s, i, 1) = " "
        i = i + 1
    Loop
    If i + 1 > Len(s) Then Exit Function
    If Not (IsDigitAt(s, i) And IsDigitAt(s, i + 1)) Then Exit Function
    m = Mid$(s, i, 2)
    If CLng(h) > 29 Or CLng(m) > 59 Then Exit Function
    TimeMinutes = CLng(h) * 60 + CLng(m)
End Function

Public Function IsDigitAt(s As String, i As Long) As Boolean
    Dim c As String
    If i < 1 Or i > Len(s) Then Exit Function
    c = Mid$(s, i, 1)
    IsDigitAt = (c >= "0" And c <= "9")
End Function

Public Function LeadingNumber(s As String) As String
    ' The digits a text starts with ('15F' -> '15'); '' when it starts with none.
    Dim i As Long
    i = 1
    Do While IsDigitAt(s, i)
        i = i + 1
    Loop
    LeadingNumber = Left$(s, i - 1)
End Function

Public Function FirstNumber(s As String) As Long
    ' The first whole number in a text ('(4' -> 4); 0 when there is none.
    Dim i As Long, j As Long
    For i = 1 To Len(s)
        If IsDigitAt(s, i) Then
            j = i
            Do While IsDigitAt(s, j)
                j = j + 1
            Loop
            FirstNumber = CLng(Mid$(s, i, j - i))
            Exit Function
        End If
    Next i
End Function

Public Function UnitClass(s As String) As String
    ' A Stock cell's class without brackets or spaces ('387)' -> '387').
    UnitClass = Replace(Replace(Replace(s, "(", ""), ")", ""), " ", "")
End Function

Public Function DayOfTab(tabName As String) As Long
    ' The day a platform workings tab is for (0 Monday ... 6 Sunday), from its name's first word ('MO', 'SuO_13.12.26',
    ' 'MO-14-12-26'); -1 for another tab (cwn_compare.days.tab_day, as DiffRead.DfTabDay reads it).
    DayOfTab = DfTabDay(tabName)
End Function

Public Function DayName(d As Long) As String
    DayName = Choose(d + 1, "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
End Function

Public Function FindLayout(ws As Worksheet, lay As Layout) As Boolean
    ' The heading row of a platform workings tab (Train, Time, Ln, Plat, Destination, cars, Stock, Op, Time, From,
    ' Pos, Ln, Due, Train) in its first 15 rows, as model._workings_header reads it.
    Dim r As Long, c As Long, cap As String, n As Long, times As Long, lines As Long, trains As Long
    Dim blank As Layout
    For r = 1 To 15
        lay = blank
        n = 0: times = 0: lines = 0: trains = 0
        For c = 1 To 30
            cap = UCase$(CellText(ws.Cells(r, c).Value))
            Select Case cap
                Case "TRAIN"
                    trains = trains + 1
                    If trains = 1 Then
                        lay.cId = c
                    Else
                        lay.cInId = c
                    End If
                    n = n Or 1
                Case "DUE": lay.cDue = c: n = n Or 2
                Case "STOCK": lay.cUnit = c: n = n Or 4
                Case "PLAT"
                    If lay.cPlat = 0 Then
                        lay.cPlat = c
                        n = n Or 8
                    End If
                Case "TIME"
                    times = times + 1
                    If times = 1 Then
                        lay.cTime = c
                    ElseIf times = 2 Then
                        lay.cDep = c
                    End If
                Case "LN"
                    lines = lines + 1
                    If lines = 1 Then
                        lay.cLine = c
                    ElseIf lines = 2 Then
                        lay.cInLine = c
                    End If
                Case "DESTINATION": If lay.cDest = 0 Then lay.cDest = c
                Case "OP": If lay.cOp = 0 Then lay.cOp = c
                Case "FROM": If lay.cFrom = 0 Then lay.cFrom = c
                Case "POS": If lay.cPos = 0 Then lay.cPos = c
            End Select
            If cap <> "" Then lay.lastCol = c
        Next c
        If n = 15 Then
            lay.headRow = r
            If lay.cUnit > 1 Then
                If CellText(ws.Cells(r, lay.cUnit - 1).Value) = "" Then lay.cCars = lay.cUnit - 1
            End If
            FindLayout = True
            Exit Function
        End If
    Next r
End Function

Public Function Cell(ws As Worksheet, r As Long, c As Long) As String
    If c > 0 Then Cell = CellText(ws.Cells(r, c).Value)
End Function

Public Function LastRow(ws As Worksheet) As Long
    LastRow = ws.UsedRange.Row + ws.UsedRange.Rows.Count - 1
End Function

Public Function IsFooterStart(ws As Worksheet, r As Long, lay As Layout) As Boolean
    ' The day's 'Berthing Arrangements' section begins (model.parse_sheet): the row's first text names a day.
    Dim c As Long, t As String, days As Variant, i As Long
    For c = 1 To lay.lastCol
        t = LCase$(CellText(ws.Cells(r, c).Value))
        If t <> "" Then Exit For
    Next c
    If InStr(t, "berthing arrangements") = 0 Then Exit Function
    days = Array("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    For i = 0 To 6
        If Left$(t, Len(days(i))) = days(i) Then IsFooterStart = True: Exit Function
    Next i
End Function

Public Function RowHasData(ws As Worksheet, r As Long, lay As Layout) As Boolean
    Dim cols As Variant, i As Long
    cols = Array(lay.cId, lay.cTime, lay.cLine, lay.cPlat, lay.cDest, lay.cCars, lay.cUnit, lay.cOp, lay.cDep, _
                 lay.cFrom, lay.cPos, lay.cInLine, lay.cDue, lay.cInId)
    For i = LBound(cols) To UBound(cols)
        If cols(i) > 0 Then
            If CellText(ws.Cells(r, cols(i)).Value) <> "" Then RowHasData = True: Exit Function
        End If
    Next i
End Function

Private Sub DataRead()
    ' The Data sheet read into memory once (a cell at a time took minutes): every look-up then reads the copy. A
    ' module's array is kept between calls, also in LibreOffice; DataForget drops it when the sheet is written.
    Dim ws As Worksheet, last As Long, cols As Long
    dataGrid = Empty
    dataN = 0
    dataCols = 0
    dataHeld = True
    Set dataIdx = Nothing
    On Error Resume Next
    Set ws = ThisWorkbook.Worksheets(DATA_SHEET)
    On Error GoTo 0
    If ws Is Nothing Then Exit Sub
    last = LastRow(ws)
    cols = ws.UsedRange.Column + ws.UsedRange.Columns.Count - 1
    If cols < 7 Then cols = 7
    If last < 1 Or CStr(ws.Cells(1, 1).Value) = "" Then Exit Sub
    dataGrid = ws.Range(ws.Cells(1, 1), ws.Cells(last, cols)).Value
    dataN = last
    dataCols = cols
    DataIndex
End Sub

Private Sub DataIndex()
    ' Each row found by its kind and keys at once (5.0.8: a look-up read every row, and the checks make thousands).
    ' A Collection's keys ignore case, as DataValue's keys do; the first row of equal keys is kept.
    Dim r As Long, k As String
    Set dataIdx = New Collection
    On Error Resume Next
    For r = 1 To dataN
        k = DataCell(r, 1) & "|" & LCase$(DataCell(r, 2)) & "|"
        dataIdx.Add r, k & LCase$(DataCell(r, 3))
        dataIdx.Add r, k & "*"
    Next r
    Err.Clear
    On Error GoTo 0
End Sub

Public Sub DataForget()
    dataHeld = False
    dataGrid = Empty
    Set dataIdx = Nothing
End Sub

Private Function DataCell(r As Long, c As Long) As String
    If c <= dataCols Then
        If Not IsError(dataGrid(r, c)) Then DataCell = CStr(dataGrid(r, c))
    End If
End Function

Public Function DataValue(kind As String, key1 As String, Optional key2 As String = "", _
                          Optional col As Long = 4, Optional fallback As Variant = "") As Variant
    ' A value from the Data sheet the app wrote (kind, key, key, value...), or `fallback`.
    Dim r As Long, k As String
    DataValue = fallback
    If Not dataHeld Or IsEmpty(dataGrid) Then DataRead
    If dataN = 0 Then Exit Function
    If dataIdx Is Nothing Then DataIndex            ' (LibreOffice may empty a module's object between calls)
    k = kind & "|" & LCase$(key1) & "|"
    If key2 = "" Then k = k & "*" Else k = k & LCase$(key2)
    On Error Resume Next
    r = dataIdx.Item(k)
    On Error GoTo 0
    If r > 0 Then
        If DataCell(r, 1) = kind Then DataValue = DataCell(r, col)   ' (the kind's case, as before)
    End If
End Function

Public Function DataRows(kind As String) As Variant
    ' Every Data sheet row of a kind (rstools.stpmacro.data_lines), each its next six columns as text; Array()
    ' when there are none.
    Dim r As Long, out() As Variant, n As Long
    DataRows = Array()
    If Not dataHeld Or IsEmpty(dataGrid) Then DataRead
    ReDim out(0 To 0)
    For r = 1 To dataN
        If DataCell(r, 1) = kind Then
            ReDim Preserve out(0 To n)
            out(n) = Array(DataCell(r, 2), DataCell(r, 3), DataCell(r, 4), DataCell(r, 5), DataCell(r, 6), _
                           DataCell(r, 7))
            n = n + 1
        End If
    Next r
    If n > 0 Then
        DataRows = out
    End If
End Function

Public Function StationOf(wb As Workbook) As String
    ' The station a platform workings book is for, from cell A1 of its first day tab (workings_berthing.station_layout).
    Dim ws As Worksheet, t As String
    For Each ws In wb.Worksheets
        If DayOfTab(ws.Name) >= 0 Then
            t = LCase$(CellText(ws.Cells(1, 1).Value))
            t = Replace(t, "london victoria", "victoria")
            If Left$(t, 8) = "victoria" Then StationOf = "Victoria": Exit Function
            If Left$(t, 13) = "london bridge" Then StationOf = "London Bridge": Exit Function
            If Left$(t, 8) = "brighton" Then StationOf = "Brighton": Exit Function
            StationOf = CellText(ws.Cells(1, 1).Value)
            Exit Function
        End If
    Next ws
End Function

Public Function NewPath(source As String, suffix As String) As String
    ' A new file beside `source`, '<name> (<suffix>).xlsx', numbered if one is there: never over a file.
    Dim folder As String, stem As String, p As String, n As Long
    folder = Left$(source, InStrRev(source, Application.PathSeparator))
    stem = Mid$(source, Len(folder) + 1)
    If InStrRev(stem, ".") > 0 Then stem = Left$(stem, InStrRev(stem, ".") - 1)
    p = folder & stem & " (" & suffix & ").xlsx"
    n = 1
    Do While Exists(p)
        n = n + 1
        p = folder & stem & " (" & suffix & ") (" & n & ").xlsx"
    Loop
    NewPath = p
End Function

Public Function Exists(ByVal p As String) As Boolean
    ' Whether a file is at `p`, hidden and system files included (Dir$ on its own does not see them).
    On Error Resume Next
    Exists = (Len(Dir$(p, vbHidden Or vbSystem Or vbReadOnly)) > 0)
    On Error GoTo 0
End Function

Public Sub SaveNew(ByVal wb As Workbook, ByVal p As String)
    ' Save `wb` as a new .xlsx at `p`, never over a file: one that took the name since NewPath chose it stops the
    ' run (fsutil.move_new's rule). Excel's own replace question is kept quiet only once the name is known free.
    If Exists(p) Then Err.Raise vbObjectError + 513, "SaveNew", "another file took the name " & FileNameOf(p) & _
        " while the copy was being made, so it was not saved."
    On Error Resume Next
    If pgHeld Then Application.Calculation = pgCalc  ' (Excel keeps the setting in the file: the copy is saved with
    On Error GoTo 0                                  '  the planner's own, its formulas worked out)
    Application.DisplayAlerts = False
    wb.SaveAs p, 51
    Application.DisplayAlerts = True
    On Error Resume Next
    If pgHeld Then Application.Calculation = -4135   ' xlCalculationManual, for the rest of the run
    On Error GoTo 0
End Sub

Public Function OpenInput(ByVal path As String, ByVal readOnly As Boolean) As Workbook
    ' Open a planner's file with its own macros switched off and its links left alone. A book opened by a macro
    ' otherwise runs its Workbook_Open and event code, whatever Excel's Trust Center says.
    Dim was As Long, known As Boolean, n As Long, d As String, src As String
    On Error Resume Next
    was = Application.AutomationSecurity
    known = (Err.Number = 0)
    Err.Clear
    If known Then Application.AutomationSecurity = 3          ' msoAutomationSecurityForceDisable
    On Error GoTo Failed
    Set OpenInput = Workbooks.Open(path, 0, readOnly)
    If known Then Application.AutomationSecurity = was
    Exit Function
Failed:
    n = Err.Number: d = Err.Description: src = Err.Source
    If known Then Application.AutomationSecurity = was
    Err.Raise n, src, d
End Function

Public Function FreeSheetName(ByVal wb As Workbook, ByVal want As String) As String
    ' `want`, or 'want (2)', '(3)'... where the book already has a sheet of that name, case ignored
    ' (fsutil.sheet_title): a copy checked again keeps its first results.
    Dim ws As Object, t As String, n As Long, taken As Boolean
    t = want
    n = 1
    Do
        taken = False
        For Each ws In wb.Sheets
            If LCase$(ws.Name) = LCase$(t) Then taken = True: Exit For
        Next ws
        If Not taken Then Exit Do
        n = n + 1
        t = Left$(want, 31 - Len(" (" & n & ")")) & " (" & n & ")"
    Loop
    FreeSheetName = t
End Function

Public Function Writable(ByVal ws As Worksheet) As Boolean
    ' Whether the macro can mark this tab: a protected tab is unprotected when it has no password (the copy is a
    ' new file, and the app ignores protection); one with a password is left as it is, and the caller says so.
    If Not ws.ProtectContents Then Writable = True: Exit Function
    On Error Resume Next
    ws.Unprotect ""
    On Error GoTo 0
    Writable = Not ws.ProtectContents
End Function

Public Function SafeText(ByVal s As String) As String
    ' Text fit for a cell (fsutil.clean_cell): control characters a workbook cannot hold taken out, and text longer
    ' than a cell holds cut short with a note saying so.
    Dim i As Long, ch As Long, out As String, note As String, clean As Boolean
    clean = True                                     ' (most text has nothing to take out: it is not rebuilt)
    For i = 1 To Len(s)
        ch = AscW(Mid$(s, i, 1))
        If ch < 0 Then ch = ch + 65536
        If (ch < 32 And ch <> 9 And ch <> 10 And ch <> 13) Or (ch >= &HD800& And ch <= &HDFFF&) Or ch >= &HFFFE& Then
            clean = False
            Exit For
        End If
    Next i
    If clean Then
        out = s
    Else
        For i = 1 To Len(s)
            ch = AscW(Mid$(s, i, 1))
            If ch < 0 Then ch = ch + 65536
            If (ch >= 32 Or ch = 9 Or ch = 10 Or ch = 13) And Not (ch >= &HD800& And ch <= &HDFFF&) _
                    And ch <> &HFFFE& And ch <> &HFFFF& Then
                out = out & Mid$(s, i, 1)
            End If
        Next i
    End If
    If Len(out) > 32767 Then
        note = " ... [cut short: " & Format$(Len(out), "#,##0") & " characters, more than an Excel cell holds]"
        out = Left$(out, 32767 - Len(note)) & note
    End If
    SafeText = out
End Function

Public Sub PutText(ByVal c As Range, ByVal s As String)
    ' Text from an input file into a cell as text, never as a formula or a number ('=HYPERLINK(...)', '2E45'
    ' stay as written; fsutil.plain_text and clean_cell).
    c.NumberFormat = "@"
    c.Value = SafeText(s)
End Sub

Public Function Part(ByVal s As String, ByVal sep As String, ByVal i As Long) As String
    ' Python's s.split(sep)[i]: '' where there is no such part (VBA's Split of '' has none, so Split("")(0) stops).
    Dim bits As Variant
    If s = "" Then Exit Function
    bits = Split(s, sep)
    If i >= LBound(bits) And i <= UBound(bits) Then Part = bits(i)
End Function

Public Sub Progress(ByVal what As String)
    ' What the macro is doing, on Excel's status bar (the screen is not redrawn while it works, so without this a
    ' long run looks as if Excel has stopped), and the time each step takes (RunDone writes them on the Trial
    ' sheet). The first step of a run also stops Excel recalculating every open workbook after each cell the
    ' macro writes; RunDone puts the planner's own setting back.
    On Error Resume Next
    If Not pgOn Then
        pgOn = True
        pgN = 0
        ReDim pgName(0 To 15)
        ReDim pgSecs(0 To 15)
        pgStart = Timer
        pgCalc = Application.Calculation
        pgHeld = (Err.Number = 0)
        Err.Clear
        If pgHeld Then Application.Calculation = -4135   ' xlCalculationManual
    Else
        StepEnds
    End If
    pgStep = what
    If InStr(pgStep, ": ") > 0 Then pgStep = Left$(pgStep, InStr(pgStep, ": ") - 1)   ' (a tab's step counts
    pgAt = Timer                                                                        '  towards its whole step)
    Application.StatusBar = "STP macros: " & what & "..."
    On Error GoTo 0
End Sub

Private Function SecsSince(ByVal t As Double) As Double
    SecsSince = Timer - t
    If SecsSince < 0 Then SecsSince = SecsSince + 86400#   ' (past midnight)
End Function

Private Sub StepEnds()
    ' The step running is over: its time added to its name's.
    Dim i As Long
    For i = 1 To pgN
        If pgName(i) = pgStep Then Exit For
    Next i
    If i > pgN Then
        pgN = pgN + 1
        If pgN > UBound(pgName) Then
            ReDim Preserve pgName(0 To 2 * pgN)
            ReDim Preserve pgSecs(0 To 2 * pgN)
        End If
        pgName(pgN) = pgStep
        i = pgN
    End If
    pgSecs(i) = pgSecs(i) + SecsSince(pgAt)
End Sub

Public Sub RunDone(ByVal title As String)
    ' The run is over: Excel's own status bar and calculation setting back, and how long each step took written
    ' on the Trial sheet ('Last run'), for finding what is slow on a planner's PC.
    Dim i As Long, t As String, ws As Worksheet
    On Error Resume Next
    If pgOn Then
        StepEnds
        If pgHeld Then Application.Calculation = pgCalc
        For i = 1 To pgN
            If t <> "" Then t = t & "; "
            t = t & pgName(i) & " " & Format$(pgSecs(i), "0.0") & " s"
        Next i
        Set ws = ThisWorkbook.Worksheets("Trial")
        ws.Range("B16").Value = title & " on " & DateText(Date) & " at " & Clock(Hour(Now) * 60 + Minute(Now)) & _
                                ": " & Format$(SecsSince(pgStart), "0.0") & " s in all (" & t & ")"
        ThisWorkbook.Saved = True                    ' (the shared copy is not offered for saving with these times)
    End If
    pgOn = False
    pgHeld = False
    Application.StatusBar = False
    On Error GoTo 0
End Sub

Public Function FrontPath(row As Long) As String
    FrontPath = Trim$(CStr(ThisWorkbook.Worksheets(FRONT_SHEET).Cells(row, 2).Value))
End Function

Public Function ChosenFile(row As Long, what As String, title As String) As String
    ' A front sheet row's file for a button, or '' after saying why not: none chosen, or no longer there.
    Dim p As String
    p = FrontPath(row)
    If p = "" Then
        Tell "Choose " & what & " on the " & FRONT_SHEET & " sheet, then press the button again.", title
    ElseIf Len(Dir$(p)) = 0 Then
        Tell NoFile(p), title
    Else
        ChosenFile = p
    End If
End Function

Public Sub Tell(ByVal said As String, ByVal title As String)
    ' A run's result, or why there is none, in a message box: with an exclamation mark where nothing was saved or
    ' something needs looking at.
    Dim look As Boolean
    look = (InStr(said, "Saved") = 0 Or InStr(said, "could not ") > 0 Or InStr(said, "with a password") > 0)
    MsgBox said, IIf(look, vbExclamation, vbInformation), title
End Sub

Public Sub Halted(ByVal title As String, ByVal why As String)
    ' A button's run stopped by an error nothing else caught. (`why` is handed over as the error is caught: RunDone's
    ' own On Error lines empty Err.)
    RunDone title
    Tell title & " stopped before it finished: " & CouldNot("", why), title
End Sub

Public Function CouldNot(ByVal what As String, ByVal why As String) As String
    ' What could not be done, why, and what to do: 'The RSIDs could not be checked: disk full. Your own files...'
    why = Trim$(why)
    If why = "" Then why = "Excel gave no reason"
    If Right$(why, 1) <> "." Then why = why & "."
    CouldNot = IIf(what = "", "", what & ": ") & why & vbLf & _
               "Your own files are as they were. Close any other workbooks, then press the button again."
End Function

Public Function NoFile(ByVal p As String) As String
    ' A file that is not there, in the app's words (fsutil.no_file).
    NoFile = FileNameOf(p) & " could not be found. Check it has not been moved or renamed, then choose it again." & _
             vbLf & p
End Function

Public Function LockedSaid(ByVal whose As String, ByVal tabs As String, ByVal done As String) As String
    ' 'The MO, TO tabs are protected with a password, so they were not marked.', and what to do. `tabs`: ', ' between.
    Dim many As Boolean
    many = (InStr(tabs, ", ") > 0)
    LockedSaid = whose & " " & tabs & IIf(many, " tabs are", " tab is") & " protected with a password, so " & _
                 IIf(many, "they were", "it was") & " not " & done & ". Remove the password in Excel (Review > " & _
                 "Unprotect Sheet), then press the button again."
End Function

Public Function OpenAlready(path As String) As String
    ' A message when Excel already has this file, or another of the same name, open ('' when it has not): opening
    ' it again would hand back the planner's own window (and Excel refuses two books of one name).
    Dim wb As Workbook, nm As String
    nm = LCase$(Mid$(path, InStrRev(path, Application.PathSeparator) + 1))
    On Error Resume Next
    For Each wb In Application.Workbooks
        If LCase$(wb.FullName) = LCase$(path) Then
            OpenAlready = wb.Name & " is open in Excel. Close it, then press the button again."
            Exit For
        ElseIf LCase$(wb.Name) = nm Then
            OpenAlready = "Another file named " & wb.Name & " is open in Excel, which opens only one of a name at a " & _
                          "time. Close it, then press the button again."
            Exit For
        End If
    Next wb
    On Error GoTo 0
End Function

Public Sub CloseQuietly(wb As Workbook)
    ' Close a book this macro opened, without saving, never stopping on an error (for the error handlers).
    On Error Resume Next
    If Not wb Is Nothing Then wb.Close False
    On Error GoTo 0
End Sub

Public Function FileNameOf(path As String) As String
    ' A path's file name ('C:\Plans\Victoria.xlsx' -> 'Victoria.xlsx').
    FileNameOf = Mid$(path, InStrRev(path, Application.PathSeparator) + 1)
End Function

Public Function DateText(d As Date) As String
    ' 'dd/mm/yyyy' (the app's way of writing dates; VBA's Format reads differently in other spreadsheets).
    DateText = Right$("0" & Day(d), 2) & "/" & Right$("0" & Month(d), 2) & "/" & Year(d)
End Function

Public Sub Note(c As Range, text As String)
    ' A hover note on a cell, the app's way (xlstyle.hover_note): its text, replacing any note there.
    If Not c.Comment Is Nothing Then c.Comment.Delete
    c.AddComment text
End Sub

Public Function HexColour(rrggbb As String) As Long
    ' An 'RRGGBB' colour (the app's way of writing them) as VBA's colour number.
    HexColour = RGB(CLng("&H" & Mid$(rrggbb, 1, 2)), CLng("&H" & Mid$(rrggbb, 3, 2)), CLng("&H" & Mid$(rrggbb, 5, 2)))
End Function

Public Function Plural(n As Long, one As String, Optional many As String = "") As String
    Dim m As String                                  ' (an Optional left out is not assigned to)
    If n = 1 Then
        Plural = "1 " & one
    Else
        m = many
        If m = "" Then m = one & "s"
        Plural = Format$(n, "#,##0") & " " & m
    End If
End Function

Public Sub AddButton(ws As Worksheet, address As String, w As Double, h As Double, caption As String, _
                     action As String, buttonName As String)
    ' A form button over a cell that runs a macro of this workbook. (LibreOffice, where packaging/macro_check*.py
    ' test the macros, refuses OnAction: there the button is left without its macro.)
    Dim b As Object
    Set b = ws.Buttons.Add(ws.Range(address).Left, ws.Range(address).Top, w, h)
    b.Caption = caption
    b.Name = buttonName
    On Error Resume Next
    b.OnAction = action
    On Error GoTo 0
End Sub

' --------------------------------------------------------------------------- CWN text
Public Function IsSpace(ByVal c As String) As Boolean
    ' Python's \s for one character: a space, tab, line feed, carriage return, vertical tab or form feed.
    IsSpace = (c = " " Or c = vbTab Or c = vbLf Or c = vbCr Or c = Chr$(11) Or c = Chr$(12))
End Function

Public Function WordChar(ByVal ch As String) As Boolean
    ' Python's \w for one character: a letter, a digit or '_'.
    If ch = "" Then Exit Function
    WordChar = (LCase$(ch) <> UCase$(ch)) Or (ch >= "0" And ch <= "9") Or ch = "_"
End Function

Public Function Ecs(ByVal headcode As String) As Boolean
    ' Empty stock and light engines (class 0, 3 and 5 headcodes): their times are written 'HH+MM'
    ' (rstools.others.EMPTY_CLASSES).
    If Len(headcode) > 0 Then Ecs = (InStr("035", Left$(headcode, 1)) > 0)
End Function

Public Function IsNextWorking(ByVal t As String) As Boolean
    ' A next-day working line ('Berth BI104 05+59MO (1)', 'SU305 05+32MO (2)'): cwn_compare.model.is_next_working.
    Dim s As String, i As Long, n As Long
    s = LCase$(t)
    If Left$(s, 5) = "berth" Then
        If Len(s) = 5 Then IsNextWorking = True: Exit Function
        If Not WordChar(Mid$(s, 6, 1)) Then IsNextWorking = True: Exit Function
    End If
    i = 1
    n = 0
    Do While i <= Len(s) And Mid$(s, i, 1) >= "a" And Mid$(s, i, 1) <= "z"
        i = i + 1
        n = n + 1
    Loop
    If n < 1 Or n > 4 Then Exit Function
    n = 0
    Do While IsDigitAt(s, i)
        i = i + 1
        n = n + 1
    Loop
    If n < 1 Or n > 4 Then Exit Function
    n = 0
    Do While i <= Len(s) And IsSpace(Mid$(s, i, 1))
        i = i + 1
        n = n + 1
    Loop
    If n = 0 Then Exit Function
    n = 0
    Do While IsDigitAt(s, i)
        i = i + 1
        n = n + 1
    Loop
    If n < 1 Or n > 2 Then Exit Function
    If i > Len(s) Then Exit Function
    If InStr(".+:", Mid$(s, i, 1)) = 0 Then Exit Function
    IsNextWorking = IsDigitAt(s, i + 1) And IsDigitAt(s, i + 2)
End Function

Public Sub ReadyCommon()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
