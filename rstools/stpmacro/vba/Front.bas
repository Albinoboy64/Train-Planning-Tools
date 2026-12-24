Attribute VB_Name = "Front"
Option Explicit

' Train Planning Tools - the STP macro workbook's front sheet. SetUp is run once by the app as it makes the
' workbook (rstools/stpmacro): it makes the Trial sheet, the front sheet where planners choose their files and run
' each function, and the hidden Data sheet from the file the app wrote (TPR platform lengths and re-occupation
' margins, the fleet's unit lengths, the berth list, the chart's facilities, the RSID ranges and service codes):
' the app's own lists, so the macros follow the same rules.

Public Sub SetUp(appVersion As String, Optional dataPath As String = "")
    Dim ws As Worksheet, labels As Variant, i As Long
    CompileAll
    MakeTrial appVersion
    Set ws = ThisWorkbook.Worksheets.Add(Before:=ThisWorkbook.Worksheets(1))
    ws.Name = FRONT_SHEET
    ws.Cells(1, 1).Value = "Train Planning Tools " & ChrW(8211) & " STP macro workbook"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 14
    ws.Cells(2, 1).Value = "Made by Train Planning Tools " & appVersion & " on " & DateText(Date)
    ws.Cells(4, 1).Value = "Your files"
    ws.Cells(4, 1).Font.Bold = True
    labels = Array("Platform workings", "Platform workings to compare with", "CWN", "CWN to compare with", _
                   "STP XML", "LTP berthing chart", "VPT or RSID list")
    For i = 0 To UBound(labels)
        ws.Cells(5 + i, 1).Value = labels(i)
        AddButton ws, "C" & (5 + i), 70, 16, "Choose...", "ChooseFile", "Choose" & (5 + i)
    Next i
    ws.Cells(13, 1).Value = "Run"
    ws.Cells(13, 1).Font.Bold = True
    RunRow ws, 14, "Compare two CWNs or platform workings", "CompareFiles", "RunCompare", _
           "What changed between two CWNs, or two sets of platform workings, marked in a new copy of the newer one."
    RunRow ws, 15, "Add berthing to platform workings", "AddBerthingInfo", "RunBerthing", _
           "The units berthed at each platform and siding, added to a new copy of your platform workings."
    RunRow ws, 16, "Find missing activities", "FindMissing", "RunMissing", _
           "STABLD, ATTACH, DETACH, CET and WASH the STP XML's diagrams could or should have."
    RunRow ws, 17, "Check the berthing chart", "CheckChart", "RunChart", _
           "Attune's next-day workings in the STP XML, checked against the berths on your LTP berthing chart."
    RunRow ws, 18, "Check platform workings", "CheckPlatformWorkings", "RunPlatforms", _
           "Clashes, trains too long for the platform and arrivals inside the re-occupation margin, in a new " & _
           "marked copy of your platform workings."
    RunRow ws, 19, "Check RSIDs", "CheckRsids", "RunRsids", _
           "Every passenger train's RSID in your VPT or RSID list, checked against GTR's RSID rules, in a new " & _
           "workbook."
    ws.Columns(1).ColumnWidth = 40
    ws.Columns(2).ColumnWidth = 70
    ws.Columns(3).ColumnWidth = 12
    LoadData dataPath
    If UBound(DataRows("length")) < 0 Then
        ws.Cells(3, 1).Value = "Note: made without TPRs (added in the app on the track map, with Maps > " & _
                               "Add PDFs...), so Check platform workings does not check platform lengths, and uses a " & _
                               DataValue("setting", "default_margin", "", 3, "3") & _
                               "-minute re-occupation margin everywhere."
    End If
    ws.Activate
End Sub

Private Sub RunRow(ws As Worksheet, r As Long, caption As String, action As String, buttonName As String, _
                   what As String)
    ' A Run button in column A and what it does in column B.
    AddButton ws, "A" & r, 200, 20, caption, action, buttonName
    ws.Cells(r, 2).Value = what
    ws.Cells(r, 2).WrapText = True
End Sub

Public Sub ChooseFile()
    ' A front sheet Choose... button: the file picked goes in column B of its row.
    Dim r As Long, got As Variant
    If TypeName(Application.Caller) <> "String" Then Exit Sub   ' (run from the Macros list, not a button)
    r = CLng(Mid$(Application.Caller, Len("Choose") + 1))
    If r = 9 Then
        got = Application.GetOpenFilename("Attune XML (*.xml),*.xml", , "Choose the STP XML")
    ElseIf r = 11 Then
        got = Application.GetOpenFilename("VPT or RSID list (*.vpt;*.csv;*.xlsx;*.xlsm),*.vpt;*.csv;*.xlsx;*.xlsm", , _
                                          "Choose the VPT or RSID list")
    Else
        got = Application.GetOpenFilename("Excel workbooks (*.xlsx;*.xlsm;*.xls),*.xlsx;*.xlsm;*.xls", , _
                                          "Choose the file: " & ThisWorkbook.Worksheets(FRONT_SHEET).Cells(r, 1).Value)
    End If
    If VarType(got) = vbString Then ThisWorkbook.Worksheets(FRONT_SHEET).Cells(r, 2).Value = got
    ThisWorkbook.Saved = True                        ' (the shared copy is not offered for saving with one planner's files)
End Sub

Private Sub CompileAll()
    ' Excel reads a module only when one of its procedures is first run, so a module it cannot read at all would
    ' show only when a planner presses its button. Running each module's Ready here, as the app makes the workbook,
    ' stops the build instead. It does not find every fault: Excel compiles each procedure as it is first run
    ' (packaging/macro_check_excel.py has it compile them all, before a release).
    ReadyBerthing
    ReadyChartIssues
    ReadyCommon
    ReadyDiffRead
    ReadyDifferences
    ReadyMissing
    ReadyPlatforms
    ReadyRsidRules
    ReadyTrial
    ReadyXmlRead
End Sub

Private Sub LoadData(dataPath As String)
    ' The app's lists, one tab-separated line each (kind, key, key, value...), into the hidden Data sheet.
    ' Rows of one length go in together: a cell at a time took most of the time the workbook takes to make.
    Dim ws As Worksheet, f As Integer, line As String, parts As Variant, r As Long, c As Long
    Dim held() As Variant, n As Long, i As Long, wide As Long, vals As Variant
    ReDim held(0 To 1023)
    Set ws = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count))
    ws.Name = DATA_SHEET
    If dataPath <> "" Then
        If Len(Dir$(dataPath)) > 0 Then
            f = FreeFile
            Open dataPath For Input As #f
            Do While Not EOF(f)
                Line Input #f, line
                If line <> "" Then
                    If n > UBound(held) Then
                        ReDim Preserve held(0 To 2 * n)
                    End If
                    held(n) = Split(line, vbTab)
                    n = n + 1
                End If
            Loop
            Close #f
            Do While r < n
                wide = UBound(held(r)) + 1
                i = r
                Do While i < n
                    If UBound(held(i)) + 1 <> wide Then Exit Do
                    i = i + 1
                Loop
                vals = Empty
                ReDim vals(1 To i - r, 1 To wide)
                For i = 1 To UBound(vals, 1)
                    parts = held(r + i - 1)
                    For c = 1 To wide
                        vals(i, c) = parts(c - 1)
                    Next c
                Next i
                PutBlock ws, r + 1, 1, vals, UBound(vals, 1), wide
                r = r + UBound(vals, 1)
            Loop
        End If
    End If
    ws.Visible = xlSheetHidden
    DataForget                                       ' (the macros read the new sheet)
End Sub
