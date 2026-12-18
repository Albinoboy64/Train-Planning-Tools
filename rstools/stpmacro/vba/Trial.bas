Attribute VB_Name = "Trial"
Option Explicit

' Train Planning Tools - the STP macro workbook's trial sheet (TPT plans\STP macro plan.md): it checks that Excel
' runs this workbook's macros where it is kept (the shared drive), and that the parts the STP functions need are
' there. It reads and changes no other file. MakeTrial is run once by the app as it makes the workbook
' (rstools/stpmacro), through Front.SetUp; RunTrial by the button on the Trial sheet.

Public Sub MakeTrial(appVersion As String)
    Dim ws As Worksheet
    Application.DisplayAlerts = False
    Do While ThisWorkbook.Worksheets.Count > 1
        ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count).Delete
    Loop
    Application.DisplayAlerts = True
    Set ws = ThisWorkbook.Worksheets(1)
    ws.Name = "Trial"
    ws.Range("A1").Value = "Train Planning Tools " & ChrW(8211) & " STP macro workbook (trial)"
    ws.Range("A2").Value = "Made by Train Planning Tools " & appVersion & " on " & DateText(Now)
    ws.Range("A4").Value = "1. Copy this workbook to the shared drive and open it from there."
    ws.Range("A5").Value = "2. If Excel shows a bar about macros, choose Enable content."
    ws.Range("A6").Value = "3. Press Run the trial. A message should say the macros ran."
    ws.Range("A8").Value = "Macros ran"
    ws.Range("B8").Value = "Not yet"
    ws.Range("A9").Value = "Excel version"
    ws.Range("A10").Value = "Opened from"
    ws.Range("A11").Value = "Large XML reader"
    ws.Range("A12").Value = "XML reader"
    ws.Range("A13").Value = "File access"
    ws.Range("A14").Value = "File picker"
    ws.Range("A16").Value = "Last run"                ' (how long each step of the last button's run took)
    ws.Range("A1").Font.Bold = True
    ws.Range("A1").Font.Size = 14
    ws.Range("A8:A16").Font.Bold = True
    ws.Columns(1).ColumnWidth = 22
    ws.Columns(2).ColumnWidth = 70
    AddButton ws, "C4", 120, 24, "Run the trial", "RunTrial", "RunTrial"
End Sub

Public Sub RunTrial()
    Dim ws As Worksheet
    Set ws = ThisWorkbook.Worksheets("Trial")
    ws.Range("B8:B14").ClearContents
    ws.Range("B8").Value = "Yes, at " & DateText(Now) & " " & Clock(Hour(Now) * 60 + Minute(Now))
    ws.Range("B9").Value = Application.Version & IIf(Is64(), " (64-bit)", " (32-bit)")
    ws.Range("B10").Value = ThisWorkbook.Path
    ws.Range("B11").Value = Works("MSXML2.SAXXMLReader.6.0")
    ws.Range("B12").Value = Works("MSXML2.DOMDocument.6.0")
    ws.Range("B13").Value = Works("Scripting.FileSystemObject")
    ws.Range("B14").Value = IIf(Application.FileDialog(3) Is Nothing, "No", "Yes")
    ThisWorkbook.Saved = True                        ' (the shared copy is not offered for saving with these results)
    MsgBox "The macros ran. The results are on the Trial sheet.", vbInformation, "STP macro workbook"
End Sub

Private Function Is64() As Boolean
    #If Win64 Then
        Is64 = True
    #Else
        Is64 = False
    #End If
End Function

Private Function Works(progId As String) As String
    Dim o As Object
    On Error Resume Next
    Set o = CreateObject(progId)
    If o Is Nothing Then Works = "No" Else Works = "Yes"
    On Error GoTo 0
End Function

Public Sub ReadyTrial()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
