Attribute VB_Name = "Front"
Option Explicit

' Train Planning Tools - the STP macro workbook's front sheet. SetUp is run once by the app as it makes the
' workbook (rstools/stpmacro): it makes the Trial sheet, the front sheet where planners choose their files and run
' each function, and the hidden Data sheet from the file the app wrote (TPR platform lengths and re-occupation
' margins, the fleet's unit lengths, the colours): the app's own lists, so the macros follow the same rules.

Public Sub SetUp(appVersion As String, Optional dataPath As String = "")
    Dim ws As Worksheet, labels As Variant, i As Long
    MakeTrial appVersion
    Set ws = ThisWorkbook.Worksheets.Add(Before:=ThisWorkbook.Worksheets(1))
    ws.Name = FRONT
    ws.Cells(1, 1).Value = "Train Planning Tools " & ChrW(8211) & " STP macro workbook"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 14
    ws.Cells(2, 1).Value = "Made by Train Planning Tools " & appVersion & " on " & Day(Date) & "/" & _
                           Right$("0" & Month(Date), 2) & "/" & Year(Date)
    ws.Cells(4, 1).Value = "Your files"
    ws.Cells(4, 1).Font.Bold = True
    labels = Array("Platform workings", "Platform workings to compare with", "CWN", "CWN to compare with", _
                   "STP XML", "LTP berthing chart")
    For i = 0 To UBound(labels)
        ws.Cells(5 + i, 1).Value = labels(i)
        AddButton ws, "C" & (5 + i), 70, 16, "Choose...", "ChooseFile", "Choose" & (5 + i)
    Next i
    ws.Cells(12, 1).Value = "Run"
    ws.Cells(12, 1).Font.Bold = True
    AddButton ws, "A13", 160, 20, "Check platform workings", "CheckPlatformWorkings", "RunPlatforms"
    ws.Cells(13, 2).Value = "Clashes, trains too long for the platform and arrivals inside the re-occupation " & _
                            "margin, in a new marked copy of your platform workings."
    ws.Columns(1).ColumnWidth = 34
    ws.Columns(2).ColumnWidth = 70
    ws.Columns(3).ColumnWidth = 12
    LoadData dataPath
    ws.Activate
End Sub

Public Sub ChooseFile()
    ' A front sheet Choose... button: the file picked goes in column B of its row.
    Dim r As Long, got As Variant
    r = CLng(Mid$(Application.Caller, Len("Choose") + 1))
    If r = 9 Then
        got = Application.GetOpenFilename("Attune XML (*.xml),*.xml", , "Choose the STP XML")
    Else
        got = Application.GetOpenFilename("Excel workbooks (*.xlsx;*.xlsm),*.xlsx;*.xlsm", , "Choose the file")
    End If
    If VarType(got) = vbString Then ThisWorkbook.Worksheets(FRONT).Cells(r, 2).Value = got
End Sub

Private Sub LoadData(dataPath As String)
    ' The app's lists, one tab-separated line each (kind, key, key, value...), into the hidden Data sheet.
    Dim ws As Worksheet, f As Integer, line As String, parts As Variant, r As Long, c As Long
    Set ws = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count))
    ws.Name = DATA_SHEET
    If dataPath <> "" Then
        If Len(Dir$(dataPath)) > 0 Then
            f = FreeFile
            Open dataPath For Input As #f
            Do While Not EOF(f)
                Line Input #f, line
                If line <> "" Then
                    r = r + 1
                    parts = Split(line, vbTab)
                    For c = 0 To UBound(parts)
                        ws.Cells(r, c + 1).NumberFormat = "@"
                        ws.Cells(r, c + 1).Value = parts(c)
                    Next c
                End If
            Loop
            Close #f
        End If
    End If
    ws.Visible = xlSheetHidden
End Sub
