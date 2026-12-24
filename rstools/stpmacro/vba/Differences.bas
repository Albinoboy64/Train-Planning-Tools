Attribute VB_Name = "Differences"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 1: compare a CWN or platform workings with an earlier one
' and mark the differences, as the app's Compare two CWNs or platform workings does with its default choices
' (cwn_compare/compare.py, writer.py and report.py; packaging/macro_check_fn1.py checks the two agree). Trains are
' matched by headcode and days within each location tab; the changes are marked on a new copy of the newer file
' (filled in the highlight colour, previous values struck through above the new ones, change notes beside them,
' cancelled trains put back struck through) and listed in a change report saved beside it. The planner's own
' files are only read.
'
' Not carried across from the app: a later round added to an earlier comparison (the app keeps hidden data in its
' copy for that), the ACWN and highlight-only outputs, changed words only, and chosen days.

Private Const DC_CAT As Long = 0, DC_SHEET As Long = 1, DC_TITLE As Long = 2, DC_BKEY As Long = 3
Private Const DC_TRAIN As Long = 4, DC_FIELD As Long = 5, DC_TARGET As Long = 6, DC_TKEY As Long = 7
Private Const DC_OLD As Long = 8, DC_NEW As Long = 9, DC_DESC As Long = 10, DC_NOTE As Long = 11
Private Const DC_KIND As Long = 12, DC_ROWS As Long = 13, DC_ANCHOR As Long = 14, DC_SORT As Long = 15
Private Const DC_HIDE As Long = 16
' DC_ROWS: Array(the original's tab title, Array of its row numbers) for rows taken out, or Empty

Private dfChg As Variant               ' every change found, in the order the app lists them
Private dfNChg As Long
Private dfCx As Variant                ' the changes of the tab being compared
Private dfNCx As Long
Private dfSheet As String, dfTitle As String, dfOldTitle As String
Private dfLooseOn As Boolean, dfSingleOld As Boolean, dfSingleNew As Boolean
Private dfMarks As Variant               ' what was marked, for DifferencesLastMarks (a line each, from 1)
Private dfNMarks As Long
Private dfChanges As String              ' what was found, for DifferencesLastChanges
Private dfShowOldOn As Boolean, dfTabsOn As Boolean   ' the choices, read once a comparison
Private dfReport As Workbook                            ' the change report while it is written
Private Const DF_WORK As String = "~tpt-compare-"       ' the working folder's name, before its number
Private dfLocked As String                              ' tabs left unmarked: protected with a password
Private dfKept As Variant, dfNKept As Long              ' the earlier file's rows that go back: DfKeepRows
Private dfRecord As Boolean                             ' list the marks (DifferencesLastMarks), for the check

' ---------------------------------------------------------------------------------------------------------------
' Entry points
' ---------------------------------------------------------------------------------------------------------------

Public Sub CompareFiles()
    ' The front sheet's button: the CWN (row 7) against the CWN to compare with (row 8), and the platform workings
    ' (row 5) against theirs (row 6), each pair that has both files.
    Dim said As String, pairs As Variant, i As Long, newer As String, older As String
    If Busy("Compare two CWNs or platform workings") Then Exit Sub
    On Error GoTo Stopped
    Ready "Compare two CWNs or platform workings"
    pairs = Array(Array(7, 8), Array(5, 6))
    For i = 0 To 1
        newer = FrontPath(CLng(pairs(i)(0)))
        older = FrontPath(CLng(pairs(i)(1)))
        If newer <> "" And older <> "" Then
            If said <> "" Then said = said & vbLf & vbLf
            Progress "comparing " & FileNameOf(newer) & " with " & FileNameOf(older)
            said = said & CompareWith(newer, older, "")
        End If
    Next i
    RunDone "Compare two CWNs or platform workings"
    If said = "" Then
        Tell "Choose two files to compare on the " & FRONT_SHEET & " sheet, then press the button again: a CWN " & _
             "and the CWN to compare with, or platform workings and the platform workings to compare with.", _
             "Compare two CWNs or platform workings"
    Else
        Tell said, "Compare two CWNs or platform workings"
    End If
    Exit Sub
Stopped:                                             ' (never left with Excel's calculation off)
    Halted "Compare two CWNs or platform workings", Err.Description
End Sub

Public Function CompareWith(newPath As String, oldPath As String, outPath As String) As String
    ' Compare `newPath` (the newer file) with `oldPath` and save the marked copy as `outPath` (blank: beside the
    ' newer file, never over a file) with its change report. Returns what was done, or what went wrong.
    Dim wbOld As Workbook, wbNew As Workbook, mOld As Long, mNew As Long, saved As String, report As String
    Dim coverO As Long, coverN As Long, tabs As Long, colour As String, hintO As String, hintN As String
    Dim work As String, problem As String, isSaved As Boolean, near As String
    Dim look As String
    On Error GoTo Failed
    DfSweep
    Set dfReport = Nothing
    DfMapReset
    dfNChg = 0
    dfChg = Empty
    ReDim dfChg(0 To 0)
    dfNMarks = 0
    dfMarks = Empty
    ReDim dfMarks(0 To 0)
    dfChanges = ""
    dfLocked = ""
    dfRecord = (outPath <> "")                       ' (the marks are listed only for packaging/macro_check_fn1.py)
    If newPath = "" Or oldPath = "" Then
        CompareWith = "Choose both files, then press the button again."
        Exit Function
    End If
    If Not Exists(newPath) Then
        CompareWith = NoFile(newPath)
        Exit Function
    End If
    If Not Exists(oldPath) Then
        CompareWith = NoFile(oldPath)
        Exit Function
    End If
    If LCase$(newPath) = LCase$(oldPath) Then
        CompareWith = "The two files are the same file, so there is nothing to compare. Choose another file to " & _
                      "compare with."
        Exit Function
    End If
    saved = outPath
    If saved = "" Then saved = DfOutStem(newPath, oldPath) & ".xlsx"
    If Exists(saved) Then
        CompareWith = FileNameOf(saved) & " is there already, so nothing was saved. Move or rename it, then press " & _
                      "the button again." & vbLf & saved
        Exit Function
    End If
    report = Left$(saved, Len(saved) - 5) & " " & ChrW(8211) & " Change Report.xlsx"
    CompareWith = OpenAlready(oldPath)
    If CompareWith = "" Then CompareWith = OpenAlready(newPath)
    If CompareWith <> "" Then Exit Function
    Application.ScreenUpdating = False
    ' One workbook is open at a time (two whole CWNs open together took more than half of 32-bit Excel's memory):
    ' the updated file is read and closed, then the original, and the copy is opened last, to be marked. It is the
    ' copy that is marked, never the planner's file (LibreOffice does not change a file opened read-only).
    Progress "copying the updated file"
    work = DfWorkPath(newPath, saved)
    DfCopyTo newPath, work
    Set wbNew = OpenInput(work, True)
    mNew = DfReadModel(wbNew, hintN, "the updated file")
    wbNew.Close False
    Set wbNew = Nothing
    DfModelMark
    near = NearCopy(oldPath)
    Set wbOld = OpenInput(near, True)
    If DfIsComparison(wbOld) Then
        CloseQuietly wbOld
        DropLocal near
        DfDropWork work
        DfForget
        Application.ScreenUpdating = True
        CompareWith = "'" & FileNameOf(oldPath) & "' is a comparison Train Planning Tools made, not a CWN or " & _
                      "platform workings. Choose the file it was made from as the file to compare with."
        Exit Function
    End If
    mOld = DfReadModel(wbOld, hintO, "the original file")
    If DfCount(mOld) = 0 Or DfCount(mNew) = 0 Then
        If DfCount(mOld) = 0 Then problem = FileNameOf(oldPath) Else problem = FileNameOf(newPath)
        CompareWith = "No CWN or platform workings location tabs (with an ID / TIME heading row) were found in " & _
                      problem & ". Check it is the right file, then press the button again."
        CloseQuietly wbOld
        DropLocal near
        DfDropWork work
        DfForget
        Application.ScreenUpdating = True
        Exit Function
    End If
    If DfIsWorkings(mOld) <> DfIsWorkings(mNew) Then
        CloseQuietly wbOld
        DropLocal near
        DfDropWork work
        DfForget
        Application.ScreenUpdating = True
        CompareWith = "One file is a CWN and the other is platform workings, so they cannot be compared. Choose two " & _
                      "of the same."
        Exit Function
    End If
    Progress "comparing"
    look = DfNothingMatched(mOld, mNew)
    coverO = DfCoverage(mOld, hintO, oldPath)
    coverN = DfCoverage(mNew, hintN, newPath)
    dfShowOldOn = True                               ' (the app's default choices: the workbook has no others)
    dfTabsOn = True
    DfCompareModels mOld, mNew, True, coverO, coverN
    If dfRecord Then DfListChanges                 ' (the list is only for packaging/macro_check_fn1.py)
    Progress "keeping the rows taken out"
    DfKeepRows wbOld
    wbOld.Close False
    Set wbOld = Nothing
    DropLocal near
    DfModelDrop
    colour = "FFFF00"
    Set wbNew = OpenInput(work, False)
    Progress "marking the copy"
    DfFormulasToValues wbNew
    tabs = DfMarkChanges(wbNew, mNew, colour)
    SaveNew wbNew, saved                             ' (saved and closed)
    Set wbNew = Nothing
    isSaved = True
    DfDropWork work
    Progress "writing the change report"
    DfWriteReport report, newPath, oldPath, saved, colour
    DfForget
    Application.ScreenUpdating = True
    CompareWith = Plural(dfNChg, "change") & " found on " & Plural(tabs, "tab") & "." & vbLf & "Saved: " & saved
    If look <> "" Then CompareWith = look & vbLf & CompareWith
    If report <> "" Then CompareWith = CompareWith & vbLf & "Report: " & report
    If dfLocked <> "" Then
        CompareWith = CompareWith & vbLf & LockedSaid("The", dfLocked, "marked")
    End If
    Exit Function
Failed:
    problem = Err.Description
    Resume Tidy                                      ' (leaves the handler: an error while tidying is then trapped)
Tidy:
    On Error Resume Next
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    CloseQuietly dfReport
    Set dfReport = Nothing
    CloseQuietly wbNew                               ' (either may be closed already)
    CloseQuietly wbOld
    DropLocal near                                   ' (nothing, unless it is a copy of the macro's own)
    DfDropWork work                                  ' (no half-marked copy left behind; never the planner's file)
    Err.Clear
    On Error GoTo 0
    If isSaved Then
        CompareWith = "Saved: " & saved & vbLf & CouldNot("The change report could not be written", problem)
    Else
        CompareWith = CouldNot("The files could not be compared", problem)
    End If
    DfForget
End Function

Private Sub DfForget()
    ' What was read and found let go of: 32-bit Excel has 2 GB for everything, the next pair of files included.
    DfMapReset
    dfChg = Empty
    dfCx = Empty
    dfKept = Empty
    dfNKept = 0
    ReDim dfChg(0 To 0)
    ReDim dfCx(0 To 0)
End Sub

Private Sub DfSweep()
    ' Working folders a run left behind when Excel was closed or ended in the middle of it: the macro's own copy in
    ' each is deleted, then the folder. One less than a day old stays: another Excel may be using it (its copy is
    ' closed for part of a run, so Windows would let it go).
    Dim root As String, sep As String, nm As String, found() As String, n As Long, i As Long, made As Date
    On Error Resume Next
    sep = Application.PathSeparator
    root = Environ$("TEMP")
    If root = "" Then Exit Sub
    If Right$(root, 1) <> sep Then root = root & sep
    ReDim found(0 To 99)
    nm = Dir(root & DF_WORK & "*", vbDirectory)
    Do While nm <> "" And n < 100
        If Left$(nm, Len(DF_WORK)) = DF_WORK Then
            found(n) = nm
            n = n + 1
        End If
        nm = Dir
    Loop
    For i = 0 To n - 1
        made = Now
        made = FileDateTime(root & found(i))         ' (one whose date cannot be read stays)
        If Now - made > 1 Then
            nm = Dir(root & found(i) & sep & "copy.*")
            If nm <> "" Then Kill root & found(i) & sep & nm
            RmDir root & found(i)                    ' (only when empty)
        End If
    Next i
    Err.Clear
    On Error GoTo 0
End Sub

Private Function DfIsComparison(wb As Workbook) As Boolean
    ' A book the app's comparison wrote: it keeps its clean copy on a '_CWNCompare...' sheet (cwn_compare/meta.py),
    ' which the macro does not read, and its marked tabs would read as changes.
    Dim ws As Object
    For Each ws In wb.Sheets
        If LCase$(Left$(ws.Name, 11)) = "_cwncompare" Then DfIsComparison = True: Exit Function
    Next ws
End Function

Private Function DfWorkPath(ByVal newPath As String, ByVal saved As String) As String
    ' A working file in a new folder of the macro's own, in the temporary folder (beside the output where there is
    ' none). Making a folder fails when its name is taken, so nothing can be there before the copy: copying to the
    ' file or deleting it can never touch a planner's file.
    Dim folder As String, ext As String, nm As String, p As String, sep As String, i As Long
    sep = Application.PathSeparator
    folder = Environ$("TEMP")
    If folder = "" Then folder = Environ$("TMP")
    If folder = "" Then folder = Left$(saved, InStrRev(saved, sep))
    If folder <> "" And Right$(folder, 1) <> sep Then folder = folder & sep
    nm = FileNameOf(newPath)
    ext = ".xlsx"
    If InStrRev(nm, ".") > 0 Then ext = Mid$(nm, InStrRev(nm, "."))
    Randomize
    For i = 1 To 20
        p = folder & DF_WORK & Format$(Int(Rnd * 1000000000#), "000000000")
        If DfNewFolder(p) Then DfWorkPath = p & sep & "copy" & ext: Exit Function
    Next i
    Err.Raise vbObjectError + 513, "DfWorkPath", "no working folder could be made in " & folder
End Function

Private Function DfNewFolder(ByVal p As String) As Boolean
    ' Whether the folder was made now (not when it was there already).
    On Error Resume Next
    Err.Clear
    MkDir p
    DfNewFolder = (Err.Number = 0)
    Err.Clear
    On Error GoTo 0
End Function

Private Sub DfCopyTo(ByVal newPath As String, ByVal work As String)
    ' The updated file copied to the working file. FileCopy cannot copy a file someone has open, so then Excel
    ' opens it read-only and saves a copy.
    Dim wb As Workbook, n As Long, d As String
    On Error Resume Next
    FileCopy newPath, work
    If Err.Number = 0 Then Exit Sub
    Err.Clear
    On Error GoTo 0
    Set wb = OpenInput(newPath, True)
    On Error GoTo Failed
    wb.SaveCopyAs work
    wb.Close False
    Exit Sub
Failed:
    n = Err.Number: d = Err.Description
    CloseQuietly wb
    Err.Raise n, "DfCopyTo", d
End Sub

Private Sub DfDropWork(ByVal work As String)
    ' The working file and its folder deleted, if they were made.
    Dim folder As String
    If work = "" Then Exit Sub
    On Error Resume Next
    If Exists(work) Then Kill work
    folder = Left$(work, InStrRev(work, Application.PathSeparator) - 1)
    If InStr(folder, DF_WORK) > 0 Then RmDir folder          ' (only the macro's own, and only when empty)
    On Error GoTo 0
End Sub

Private Sub DfFormulasToValues(wb As Workbook)
    ' Formulas in the copy replaced by what they show, as the app writes values only (openpyxl data_only): a
    ' marked time cell would otherwise break a formula that reads it. Cell by cell, so text that looks like a
    ' formula or a number stays text.
    Dim ws As Worksheet, found As Range, cl As Range, v As Variant, n As Long
    For Each ws In wb.Worksheets
        Set found = Nothing
        On Error Resume Next
        If Writable(ws) Then Set found = ws.UsedRange.SpecialCells(-4123)   ' xlCellTypeFormulas
        Err.Clear
        If Not found Is Nothing Then
            For Each cl In found.Cells
                n = n + 1
                Tick n, 0
                v = cl.Value
                If VarType(v) = vbString Then cl.NumberFormat = "@"
                cl.Value = v
            Next cl
        End If
        Err.Clear
        On Error GoTo 0
    Next ws
End Sub

Public Function DifferencesLastChanges() As String
    ' The last comparison's changes, a line each: category, tab, block, train, field, target, target key, was, now,
    ' details, note, kind, time, previous hidden (tab-separated), for packaging/macro_check_fn1.py.
    DifferencesLastChanges = dfChanges
End Function

Public Function DifferencesLastMarks() As String
    ' What the last comparison marked on its copy, a line each: kind, tab, row, column, text.
    DifferencesLastMarks = DfLines(dfMarks, dfNMarks)
End Function

Private Function DfLines(list As Variant, ByVal n As Long) As String
    ' list(1 To n), a line each. (Adding each to one long text instead copies the whole text every time.)
    Dim out() As String, i As Long
    If n = 0 Then Exit Function
    ReDim out(0 To n)
    For i = 1 To n
        out(i - 1) = list(i)
    Next i
    DfLines = Join(out, vbLf)                           ' (the empty last one ends the last line)
End Function

Private Sub DfListChanges()
    Dim i As Long, c As Variant, out As Variant, n As Long, t As String
    out = Empty
    ReDim out(0 To 0)
    For i = 1 To dfNChg
        c = dfChg(i)
        If c(DC_SORT) < 0 Then t = "" Else t = CStr(c(DC_SORT))
        DfPush out, n, c(DC_CAT) & vbTab & c(DC_TITLE) & vbTab & c(DC_BKEY) & vbTab & c(DC_TRAIN) & vbTab & _
              c(DC_FIELD) & vbTab & c(DC_TARGET) & vbTab & c(DC_TKEY) & vbTab & c(DC_OLD) & vbTab & c(DC_NEW) & _
              vbTab & c(DC_DESC) & vbTab & c(DC_NOTE) & vbTab & c(DC_KIND) & vbTab & t & vbTab & _
              IIf(c(DC_HIDE), "1", "0")
    Next i
    dfChanges = DfLines(out, n)
End Sub

Private Function DfShowOld(ByVal cat As String) As Boolean
    ' Previous values shown, as the app's defaults: for every kind of change but new and cancelled trains.
    If cat = "NEW" Or cat = "CANCELLED" Then Exit Function
    DfShowOld = dfShowOldOn
End Function

Private Function DfOutStem(ByVal newPath As String, ByVal oldPath As String) As String
    ' '<newer file> (compared)' beside it, numbered when that or its report is there already, or when a book of that
    ' name is open (the earlier file among them: Excel refuses two open books of one name).
    Dim folder As String, stem As String, p As String, n As Long
    folder = Left$(newPath, InStrRev(newPath, Application.PathSeparator))
    stem = Mid$(newPath, Len(folder) + 1)
    If InStrRev(stem, ".") > 0 Then stem = Left$(stem, InStrRev(stem, ".") - 1)
    p = folder & stem & " (compared)"
    n = 1
    Do While Exists(p & ".xlsx") Or Exists(p & " " & ChrW(8211) & " Change Report.xlsx") Or _
             DfBookOpen(FileNameOf(p & ".xlsx")) Or LCase$(FileNameOf(p & ".xlsx")) = LCase$(FileNameOf(oldPath))
        n = n + 1
        p = folder & stem & " (compared) (" & n & ")"
    Loop
    DfOutStem = p
End Function

Private Function DfBookOpen(ByVal nm As String) As Boolean
    Dim wb As Workbook
    On Error Resume Next
    For Each wb In Application.Workbooks
        If LCase$(wb.Name) = LCase$(nm) Then DfBookOpen = True: Exit For
    Next wb
    On Error GoTo 0
End Function

' ---------------------------------------------------------------------------------------------------------------
' Comparing (compare.compare_models)
' ---------------------------------------------------------------------------------------------------------------

Private Function DfFieldLabel(ByVal f As String) As String
    Select Case f
        Case "id": DfFieldLabel = "Headcode"
        Case "days": DfFieldLabel = "Days"
        Case "time": DfFieldLabel = "Time"
        Case "plat": DfFieldLabel = "Platform"
        Case "dest": DfFieldLabel = "Destination"
        Case "unit": DfFieldLabel = "Unit / stock"
        Case "am": DfFieldLabel = "AM berth"
        Case "pm": DfFieldLabel = "PM berth"
        Case "diag": DfFieldLabel = "Diagram"
        Case "dep": DfFieldLabel = "Inward departure time"
        Case "from": DfFieldLabel = "From"
        Case "fp": DfFieldLabel = "Portion (FP/RP)"
        Case "inwards": DfFieldLabel = "Inward arrival time"
        Case "in_id": DfFieldLabel = "Inward headcode"
        Case "loc": DfFieldLabel = "Start/Call/Pass"
        Case "cars": DfFieldLabel = "Number of cars"
        Case "op": DfFieldLabel = "Operator"
        Case "line": DfFieldLabel = "Line"
        Case "in_line": DfFieldLabel = "Inward line"
        Case "footer": DfFieldLabel = "Berthing arrangements"
        Case "note": DfFieldLabel = "Note"
        Case "portion": DfFieldLabel = "Portion destination"
        Case "nw": DfFieldLabel = "Next-day working"
        Case Else: DfFieldLabel = f
    End Select
End Function

Private Function DfCategoryLabel(ByVal k As String) As String
    Select Case k
        Case "CANCELLED": DfCategoryLabel = "Cancelled train"
        Case "NEW": DfCategoryLabel = "New train"
        Case "TIME": DfCategoryLabel = "Time change"
        Case "LOCATION": DfCategoryLabel = "Location change"
        Case "PLATFORM": DfCategoryLabel = "Platform change"
        Case "STOCK": DfCategoryLabel = "Stock / unit change"
        Case "FORMATION": DfCategoryLabel = "Inbound / outbound working change"
        Case "BERTHING": DfCategoryLabel = "Berthing / next-day working change"
        Case "DAYS": DfCategoryLabel = "Days run change"
        Case "NOTES": DfCategoryLabel = "Notes / routing change"
        Case Else: DfCategoryLabel = k
    End Select
End Function

Private Function DfShow(ByVal v As String) As String
    If v = "" Then DfShow = "(blank)" Else DfShow = v
End Function

Private Function DfOrigin(ByVal frm As String) As String
    If frm = "" Then
        DfOrigin = "nothing"
    ElseIf LCase$(Trim$(frm)) = "berth" Then
        DfOrigin = "berth"
    Else
        DfOrigin = "berth (" & frm & ")"
    End If
End Function

Private Function DfDiffers(ByVal fieldName As String, ByVal a As String, ByVal b As String) As Boolean
    If a = b Then Exit Function
    If dfLooseOn And InStr("|dest|from|portion|frm|", "|" & fieldName & "|") > 0 Then
        If DfLoose(a) = DfLoose(b) Then Exit Function
    End If
    DfDiffers = True
End Function

Private Sub DfAdd(ByVal cat As String, blk As Variant, ByVal fld As String, ByVal target As String, _
                  ByVal oldText As String, ByVal newText As String, ByVal desc As String, _
                  Optional tkey As Variant, Optional noteText As Variant, _
                  Optional kind As Variant, Optional rowsInfo As Variant, _
                  Optional anchor As Variant)
    ' (The optional ones are Variants with no defaults: some LibreOffice versions refuse an omitted typed Optional
    ' with a default in an Array. Built with Array() each time: LibreOffice shares one local array between calls.)
    Dim rowsTaken As Variant, a As String, b As String, c As String, e As String
    If Not IsMissing(rowsInfo) Then rowsTaken = rowsInfo
    If Not IsMissing(tkey) Then a = tkey
    If Not IsMissing(noteText) Then b = noteText
    c = "modify"
    If Not IsMissing(kind) Then c = kind
    If Not IsMissing(anchor) Then e = anchor
    DfPush dfCx, dfNCx, Array(cat, dfSheet, dfTitle, blk(DB_KEY), DfLabel(blk), fld, target, a, oldText, _
                              newText, desc, b, c, rowsTaken, e, blk(DB_SORT), False)
End Sub

Private Sub DfAddFooter(ByVal label As String, ByVal train As String, ByVal oldText As String, _
                        ByVal newText As String, ByVal desc As String)
    DfPush dfCx, dfNCx, Array("BERTHING", dfSheet, dfTitle, "FOOTER|" & label, train, "footer", "footer", label, _
                              oldText, newText, desc, "", "modify", Empty, "", 10000, False)
End Sub

Private Function DfRowsOf(blk As Variant, Optional ByVal onlyRow As Long = 0) As Variant
    ' The original's rows a change takes out: the whole block, or one row of it.
    Dim rows As Variant, out As Variant, i As Long
    If onlyRow > 0 Then
        DfRowsOf = Array(dfOldTitle, Array(onlyRow))
        Exit Function
    End If
    rows = blk(DB_ROWS)
    out = Empty
    ReDim out(0 To blk(DB_NROWS) - 1)
    For i = 1 To blk(DB_NROWS)
        out(i - 1) = rows(i)
    Next i
    DfRowsOf = Array(dfOldTitle, out)
End Function

' ---- matching (compare.match_blocks) --------------------------------------------------------------------------

Private Function DfSetOf(blk As Variant, ByVal what As String) As Long
    ' The block's unit diagrams ('diag') or next-day working keys ('nw') as a set (a map).
    Dim d As Long, i As Long, items As Variant
    d = DfMapNew()
    If what = "diag" Then
        items = blk(DB_UNITS)
        For i = 1 To blk(DB_NU)
            DfPut d, DfStr(CLng(items(i)(DU_N)), "diag"), True
        Next i
    Else
        items = blk(DB_NW)
        For i = 1 To blk(DB_NNW)
            DfPut d, CStr(items(i)(1)), True
        Next i
    End If
    DfSetOf = d
End Function

Private Function DfSimilarity(o As Variant, n As Variant) As Long
    Dim s As Long, f As Variant, a As Long, b As Long, k As Variant, ov As String, om As Long, nm As Long
    om = o(DB_MAIN)
    nm = n(DB_MAIN)
    If LCase$(o(DB_VARIANT)) = LCase$(n(DB_VARIANT)) Then s = 6
    For Each f In Array("time", "in_id", "dest", "from", "plat", "inwards")
        ov = DfStr(om, CStr(f))
        If ov <> "" Then
            If DfHas(nm, CStr(f)) Then
                If ov = DfStr(nm, CStr(f)) Then s = s + 2
            End If
        End If
    Next f
    For Each f In Array("diag", "nw")
        a = DfSetOf(o, CStr(f))
        b = DfSetOf(n, CStr(f))
        For Each k In DfKeys(a)
            If DfHas(b, CStr(k)) Then s = s + 1
        Next k
    Next f
    DfSimilarity = s
End Function

Private Function DfBest(target As Variant, blocks As Variant, cands As Variant, ByVal nc As Long) As Long
    ' The candidate (an index into `blocks`) most like `target`, then the nearest in order; the first of equals.
    Dim i As Long, s As Long, d As Long, bs As Long, bd As Long, cand As Variant
    For i = 1 To nc
        cand = blocks(cands(i))
        s = DfSimilarity(target, cand)
        d = Abs(CLng(cand(DB_ORDER)) - CLng(target(DB_ORDER)))
        If DfBest = 0 Or s > bs Or (s = bs And d < bd) Then
            DfBest = cands(i)
            bs = s
            bd = d
        End If
    Next i
End Function

Private Function DfBaseKey(b As Variant) As String
    If b(DB_BERTH) Then DfBaseKey = "1|" & b(DB_BASE) Else DfBaseKey = "0|" & b(DB_BASE)
End Function

Private Sub DfAppend(ByVal m As Long, ByVal k As String, v As Variant)
    ' A map of lists: v added to k's list (1-based, element 0 unused).
    Dim list As Variant
    If DfHas(m, k) Then
        list = DfGet(m, k)
    Else
        list = Empty
        ReDim list(0 To 0)
    End If
    ReDim Preserve list(0 To UBound(list) + 1)
    list(UBound(list)) = v
    DfPut m, k, list
End Sub

Private Function DfVariantDays(b As Variant) As Long
    DfVariantDays = DfDaysOfCode(CStr(b(DB_VARIANT)))
End Function

Private Sub DfMatch(ob As Variant, ByVal no As Long, nb As Variant, ByVal nn As Long, pairs As Variant, _
                    np As Long, removed As Variant, nr As Long, added As Variant, na As Long, _
                    ByVal coverO As Long, ByVal coverN As Long)
    ' pairs: Array(old index, new index, 'same' / 'split' / 'merged'); removed and added: indices. coverO and coverN:
    ' the days each CWN covers, which a train with no day code runs on.
    Dim usedO As Long, usedN As Long, newByKey As Long, oldByBase As Long, newByBase As Long, absorbed As Long
    Dim splitFrom As Long, i As Long, j As Long, k As Variant, ns As Variant, os As Variant, cands As Variant
    Dim nc As Long, ol As Variant, nl As Variant, nol As Long, nnl As Long, oldDays As Long, newDays As Long
    Dim oldCover As Long, newCover As Long, any1 As Boolean, oi As Long, oa As Variant, nae As Variant
    Dim vd As Long, t As Variant, nt As Long
    usedO = DfMapNew()
    usedN = DfMapNew()
    newByKey = DfMapNew()
    oldByBase = DfMapNew()
    newByBase = DfMapNew()
    absorbed = DfMapNew()
    pairs = Empty
    ReDim pairs(0 To 0)
    ReDim removed(0 To 0)
    ReDim added(0 To 0)
    np = 0
    nr = 0
    na = 0
    For j = 1 To nn
        If InStr(nb(j)(DB_KEY), "#") = 0 Then DfPut newByKey, CStr(nb(j)(DB_KEY)), j
    Next j
    ' (Python's {b.key: b} keeps the last of equal keys; keys without '#' are unique)
    For i = 1 To no
        If InStr(ob(i)(DB_KEY), "#") = 0 Then
            If DfHas(newByKey, CStr(ob(i)(DB_KEY))) Then
                j = DfNum(newByKey, CStr(ob(i)(DB_KEY)))
                DfPush pairs, np, Array(i, j, "same")
                DfPut usedO, CStr(ob(i)(DB_KEY)), True
                DfPut usedN, CStr(nb(j)(DB_KEY)), True
            End If
        End If
    Next i
    For i = 1 To no
        If ob(i)(DB_BASE) <> "" Then DfAppend oldByBase, DfBaseKey(ob(i)), i
    Next i
    For j = 1 To nn
        If nb(j)(DB_BASE) <> "" Then DfAppend newByBase, DfBaseKey(nb(j)), j
    Next j
    ' the same headcode and the same days variant
    For Each k In DfKeys(newByBase)
        ns = DfGet(newByBase, CStr(k))
        For j = 1 To UBound(ns)
            nc = 0
            cands = Empty
            ReDim cands(0 To 0)
            If DfHas(oldByBase, CStr(k)) Then
                os = DfGet(oldByBase, CStr(k))
                For i = 1 To UBound(os)
                    If Not DfHas(usedO, CStr(ob(os(i))(DB_KEY))) Then
                        If LCase$(ob(os(i))(DB_VARIANT)) = LCase$(nb(ns(j))(DB_VARIANT)) Then DfPush cands, nc, os(i)
                    End If
                Next i
            End If
            If Not DfHas(usedN, CStr(nb(ns(j))(DB_KEY))) And nc > 0 Then
                oi = DfBest(nb(ns(j)), ob, cands, nc)
                DfPush pairs, np, Array(oi, ns(j), "same")
                DfPut usedO, CStr(ob(oi)(DB_KEY)), True
                DfPut usedN, CStr(nb(ns(j))(DB_KEY)), True
            End If
        Next j
    Next k
    ' days changed, split or merged
    For Each k In DfKeys(oldByBase)
        If DfHas(newByBase, CStr(k)) Then
            oa = DfGet(oldByBase, CStr(k))
            nae = DfGet(newByBase, CStr(k))
            nol = 0
            nnl = 0
            ol = Empty
            ReDim ol(0 To 0)
            nl = Empty
            ReDim nl(0 To 0)
            For i = 1 To UBound(oa)
                If Not DfHas(usedO, CStr(ob(oa(i))(DB_KEY))) Then DfPush ol, nol, oa(i)
            Next i
            For j = 1 To UBound(nae)
                If Not DfHas(usedN, CStr(nb(nae(j))(DB_KEY))) Then DfPush nl, nnl, nae(j)
            Next j
            If nol > 0 Or nnl > 0 Then
                If UBound(oa) = UBound(nae) Then             ' a straight days change: compared one to one
                    For j = 1 To nnl
                        nc = 0
                        cands = Empty
                        ReDim cands(0 To 0)
                        For i = 1 To nol
                            If Not DfHas(usedO, CStr(ob(ol(i))(DB_KEY))) Then DfPush cands, nc, ol(i)
                        Next i
                        If nc > 0 Then
                            oi = DfBest(nb(nl(j)), ob, cands, nc)
                            DfPush pairs, np, Array(oi, nl(j), "same")
                            DfPut usedO, CStr(ob(oi)(DB_KEY)), True
                            DfPut usedN, CStr(nb(nl(j))(DB_KEY)), True
                        End If
                    Next j
                Else
                    oldDays = DfMapNew()
                    newDays = DfMapNew()
                    For i = 1 To UBound(oa)
                        DfPut oldDays, LCase$(ob(oa(i))(DB_VARIANT)), True
                    Next i
                    For j = 1 To UBound(nae)
                        DfPut newDays, LCase$(nb(nae(j))(DB_VARIANT)), True
                    Next j
                    any1 = False
                    For j = 1 To nnl
                        If Not DfHas(oldDays, LCase$(nb(nl(j))(DB_VARIANT))) Then any1 = True
                    Next j
                    For i = 1 To nol
                        If Not DfHas(newDays, LCase$(ob(ol(i))(DB_VARIANT))) Then any1 = True
                    Next i
                    If any1 Then
                        oldCover = 0
                        newCover = 0
                        For i = 1 To UBound(oa)
                            vd = DfVariantDays(ob(oa(i)))
                            If vd = 0 Then vd = coverO
                            oldCover = oldCover Or vd
                        Next i
                        For j = 1 To UBound(nae)
                            vd = DfVariantDays(nb(nae(j)))
                            If vd = 0 Then vd = coverN
                            newCover = newCover Or vd
                        Next j
                        nt = 0
                        t = Empty
                        ReDim t(0 To 0)
                        For j = 1 To nnl
                            vd = DfVariantDays(nb(nl(j)))
                            If vd = 0 Or (vd And oldCover) <> 0 Then DfPush t, nt, nl(j)
                        Next j
                        nl = t
                        nnl = nt
                        nt = 0
                        t = Empty
                        ReDim t(0 To 0)
                        For i = 1 To nol
                            vd = DfVariantDays(ob(ol(i)))
                            If vd = 0 Or (vd And newCover) <> 0 Then DfPush t, nt, ol(i)
                        Next i
                        ol = t
                        nol = nt
                        splitFrom = DfMapNew()
                        For j = 1 To nnl                       ' a day split: each new part against its closest
                            oi = DfBest(nb(nl(j)), ob, oa, UBound(oa))
                            DfPush pairs, np, Array(oi, nl(j), "split")
                            DfPut splitFrom, CStr(ob(oi)(DB_KEY)), True
                            DfPut usedN, CStr(nb(nl(j))(DB_KEY)), True
                        Next j
                        For i = 1 To nol                       ' a day merge: the part against where it went
                            DfPut absorbed, CStr(ob(ol(i))(DB_KEY)), True
                            If Not DfHas(splitFrom, CStr(ob(ol(i))(DB_KEY))) Then
                                DfPush pairs, np, Array(ol(i), DfBest(ob(ol(i)), nb, nae, UBound(nae)), "merged")
                            End If
                        Next i
                    End If
                End If
            End If
        End If
    Next k
    For i = 1 To no
        If Not DfHas(usedO, CStr(ob(i)(DB_KEY))) And Not DfHas(absorbed, CStr(ob(i)(DB_KEY))) Then
            DfPush removed, nr, i
        End If
    Next i
    For j = 1 To nn
        If Not DfHas(usedN, CStr(nb(j)(DB_KEY))) Then DfPush added, na, j
    Next j
End Sub

' ---- one pair of trains (compare._compare_pair) ----------------------------------------------------------------

Private Function DfLocCode(ByVal code As String, ByVal shown As String) As String
    Select Case code
        Case "s": DfLocCode = "Start/terminate"
        Case "c": DfLocCode = "Call"
        Case "p": DfLocCode = "Pass"
        Case Else: DfLocCode = DfShow(shown)
    End Select
End Function

Private Sub DfComparePair(o As Variant, n As Variant, ByVal mode As String)
    Dim om As Long, nm As Long, orw As Long, nrw As Long, ignoreDays As Boolean, lbl As String
    Dim simple As Variant, i As Long, f As String, cat As String, desc As String, inbound As Boolean
    Dim was As String, now As String, extra As Variant, skip As Boolean
    om = o(DB_MAIN)
    nm = n(DB_MAIN)
    orw = o(DB_RAW)
    nrw = n(DB_RAW)
    ignoreDays = (mode <> "same")
    lbl = DfLabel(n)
    If mode = "merged" Then
        If o(DB_VARIANT) <> "" Then
            lbl = lbl & " (former " & o(DB_VARIANT) & " variant)"
        Else
            lbl = lbl & " (former days variant)"
        End If
    End If
    If n(DB_BERTH) Then cat = "BERTHING" Else cat = "LOCATION"
    simple = Array("time", "TIME", "plat", "PLATFORM", "line", "PLATFORM", "days", "DAYS", "dest", cat, _
                   "loc", "LOCATION")
    For i = 0 To UBound(simple) Step 2
        f = simple(i)
        cat = simple(i + 1)
        skip = True
        If DfHas(nm, f) Then skip = Not DfDiffers(f, DfStr(om, f), DfStr(nm, f))
        If f = "days" And ignoreDays Then skip = True
        If Not skip And f = "days" Then
            If (dfSingleOld And DfStr(om, f) = "") Or (dfSingleNew And DfStr(nm, f) = "") Then skip = True
        End If
        If f = "loc" And Not DfHas(om, f) Then skip = True    ' (the original has no LOC column: nothing to compare)
        If Not skip And f = "dest" Then
            If IsNextWorking(DfStr(orw, "dest")) And IsNextWorking(DfStr(nrw, "dest")) Then skip = True
        End If
        If Not skip Then
            If f = "loc" Then
                desc = lbl & ": changed from " & DfLocCode(DfStr(om, f), DfStr(orw, f)) & " to " & _
                       DfLocCode(DfStr(nm, f), DfStr(nrw, f)) & " at " & dfTitle
            Else
                desc = lbl & ": " & DfFieldLabel(f) & " changed from " & DfShow(DfStr(orw, f)) & " to " & _
                       DfShow(DfStr(nrw, f))
            End If
            DfAdd cat, n, f, "main", DfStr(orw, f), DfStr(nrw, f), desc
        End If
    Next i
    If DfHas(nm, "in_id") Then inbound = DfDiffers("in_id", DfStr(om, "in_id"), DfStr(nm, "in_id"))
    If inbound Then
        was = DfStr(orw, "in_id")
        If was = "" Then was = DfOrigin(DfStr(orw, "from"))
        now = DfStr(nrw, "in_id")
        If now = "" Then now = DfOrigin(DfStr(nrw, "from"))
        DfAdd "FORMATION", n, "in_id", "main", DfStr(orw, "in_id"), DfStr(nrw, "in_id"), _
              lbl & ": now formed from " & now & " (previously formed from " & was & ")", "", _
              "Amended: previously formed from " & was
    End If
    extra = Array("dep", "TIME", "inwards", "TIME", "from", "LOCATION", "fp", "FORMATION", "in_line", "PLATFORM")
    For i = 0 To UBound(extra) Step 2
        f = extra(i)
        If DfHas(nm, f) Then
            If DfDiffers(f, DfStr(om, f), DfStr(nm, f)) Then
                If inbound Then cat = "FORMATION" Else cat = extra(i + 1)
                DfAdd cat, n, f, "main", DfStr(orw, f), DfStr(nrw, f), _
                      lbl & ": " & DfFieldLabel(f) & " changed from " & DfShow(DfStr(orw, f)) & " to " & _
                      DfShow(DfStr(nrw, f))
            End If
        End If
    Next i
    DfCompareUnits o, n, lbl
    DfCompareNotes o, n, lbl
    DfCompareNextWorkings o, n, lbl
End Sub

Private Function DfUnitKey(blk As Variant, u As Variant) As String
    ' How a unit row is found again: its diagram, or (platform workings have none) its place in the block.
    Dim units As Variant, i As Long
    DfUnitKey = DfStr(CLng(u(DU_N)), "diag")
    If DfUnitKey <> "" Then Exit Function
    units = blk(DB_UNITS)
    For i = 1 To blk(DB_NU)
        If units(i)(DU_ROW) = u(DU_ROW) Then
            DfUnitKey = "#" & (i - 1)
            Exit Function
        End If
    Next i
    DfUnitKey = "#0"
End Function

Private Function DfUnbracket(ByVal s As String) As String
    ' Python's s.strip('()').
    Do While Len(s) > 0
        If InStr("()", Left$(s, 1)) = 0 Then Exit Do
        s = Mid$(s, 2)
    Loop
    Do While Len(s) > 0
        If InStr("()", Right$(s, 1)) = 0 Then Exit Do
        s = Left$(s, Len(s) - 1)
    Loop
    DfUnbracket = s
End Function

Private Sub DfCompareUnits(o As Variant, n As Variant, ByVal lbl As String)
    Dim ou As Variant, nu As Variant, usedO As Long, usedN As Long, i As Long, j As Long, pairs As Variant
    Dim np As Long, lo As Variant, ln As Variant, nlo As Long, nln As Long, k As Long, p As Long
    Dim v As Variant, u As Variant, tk As String, checks As Variant, f As String, attr As String, cat As String
    Dim ov As String, nv As String, inChanged As Boolean, was As String, now As String, q As Long
    Dim vn As Long, un As Long, vr As Long, ur As Long, cont As Boolean, what As String
    ou = o(DB_UNITS)
    nu = n(DB_UNITS)
    usedO = DfMapNew()
    usedN = DfMapNew()
    pairs = Empty
    ReDim pairs(0 To 0)
    For j = 1 To n(DB_NU)
        If DfStr(CLng(nu(j)(DU_N)), "diag") <> "" Then
            For i = 1 To o(DB_NU)
                If Not DfHas(usedO, CStr(i)) Then
                    If DfStr(CLng(ou(i)(DU_N)), "diag") = DfStr(CLng(nu(j)(DU_N)), "diag") Then
                        DfPush pairs, np, Array(i, j)
                        DfPut usedO, CStr(i), True
                        DfPut usedN, CStr(j), True
                        Exit For
                    End If
                End If
            Next i
        End If
    Next j
    lo = Empty
    ReDim lo(0 To 0)
    ln = Empty
    ReDim ln(0 To 0)
    For i = 1 To o(DB_NU)
        If Not DfHas(usedO, CStr(i)) Then DfPush lo, nlo, i
    Next i
    For j = 1 To n(DB_NU)
        If Not DfHas(usedN, CStr(j)) Then DfPush ln, nln, j
    Next j
    k = nlo
    If nln < k Then k = nln
    For i = 1 To k
        DfPush pairs, np, Array(lo(i), ln(i))
    Next i
    For p = 1 To np
        v = ou(pairs(p)(0))
        u = nu(pairs(p)(1))
        vn = v(DU_N)
        un = u(DU_N)
        vr = v(DU_RAW)
        ur = u(DU_RAW)
        tk = DfUnitKey(n, u)
        cont = (v(DU_ROW) <> o(DB_START) And u(DU_ROW) <> n(DB_START))
        If n(DB_BERTH) Then cat = "BERTHING" Else cat = "LOCATION"
        checks = Array("unit", "unit", "STOCK", "cars", "cars", "STOCK", "op", "op", "STOCK", _
                       "am", "am", "BERTHING", "pm", "pm", "BERTHING", "dest", "portion", cat)
        For q = 0 To UBound(checks) Step 3
            f = checks(q)
            attr = checks(q + 1)
            If f <> "dest" Or cont Then
                If DfHas(ur, f) Then
                    If DfDiffers(attr, DfStr(vn, attr), DfStr(un, attr)) Then
                        ov = DfStr(vr, f)
                        nv = DfStr(ur, f)
                        If attr = "portion" Then what = DfFieldLabel("portion") Else what = DfFieldLabel(f)
                        DfAdd CStr(checks(q + 2)), n, f, "unit", ov, nv, lbl & ": " & what & " changed from " & _
                              DfShow(ov) & " to " & DfShow(nv), tk
                    End If
                End If
            End If
        Next q
        If cont Then                                    ' a second inbound working on a continuation row
            inChanged = (DfStr(vn, "in_id") <> DfStr(un, "in_id"))
            If inChanged Then
                was = DfStr(vr, "in_id")
                If was = "" Then was = "nothing"
                now = DfStr(ur, "in_id")
                If now = "" Then now = "nothing"
                DfAdd "FORMATION", n, "in_id", "unit", DfStr(vr, "in_id"), DfStr(ur, "in_id"), _
                      lbl & ": unit now comes from " & now & " (previously " & was & ")", tk, _
                      "Amended: unit previously from " & was
            End If
            checks = Array("dep", "dep", "TIME", "inwards", "inwards", "TIME", "from", "frm", "LOCATION", _
                           "fp", "fp", "FORMATION", "in_line", "in_line", "PLATFORM")
            For q = 0 To UBound(checks) Step 3
                f = checks(q)
                attr = checks(q + 1)
                If DfHas(ur, f) Then
                    If DfDiffers(attr, DfStr(vn, attr), DfStr(un, attr)) Then
                        ov = DfStr(vr, f)
                        nv = DfStr(ur, f)
                        If inChanged Then cat = "FORMATION" Else cat = checks(q + 2)
                        DfAdd cat, n, f, "unit", ov, nv, lbl & ": " & DfFieldLabel(f) & " changed from " & _
                              DfShow(ov) & " to " & DfShow(nv), tk
                    End If
                End If
            Next q
        End If
    Next p
    For j = k + 1 To nln
        u = nu(ln(j))
        DfAdd "STOCK", n, "unit", "unit", "", DfStr(CLng(u(DU_RAW)), "unit"), lbl & ": unit added " & ChrW(8211) & _
              " " & DfUnbracket(DfStr(CLng(u(DU_RAW)), "unit")), DfUnitKey(n, u), "", "add_row"
    Next j
    For i = k + 1 To nlo
        v = ou(lo(i))
        DfAdd "STOCK", n, "unit", "block_end", DfStr(CLng(v(DU_RAW)), "unit"), "", lbl & ": unit removed " & _
              ChrW(8211) & " " & DfUnbracket(DfStr(CLng(v(DU_RAW)), "unit")), "", "", "remove_row", _
              DfRowsOf(o, CLng(v(DU_ROW)))
    Next i
End Sub

Private Function DfNoteKey(ByVal t As String) As String
    If dfLooseOn Then DfNoteKey = DfLoose(t) Else DfNoteKey = t
End Function

Private Sub DfCompareNotes(o As Variant, n As Variant, ByVal lbl As String)
    Dim pool As Long, i As Long, items As Variant, t As String
    pool = DfMapNew()
    items = o(DB_NOTES)
    For i = 1 To o(DB_NN)
        DfAddTo pool, DfNoteKey(CStr(items(i)(1))), 1
    Next i
    items = n(DB_NOTES)
    For i = 1 To n(DB_NN)
        t = DfNoteKey(CStr(items(i)(1)))
        If DfNum(pool, t) > 0 Then
            DfAddTo pool, t, -1
        Else
            DfAdd "NOTES", n, "note", "note", "", CStr(items(i)(2)), lbl & ": note added " & ChrW(8211) & " " & _
                  items(i)(2), CStr(items(i)(1)), "", "add_row"
        End If
    Next i
    items = o(DB_NOTES)
    For i = 1 To o(DB_NN)
        t = DfNoteKey(CStr(items(i)(1)))
        If DfNum(pool, t) > 0 Then
            DfAddTo pool, t, -1
            DfAdd "NOTES", n, "note", "block_end", CStr(items(i)(2)), "", lbl & ": note removed " & ChrW(8211) & _
                  " " & items(i)(2), "", "", "remove_row", DfRowsOf(o, CLng(items(i)(0)))
        End If
    Next i
End Sub

Private Function DfRoad(ByVal key As String) As String
    ' The berth road of a next-working key: 'bi149' from 'berth bi149 06+16mo'.
    Dim p As Long, w As String
    p = InStr(key, "berth")
    If p > 0 Then key = Left$(key, p - 1) & Mid$(key, p + 5)
    w = DfSquash(key)
    If w = "" Then Exit Function
    If InStr(w, " ") > 0 Then DfRoad = Left$(w, InStr(w, " ") - 1) Else DfRoad = w
End Function

Private Sub DfCompareNextWorkings(o As Variant, n As Variant, ByVal lbl As String)
    ' Next-day working lines compared as a set on berth road and next time (compare._compare_next_workings).
    Dim oldItems As Variant, newItems As Variant, pool As Long, i As Long, j As Long, k As Variant, list As Variant
    Dim newOnly As Variant, nNew As Long, oldOnly As Variant, nOld As Long, paired() As Boolean, pass As Long
    Dim t As Variant, left1 As Long, nLeft As Long, m As Long, hit As Boolean, pairedItem As Variant
    oldItems = o(DB_NW)
    newItems = n(DB_NW)
    pool = DfMapNew()
    For i = 1 To o(DB_NNW)
        DfAppend pool, CStr(oldItems(i)(1)), oldItems(i)
    Next i
    newOnly = Empty
    ReDim newOnly(0 To 0)
    For i = 1 To n(DB_NNW)
        k = CStr(newItems(i)(1))
        hit = False
        If DfHas(pool, CStr(k)) Then
            list = DfGet(pool, CStr(k))
            If UBound(list) >= 1 Then                     ' (Python's pop: the last one goes)
                ReDim Preserve list(0 To UBound(list) - 1)
                DfPut pool, CStr(k), list
                hit = True
            End If
        End If
        If Not hit Then DfPush newOnly, nNew, newItems(i)
    Next i
    oldOnly = Empty
    ReDim oldOnly(0 To 0)
    For Each k In DfKeys(pool)
        list = DfGet(pool, CStr(k))
        For j = 1 To UBound(list)
            DfPush oldOnly, nOld, list(j)
        Next j
    Next k
    For i = 2 To nOld                                     ' in row order (a stable sort)
        t = oldOnly(i)
        j = i - 1
        Do While j >= 1
            If oldOnly(j)(0) <= t(0) Then Exit Do
            oldOnly(j + 1) = oldOnly(j)
            j = j - 1
        Loop
        oldOnly(j + 1) = t
    Next i
    ReDim paired(0 To nNew)
    pairedItem = Empty
    ReDim pairedItem(0 To nNew)
    For pass = 1 To 2
        For i = 1 To nNew
            If Not paired(i) Then
                For j = 1 To nOld
                    If pass = 1 Then
                        hit = (DfRoad(CStr(oldOnly(j)(1))) = DfRoad(CStr(newOnly(i)(1))))
                    Else
                        hit = False
                        If DfUnitPosition(CStr(oldOnly(j)(2))) <> "" Then
                            hit = (DfUnitPosition(CStr(oldOnly(j)(2))) = DfUnitPosition(CStr(newOnly(i)(2))))
                        End If
                    End If
                    If hit Then
                        paired(i) = True
                        pairedItem(i) = oldOnly(j)
                        For m = j To nOld - 1
                            oldOnly(m) = oldOnly(m + 1)
                        Next m
                        nOld = nOld - 1
                        Exit For
                    End If
                Next j
            End If
        Next i
    Next pass
    For i = 1 To nNew
        If Not paired(i) Then
            nLeft = nLeft + 1
            left1 = i
        End If
    Next i
    If nLeft = 1 And nOld = 1 Then
        If DfUnitPosition(CStr(newOnly(left1)(2))) = "" And DfUnitPosition(CStr(oldOnly(1)(2))) = "" Then
            paired(left1) = True
            pairedItem(left1) = oldOnly(1)
            nOld = 0
        End If
    End If
    For i = 1 To nNew
        If paired(i) Then
            DfAdd "BERTHING", n, "dest", "nw", CStr(pairedItem(i)(2)), CStr(newOnly(i)(2)), _
                  lbl & ": next-day working changed from " & pairedItem(i)(2) & " to " & newOnly(i)(2), _
                  CStr(newOnly(i)(1))
        Else
            DfAdd "BERTHING", n, "dest", "nw", "", CStr(newOnly(i)(2)), lbl & ": next-day working added " & _
                  ChrW(8211) & " " & newOnly(i)(2), CStr(newOnly(i)(1)), "", "add_row"
        End If
    Next i
    For j = 1 To nOld
        DfAdd "BERTHING", n, "dest", "block_end", CStr(oldOnly(j)(2)), "", lbl & ": next-day working removed " & _
              ChrW(8211) & " " & oldOnly(j)(2), "", "", "remove_row", DfRowsOf(o, CLng(oldOnly(j)(0)))
    Next j
End Sub

Private Sub DfCompareForms(so As Variant, sn As Variant, ByVal pairMap As Long)
    ' An inbound service now forms a different outbound service (compare._compare_forms).
    Dim oldForms As Long, newForms As Long, oldLbl As Long, newIdx As Long, i As Long, j As Long, b As Variant
    Dim ids As Variant, inb As Variant, okeys As Long, nkeys As Long, mapped As Long, k As Variant, m As Variant
    Dim allIn As Boolean, also As Boolean, labels() As String, nl As Long, was As String, rest() As String
    Dim nrest As Long, nb As Variant, blocks As Variant, verb As String, desc As String, noteText As String
    Dim dispIn As String, list As Variant
    oldForms = DfMapNew()
    newForms = DfMapNew()
    oldLbl = DfMapNew()
    newIdx = DfMapNew()
    blocks = so(DT_BLOCKS)
    For i = 1 To so(DT_NB)
        b = blocks(i)
        DfPut oldLbl, CStr(b(DB_KEY)), DfLabel(b)
        ids = b(DB_INIDS)
        For j = 1 To b(DB_NIN)
            If Not DfHas(oldForms, CStr(ids(j))) Then DfPut oldForms, CStr(ids(j)), DfMapNew()
            DfPut DfNum(oldForms, CStr(ids(j))), CStr(b(DB_KEY)), True
        Next j
    Next i
    blocks = sn(DT_BLOCKS)
    For i = 1 To sn(DT_NB)
        b = blocks(i)
        DfPut newIdx, CStr(b(DB_KEY)), i
        ids = b(DB_INIDS)
        For j = 1 To b(DB_NIN)
            If Not DfHas(newForms, CStr(ids(j))) Then DfPut newForms, CStr(ids(j)), DfMapNew()
            DfPut DfNum(newForms, CStr(ids(j))), CStr(b(DB_KEY)), True
        Next j
    Next i
    For Each inb In DfKeys(newForms)
        If DfHas(oldForms, CStr(inb)) Then
            okeys = DfNum(oldForms, CStr(inb))
            nkeys = DfNum(newForms, CStr(inb))
            mapped = DfMapNew()
            For Each k In DfKeys(okeys)
                If DfHas(pairMap, CStr(k)) Then
                    list = DfGet(pairMap, CStr(k))
                    For j = 1 To UBound(list)
                        DfPut mapped, CStr(list(j)), True
                    Next j
                End If
            Next k
            allIn = True
            also = False
            nrest = 0
            ReDim rest(0 To DfCount(nkeys))
            For Each k In DfKeys(nkeys)
                If DfHas(mapped, CStr(k)) Then
                    also = True
                Else
                    allIn = False
                    rest(nrest) = k
                    nrest = nrest + 1
                End If
            Next k
            If Not allIn Then
                nl = 0
                ReDim labels(0 To DfCount(okeys) - 1)
                For Each k In DfKeys(okeys)
                    labels(nl) = DfStr(oldLbl, CStr(k))
                    nl = nl + 1
                Next k
                DfSortStrings labels
                was = Join(labels, ", ")
                ReDim Preserve rest(0 To nrest - 1)
                DfSortStrings rest
                dispIn = UCase$(CStr(inb))
                For i = 0 To nrest - 1
                    nb = blocks(DfNum(newIdx, rest(i)))
                    If nb(DB_BERTH) Then verb = "berths" Else verb = "forms " & DfLabel(nb)
                    If also Then
                        desc = "Inbound " & dispIn & " now also " & verb & " (previously only formed " & was & ")"
                        noteText = "Amended: inbound " & dispIn & " previously only formed " & was
                    Else
                        desc = "Inbound " & dispIn & " now " & verb & " (previously formed " & was & ")"
                        noteText = "Amended: inbound " & dispIn & " previously formed " & was
                    End If
                    DfAdd "FORMATION", nb, "in_id", "inrow", was, dispIn, desc, CStr(inb), noteText
                Next i
            End If
        End If
    Next inb
End Sub

Private Sub DfCompareFooter(so As Variant, sn As Variant)
    ' Platform workings: the berthing arrangements below the trains, line by line (compare._compare_footer).
    Dim oldF As Long, newF As Long, f As Variant, i As Long, title As String, k As Variant, e As Variant
    Dim was As Variant, desc As String, p As Long
    oldF = DfMapNew()
    newF = DfMapNew()
    f = so(DT_FOOTER)
    For i = 1 To so(DT_NF)
        DfPut oldF, LCase$(f(i)(1)), f(i)
    Next i
    f = sn(DT_FOOTER)
    For i = 1 To sn(DT_NF)
        DfPut newF, LCase$(f(i)(1)), f(i)
    Next i
    title = dfTitle
    For i = 1 To sn(DT_NF)
        If InStr(LCase$(f(i)(1)), "berthing arrangements") > 0 Then
            p = InStr(f(i)(1), " Berthing")
            If p > 0 Then title = Left$(f(i)(1), p - 1) Else title = f(i)(1)
            Exit For
        End If
    Next i
    For Each k In DfKeys(newF)
        If InStr(k, "berthing arrangements") = 0 Then
            e = DfGet(newF, CStr(k))
            If DfHas(oldF, CStr(k)) Then
                was = DfGet(oldF, CStr(k))
                If LCase$(DfSquash(CStr(was(4)))) <> LCase$(DfSquash(CStr(e(4)))) Then
                    desc = title & " berthing " & ChrW(8211) & " " & e(1) & ": changed from " & DfShow(CStr(was(4))) & _
                           " to " & DfShow(CStr(e(4)))
                    DfAddFooter CStr(e(1)), title & " berthing: " & e(1), CStr(was(4)), CStr(e(4)), desc
                End If
            ElseIf e(4) <> "" Then
                desc = title & " berthing " & ChrW(8211) & " " & e(1) & ": added " & ChrW(8211) & " " & e(4)
                DfAddFooter CStr(e(1)), title & " berthing: " & e(1), "", CStr(e(4)), desc
            End If
        End If
    Next k
    For Each k In DfKeys(oldF)
        was = DfGet(oldF, CStr(k))
        If Not DfHas(newF, CStr(k)) And InStr(k, "berthing arrangements") = 0 And was(4) <> "" Then
            DfAddFooter CStr(was(1)), title & " berthing: " & was(1), CStr(was(4)), "", _
                        title & " berthing " & ChrW(8211) & " " & was(1) & ": no longer shown (was " & was(4) & ")"
        End If
    Next k
End Sub

Private Function DfAllIds(ByVal m As Long) As Long
    ' Every headcode in a model, outbound and inbound (CWNModel.all_train_ids).
    Dim d As Long, k As Variant, at As Long, i As Long, j As Long, blocks As Variant, ids As Variant
    d = DfMapNew()
    For Each k In DfKeys(m)
        at = DfNum(m, CStr(k))
        blocks = dfTab(at)(DT_BLOCKS)
        For i = 1 To dfTab(at)(DT_NB)
            If blocks(i)(DB_BASE) <> "" Then DfPut d, CStr(blocks(i)(DB_BASE)), True
            ids = blocks(i)(DB_INIDS)
            For j = 1 To blocks(i)(DB_NIN)
                DfPut d, CStr(ids(j)), True
            Next j
        Next i
    Next k
    DfAllIds = d
End Function

Private Function DfIdsAt(ByVal m As Long, ByVal sk As String) As Long
    ' The headcodes of a model's tab (none when it has no such tab).
    Dim d As Long, at As Long, i As Long, blocks As Variant
    d = DfMapNew()
    If DfHas(m, sk) Then
        at = DfNum(m, sk)
        blocks = dfTab(at)(DT_BLOCKS)
        For i = 1 To dfTab(at)(DT_NB)
            If blocks(i)(DB_BASE) <> "" Then DfPut d, CStr(blocks(i)(DB_BASE)), True
        Next i
    End If
    DfIdsAt = d
End Function

Private Function DfNothingMatched(ByVal mOld As Long, ByVal mNew As Long) As String
    ' What to say first when the comparison has nothing to compare, '' when it has (engine._nothing_matched).
    Dim tabAlias As Long, k As Variant, ok As String, ids As Long, blocks As Variant, i As Long, pairs As Long
    tabAlias = DfTabPairs(mOld, mNew)
    For Each k In DfKeys(mNew)
        ok = ""
        If DfHas(tabAlias, CStr(k)) Then
            ok = DfStr(tabAlias, CStr(k))
        ElseIf DfHas(mOld, CStr(k)) Then
            ok = k
        End If
        If ok <> "" Then
            pairs = pairs + 1
            ids = DfIdsAt(mOld, ok)
            blocks = dfTab(DfNum(mNew, CStr(k)))(DT_BLOCKS)
            For i = 1 To dfTab(DfNum(mNew, CStr(k)))(DT_NB)
                If DfHas(ids, CStr(blocks(i)(DB_BASE))) Then Exit Function
            Next i
        End If
    Next k
    If pairs = 0 Then
        DfNothingMatched = "Nothing was compared: the two CWNs have no location tab in common."
    Else
        DfNothingMatched = "No train is in both CWNs, so every train shows as cancelled or new. Check they are the " & _
                           "right files."
    End If
End Function

Private Function DfNoDayCodes(ByVal m As Long) As Boolean
    Dim k As Variant, at As Long, i As Long
    For Each k In DfKeys(m)
        at = DfNum(m, CStr(k))
        For i = 1 To dfTab(at)(DT_NB)
            If DfStr(CLng(dfTab(at)(DT_BLOCKS)(i)(DB_MAIN)), "days") <> "" Then Exit Function
        Next i
    Next k
    DfNoDayCodes = True
End Function

Private Function DfDaysWithin(b As Variant, ByVal cover As Long) As Long
    ' A day variant's days, an 'X' code read within the CWN's own days (compare._days_within).
    Dim d As Long
    d = DfVariantDays(b)
    If d = 0 Then Exit Function
    DfDaysWithin = DfCodeDays(CStr(b(DB_VARIANT)), cover)
    If DfDaysWithin <= 0 Then DfDaysWithin = d
End Function

Private Function DfTabPairs(ByVal mOld As Long, ByVal mNew As Long) As Long
    ' {new tab key: old tab key} for workings day tabs named with different dates (compare.workings_tab_pairs).
    Dim spare As Long, out As Long, k As Variant, d As Long
    spare = DfMapNew()
    out = DfMapNew()
    For Each k In DfKeys(mOld)
        d = DfSheetDay(dfTab(DfNum(mOld, CStr(k))))
        If Not DfHas(mNew, CStr(k)) And d >= 0 Then
            If Not DfHas(spare, CStr(d)) Then DfPut spare, CStr(d), CStr(k)
        End If
    Next k
    For Each k In DfKeys(mNew)
        d = DfSheetDay(dfTab(DfNum(mNew, CStr(k))))
        If Not DfHas(mOld, CStr(k)) And d >= 0 Then
            If DfHas(spare, CStr(d)) Then
                DfPut out, CStr(k), DfStr(spare, CStr(d))
                DfDel spare, CStr(d)
            End If
        End If
    Next k
    DfTabPairs = out
End Function

Private Function DfTabOrder(ByVal title As String) As String
    ' A sort key: workings day tabs Monday first, then other tabs by name (compare.tab_order).
    Dim t As String, d As Long
    t = UCase$(Trim$(title))
    d = DfTabDay(t)
    If d >= 0 Then DfTabOrder = "0" & d & t Else DfTabOrder = "10" & t
End Function

Private Function DfInfo(b As Variant) As String
    Dim raw As Long, info As String
    raw = b(DB_RAW)
    info = DfStr(raw, "time")
    If info = "" Then info = DfStr(raw, "inwards")
    If DfStr(raw, "dest") <> "" Then
        If info <> "" Then info = info & " "
        info = info & DfStr(raw, "dest")
    End If
    DfInfo = info
End Function

Private Sub DfCompareModels(ByVal mOld As Long, ByVal mNew As Long, ByVal loose As Boolean, ByVal coverO As Long, _
                            ByVal coverN As Long)
    Dim oldIds As Long, newIds As Long, tabAlias As Long, inAlias As Long, keys() As String, nk As Long, k As Variant
    Dim i As Long, sk As String, ok As String, so As Long, sn As Long, hasO As Boolean, hasN As Boolean
    Dim ob As Variant, nb As Variant, no As Long, nn As Long, pairs As Variant, np As Long, removed As Variant
    Dim nr As Long, added As Variant, na As Long, pairMap As Long, p As Long, start As Long, allDays As Boolean
    Dim j As Long, o As Variant, n As Variant, anchor As String, cat As String, desc As String, c As Variant
    Dim seen As Long, dk As String, lst As Variant, idsNew As Long, idsOld As Long, slots As Long, maps As Long, there() As Long
    oldIds = DfAllIds(mOld)
    newIds = DfAllIds(mNew)
    dfSingleOld = DfNoDayCodes(mOld)
    dfSingleNew = DfNoDayCodes(mNew)
    dfLooseOn = loose
    tabAlias = DfTabPairs(mOld, mNew)
    inAlias = DfMapNew()
    For Each k In DfKeys(tabAlias)
        DfPut inAlias, DfStr(tabAlias, CStr(k)), True
    Next k
    ReDim keys(0 To DfCount(mOld) + DfCount(mNew))
    For Each k In DfKeys(mNew)
        keys(nk) = k
        nk = nk + 1
    Next k
    For Each k In DfKeys(mOld)
        If Not DfHas(mNew, CStr(k)) And Not DfHas(inAlias, CStr(k)) Then
            keys(nk) = k
            nk = nk + 1
        End If
    Next k
    For i = 0 To nk - 1
        sk = keys(i)
        Tick i + 1, nk
        DfMapMark slots, maps                            ' (this tab's own maps let go of at its end)
        If DfHas(tabAlias, sk) Then ok = DfStr(tabAlias, sk) Else ok = sk
        hasO = DfHas(mOld, ok)
        hasN = DfHas(mNew, sk)
        no = 0
        nn = 0
        ob = Array(0)
        nb = Array(0)
        dfOldTitle = ""
        If hasO Then
            so = DfNum(mOld, ok)
            ob = dfTab(so)(DT_BLOCKS)
            no = dfTab(so)(DT_NB)
            dfOldTitle = dfTab(so)(DT_TITLE)
            dfTitle = dfOldTitle
        End If
        If hasN Then
            sn = DfNum(mNew, sk)
            nb = dfTab(sn)(DT_BLOCKS)
            nn = dfTab(sn)(DT_NB)
            dfTitle = dfTab(sn)(DT_TITLE)
        End If
        dfSheet = sk
        dfNCx = 0
        dfCx = Empty
        ReDim dfCx(0 To 0)
        DfMatch ob, no, nb, nn, pairs, np, removed, nr, added, na, coverO, coverN
        pairMap = DfMapNew()
        For p = 1 To np
            DfAppend pairMap, CStr(ob(pairs(p)(0))(DB_KEY)), CStr(nb(pairs(p)(1))(DB_KEY))
        Next p
        For p = 1 To np
            start = dfNCx
            Tick i + 1, nk
            DfComparePair ob(pairs(p)(0)), nb(pairs(p)(1)), CStr(pairs(p)(2))
            If dfNCx > start Then
                allDays = True
                For j = start + 1 To dfNCx
                    If dfCx(j)(DC_CAT) <> "DAYS" Then allDays = False
                Next j
                If allDays Then
                    For j = start + 1 To dfNCx
                        c = dfCx(j)
                        c(DC_HIDE) = True
                        dfCx(j) = c
                    Next j
                End If
            End If
        Next p
        idsNew = 0
        idsOld = 0
        If nr > 0 Then                                   ' each train's nearest one up to it that is still there
            ReDim there(0 To no)
            there(0) = 0
            For j = 1 To no
                there(j) = there(j - 1)
                If DfHas(pairMap, CStr(ob(j)(DB_KEY))) Then there(j) = j
            Next j
        End If
        For p = 1 To nr
            If idsNew = 0 Then idsNew = DfIdsAt(mNew, sk)
            o = ob(removed(p))
            anchor = "__TOP__"                           ' or the train before it that is still there
            If there(o(DB_ORDER)) > 0 Then
                lst = DfGet(pairMap, CStr(ob(there(o(DB_ORDER)))(DB_KEY)))
                anchor = lst(1)
            End If
            cat = ""
            If o(DB_BASE) <> "" Then
                If DfHas(idsNew, CStr(o(DB_BASE))) And DfVariantDays(o) <> 0 Then
                    cat = "DAYS"
                    desc = "No longer runs on " & DfDayNames(DfDaysWithin(o, coverO)) & " (" & DfInfo(o) & ")"
                ElseIf Not DfHas(newIds, CStr(o(DB_BASE))) Then
                    cat = "CANCELLED"
                    desc = "Train cancelled (" & DfInfo(o) & ")"
                End If
            End If
            If cat = "" Then
                cat = "LOCATION"
                desc = "No longer shown at " & dfTitle & " (" & DfInfo(o) & ")"
            End If
            If Not hasN Then desc = desc & " " & ChrW(8211) & " location tab removed from updated CWN"
            DfAdd cat, o, "", "block", "present", "removed", desc, "", "", "remove_block", DfRowsOf(o), anchor
        Next p
        For p = 1 To na
            n = nb(added(p))
            If idsOld = 0 Then idsOld = DfIdsAt(mOld, ok)
            cat = ""
            If n(DB_BASE) <> "" Then
                If DfHas(idsOld, CStr(n(DB_BASE))) And DfVariantDays(n) <> 0 Then
                    cat = "DAYS"
                    desc = "Now also runs on " & DfDayNames(DfDaysWithin(n, coverN)) & " (" & DfInfo(n) & ")"
                ElseIf Not DfHas(oldIds, CStr(n(DB_BASE))) Then
                    cat = "NEW"
                    desc = "New train (" & DfInfo(n) & ")"
                End If
            End If
            If cat = "" Then
                cat = "LOCATION"
                desc = "Now shown at " & dfTitle & " (" & DfInfo(n) & ")"
            End If
            DfAdd cat, n, "", "block", "", "added", desc, "", "", "add_block"
        Next p
        If hasO And hasN Then
            DfCompareForms dfTab(so), dfTab(sn), pairMap
            DfCompareFooter dfTab(so), dfTab(sn)
        End If
        seen = DfMapNew()                                ' the same difference reported once (compare._dedupe)
        For j = 1 To dfNCx
            c = dfCx(j)
            dk = c(DC_BKEY) & vbTab & c(DC_KIND) & vbTab & c(DC_CAT) & vbTab & c(DC_FIELD) & vbTab & _
                 c(DC_TARGET) & vbTab & c(DC_TKEY) & vbTab & c(DC_OLD) & vbTab & c(DC_NEW)
            If Not DfHas(seen, dk) Then
                DfPut seen, dk, True
                DfPush dfChg, dfNChg, c
            End If
        Next j
        DfMapRelease slots, maps
    Next i
    dfCx = Empty
    ReDim dfCx(0 To 0)
    DfSortChanges
End Sub

Private Function DfSortKey(c As Variant) As String
    Dim t As Long
    t = c(DC_SORT)
    If t < 0 Then t = 9999
    DfSortKey = DfTabOrder(CStr(c(DC_TITLE))) & vbTab & Right$("00000" & t, 5)
End Function

Private Sub DfSortChanges()
    ' By tab, then time (a stable sort), as the app lists them.
    Dim i As Long, keys() As String, idx() As Long, sorted As Variant
    If dfNChg < 2 Then Exit Sub
    ReDim keys(0 To dfNChg - 1)
    ReDim idx(0 To dfNChg - 1)
    For i = 1 To dfNChg
        keys(i - 1) = DfSortKey(dfChg(i))
    Next i
    SortKeys keys, idx, dfNChg
    sorted = Empty
    ReDim sorted(0 To dfNChg)
    For i = 1 To dfNChg
        sorted(i) = dfChg(idx(i - 1) + 1)
        dfChg(idx(i - 1) + 1) = Empty                ' (never two of the whole list)
    Next i
    For i = 1 To dfNChg
        dfChg(i) = sorted(i)
        sorted(i) = Empty
    Next i
End Sub

' ---------------------------------------------------------------------------------------------------------------
' Marking the copy (writer.apply_changes)
' ---------------------------------------------------------------------------------------------------------------

Private Sub DfMark(ByVal kind As String, ByVal tabName As String, ByVal r As Long, ByVal c As Long, _
                   ByVal text As String)
    If Not dfRecord Then Exit Sub
    DfPush dfMarks, dfNMarks, kind & vbTab & tabName & vbTab & r & vbTab & c & vbTab & Replace(text, vbLf, "\n")
End Sub

Private Function DfResolveRow(c As Variant, blk As Variant) As Long
    ' The row of the block a change is on (writer.resolve_row); 0 when it is not found.
    Dim units As Variant, i As Long, items As Variant, tk As String
    tk = c(DC_TKEY)
    Select Case c(DC_TARGET)
        Case "unit"
            units = blk(DB_UNITS)
            If Left$(tk, 1) = "#" And Len(tk) > 1 And IsNumeric(Mid$(tk, 2)) Then
                i = CLng(Mid$(tk, 2)) + 1
                If i <= blk(DB_NU) Then DfResolveRow = units(i)(DU_ROW)
                Exit Function
            End If
            For i = 1 To blk(DB_NU)
                If DfStr(CLng(units(i)(DU_N)), "diag") = tk Then
                    DfResolveRow = units(i)(DU_ROW)
                    Exit Function
                End If
            Next i
            If blk(DB_NU) = 1 Then DfResolveRow = units(1)(DU_ROW)
        Case "note"
            items = blk(DB_NOTES)
            For i = 1 To blk(DB_NN)
                If items(i)(1) = tk Then
                    DfResolveRow = items(i)(0)
                    Exit Function
                End If
            Next i
        Case "nw"
            items = blk(DB_NW)
            For i = 1 To blk(DB_NNW)
                If items(i)(1) = tk Then
                    DfResolveRow = items(i)(0)
                    Exit Function
                End If
            Next i
        Case "inrow"
            units = blk(DB_UNITS)
            For i = 1 To blk(DB_NU)
                If DfStr(CLng(units(i)(DU_N)), "in_id") = tk Then
                    DfResolveRow = units(i)(DU_ROW)
                    Exit Function
                End If
            Next i
            DfResolveRow = blk(DB_START)
        Case Else
            DfResolveRow = blk(DB_START)
    End Select
End Function

Private Sub DfKeepRows(wbOld As Workbook)
    ' The earlier file's rows that go back onto the copy struck through, kept so that it can be closed: Array(tab,
    ' row, its values, the formats of those that are not text).
    Dim i As Long, q As Long, c As Long, w As Long, lo As Long, hi As Long, r As Long, k As Long, rows As Variant
    Dim src As Worksheet, grid As Variant, vals As Variant, fmts As Variant, together As Boolean, wanted As Boolean
    dfKept = Empty
    ReDim dfKept(0 To 0)
    dfNKept = 0
    For i = 1 To dfNChg
        Tick i, dfNChg
        wanted = False
        If Not IsEmpty(dfChg(i)(DC_ROWS)) Then
            wanted = DfShowOld(CStr(dfChg(i)(DC_CAT))) And Not dfChg(i)(DC_HIDE)
            If dfChg(i)(DC_KIND) = "remove_block" And dfChg(i)(DC_CAT) = "CANCELLED" Then wanted = True
        End If
        If wanted Then
            Set src = wbOld.Worksheets(CStr(dfChg(i)(DC_ROWS)(0)))
            rows = dfChg(i)(DC_ROWS)(1)
            w = DfOldMax(CStr(dfChg(i)(DC_ROWS)(0)))
            lo = rows(0)
            hi = lo
            For q = 1 To UBound(rows)
                If rows(q) < lo Then lo = rows(q)
                If rows(q) > hi Then hi = rows(q)
            Next q
            together = (hi - lo < 2 * UBound(rows) + 50)         ' (rows far apart are read one at a time)
            If together Then grid = src.Range(src.Cells(lo, 1), src.Cells(hi, w + 1)).Value
            For q = 0 To UBound(rows)
                r = rows(q)
                k = r - lo + 1
                If Not together Then
                    grid = src.Range(src.Cells(r, 1), src.Cells(r, w + 1)).Value
                    k = 1
                End If
                vals = Empty
                ReDim vals(1 To w)
                fmts = Empty
                ReDim fmts(1 To w)
                For c = 1 To w
                    vals(c) = grid(k, c)
                    If VarType(grid(k, c)) <> vbString And Not IsEmpty(grid(k, c)) Then
                        fmts(c) = src.Cells(r, c).NumberFormat
                    End If
                Next c
                DfPush dfKept, dfNKept, Array(CStr(dfChg(i)(DC_ROWS)(0)), r, vals, fmts)
            Next q
        End If
    Next i
End Sub

Private Function DfOldMax(ByVal title As String) As Long
    ' The last column of the earlier file's tab, as it was read.
    Dim i As Long
    For i = dfTabN To 1 Step -1                          ' (the earlier file is read last)
        If dfTab(i)(DT_TITLE) = title Then
            DfOldMax = dfTab(i)(DT_MAX)
            Exit Function
        End If
    Next i
End Function

Private Function DfMarkChanges(wbNew As Workbook, ByVal mNew As Long, ByVal colour As String) As Long
    ' Every change marked on the copy; returns how many tabs have changes. A tab protected with a password is left
    ' as it is and named in dfLocked.
    Dim k As Variant, at As Long, isWorkings As Boolean, ws As Worksheet, kept As Long
    Dim slots As Long, maps As Long
    kept = DfMapNew()                                   ' "tab|row" of the earlier file -> its place in dfKept
    For at = 1 To dfNKept
        DfPut kept, dfKept(at)(0) & "|" & dfKept(at)(1), at
    Next at
    For Each k In DfKeys(mNew)
        at = DfNum(mNew, CStr(k))
        DfMapMark slots, maps
        Set ws = wbNew.Worksheets(CStr(dfTab(at)(DT_TITLE)))
        Progress "marking the copy: " & ws.Name
        If Not Writable(ws) Then
            If DfTabChanged(CStr(k)) Then
                If dfLocked <> "" Then dfLocked = dfLocked & ", "
                dfLocked = dfLocked & ws.Name
            End If
        ElseIf DfMarkTab(ws, dfTab(at), CStr(k), colour, kept) Then
            DfMarkChanges = DfMarkChanges + 1
        End If
        If DfSheetDay(dfTab(at)) >= 0 Then isWorkings = True
        DfMapRelease slots, maps
    Next k
    If isWorkings Then DfCoverColour wbNew, mNew, colour
End Function

Private Function DfTabChanged(ByVal sk As String) As Boolean
    Dim i As Long
    For i = 1 To dfNChg
        If dfChg(i)(DC_SHEET) = sk Then DfTabChanged = True: Exit Function
    Next i
End Function

Private Function DfColourName(ByVal colour As String) As String
    ' The app's highlight colours by name (options.PRESET_COLOURS); any other as its hex code.
    Select Case UCase$(colour)
        Case "FFFF00": DfColourName = "Yellow"
        Case "92D050": DfColourName = "Light green"
        Case "9BC2E6": DfColourName = "Light blue"
        Case "FFC000": DfColourName = "Orange"
        Case "FF99CC": DfColourName = "Pink"
        Case "CCC0DA": DfColourName = "Lavender"
        Case "66FFFF": DfColourName = "Turquoise"
        Case "FF7C80": DfColourName = "Light red"
        Case Else: DfColourName = "#" & UCase$(colour)
    End Select
End Function

Private Function DfLastColOf(ws As Worksheet) As Long
    DfLastColOf = ws.UsedRange.Column + ws.UsedRange.Columns.Count - 1
    If DfLastColOf > 60 Then DfLastColOf = 60
End Function

Private Sub DfCoverColour(wb As Workbook, ByVal m As Long, ByVal colour As String)
    ' Platform workings: the cover's 'UPDATES HIGHLIGHTED IN <colour>' line names this round's colour.
    Dim ws As Worksheet, r As Long, c As Long, v As Variant, t As String, isTab As Boolean, k As Variant
    Dim titles As Long, grid As Variant, last As Long
    titles = DfMapNew()
    For Each k In DfKeys(m)
        DfPut titles, CStr(dfTab(DfNum(m, CStr(k)))(DT_TITLE)), True
    Next k
    For Each ws In wb.Worksheets
        isTab = DfHas(titles, ws.Name)
        If Not isTab Then isTab = Not Writable(ws)          ' (a cover protected with a password: left as it is)
        If Not isTab Then
            last = DfLastColOf(ws)
            ReadGrid ws, 40, last, grid
            For r = 1 To 40
                For c = 1 To last
                    v = grid(r, c)
                    If VarType(v) = vbString Then
                        t = LCase$(LTrim$(v))
                        If Left$(t, 22) = "updates highlighted in" Then
                            t = "Updates highlighted in " & LCase$(DfColourName(colour))
                            If UCase$(Trim$(v)) = Trim$(v) And LCase$(Trim$(v)) <> Trim$(v) Then t = UCase$(t)
                            ws.Cells(r, c).Value = t
                            DfMark "cover", ws.Name, r, c, t
                        End If
                    End If
                Next c
            Next r
        End If
    Next ws
End Sub

Private Sub DfAddOld(ByVal olds As Long, ByVal key As String, ByVal text As String)
    Dim list As Variant
    If DfHas(olds, key) Then
        list = DfGet(olds, key)
        ReDim Preserve list(0 To UBound(list) + 1)
        list(UBound(list)) = text
    Else
        list = Array(text)
    End If
    DfPut olds, key, list
End Sub

Private Function DfAnchorRow(c As Variant, sh As Variant, ByVal blocks As Long) As Long
    ' Where a taken-out train is put back: after the train before it that is still there (writer._anchor_row).
    Dim i As Long, st As Long
    If c(DC_ANCHOR) = "__TOP__" Then
        DfAnchorRow = sh(DT_HEAD)
        Exit Function
    End If
    If DfHas(blocks, CStr(c(DC_ANCHOR))) Then
        DfAnchorRow = sh(DT_BLOCKS)(DfNum(blocks, CStr(c(DC_ANCHOR))))(DB_END)
        Exit Function
    End If
    DfAnchorRow = sh(DT_HEAD)
    For i = 1 To sh(DT_NB)
        st = sh(DT_BLOCKS)(i)(DB_SORT)
        If c(DC_SORT) < 0 Or (st >= 0 And st <= c(DC_SORT)) Then DfAnchorRow = sh(DT_BLOCKS)(i)(DB_END)
    Next i
End Function

Private Function DfMarkTab(ws As Worksheet, sh As Variant, ByVal sk As String, ByVal colour As String, _
                           ByVal kept As Long) As Boolean
    ' One tab's changes (writer._apply_one, _write_cell_ops, _write_notes, _rebuild).
    Dim cells As Long, olds As Long, curs As Long, seen As Long, rowFill As Long, notes As Long, inserts As Long
    Dim blocks As Long, i As Long, c As Variant, blk As Variant, r As Long, col As Long, key As String
    Dim showIt As Boolean, any1 As Boolean, cols As Long, f As Variant, after As Long, tmpl As Long, all As Variant
    Dim oldText As String, k As Variant, mc As Long, n As String, vals As Variant
    cols = sh(DT_COLS)
    mc = sh(DT_MAX)
    all = sh(DT_BLOCKS)
    blocks = DfMapNew()
    For i = 1 To sh(DT_NB)
        DfPut blocks, CStr(all(i)(DB_KEY)), i
    Next i
    cells = DfMapNew()                                  ' "r|c" -> fill colour
    olds = DfMapNew()                                   ' "r|c" -> previous values shown (an array)
    curs = DfMapNew()                                   ' "r|c" -> the value now
    seen = DfMapNew()
    rowFill = DfMapNew()                                ' row -> fill colour
    inserts = DfMapNew()                                ' after row -> Array(old title, rows, template row)...
    notes = DfMapNew()                                  ' row -> notes joined by '; '
    For i = 1 To dfNChg
        If dfChg(i)(DC_SHEET) = sk Then
            c = dfChg(i)
            Tick i, dfNChg
            showIt = DfShowOld(CStr(c(DC_CAT))) And Not c(DC_HIDE)
            If c(DC_KIND) = "remove_block" Then
                If (c(DC_CAT) = "CANCELLED" Or showIt) And Not IsEmpty(c(DC_ROWS)) Then
                    after = DfAnchorRow(c, sh, blocks)
                    tmpl = after
                    If tmpl < sh(DT_HEAD) + 1 Then tmpl = sh(DT_HEAD) + 1
                    DfAppend inserts, CStr(after), Array(c(DC_ROWS)(0), c(DC_ROWS)(1), tmpl)
                    any1 = True
                End If
            ElseIf c(DC_TARGET) = "footer" Then
                f = sh(DT_FOOTER)
                For r = 1 To sh(DT_NF)
                    If f(r)(1) = c(DC_TKEY) Then Exit For
                Next r
                If r <= sh(DT_NF) And c(DC_NEW) <> "" Then
                    key = f(r)(0) & "|" & f(r)(3)
                    DfPut cells, key, colour
                    DfPut curs, key, c(DC_NEW)
                    If showIt And c(DC_OLD) <> "" And c(DC_OLD) <> c(DC_NEW) Then DfAddOld olds, key, CStr(c(DC_OLD))
                    any1 = True
                End If
            ElseIf DfHas(blocks, CStr(c(DC_BKEY))) Then
                blk = all(DfNum(blocks, CStr(c(DC_BKEY))))
                Select Case c(DC_KIND)
                    Case "add_block"
                        For r = blk(DB_START) To blk(DB_END)
                            DfPut rowFill, CStr(r), colour
                        Next r
                        any1 = True
                    Case "add_row"
                        r = DfResolveRow(c, blk)
                        If r > 0 Then
                            DfPut rowFill, CStr(r), colour
                            any1 = True
                        End If
                    Case "remove_row"
                        If showIt And Not IsEmpty(c(DC_ROWS)) Then
                            DfAppend inserts, CStr(blk(DB_END)), Array(c(DC_ROWS)(0), c(DC_ROWS)(1), blk(DB_START))
                        Else
                            DfPut cells, blk(DB_START) & "|" & DfNum(cols, "id"), colour
                        End If
                        any1 = True
                    Case Else
                        r = DfResolveRow(c, blk)
                        col = 0
                        If DfHas(cols, CStr(c(DC_FIELD))) Then col = DfNum(cols, CStr(c(DC_FIELD)))
                        If r > 0 And col > 0 Then
                            any1 = True
                            key = r & "|" & col
                            DfPut cells, key, colour
                            If c(DC_TARGET) <> "inrow" Then
                                DfPut curs, key, c(DC_NEW)
                                oldText = c(DC_OLD)
                                If oldText = "" Then oldText = "-"
                                If showIt And c(DC_OLD) <> c(DC_NEW) And Not DfHas(seen, key & vbTab & oldText) Then
                                    DfPut seen, key & vbTab & oldText, True
                                    DfAddOld olds, key, oldText
                                End If
                            End If
                            If showIt And c(DC_NOTE) <> "" Then
                                n = DfStr(notes, CStr(r))
                                If n = "" Then
                                    DfPut notes, CStr(r), c(DC_NOTE)
                                ElseIf InStr("; " & n & "; ", "; " & c(DC_NOTE) & "; ") = 0 Then
                                    DfPut notes, CStr(r), n & "; " & c(DC_NOTE)
                                End If
                            End If
                            If c(DC_TARGET) = "inrow" And Not blk(DB_BERTH) Then
                                DfPut cells, blk(DB_START) & "|" & DfNum(cols, "id"), colour
                            End If
                        End If
                End Select
            End If
        End If
    Next i
    If Not any1 Then Exit Function
    DfMarkTab = True
    DfWriteCells ws, cells, olds, curs
    For Each k In DfKeys(rowFill)                       ' new trains and rows: their text filled
        r = CLng(k)
        Tick r, 0
        vals = ws.Range(ws.Cells(r, 1), ws.Cells(r, mc + 1)).Value
        col = 1
        Do While col <= mc
            If DfText(vals(1, col)) <> "" Then
                after = col                              ' (cells side by side filled together)
                Do While after < mc
                    If DfText(vals(1, after + 1)) = "" Then Exit Do
                    after = after + 1
                Loop
                ws.Range(ws.Cells(r, col), ws.Cells(r, after)).Interior.Color = HexColour(DfStr(rowFill, CStr(k)))
                col = after
            End If
            col = col + 1
        Loop
    Next k
    If DfCount(notes) > 0 Then DfWriteNotes ws, sh, notes, colour
    DfPutBack ws, sh, inserts, colour, kept
    If dfTabsOn Then
        On Error Resume Next
        ws.Tab.Color = HexColour(colour)
        On Error GoTo 0
        DfMark "tab", ws.Name, 0, 0, colour
    End If
    If dfRecord Then DfScanFills ws, sh, inserts, colour
End Function

Private Sub DfWriteCells(ws As Worksheet, ByVal cells As Long, ByVal olds As Long, ByVal curs As Long)
    ' Each changed cell filled, its previous values struck through on the lines above the new one.
    Dim k As Variant, p As Long, r As Long, c As Long, list As Variant, cur As String, text As String, i As Long
    Dim struck As String, rng As Range, lines As Long, n As Long
    For Each k In DfKeys(cells)
        p = InStr(k, "|")
        r = CLng(Left$(k, p - 1))
        c = CLng(Mid$(k, p + 1))
        Set rng = ws.Cells(r, c)
        Tick r, 0
        rng.Interior.Color = HexColour(DfStr(cells, CStr(k)))
        If DfHas(olds, CStr(k)) Then
            list = DfGet(olds, CStr(k))
            If DfHas(curs, CStr(k)) Then cur = DfStr(curs, CStr(k)) Else cur = DfText(rng.Value)
            struck = ""
            For i = 0 To UBound(list)
                struck = struck & list(i)
                If i < UBound(list) Or cur <> "" Then struck = struck & vbLf
            Next i
            struck = SafeText(struck)
            text = SafeText(struck & cur)                ' (cut short with a note past a cell's 32,767 characters)
            n = Len(struck)
            If n > Len(text) Then n = Len(text)
            lines = UBound(list) + 1
            If cur <> "" Then lines = lines + 1
            On Error Resume Next
            rng.NumberFormat = "@"                       ' (the text as it is: never read as a number or formula)
            rng.Value = text
            rng.WrapText = True
            If n > 0 Then rng.Characters(1, n).Font.Strikethrough = True
            If rng.RowHeight < 15 * lines Then rng.RowHeight = 15 * lines
            On Error GoTo 0
            DfMark "struck", ws.Name, r, c, struck & "||" & text
        End If
    Next k
End Sub

Private Function DfNotesCol(ws As Worksheet, sh As Variant) As Long
    ' The change notes' column: the first one right of the table with nothing of the planner's in it (a Remarks column
    ' is stepped over), or the one an earlier comparison's change notes are in.
    Dim v As Variant, i As Long, head As Long, last As Long, most As Long, taken As Boolean
    head = sh(DT_HEAD)
    last = LastTextRow(ws)
    If last <= head Then last = head + 1                 ' (two cells at least, so the values come as a list)
    most = ws.UsedRange.Column + ws.UsedRange.Columns.Count - 1
    DfNotesCol = sh(DT_MAX) + 1
    Do While DfNotesCol <= most
        If DfText(ws.Cells(head, DfNotesCol).Value) = "Change notes" Then Exit Function
        v = ws.Range(ws.Cells(head, DfNotesCol), ws.Cells(last, DfNotesCol)).Value
        taken = False
        For i = LBound(v, 1) To UBound(v, 1)
            If DfText(v(i, LBound(v, 2))) <> "" Then taken = True: Exit For
        Next i
        If Not taken Then Exit Function
        DfNotesCol = DfNotesCol + 1
    Loop
End Function

Private Sub DfWriteNotes(ws As Worksheet, sh As Variant, ByVal notes As Long, ByVal colour As String)
    ' The change notes in a column just right of the CWN, beside the change they explain (writer._write_notes).
    Dim col As Long, k As Variant
    col = DfNotesCol(ws, sh)
    ws.Cells(sh(DT_HEAD), col).Value = "Change notes"
    On Error Resume Next
    ws.Cells(sh(DT_HEAD), col).Font.Bold = ws.Cells(sh(DT_HEAD), sh(DT_MAX)).Font.Bold
    ws.Cells(sh(DT_HEAD), col).Interior.Color = ws.Cells(sh(DT_HEAD), sh(DT_MAX)).Interior.Color
    On Error GoTo 0
    DfMark "note", ws.Name, CLng(sh(DT_HEAD)), col, "Change notes"
    For Each k In DfKeys(notes)
        ws.Cells(CLng(k), col).NumberFormat = "@"
        ws.Cells(CLng(k), col).Value = SafeText(DfStr(notes, CStr(k)))
        ws.Cells(CLng(k), col).Interior.Color = HexColour(colour)
        ws.Cells(CLng(k), col).Font.Italic = True
        DfMark "note", ws.Name, CLng(k), col, DfStr(notes, CStr(k))
    Next k
End Sub

Private Function DfShifted(ByVal inserts As Long, ByVal r As Long) As Long
    ' Where an original row ends up once the taken-out rows are put back above it.
    Dim k As Variant, list As Variant, i As Long
    DfShifted = r
    For Each k In DfKeys(inserts)
        If CLng(k) < r Then
            list = DfGet(inserts, CStr(k))
            For i = 1 To UBound(list)
                DfShifted = DfShifted + UBound(list(i)(1)) + 1
            Next i
        End If
    Next k
End Function

Private Sub DfPutBack(ws As Worksheet, sh As Variant, ByVal inserts As Long, ByVal colour As String, _
                      ByVal kept As Long)
    ' Cancelled trains and taken-out rows put back struck through, after the row each follows (writer._rebuild).
    Dim keys() As String, idx() As Long, afters() As Long, n As Long, k As Variant, i As Long, j As Long
    Dim totals() As Long, below As Long, list As Variant, total As Long, rows As Variant
    Dim q As Long, at As Long, mc As Long, tmpl As Long, finalAt As Long
    Dim parts As Variant, done As Long, part As Long, look As Long, was As Variant
    n = DfCount(inserts)
    If n = 0 Then Exit Sub
    ReDim keys(0 To n - 1)
    ReDim idx(0 To n - 1)
    ReDim afters(0 To n - 1)
    ReDim totals(0 To n - 1)
    i = 0
    For Each k In DfKeys(inserts)
        keys(i) = NumKey(CLng(k))
        i = i + 1
    Next k
    SortKeys keys, idx, n
    For i = 0 To n - 1                                   ' bottom first, so the rows above keep their numbers
        afters(i) = CLng(CDbl(keys(idx(n - 1 - i))) - 2147483648#)
        list = DfGet(inserts, CStr(afters(i)))
        For j = 1 To UBound(list)
            totals(i) = totals(i) + UBound(list(j)(1)) + 1
        Next j
        below = below + totals(i)
    Next i
    If dfRecord Then
        ' the marks already made on this tab move down with their rows
        For i = dfNMarks To 1 Step -1                    ' (the newest are this tab's)
            parts = Split(dfMarks(i), vbTab)
            If parts(1) <> ws.Name Then Exit For
            If parts(0) = "struck" Or parts(0) = "note" Then
                parts(2) = CStr(DfShifted(inserts, CLng(parts(2))))
                dfMarks(i) = Join(parts, vbTab)
            End If
        Next i
    End If
    mc = DfLastColOf(ws)
    If mc < sh(DT_MAX) + 1 Then mc = sh(DT_MAX) + 1
    For i = 0 To n - 1
        list = DfGet(inserts, CStr(afters(i)))
        total = totals(i)
        below = below - total                            ' (the rows still to be put back above this place)
        ws.Rows((afters(i) + 1) & ":" & (afters(i) + total)).Insert
        at = afters(i) + 1
        finalAt = at + below
        For j = 1 To UBound(list)
            tmpl = list(j)(2)
            If tmpl > afters(i) Then tmpl = tmpl + total
            rows = list(j)(1)
            part = 0                                     ' the look of the row they sit among, for all of them at once
            If j > 1 Then
                If list(j)(2) = list(j - 1)(2) Then part = 1             ' (pasted with the train before)
            End If
            If part = 0 Then
                look = UBound(rows) + 1
                For q = j + 1 To UBound(list)
                    If list(q)(2) <> list(j)(2) Then Exit For
                    look = look + UBound(list(q)(1)) + 1
                Next q
                On Error Resume Next
                ws.Rows(tmpl).Copy
                ws.Rows(at & ":" & (at + look - 1)).PasteSpecial -4122    ' xlPasteFormats
                Application.CutCopyMode = False
                was = ws.Rows(at & ":" & (at + look - 1)).Hidden          ' (Null when only some are)
                If IsNull(was) Then was = True
                If was Then ws.Rows(at & ":" & (at + look - 1)).Hidden = False
                On Error GoTo 0
            End If
            For q = 0 To UBound(rows) Step 200           ' (a long list of rows a part at a time)
                part = UBound(rows) - q + 1
                If part > 200 Then part = 200
                DfPutRows ws, at, CStr(list(j)(0)), rows, q, part, mc, colour, finalAt, kept
                done = done + part
                Tick done, 0
                at = at + part
                finalAt = finalAt + part
            Next q
        Next j
    Next i
End Sub

Private Sub DfPutRows(ws As Worksheet, ByVal at As Long, ByVal title As String, rows As Variant, _
                      ByVal first As Long, ByVal n As Long, ByVal mc As Long, ByVal colour As String, _
                      ByVal finalAt As Long, ByVal kept As Long)
    ' The earlier file's rows rows(first), rows(first + 1)... (n of them, from DfKeepRows) written from row `at`,
    ' struck through and filled. Text goes in as one block, and cells beside or under each other are marked
    ' together: a call to Excel for each cell took most of a long comparison's time.
    Dim vals As Variant, i As Long, c As Long, z As Long, x As Long, was As Boolean, want As Long, s As String
    Dim sig() As String, k As Long, area As Range, nums() As Long, nn As Long, row As Variant
    ReDim vals(1 To n, 1 To mc)
    ReDim sig(1 To n + 1)                                ' each row's cells: 1 with something in it, 0 empty
    ReDim nums(0 To 31)
    For i = 1 To n
        row = dfKept(DfNum(kept, title & "|" & rows(first + i - 1)))(2)
        s = ""
        For c = 1 To mc
            If c > UBound(row) Then
                s = s & "0"
            ElseIf DfText(row(c)) = "" Then
                s = s & "0"
            Else
                s = s & "1"
                If VarType(row(c)) = vbString Then
                    vals(i, c) = row(c)
                Else                                     ' (a number or time keeps its own format: put in on its own)
                    nn = nn + 1
                    If 2 * nn > UBound(nums) Then
                        ReDim Preserve nums(0 To 4 * nn)
                    End If
                    nums(2 * nn - 1) = i
                    nums(2 * nn) = c
                End If
            End If
        Next c
        sig(i) = s
    Next i
    Set area = ws.Range(ws.Cells(at, 1), ws.Cells(at + n - 1, mc))
    want = HexColour(colour)
    area.ClearContents
    On Error Resume Next                                 ' no fill on an empty cell
    area.Interior.ColorIndex = -4142                     ' (xlNone)
    For c = 1 To mc                                      ' (LibreOffice ignores xlNone: a highlighted cell is cleared)
        was = False
        was = (ws.Cells(at, c).Interior.Color = want)
        If was Then
            For i = 1 To n
                If Mid$(sig(i), c, 1) = "0" Then ws.Cells(at + i - 1, c).ClearFormats
            Next i
        End If
    Next c
    On Error GoTo 0
    PutBlock ws, at, 1, vals, n, mc
    For k = 1 To nn
        i = nums(2 * k - 1)
        c = nums(2 * k)
        x = DfNum(kept, title & "|" & rows(first + i - 1))
        ws.Cells(at + i - 1, c).NumberFormat = dfKept(x)(3)(c)
        ws.Cells(at + i - 1, c).Value = dfKept(x)(2)(c)
    Next k
    i = 1
    Do While i <= n                                      ' rows with the same cells filled, marked together
        k = i
        Do While sig(k + 1) = sig(i)
            k = k + 1
        Loop
        c = 1
        Do While c <= mc
            If Mid$(sig(i), c, 1) = "1" Then
                z = c
                Do While z < mc
                    If Mid$(sig(i), z + 1, 1) = "0" Then Exit Do
                    z = z + 1
                Loop
                Set area = ws.Range(ws.Cells(at + i - 1, c), ws.Cells(at + k - 1, z))
                On Error Resume Next
                area.Font.Strikethrough = True
                On Error GoTo 0
                area.Interior.Color = want
                c = z
            End If
            c = c + 1
        Loop
        i = k + 1
    Loop
    If dfRecord Then
        For i = 1 To n
            row = dfKept(DfNum(kept, title & "|" & rows(first + i - 1)))(2)
            For x = 1 To mc
                If Mid$(sig(i), x, 1) = "1" Then
                    DfMark "strike", ws.Name, finalAt + i - 1, x, DfText(row(x))
                End If
            Next x
        Next i
    End If
End Sub

Private Sub DfScanFills(ws As Worksheet, sh As Variant, ByVal inserts As Long, ByVal colour As String)
    ' The cells filled in the highlight colour, for DifferencesLastMarks (as the check reads the app's copy).
    Dim r As Long, c As Long, last As Long, want As Long, most As Long
    want = HexColour(colour)
    last = LastTextRow(ws)                              ' (only cells with text are filled)
    most = DfNotesCol(ws, sh)
    For r = sh(DT_HEAD) + 1 To last
        For c = 1 To most
            ' (by colour alone: LibreOffice gives every cell's pattern as none)
            If ws.Cells(r, c).Interior.Color = want Then DfMark "fill", ws.Name, r, c, ""
        Next c
    Next r
End Sub

' ---------------------------------------------------------------------------------------------------------------
' The change report (report.write_report)
' ---------------------------------------------------------------------------------------------------------------

Private Function DfWithoutTrain(c As Variant) As String
    ' The details without the train at their start (report._without_train).
    Dim d As String, p As Long, head As String, rest As String, train As String, full As String
    d = c(DC_DESC)
    full = c(DC_TRAIN)
    train = full
    If InStr(train, " (") > 0 Then train = Left$(train, InStr(train, " (") - 1)
    p = InStr(d, ": ")
    DfWithoutTrain = d
    If p = 0 Then Exit Function
    head = Left$(d, p - 1)
    rest = Mid$(d, p + 2)
    If head = full Or head = train Then
        DfWithoutTrain = rest
    ElseIf Left$(head, Len(full) + 1) = full & " " Then
        DfWithoutTrain = Mid$(head, Len(full) + 2) & " " & rest
    End If
End Function

Private Function DfDetails(c As Variant) As String
    ' Only what the other columns do not already say (report._details).
    Dim d As String, rest As String
    d = c(DC_DESC)
    If (Left$(d, 17) = "Train cancelled (" Or Left$(d, 11) = "New train (") And Right$(d, 1) = ")" Then
        DfDetails = Mid$(d, InStr(d, "(") + 1, Len(d) - InStr(d, "(") - 1)
        Exit Function
    End If
    rest = DfWithoutTrain(c)
    If c(DC_KIND) = "modify" And c(DC_OLD) <> "" And c(DC_NEW) <> "" And _
       rest = DfFieldLabel(CStr(c(DC_FIELD))) & " changed from " & c(DC_OLD) & " to " & c(DC_NEW) Then
        DfDetails = ""
    Else
        DfDetails = rest
    End If
End Function

Private Sub DfTable(ws As Worksheet, r As Long, heads As Variant, rows As Variant, ByVal n As Long)
    ' A table with its heading row at row r; r is moved to the row after it. Written 500 rows at a time.
    Dim c As Long, i As Long, at As Long, part As Long, wide As Long, vals As Variant, asText As Boolean
    wide = UBound(heads) + 1
    For c = 1 To wide
        ws.Cells(r, c).Value = heads(c - 1)
        ws.Cells(r, c).Font.Bold = True
        ws.Cells(r, c).Font.Color = RGB(255, 255, 255)
        ws.Cells(r, c).Interior.Color = HexColour("1F4E78")
    Next c
    at = 1
    Do While at <= n
        Tick at, n
        part = n - at + 1
        If part > 500 Then part = 500
        For c = 1 To wide
            vals = Empty
            ReDim vals(1 To part, 1 To 1)
            asText = False
            For i = 1 To part
                vals(i, 1) = rows(at + i - 1)(c - 1)
                If VarType(vals(i, 1)) = vbString Then asText = True
            Next i
            PutBlock ws, r + at, c, vals, part, 1, asText
        Next c
        at = at + part
    Loop
    If n > 0 Then
        With ws.Range(ws.Cells(r + 1, 1), ws.Cells(r + n, wide))
            .WrapText = True
            .VerticalAlignment = -4160                   ' xlTop
        End With
    End If
    r = r + n + 1
End Sub

Private Sub DfSortByTab(a As Variant)
    ' Tab titles in the order the app lists them (compare.tab_order).
    Dim i As Long, n As Long, keys() As String, idx() As Long, sorted() As String
    If Not IsArray(a) Then Exit Sub
    n = UBound(a) + 1
    If n < 2 Then Exit Sub
    ReDim keys(0 To n - 1)
    ReDim idx(0 To n - 1)
    ReDim sorted(0 To n - 1)
    For i = 0 To n - 1
        keys(i) = DfTabOrder(CStr(a(i)))
    Next i
    SortKeys keys, idx, n
    For i = 0 To n - 1
        sorted(i) = CStr(a(idx(i)))
    Next i
    For i = 0 To n - 1
        a(i) = sorted(i)
    Next i
End Sub

Private Function DfCats() As Variant
    DfCats = Array("CANCELLED", "NEW", "TIME", "LOCATION", "PLATFORM", "STOCK", "FORMATION", "BERTHING", "DAYS", _
                   "NOTES")
End Function

Private Function DfFileName(ByVal p As String) As String
    DfFileName = Mid$(p, InStrRev(p, Application.PathSeparator) + 1)
End Function

Private Sub DfWriteReport(ByVal path As String, ByVal newPath As String, ByVal oldPath As String, _
                          ByVal saved As String, ByVal colour As String)
    Dim wb As Workbook, ws As Worksheet, r As Long, rows As Variant, n As Long, i As Long, c As Variant
    Dim k As Variant, cnt As Long, byTab As Long, byTrain As Long, t As Variant, list As Variant, trains As Long
    Dim parts As String, keys As Variant, j As Long, q As Variant, made As String, tabSeen As Long
    Dim detailSeen As Long, det As String, cl As String, catSeen As String, tk As Variant, nc As Long
    Dim counts As Long
    made = DateText(Now) & " " & Clock(Hour(Now) * 60 + Minute(Now))
    trains = DfMapNew()
    byTab = DfMapNew()
    counts = DfMapNew()
    For i = 1 To dfNChg
        DfPut trains, CStr(dfChg(i)(DC_TRAIN)), True
        DfAddTo byTab, Trim$(CStr(dfChg(i)(DC_TITLE))), 1
        DfAddTo counts, CStr(dfChg(i)(DC_CAT)), 1
        DfAddTo counts, Trim$(CStr(dfChg(i)(DC_TITLE))) & vbTab & dfChg(i)(DC_CAT), 1
    Next i
    Set wb = Workbooks.Add
    Set dfReport = wb                                ' (closed by CompareWith if writing it fails)
    Application.DisplayAlerts = False
    Do While wb.Worksheets.Count > 1
        wb.Worksheets(wb.Worksheets.Count).Delete
    Loop
    Application.DisplayAlerts = True
    Set ws = wb.Worksheets(1)
    ws.Name = "Summary"
    ws.Cells(1, 1).Value = "Carriage Working Notice " & ChrW(8211) & " Change Report"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 16
    q = Array(Array("Created", made), Array("Comparison type", "Compare two CWNs"), _
              Array("Original CWN", oldPath), Array("Updated CWN", newPath), Array("Output CWN", saved), _
              Array("Output format", "Full CWN (changes highlighted and noted)"), _
              Array("Days checked", "All days in the CWNs"), Array("Total changes in this report", dfNChg), _
              Array("Trains affected", DfCount(trains)), Array("Location tabs affected", DfCount(byTab)))
    r = 3
    For i = 0 To UBound(q)
        ws.Cells(r, 1).Value = q(i)(0)
        ws.Cells(r, 1).Font.Bold = True
        ws.Cells(r, 2).NumberFormat = "@"
        ws.Cells(r, 2).Value = q(i)(1)
        r = r + 1
    Next i
    r = r + 1
    ws.Cells(r, 1).Value = "Highlight colour key"
    ws.Cells(r, 1).Font.Bold = True
    r = r + 1
    rows = Empty
    ReDim rows(0 To 1)
    rows(1) = Array("Round 1", "", DfFileName(oldPath) & " " & ChrW(8594) & " " & DfFileName(newPath), made)
    DfTable ws, r, Array("Round", "Colour", "Comparison", "Run on"), rows, 1
    ws.Cells(r - 1, 2).Interior.Color = HexColour(colour)
    r = r + 1
    ws.Cells(r, 1).Value = "Changes by category"
    ws.Cells(r, 1).Font.Bold = True
    r = r + 1
    n = 0
    rows = Empty
    ReDim rows(0 To 10)
    For Each k In DfCats()
        cnt = DfNum(counts, CStr(k))
        If cnt > 0 Then
            n = n + 1
            rows(n) = Array(DfCategoryLabel(CStr(k)), cnt)
        End If
    Next k
    If n = 0 Then
        n = 1
        rows(1) = Array("No changes", 0)
    End If
    DfTable ws, r, Array("Category", "Changes"), rows, n
    r = r + 1
    ws.Cells(r, 1).Value = "Changes by location tab"
    ws.Cells(r, 1).Font.Bold = True
    r = r + 1
    n = 0
    rows = Empty
    ReDim rows(0 To DfCount(byTab))
    keys = DfKeys(byTab)
    DfSortByTab keys
    For Each t In keys
        parts = ""
        For Each k In DfCats()
            j = DfNum(counts, t & vbTab & k)
            If j > 0 Then
                If parts <> "" Then parts = parts & ", "
                parts = parts & DfCategoryLabel(CStr(k)) & " (" & j & ")"
            End If
        Next k
        n = n + 1
        rows(n) = Array(CStr(t), DfNum(byTab, CStr(t)), parts)
    Next t
    DfTable ws, r, Array("Tab", "Changes", "Breakdown"), rows, n
    ws.Columns(1).ColumnWidth = 30
    ws.Columns(2).ColumnWidth = 16
    ws.Columns(3).ColumnWidth = 70
    ' every change
    Set ws = wb.Worksheets.Add(After:=wb.Worksheets(wb.Worksheets.Count))
    ws.Name = "All Changes"
    rows = Empty
    ReDim rows(0 To dfNChg)
    For i = 1 To dfNChg
        c = dfChg(i)
        rows(i) = Array(Trim$(c(DC_TITLE)), c(DC_TRAIN), DfCategoryLabel(CStr(c(DC_CAT))), _
                        IIf(c(DC_FIELD) <> "", DfFieldLabel(CStr(c(DC_FIELD))), "Whole train"), _
                        IIf(c(DC_KIND) = "modify" Or c(DC_KIND) = "remove_row", c(DC_OLD), ""), _
                        IIf(c(DC_KIND) = "modify" Or c(DC_KIND) = "add_row", c(DC_NEW), ""), DfDetails(c))
    Next i
    r = 1
    DfTable ws, r, Array("Tab", "Train", "Category", "Field", "Was", "Now", "Details"), rows, dfNChg
    ' by train
    Set ws = wb.Worksheets.Add(After:=wb.Worksheets(wb.Worksheets.Count))
    ws.Name = "Changes by Train"
    byTrain = DfMapNew()
    For i = 1 To dfNChg
        DfAppend byTrain, CStr(dfChg(i)(DC_TRAIN)), i
    Next i
    keys = DfKeys(byTrain)
    DfSortStrings keys
    n = 0
    rows = Empty
    ReDim rows(0 To DfCount(byTrain))
    For Each t In keys
        list = DfGet(byTrain, CStr(t))
        catSeen = ""
        det = ""
        tabSeen = DfMapNew()
        detailSeen = DfMapNew()
        For Each k In DfCats()
            For j = 1 To UBound(list)
                If dfChg(list(j))(DC_CAT) = k Then
                    If catSeen <> "" Then catSeen = catSeen & ", "
                    catSeen = catSeen & DfCategoryLabel(CStr(k))
                    Exit For
                End If
            Next j
        Next k
        For j = 1 To UBound(list)
            DfPut tabSeen, Trim$(CStr(dfChg(list(j))(DC_TITLE))), True
            cl = DfWithoutTrain(dfChg(list(j)))
            If Not DfHas(detailSeen, cl) Then
                DfPut detailSeen, cl, True
                If det <> "" Then det = det & vbLf
                det = det & cl
            End If
        Next j
        tk = DfKeys(tabSeen)
        DfSortByTab tk
        n = n + 1
        rows(n) = Array(CStr(t), catSeen, Join(tk, ", "), UBound(list), det)
    Next t
    r = 1
    DfTable ws, r, Array("Train", "Change types", "Tabs", "Count", "Details"), rows, n
    ' new and cancelled trains
    Set ws = wb.Worksheets.Add(After:=wb.Worksheets(wb.Worksheets.Count))
    ws.Name = "New and Cancelled Trains"
    nc = DfMapNew()
    For i = 1 To dfNChg
        c = dfChg(i)
        If c(DC_CAT) = "NEW" Or c(DC_CAT) = "CANCELLED" Then DfAppend nc, c(DC_CAT) & vbTab & c(DC_TRAIN), i
    Next i
    n = 0
    rows = Empty
    ReDim rows(0 To DfCount(nc) + 1)
    For Each t In DfKeys(nc)
        list = DfGet(nc, CStr(t))
        tabSeen = DfMapNew()
        For j = 1 To UBound(list)
            DfPut tabSeen, Trim$(CStr(dfChg(list(j))(DC_TITLE))), True
        Next j
        tk = DfKeys(tabSeen)
        DfSortByTab tk
        c = dfChg(list(1))
        n = n + 1
        rows(n) = Array(IIf(c(DC_CAT) = "NEW", "New", "Cancelled"), c(DC_TRAIN), Join(tk, ", "), DfDetails(c))
    Next t
    If n = 0 Then
        n = 1
        rows(1) = Array("None identified", "", "", "")
    End If
    r = 1
    DfTable ws, r, Array("Status", "Train", "Tabs", "Time and destination"), rows, n
    wb.Worksheets(1).Activate
    SaveNew wb, path                                 ' (saved and closed)
    Set dfReport = Nothing
End Sub

Public Sub ReadyDifferences()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
