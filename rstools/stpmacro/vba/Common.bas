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
    ' A cell's text with its spaces collapsed (rstools.cells.cell_text); a time kept as a number reads as HH.MM.
    Dim s As String
    If IsError(v) Or IsEmpty(v) Then Exit Function
    If VarType(v) = vbDouble Or VarType(v) = vbDate Then
        If CDbl(v) >= 0 And CDbl(v) < 2 And CDbl(v) <> Int(CDbl(v)) Then
            CellText = Clock(CLng(CDbl(v) * 1440), ".")
            Exit Function
        End If
    End If
    s = Trim$(CStr(v))
    Do While InStr(s, "  ") > 0
        s = Replace(s, "  ", " ")
    Loop
    CellText = s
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
    ' The day a platform workings tab is for (0 Monday ... 6 Sunday), from its name's first word; -1 for another
    ' tab (cwn_compare.days.sheet_day).
    Dim w As String, codes As Variant, i As Long
    w = UCase$(Trim$(tabName))
    If InStr(w, " ") > 0 Then w = Left$(w, InStr(w, " ") - 1)
    codes = Array("MO", "TO", "WO", "THO", "FO", "SO", "SUO")
    DayOfTab = -1
    For i = 0 To 6
        If w = codes(i) Then DayOfTab = i: Exit Function
    Next i
    If w = "SUN" Then DayOfTab = 6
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
End Sub

Public Sub DataForget()
    dataHeld = False
    dataGrid = Empty
End Sub

Private Function DataCell(r As Long, c As Long) As String
    If c <= dataCols Then
        If Not IsError(dataGrid(r, c)) Then DataCell = CStr(dataGrid(r, c))
    End If
End Function

Public Function DataValue(kind As String, key1 As String, Optional key2 As String = "", _
                          Optional col As Long = 4, Optional fallback As Variant = "") As Variant
    ' A value from the Data sheet the app wrote (kind, key, key, value...), or `fallback`.
    Dim r As Long
    DataValue = fallback
    If Not dataHeld Or IsEmpty(dataGrid) Then DataRead
    For r = 1 To dataN
        If DataCell(r, 1) = kind Then
            If LCase$(DataCell(r, 2)) = LCase$(key1) Then
                If key2 = "" Or LCase$(DataCell(r, 3)) = LCase$(key2) Then
                    DataValue = DataCell(r, col)
                    Exit Function
                End If
            End If
        End If
    Next r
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
    Do While Len(Dir$(p)) > 0
        n = n + 1
        p = folder & stem & " (" & suffix & ") (" & n & ").xlsx"
    Loop
    NewPath = p
End Function

Public Function FrontPath(row As Long) As String
    FrontPath = Trim$(CStr(ThisWorkbook.Worksheets(FRONT_SHEET).Cells(row, 2).Value))
End Function

Public Function ChosenFile(row As Long, what As String, title As String) As String
    ' A front sheet row's file for a button, or '' after saying why not: none chosen, or no longer there.
    Dim p As String
    p = FrontPath(row)
    If p = "" Then
        MsgBox "Choose " & what & " on the " & FRONT_SHEET & " sheet first.", vbExclamation, title
    ElseIf Len(Dir$(p)) = 0 Then
        MsgBox "This file could not be found:" & vbLf & p, vbExclamation, title
    Else
        ChosenFile = p
    End If
End Function

Public Function OpenAlready(path As String) As String
    ' A message when Excel already has this file, or another of the same name, open ('' when it has not): opening
    ' it again would hand back the planner's own window (and Excel refuses two books of one name).
    Dim wb As Workbook, nm As String
    nm = LCase$(Mid$(path, InStrRev(path, Application.PathSeparator) + 1))
    On Error Resume Next
    For Each wb In Application.Workbooks
        If LCase$(wb.FullName) = LCase$(path) Or LCase$(wb.Name) = nm Then
            OpenAlready = "Close " & wb.Name & " in Excel first, then try again."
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
    If n = 1 Then
        Plural = "1 " & one
    Else
        If many = "" Then many = one & "s"
        Plural = Format$(n, "#,##0") & " " & many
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
