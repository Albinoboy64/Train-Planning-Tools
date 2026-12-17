Attribute VB_Name = "Common"
Option Explicit

' Train Planning Tools - the STP macro workbook: what every function shares. Reading CWNs and platform workings as
' the app reads them (cwn_compare/model.py: the heading row, train blocks, times), the Data sheet the app writes
' (rstools/stpmacro: TPR lengths and margins, the fleet, colours) and saving a new marked copy beside the input,
' never over a file.

Public Const DAY_FROM As Long = 180              ' the workings' day starts at 03:00 (workings_check.DAY_FROM)
Public Const DAY_TO As Long = 1620
Public Const FRONT As String = "STP macros"
Public Const DATA_SHEET As String = "Data"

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

Public Function DataValue(kind As String, key1 As String, Optional key2 As String = "", _
                          Optional col As Long = 4, Optional fallback As Variant = "") As Variant
    ' A value from the Data sheet the app wrote (kind, key, key, value...), or `fallback`.
    Dim ws As Worksheet, r As Long, last As Long
    DataValue = fallback
    On Error Resume Next
    Set ws = ThisWorkbook.Worksheets(DATA_SHEET)
    On Error GoTo 0
    If ws Is Nothing Then Exit Function
    last = LastRow(ws)
    For r = 1 To last
        If CStr(ws.Cells(r, 1).Value) = kind Then
            If LCase$(CStr(ws.Cells(r, 2).Value)) = LCase$(key1) Then
                If key2 = "" Or LCase$(CStr(ws.Cells(r, 3).Value)) = LCase$(key2) Then
                    DataValue = ws.Cells(r, col).Value
                    Exit Function
                End If
            End If
        End If
    Next r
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
    FrontPath = Trim$(CStr(ThisWorkbook.Worksheets(FRONT).Cells(row, 2).Value))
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
    ' A form button over a cell that runs a macro of this workbook. (LibreOffice, where packaging/macro_check.py
    ' tests the macros, refuses OnAction: there the button is left without its macro.)
    Dim b As Object
    Set b = ws.Buttons.Add(ws.Range(address).Left, ws.Range(address).Top, w, h)
    b.Caption = caption
    b.Name = buttonName
    On Error Resume Next
    b.OnAction = action
    On Error GoTo 0
End Sub
