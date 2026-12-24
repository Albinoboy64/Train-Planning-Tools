Attribute VB_Name = "DiffRead"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 1's reader: a CWN or platform workings book read into
' location tabs and train blocks, as the app reads them (cwn_compare/model.py: find_header, parse_sheet,
' build_sheet, _build_block), with the text and day code rules the comparison uses (cwn_compare/days.py,
' rstools/days.py, rstools/clock.py cwn_text). Keep the two the same: packaging/macro_check_fn1.py compares them.
'
' A model is a map (DfMap...) of tab key -> the tab's place in dfTab. A tab is a Variant array (DT_...), a block a
' Variant array (DB_...), a unit row a Variant array (DU_...). A row's fields are read with DfStr and DfHas as a map's
' are, but its number is negative (RowHandle): the row's shown text is held once, in rwText, and its compared text is
' worked out when asked for. (Three maps a row took 4 KB for each row of a CWN, more than 32-bit Excel has to give.)
' Scripting.Dictionary is not used and every name here starts with Df or D.._: LibreOffice, where the check runs
' these macros, cannot change a Dictionary's value, and it shares one name space between modules.

Public Const DT_KEY As Long = 0, DT_TITLE As Long = 1, DT_HEAD As Long = 2, DT_COLS As Long = 3, DT_MAX As Long = 4
Public Const DT_BLOCKS As Long = 5, DT_NB As Long = 6, DT_FOOTER As Long = 7, DT_NF As Long = 8
' a footer line: Array(row, label, label column, text column, text)
Public Const DB_KEY As Long = 1, DB_BASE As Long = 2, DB_DAYS As Long = 3
Public Const DB_BERTH As Long = 4, DB_START As Long = 5, DB_END As Long = 6, DB_MAIN As Long = 7, DB_RAW As Long = 8
Public Const DB_UNITS As Long = 9, DB_NU As Long = 10, DB_NOTES As Long = 11, DB_NN As Long = 12, DB_NW As Long = 13
Public Const DB_NNW As Long = 14, DB_INIDS As Long = 15, DB_NIN As Long = 16, DB_ORDER As Long = 17
Public Const DB_VARIANT As Long = 18, DB_SORT As Long = 19, DB_ROWS As Long = 20, DB_NROWS As Long = 21
' a note or next-day working line: Array(row, compared text, shown text)
Public Const DU_ROW As Long = 0, DU_N As Long = 1, DU_RAW As Long = 2

Private Const SYN_FIELDS As String = "id days time plat dest unit am pm diag from inwards in_id loc"
Private Const BUCKETS As Long = 8191          ' the table's first size: it grows with the entries (MpGrow)

' ---------------------------------------------------------------------------------------------------------------
' Maps: key -> value in the order keys were first put, keys matched exactly (as Python's dict). A map is a number.
' ---------------------------------------------------------------------------------------------------------------

Private mpBucket() As Long, mpChain() As Long, mpOf() As Long, mpKey() As String, mpVal() As Variant
Private mpNext() As Long, mpGone() As Boolean, mpSlots As Long, mpNB As Long
Public dfTab() As Variant, dfTabN As Long     ' every tab read, of both files (a model holds their places)
Private Const RW_N As Long = 19                         ' the fields a row can have (RowField)
Private rwText() As String, rwMask() As Long, rwN As Long   ' each row's shown text, and the fields its tab has
Private rwKey As Variant, rwCol As Variant, rwPlace As Variant, rwTop As Long   ' the tab's fields, in its order
Private dfGrid As Variant, dfGridRows As Long, dfGridCols As Long   ' the tab being read (DfLoadGrid)
Private mdSlots As Long, mdMaps As Long, mdTabs As Long, mdRows As Long   ' where a model began (DfModelMark)
Private mpHead() As Long, mpTail() As Long, mpCnt() As Long, mpMaps As Long, mpReady As Boolean

Public Sub DfMapReset()
    ' Every map forgotten (each comparison starts with this).
    mpNB = BUCKETS
    ReDim mpBucket(0 To mpNB - 1)
    ReDim mpChain(0 To 255)
    ReDim mpOf(0 To 255)
    ReDim mpKey(0 To 255)
    ReDim mpVal(0 To 255)
    ReDim mpNext(0 To 255)
    ReDim mpGone(0 To 255)
    ReDim mpHead(0 To 63)
    ReDim mpTail(0 To 63)
    ReDim mpCnt(0 To 63)
    mpSlots = 0
    mpMaps = 0
    mpReady = True
    ReDim dfTab(0 To 15)
    dfTabN = 0
    ReDim rwText(0 To 255)
    ReDim rwMask(0 To 15)
    rwN = 0
    dfGrid = Empty
    dfGridRows = 0
    dfGridCols = 0
End Sub

Public Sub DfMapMark(slots As Long, maps As Long)
    ' Where the maps have got to, for DfMapRelease.
    slots = mpSlots
    maps = mpMaps
End Sub

Public Sub DfMapRelease(ByVal slots As Long, ByVal maps As Long)
    ' Every map made since DfMapMark forgotten and its room used again. No map made before may have gained a key since.
    Dim s As Long
    For s = mpSlots To slots + 1 Step -1              ' (the newest is always first in its chain)
        mpBucket(MpHash(mpOf(s), mpKey(s))) = mpChain(s)
        mpKey(s) = ""
        mpVal(s) = Empty
    Next s
    mpSlots = slots
    mpMaps = maps
End Sub

Public Sub DfModelMark()
    ' The model read next is dropped, with every map made after it, by DfModelDrop.
    mdSlots = mpSlots
    mdMaps = mpMaps
    mdTabs = dfTabN
    mdRows = rwN
End Sub

Public Sub DfModelDrop()
    ' The model read since DfModelMark forgotten and its memory given back: 32-bit Excel has 2 GB for everything.
    Dim i As Long
    DfMapRelease mdSlots, mdMaps
    ReDim Preserve mpChain(0 To mpSlots + 255)
    ReDim Preserve mpOf(0 To mpSlots + 255)
    ReDim Preserve mpKey(0 To mpSlots + 255)
    ReDim Preserve mpVal(0 To mpSlots + 255)
    ReDim Preserve mpNext(0 To mpSlots + 255)
    ReDim Preserve mpGone(0 To mpSlots + 255)
    For i = mdTabs + 1 To dfTabN
        dfTab(i) = Empty
    Next i
    dfTabN = mdTabs
    rwN = mdRows
    ReDim Preserve rwText(0 To (rwN + 1) * RW_N - 1)     ' (RW_N texts a row)
End Sub

Public Function DfMapNew() As Long
    If Not mpReady Then DfMapReset
    mpMaps = mpMaps + 1
    If mpMaps > UBound(mpHead) Then
        ReDim Preserve mpHead(0 To 2 * mpMaps)
        ReDim Preserve mpTail(0 To 2 * mpMaps)
        ReDim Preserve mpCnt(0 To 2 * mpMaps)
    End If
    mpHead(mpMaps) = 0
    mpTail(mpMaps) = 0
    mpCnt(mpMaps) = 0
    DfMapNew = mpMaps
End Function

Private Function MpHash(ByVal m As Long, ByVal k As String) As Long
    Dim i As Long, h As Long
    h = m Mod mpNB
    For i = 1 To Len(k)
        h = (h * 31 + (AscW(Mid$(k, i, 1)) And &HFFFF&)) Mod mpNB
    Next i
    MpHash = h
End Function

Private Function MpFind(ByVal m As Long, ByVal k As String) As Long
    MpFind = MpFindIn(MpHash(m, k), m, k)
End Function

Private Function MpFindIn(ByVal b As Long, ByVal m As Long, ByVal k As String) As Long
    Dim s As Long
    s = mpBucket(b)
    Do While s > 0
        If mpOf(s) = m Then
            If Not mpGone(s) Then
                If StrComp(mpKey(s), k, vbBinaryCompare) = 0 Then
                    MpFindIn = s
                    Exit Function
                End If
            End If
        End If
        s = mpChain(s)
    Loop
End Function

Public Function DfHas(ByVal m As Long, ByVal k As String) As Boolean
    If m < 0 Then
        DfHas = ((rwMask(-m \ 4) And 2 ^ RowField(k)) <> 0)
    Else
        DfHas = (MpFind(m, k) > 0)
    End If
End Function

Private Function RowField(ByVal k As String) As Long
    ' A field's place in a row's text ('frm' and 'portion' as a unit row names them); the last place is always empty.
    Select Case k
        Case "id": RowField = 0
        Case "days": RowField = 1
        Case "time": RowField = 2
        Case "plat": RowField = 3
        Case "dest", "portion": RowField = 4
        Case "unit": RowField = 5
        Case "am": RowField = 6
        Case "pm": RowField = 7
        Case "diag": RowField = 8
        Case "from", "frm": RowField = 9
        Case "inwards": RowField = 10
        Case "in_id": RowField = 11
        Case "loc": RowField = 12
        Case "dep": RowField = 13
        Case "fp": RowField = 14
        Case "line": RowField = 15
        Case "in_line": RowField = 16
        Case "op": RowField = 17
        Case "cars": RowField = 18
        Case Else: RowField = RW_N
    End Select
End Function

Private Function RowHandle(ByVal r As Long, ByVal how As Long) As Long
    ' Row r of rwText as DfStr reads it: 0 as shown (model._display_row), 1 as compared (model._normalise), 2 a unit
    ' row on a portion of its own (model.UnitRow), 3 a unit row on none.
    RowHandle = -(4 * r + how)
End Function

Private Function RowText(ByVal m As Long, ByVal k As String) As String
    Dim how As Long, f As Long
    f = RowField(k)
    If f = RW_N Then Exit Function
    m = -m
    how = m And 3
    If how = 3 And k = "portion" Then Exit Function
    RowText = rwText((m \ 4) * RW_N + f)
    If how = 0 Or RowText = "" Then Exit Function
    Select Case k
        Case "unit", "diag", "cars": RowText = DfBracket(RowText)
        Case "days": RowText = LCase$(DfCanonDays(RowText))
        Case Else: RowText = LCase$(RowText)
    End Select
End Function

Public Function DfGet(ByVal m As Long, ByVal k As String) As Variant
    Dim s As Long
    s = MpFind(m, k)
    If s > 0 Then DfGet = mpVal(s)
End Function

Public Function DfStr(ByVal m As Long, ByVal k As String) As String
    ' A field's text ('' when the map has no such field), as Python's dict.get(k, '').
    Dim s As Long
    If m < 0 Then
        DfStr = RowText(m, k)
        Exit Function
    End If
    s = MpFind(m, k)
    If s > 0 Then DfStr = CStr(mpVal(s))
End Function

Public Function DfNum(ByVal m As Long, ByVal k As String) As Long
    Dim s As Long
    s = MpFind(m, k)
    If s > 0 Then DfNum = CLng(mpVal(s))
End Function

Public Sub DfPut(ByVal m As Long, ByVal k As String, v As Variant)
    Dim s As Long, b As Long
    b = MpHash(m, k)
    s = MpFindIn(b, m, k)
    If s > 0 Then
        mpVal(s) = v
        Exit Sub
    End If
    mpSlots = mpSlots + 1
    s = mpSlots
    If s > UBound(mpKey) Then
        ReDim Preserve mpChain(0 To 2 * s)
        ReDim Preserve mpOf(0 To 2 * s)
        ReDim Preserve mpKey(0 To 2 * s)
        ReDim Preserve mpVal(0 To 2 * s)
        ReDim Preserve mpNext(0 To 2 * s)
        ReDim Preserve mpGone(0 To 2 * s)
    End If
    mpChain(s) = mpBucket(b)
    mpBucket(b) = s
    mpOf(s) = m
    mpKey(s) = k
    mpVal(s) = v
    mpNext(s) = 0
    mpGone(s) = False
    If mpTail(m) > 0 Then mpNext(mpTail(m)) = s Else mpHead(m) = s
    mpTail(m) = s
    mpCnt(m) = mpCnt(m) + 1
    If mpSlots > 2 * mpNB Then MpGrow
End Sub

Private Sub MpGrow()
    ' A larger table once there are twice as many entries as places (5.0.6): with a fixed table every lookup walked
    ' a longer chain as the CWN grew, so a large comparison took hours.
    Dim s As Long, b As Long
    mpNB = 2 * mpNB + 1
    ReDim mpBucket(0 To mpNB - 1)
    For s = 1 To mpSlots
        b = MpHash(mpOf(s), mpKey(s))
        mpChain(s) = mpBucket(b)
        mpBucket(b) = s
    Next s
End Sub

Public Sub DfAddTo(ByVal m As Long, ByVal k As String, ByVal n As Long)
    ' A counter kept in a map: k's number raised by n.
    DfPut m, k, DfNum(m, k) + n
End Sub

Public Sub DfDel(ByVal m As Long, ByVal k As String)
    Dim s As Long
    s = MpFind(m, k)
    If s > 0 Then
        mpGone(s) = True
        mpCnt(m) = mpCnt(m) - 1
    End If
End Sub

Public Function DfCount(ByVal m As Long) As Long
    If m > 0 Then DfCount = mpCnt(m)
End Function

Public Function DfKeys(ByVal m As Long) As Variant
    ' The map's keys in the order they were first put (an empty array when none).
    Dim out As Variant, n As Long, s As Long
    If DfCount(m) = 0 Then
        DfKeys = Array()
        Exit Function
    End If
    out = Empty
    ReDim out(0 To mpCnt(m) - 1)
    s = mpHead(m)
    Do While s > 0
        If Not mpGone(s) Then
            out(n) = mpKey(s)
            n = n + 1
        End If
        s = mpNext(s)
    Loop
    DfKeys = out
End Function

Public Sub DfPush(list As Variant, n As Long, v As Variant)
    ' v added to a 1-based list (element 0 unused) holding n items. (The ReDim is never on the If's own line:
    ' LibreOffice then loses the next item put in the list.)
    n = n + 1
    If n > UBound(list) Then
        ReDim Preserve list(0 To 2 * n)
    End If
    list(n) = v
End Sub

' ---------------------------------------------------------------------------------------------------------------
' Text
' ---------------------------------------------------------------------------------------------------------------

Public Function DfSquash(ByVal s As String) As String
    ' Whitespace collapsed to single spaces, trimmed (Python's ' '.join(s.split())).
    s = Replace(Replace(Replace(Replace(s, vbCr, " "), vbLf, " "), vbTab, " "), ChrW(160), " ")
    Do While InStr(s, "  ") > 0
        s = Replace(s, "  ", " ")
    Loop
    DfSquash = Trim$(s)
End Function

Private Function DfTwo(ByVal n As Long) As String
    DfTwo = Right$("0" & CStr(n), 2)
End Function

Public Function DfText(ByVal v As Variant) As String
    ' A cell's display text (rstools.cells.cell_text): spaces collapsed, a whole number without '.0', a time of day
    ' as HH.MM (a number from 0 to 2 that is not whole, as Common.CellText reads one), the day-variant marker left
    ' out.
    Dim s As String, d As Double, mins As Long
    If IsError(v) Or IsEmpty(v) Or IsNull(v) Then Exit Function
    Select Case VarType(v)
        Case vbDate, vbDouble, vbSingle, vbCurrency, vbInteger, vbLong
            d = CDbl(v)
            If d >= 0 And d < 2 And d <> Int(d) Then
                DfText = Clock(CLng(Int((d - Int(d)) * 1440 + 0.5)), ".")
            ElseIf VarType(v) = vbDate Then
                s = DfTwo(Day(v)) & "/" & DfTwo(Month(v)) & "/" & Year(v)
                mins = CLng(Int((d - Int(d)) * 1440 + 0.5))
                If mins > 0 Then s = s & " " & Clock(mins, ":")
                DfText = s
            ElseIf d = Int(d) Then
                DfText = Format$(d, "0")                ' (str(int(v)): no overflow past 2,147,483,647)
            Else
                DfText = Replace(CStr(d), ",", ".")
            End If
            Exit Function
        Case vbBoolean
            If v Then DfText = "True" Else DfText = "False"
            Exit Function
    End Select
    s = CStr(v)
    s = Replace(Replace(s, " " & ChrW(9662), ""), ChrW(9662), "")
    DfText = DfSquash(s)
End Function

Private Function DfDigit(ByVal ch As String) As Boolean
    DfDigit = (Len(ch) = 1 And ch >= "0" And ch <= "9")
End Function

Private Function DfLetter(ByVal ch As String) As Boolean
    DfLetter = (Len(ch) = 1 And ((ch >= "a" And ch <= "z") Or (ch >= "A" And ch <= "Z")))
End Function

Public Function DfLoose(ByVal s As String) As String
    ' '(via  Redhill.)' -> 'via redhill': punctuation and repeated spaces ignored (compare.loose_text).
    Dim i As Long, ch As String, out As String
    For i = 1 To Len(s)
        ch = Mid$(s, i, 1)
        If WordChar(ch) Or ch = " " Or ch = vbTab Or ch = vbLf Or ch = vbCr Then
            out = out & ch
        Else
            out = out & " "
        End If
    Next i
    DfLoose = LCase$(DfSquash(out))
End Function

Public Function DfBracket(ByVal s As String) As String
    ' Units and diagrams of coupled formations are wrapped in ( ... ) across rows (model.norm_bracket).
    Do While Len(s) > 0
        If InStr("()[] ", Left$(s, 1)) = 0 Then Exit Do
        s = Mid$(s, 2)
    Loop
    Do While Len(s) > 0
        If InStr("()[] ", Right$(s, 1)) = 0 Then Exit Do
        s = Left$(s, Len(s) - 1)
    Loop
    DfBracket = LCase$(s)
End Function

Public Function DfTimeText(ByVal v As Variant, ByVal sep As String) As String
    ' A CWN time cell as the CWN writes it, HH<sep>MM (rstools.clock.cwn_text); text that is not a time is kept.
    Dim t As String, h As String, i As Long, s As String, m As String, d As Double
    Select Case VarType(v)
        Case vbDate, vbDouble, vbSingle
            d = CDbl(v)
            If (d >= 0 And d < 2) Or (VarType(v) = vbDate And d >= 2) Then   ' (a date and time: its time)
                DfTimeText = Clock(CLng(Int((d - Int(d)) * 1440 + 0.5)) Mod 1440, sep)
                Exit Function
            End If
    End Select
    t = DfText(v)
    DfTimeText = t
    If Len(t) = 4 Then
        If DfDigit(Mid$(t, 1, 1)) And DfDigit(Mid$(t, 2, 1)) And DfDigit(Mid$(t, 3, 1)) And DfDigit(Mid$(t, 4, 1)) Then
            If CLng(Left$(t, 2)) < 24 And CLng(Right$(t, 2)) < 60 Then
                DfTimeText = Left$(t, 2) & sep & Right$(t, 2)
                Exit Function
            End If
        End If
    End If
    ' ^(\d{1,2})\s*([.+/:hH])\s*(\d{2})(.*)$
    i = 1
    Do While i <= Len(t)
        If Not DfDigit(Mid$(t, i, 1)) Then Exit Do
        i = i + 1
    Loop
    If i = 1 Or i > 3 Then Exit Function
    h = Left$(t, i - 1)
    Do While Mid$(t, i, 1) = " "
        i = i + 1
    Loop
    s = Mid$(t, i, 1)
    If s = "" Then Exit Function
    If InStr(".+/:hH", s) = 0 Then Exit Function
    i = i + 1
    Do While Mid$(t, i, 1) = " "
        i = i + 1
    Loop
    m = Mid$(t, i, 2)
    If Len(m) < 2 Then Exit Function
    If Not DfDigit(Left$(m, 1)) Or Not DfDigit(Right$(m, 1)) Then Exit Function
    If InStr(":hH", s) > 0 Then s = sep
    DfTimeText = Right$("0" & h, 2) & s & m & Trim$(Mid$(t, i + 2))
End Function

Public Function DfMinutes(ByVal t As String) As Long
    ' A CWN time's text as minutes after midnight, -1 for none (rstools.clock.cwn_minutes: hours to 29).
    Dim i As Long, h As String, s As String, m As String
    DfMinutes = -1
    i = 1
    Do While i <= Len(t)
        If Not DfDigit(Mid$(t, i, 1)) Then Exit Do
        i = i + 1
    Loop
    If i = 1 Or i > 3 Then Exit Function
    h = Left$(t, i - 1)
    Do While Mid$(t, i, 1) = " "
        i = i + 1
    Loop
    s = Mid$(t, i, 1)
    If s = "" Then Exit Function
    If InStr(".+/:hH", s) = 0 Then Exit Function
    i = i + 1
    Do While Mid$(t, i, 1) = " "
        i = i + 1
    Loop
    m = Mid$(t, i, 2)
    If Len(m) < 2 Then Exit Function
    If Not DfDigit(Left$(m, 1)) Or Not DfDigit(Right$(m, 1)) Then Exit Function
    If CLng(h) > 29 Or CLng(m) > 59 Then Exit Function
    DfMinutes = CLng(h) * 60 + CLng(m)
End Function

Private Function DfRunMinutes(ByVal t As String) As Long
    ' DfMinutes, a day later where the time ends '+1' ('00.05 +1': past midnight; rstools.clock.cwn_run_minutes).
    DfRunMinutes = DfMinutes(t)
    If DfRunMinutes < 0 Then Exit Function
    t = Replace(t, " ", "")
    If InStr(Mid$(t, IIf(DfDigit(Mid$(t, 2, 1)), 6, 5)), "+1") > 0 Then DfRunMinutes = DfRunMinutes + 1440
End Function

' ---------------------------------------------------------------------------------------------------------------
' Day codes (rstools/days.py); a set of days is a number, bit 0 Monday
' ---------------------------------------------------------------------------------------------------------------

Public Function DfSplitCode(ByVal code As String, tokens As Variant, suffix As String) As Boolean
    ' Day letter groups and 'O' / 'X' / '' if `code` is a day code ('MO', 'FSX', 'ThFO', 'Su'), else False.
    Dim body As String, i As Long, two As String, one As String, n As Long, got() As String
    suffix = ""
    body = code
    If Len(code) > 1 And InStr("OXox", Right$(code, 1)) > 0 Then
        suffix = UCase$(Right$(code, 1))
        body = Left$(code, Len(code) - 1)
    End If
    If body = "" Then Exit Function
    ReDim got(0 To Len(body))
    i = 1
    Do While i <= Len(body)
        two = LCase$(Mid$(body, i, 2))
        one = LCase$(Mid$(body, i, 1))
        If two = "su" Or two = "sa" Or two = "th" Or two = "tu" Then
            got(n) = two
            n = n + 1
            i = i + 2
        ElseIf one = "m" Or one = "t" Or one = "w" Or one = "f" Or one = "s" Then
            got(n) = one
            n = n + 1
            i = i + 1
        Else
            Exit Function
        End If
    Loop
    ReDim Preserve got(0 To n - 1)
    tokens = got
    DfSplitCode = True
End Function

Private Function DfTokenDay(ByVal t As String) As Long
    Select Case LCase$(t)
        Case "m": DfTokenDay = 0
        Case "t", "tu": DfTokenDay = 1
        Case "w": DfTokenDay = 2
        Case "th": DfTokenDay = 3
        Case "f": DfTokenDay = 4
        Case "s", "sa": DfTokenDay = 5
        Case "su": DfTokenDay = 6
    End Select
End Function

Public Function DfTokensMask(tokens As Variant) As Long
    Dim i As Long, m As Long
    For i = LBound(tokens) To UBound(tokens)
        m = m Or (2 ^ DfTokenDay(CStr(tokens(i))))
    Next i
    DfTokensMask = m
End Function

Public Function DfCanonCode(ByVal code As String) As String
    ' 'ThFO' == 'FThO', 'SU' == 'Su': day letters in week order (rstools.days.canon_code).
    Dim tokens As Variant, suffix As String, m As Long, d As Long, out As String, letters As Variant
    If Not DfSplitCode(code, tokens, suffix) Then
        DfCanonCode = code
        Exit Function
    End If
    letters = Array("M", "T", "W", "Th", "F", "S", "Su")
    m = DfTokensMask(tokens)
    For d = 0 To 6
        If m And (2 ^ d) Then out = out & letters(d)
    Next d
    DfCanonCode = out & suffix
End Function

Public Function DfDayParts(ByVal s As String) As Variant
    ' `s` split on spaces, ',', '/', '&', '+' and ';' (re.split(r"[\s,/&+;]+")), empty parts left out.
    Dim seps As Variant, i As Long
    seps = Array(",", "/", "&", "+", ";", vbTab, vbLf, vbCr)
    For i = 0 To UBound(seps)
        s = Replace(s, seps(i), " ")
    Next i
    s = DfSquash(s)
    If s = "" Then
        DfDayParts = Array()
    Else
        DfDayParts = Split(s, " ")
    End If
End Function

Public Sub DfSortStrings(a As Variant)
    ' Binary (Python) order, in place; stable.
    Dim i As Long, n As Long, lo As Long, keys() As String, idx() As Long
    If Not IsArray(a) Then Exit Sub
    lo = LBound(a)
    n = UBound(a) - lo + 1
    If n < 2 Then Exit Sub
    ReDim keys(0 To n - 1)
    ReDim idx(0 To n - 1)
    For i = 0 To n - 1
        keys(i) = CStr(a(lo + i))
    Next i
    SortKeys keys, idx, n
    For i = 0 To n - 1
        a(lo + i) = keys(idx(i))
    Next i
End Sub

Public Function DfCanonDays(ByVal text As String) As String
    ' A days-run field ('SX', 'FSX', 'MO FO'), its codes' order ignored (model.canon_days).
    Dim parts As Variant, i As Long, out() As String
    parts = DfDayParts(text)
    If UBound(parts) < 0 Then Exit Function
    ReDim out(0 To UBound(parts))
    For i = 0 To UBound(parts)
        out(i) = DfCanonCode(CStr(parts(i)))
    Next i
    DfSortStrings out
    DfCanonDays = Join(out, " ")
End Function

Public Function DfDaysOfCode(ByVal code As String) As Long
    ' The weekdays a days-run code covers, 'X' within Monday to Saturday (rstools.days.days_of_code).
    Dim tokens As Variant, suffix As String
    code = Trim$(code)
    If code = "" Then Exit Function
    If LCase$(code) = "su" Or LCase$(code) = "suo" Then
        DfDaysOfCode = 64
        Exit Function
    End If
    If Not DfSplitCode(code, tokens, suffix) Then Exit Function
    If suffix = "X" Then
        DfDaysOfCode = 63 And Not DfTokensMask(tokens)
    Else
        DfDaysOfCode = DfTokensMask(tokens)
    End If
End Function

Public Function DfCodeDays(ByVal code As String, ByVal baseMask As Long) As Long
    ' The days one DAYS cell runs within the CWN's days (cwn_compare.days.code_days); -1 when it is no day code.
    Dim parts As Variant, i As Long, tokens As Variant, suffix As String, m As Long, listed As Long
    parts = DfDayParts(code)
    If UBound(parts) < 0 Then
        DfCodeDays = baseMask
        Exit Function
    End If
    For i = 0 To UBound(parts)
        If Not DfSplitCode(CStr(parts(i)), tokens, suffix) Then
            DfCodeDays = -1
            Exit Function
        End If
        listed = DfTokensMask(tokens)
        If suffix = "X" Then m = m Or (baseMask And Not listed) Else m = m Or listed
    Next i
    DfCodeDays = m
End Function

Public Function DfDayNames(ByVal mask As Long) As String
    ' 'Monday', 'Monday and Friday', 'Monday, Tuesday and Friday' (compare._day_names).
    Dim names As Variant, d As Long, got() As String, n As Long
    names = Array("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    ReDim got(0 To 6)
    For d = 0 To 6
        If mask And (2 ^ d) Then
            got(n) = names(d)
            n = n + 1
        End If
    Next d
    If n = 0 Then Exit Function
    If n = 1 Then
        DfDayNames = got(0)
        Exit Function
    End If
    DfDayNames = got(n - 1)
    ReDim Preserve got(0 To n - 2)
    DfDayNames = Join(got, ", ") & " and " & DfDayNames
End Function

Public Function DfTabDay(ByVal key As String) As Long
    ' The day of a platform workings tab from its name ('MO', 'SuO 13-12-26'); -1 for any other (days.tab_day).
    Dim i As Long, ch As String, first As String
    key = UCase$(Trim$(key))
    For i = 1 To Len(key)
        ch = Mid$(key, i, 1)
        If InStr(" _-.#(" & vbTab, ch) > 0 Then Exit For
        first = first & ch
    Next i
    Select Case first
        Case "MO": DfTabDay = 0
        Case "TO": DfTabDay = 1
        Case "WO": DfTabDay = 2
        Case "THO": DfTabDay = 3
        Case "FO": DfTabDay = 4
        Case "SO": DfTabDay = 5
        Case "SUO": DfTabDay = 6
        Case Else: DfTabDay = -1
    End Select
End Function

Public Function DfSheetDay(sh As Variant) As Long
    ' A platform workings tab's day (it has a cars column), else -1 (days.sheet_day).
    DfSheetDay = -1
    If DfHas(CLng(sh(DT_COLS)), "cars") Then DfSheetDay = DfTabDay(CStr(sh(DT_KEY)))
End Function

' ---------------------------------------------------------------------------------------------------------------
' Next-day working lines (model.is_next_working, canon_next_working, next_working_days)
' ---------------------------------------------------------------------------------------------------------------

Private Function DfTimeDaysAt(ByVal t As String, ByVal i As Long, tm As String, letters As String, _
                              finish As Long) As Boolean
    ' The pattern (\d{1,2}[.+:]\d{2})\s?([A-Za-z]{1,8})\b tried at position i of t.
    Dim j As Long, k As Long, startL As Long, n As Long
    If Not DfDigit(Mid$(t, i, 1)) Then Exit Function
    j = i + 1
    If DfDigit(Mid$(t, j, 1)) Then j = j + 1
    If Mid$(t, j, 1) = "" Then Exit Function
    If InStr(".+:", Mid$(t, j, 1)) = 0 Then Exit Function
    If Not (DfDigit(Mid$(t, j + 1, 1)) And DfDigit(Mid$(t, j + 2, 1))) Then Exit Function
    tm = Mid$(t, i, j + 3 - i)
    k = j + 3
    For n = 0 To 1                                        ' with the optional space first, then without
        startL = k
        If n = 0 Then
            startL = -1
            If Mid$(t, k, 1) <> "" Then
                If InStr(" " & vbTab & vbLf & vbCr, Mid$(t, k, 1)) > 0 Then startL = k + 1
            End If
        End If
        If startL > 0 Then
            j = startL
            Do While j <= Len(t)
                If Not DfLetter(Mid$(t, j, 1)) Then Exit Do
                j = j + 1
            Loop
            If j > startL And j - startL <= 8 Then
                If Not WordChar(Mid$(t, j, 1)) Then
                    letters = Mid$(t, startL, j - startL)
                    finish = j
                    DfTimeDaysAt = True
                    Exit Function
                End If
            End If
        End If
    Next n
End Function

Private Function DfPositionAt(ByVal text As String) As Long
    ' Where a trailing '(n)' starts in `text` (\(\d+\)\s*$), 0 when there is none.
    Dim t As String, j As Long
    t = RTrim$(text)
    If Right$(t, 1) <> ")" Then Exit Function
    j = Len(t) - 1
    Do While j >= 1
        If Not DfDigit(Mid$(t, j, 1)) Then Exit Do
        j = j - 1
    Loop
    If j >= 1 And j < Len(t) - 1 Then
        If Mid$(t, j, 1) = "(" Then DfPositionAt = j
    End If
End Function

Public Function DfUnitPosition(ByVal text As String) As String
    ' The unit position at the end of a next-working line: '2' from 'Berth BI150 06+10MO (2)'.
    Dim j As Long, t As String
    j = DfPositionAt(text)
    t = RTrim$(text)
    If j > 0 Then DfUnitPosition = Mid$(t, j + 1, Len(t) - 1 - j)
End Function

Public Function DfCanonNextWorking(ByVal text As String) As String
    ' The berth road and next time only: the position '(n)' and a day code are left out (model.canon_next_working).
    Dim t As String, out As String, i As Long, tm As String, letters As String, finish As Long
    Dim tokens As Variant, suffix As String, j As Long
    t = text
    j = DfPositionAt(t)
    If j > 0 Then t = Left$(t, j - 1)
    i = 1
    Do While i <= Len(t)
        If DfTimeDaysAt(t, i, tm, letters, finish) Then
            If DfSplitCode(letters, tokens, suffix) Then
                out = out & DfTimeText(tm, ".")
            Else
                out = out & DfTimeText(tm, ".") & " " & letters
            End If
            i = finish
        Else
            out = out & Mid$(t, i, 1)
            i = i + 1
        End If
    Loop
    DfCanonNextWorking = LCase$(DfSquash(out))
End Function

Private Function DfNextWorkingDays(nw As Variant, ByVal n As Long) As String
    ' The day codes named in next-day working lines, e.g. 'MO': a day variant's days (model.next_working_days).
    Dim seen As Long, i As Long, t As String, k As Long, tm As String, letters As String, finish As Long
    Dim tokens As Variant, suffix As String, keys As Variant
    seen = DfMapNew()
    For i = 1 To n
        t = CStr(nw(i)(2))
        k = 1
        Do While k <= Len(t)
            If DfTimeDaysAt(t, k, tm, letters, finish) Then
                If DfSplitCode(letters, tokens, suffix) Then DfPut seen, DfCanonCode(letters), True
                k = finish
            Else
                k = k + 1
            End If
        Loop
    Next i
    If DfCount(seen) = 0 Then Exit Function
    keys = DfKeys(seen)
    DfSortStrings keys
    DfNextWorkingDays = Join(keys, " ")
End Function

' ---------------------------------------------------------------------------------------------------------------
' Reading a book
' ---------------------------------------------------------------------------------------------------------------

Private Function DfLastCol(ws As Worksheet, ByVal lastR As Long) As Long
    ' The used range's last column. Where formatting runs far to the right, the last column with anything in it, and
    ' the one after (a heading row's blank column can be a field).
    Dim lo As Long, hi As Long, m As Long
    hi = ws.UsedRange.Column + ws.UsedRange.Columns.Count - 1
    DfLastCol = hi
    If hi <= 100 Or lastR < 1 Then Exit Function
    On Error GoTo Plain
    lo = 1
    Do While lo < hi
        m = (lo + hi) \ 2
        If Application.WorksheetFunction.CountA(ws.Range(ws.Cells(1, m + 1), ws.Cells(lastR, hi))) > 0 Then
            lo = m + 1
        Else
            hi = m
        End If
    Loop
    If lo < 100 Then DfLastCol = 100 Else If lo < DfLastCol Then DfLastCol = lo + 1
Plain:
End Function

Private Sub DfLoadGrid(ws As Worksheet)
    ' The tab's values read in one go (a cell at a time took minutes on a whole CWN in LibreOffice); DfV reads them.
    dfGridRows = LastTextRow(ws)
    dfGridCols = DfLastCol(ws, dfGridRows)
    ReadGrid ws, dfGridRows, dfGridCols, dfGrid
End Sub

Private Function DfV(ByVal r As Long, ByVal c As Long) As Variant
    ' A cell's value on the tab last read (DfLoadGrid); Empty outside its used range.
    If r < 1 Or c < 1 Or r > dfGridRows Or c > dfGridCols Then
        DfV = Empty
    Else
        DfV = dfGrid(r, c)
    End If
End Function

Public Function DfReadModel(wb As Workbook, hint As String, ByVal what As String) As Long
    ' Every location tab of a CWN or platform workings book (model.parse_workbook): a map of tab key -> its place in
    ' dfTab; `hint` is given the cover's wording and the tab names. `what` names the file on the status bar.
    Dim m As Long, ws As Worksheet, sh As Variant, k As String, n As Long, head As Long
    m = DfMapNew()
    hint = ""
    For Each ws In wb.Worksheets
        If Left$(ws.Name, 11) <> "_CWNCompare" Then
            Progress "reading " & what & ": " & ws.Name
            sh = DfReadSheet(ws)
            hint = hint & " " & ws.Name
            If Not IsArray(sh) Then
                hint = hint & DfHeadText(ws, 30)
            Else
                head = sh(DT_HEAD)
                hint = hint & DfHeadText(ws, head - 1)
                k = CStr(sh(DT_KEY))
                n = 2
                Do While DfHas(m, k)
                    k = sh(DT_KEY) & "#" & n
                    n = n + 1
                Loop
                sh(DT_KEY) = k
                dfTabN = dfTabN + 1
                If dfTabN > UBound(dfTab) Then
                    ReDim Preserve dfTab(0 To 2 * dfTabN)
                End If
                dfTab(dfTabN) = sh
                DfPut m, k, dfTabN
            End If
            sh = Empty
            dfGrid = Empty                           ' (each tab's values let go of before the next is read)
        End If
    Next ws
    hint = Left$(Trim$(hint), 4000)
    DfReadModel = m
End Function

Private Function DfHeadText(ws As Worksheet, ByVal rows As Long) As String
    ' The text in a tab's first rows (model._head_text).
    Dim r As Long, c As Long, v As Variant, out As String
    For r = 1 To rows
        For c = 1 To 20
            v = DfV(r, c)
            If VarType(v) = vbString Then
                If Trim$(v) <> "" Then out = out & " " & DfText(v)
            End If
        Next c
    Next r
    DfHeadText = out
End Function

Private Function DfSynonym(ByVal cap As String, ByVal cols As Long) As String
    ' The field a heading names, of those not already found (model.HEADER_SYNONYMS, in its order).
    Dim f As Variant, syn As String
    If cap = "" Then Exit Function
    For Each f In Split(SYN_FIELDS, " ")
        If Not DfHas(cols, CStr(f)) Then
            Select Case f
                Case "id": syn = "|ID|HEADCODE|"
                Case "days": syn = "|DAYS|DAY|DAYS RUN|"
                Case "time": syn = "|TIME|DEP|DEPART|DEP TIME|"
                Case "plat": syn = "|PL|PLAT|PLATFORM|PLT|"
                Case "dest": syn = "|DESTINATION|DEST|"
                Case "unit": syn = "|UNIT|STOCK|CLASS|UNITS|"
                Case "am": syn = "|AM|"
                Case "pm": syn = "|PM|"
                Case "diag": syn = "|DIAG|DIAGRAM|"
                Case "from": syn = "|FROM|ORIGIN|"
                Case "inwards": syn = "|INWARDS|INWARD|ARR|ARR TIME|"
                Case "in_id": syn = "|IN ID|INWARD ID|INWARDS ID|"
                Case "loc": syn = "|LOC|ACT|ACTIVITY|"
            End Select
            If InStr(syn, "|" & cap & "|") > 0 Then
                DfSynonym = CStr(f)
                Exit Function
            End If
        End If
    Next f
End Function

Private Function DfUsedCol(ByVal cols As Long, ByVal c As Long) As Boolean
    Dim k As Variant
    For Each k In DfKeys(cols)
        If DfNum(cols, CStr(k)) = c Then
            DfUsedCol = True
            Exit Function
        End If
    Next k
End Function

Private Function DfMaxCol(ByVal cols As Long) As Long
    Dim k As Variant
    For Each k In DfKeys(cols)
        If DfNum(cols, CStr(k)) > DfMaxCol Then DfMaxCol = DfNum(cols, CStr(k))
    Next k
End Function

Private Function DfWorkingsHeader(caps() As String, ByVal nc As Long) As Long
    ' Train / Time / Ln / Plat / Destination / cars / Stock / Op / Time / From / Pos / Ln / Due / Train
    ' (model._workings_header): a map of field -> column, or 0.
    Dim cols As Long, c As Long, firstOf As Long, lastOf As Long, nTime As Long, nLn As Long, s As Long
    Dim names As Variant, need As Variant, i As Long
    firstOf = DfMapNew()
    lastOf = DfMapNew()
    For c = 1 To nc
        If caps(c) <> "" Then
            If Not DfHas(firstOf, caps(c)) Then DfPut firstOf, caps(c), c
            DfPut lastOf, caps(c), c
        End If
    Next c
    need = Array("TRAIN", "DUE", "STOCK", "PLAT")
    For i = 0 To 3
        If Not DfHas(firstOf, CStr(need(i))) Then Exit Function
    Next i
    cols = DfMapNew()
    DfPut cols, "id", DfNum(firstOf, "TRAIN")
    DfPut cols, "plat", DfNum(firstOf, "PLAT")
    DfPut cols, "unit", DfNum(firstOf, "STOCK")
    DfPut cols, "inwards", DfNum(firstOf, "DUE")
    If DfNum(lastOf, "TRAIN") <> DfNum(firstOf, "TRAIN") Then DfPut cols, "in_id", DfNum(lastOf, "TRAIN")
    names = Array("time", "dep")
    For c = 1 To nc
        If caps(c) = "TIME" And nTime < 2 Then
            DfPut cols, CStr(names(nTime)), c
            nTime = nTime + 1
        End If
    Next c
    names = Array("line", "in_line")
    For c = 1 To nc
        If caps(c) = "LN" And nLn < 2 Then
            DfPut cols, CStr(names(nLn)), c
            nLn = nLn + 1
        End If
    Next c
    If DfHas(firstOf, "DESTINATION") Then DfPut cols, "dest", DfNum(firstOf, "DESTINATION")
    If DfHas(firstOf, "OP") Then DfPut cols, "op", DfNum(firstOf, "OP")
    If DfHas(firstOf, "FROM") Then DfPut cols, "from", DfNum(firstOf, "FROM")
    If DfHas(firstOf, "POS") Then DfPut cols, "fp", DfNum(firstOf, "POS")
    s = DfNum(cols, "unit")
    If s > 1 Then
        If caps(s - 1) = "" And Not DfUsedCol(cols, s - 1) Then DfPut cols, "cars", s - 1
    End If
    DfWorkingsHeader = cols
End Function

Private Function DfCwnHeader(caps() As String, ByVal nc As Long) As Long
    ' A CWN tab's heading row (model.find_header): a map of field -> column, or 0.
    Dim cols As Long, c As Long, idCols As Long, firstId As Long, secondId As Long, hasTime As Boolean
    Dim f As String, i As Long, fr As Long, usedDep As Boolean, usedFp As Boolean
    For c = 1 To nc
        If caps(c) = "ID" Or caps(c) = "HEADCODE" Then
            idCols = idCols + 1
            If idCols = 1 Then
                firstId = c
            ElseIf idCols = 2 Then
                secondId = c
            End If
        End If
        If caps(c) = "TIME" Or caps(c) = "DEP" Or caps(c) = "DEPART" Or caps(c) = "DEP TIME" Then hasTime = True
    Next c
    If idCols = 0 Or Not hasTime Then Exit Function
    cols = DfMapNew()
    DfPut cols, "id", firstId
    If secondId > 0 Then DfPut cols, "in_id", secondId
    For c = 1 To nc
        If c <> firstId And c <> secondId Then
            f = DfSynonym(caps(c), cols)
            If f <> "" Then DfPut cols, f, c
        End If
    Next c
    i = DfNum(cols, "id")
    If Not DfHas(cols, "days") And i < nc Then
        If caps(i + 1) = "" And Not DfUsedCol(cols, i + 1) Then DfPut cols, "days", i + 1
    End If
    If DfHas(cols, "from") Then
        fr = DfNum(cols, "from")
        If fr > 1 Then usedDep = (caps(fr - 1) = "" And Not DfUsedCol(cols, fr - 1))
        If fr < nc Then usedFp = (caps(fr + 1) = "" And Not DfUsedCol(cols, fr + 1))
        If usedDep Then DfPut cols, "dep", fr - 1
        If usedFp Then DfPut cols, "fp", fr + 1
    End If
    DfCwnHeader = cols
End Function

Private Sub DfRowFields(ByVal cols As Long, keys As Variant)
    ' The tab's fields, their columns and their places in a row's text, for DfDisplayRow.
    Dim i As Long
    rwTop = UBound(keys)
    rwKey = Empty
    rwCol = Empty
    rwPlace = Empty
    ReDim rwKey(0 To rwTop)
    ReDim rwCol(0 To rwTop)
    ReDim rwPlace(0 To rwTop)
    For i = 0 To rwTop
        rwKey(i) = CStr(keys(i))
        rwCol(i) = DfNum(cols, CStr(keys(i)))
        rwPlace(i) = RowField(CStr(keys(i)))
    Next i
End Sub

Public Function DfReadSheet(ws As Worksheet) As Variant
    ' One tab's train blocks and berthing arrangements (model.parse_sheet); not an array when it is no location tab.
    Dim nc As Long, lastR As Long, r As Long, c As Long, caps() As String, cols As Long, headRow As Long
    Dim mc As Long, sh As Variant, first As String, t As String, inFooter As Boolean, footer As Variant
    Dim nf As Long, has As Boolean, rows() As Long, nr As Long, lc As Long, label As String
    Dim restCol As Long, restText As String, dayWords As Variant, i As Long, keys As Variant, top As Long
    DfReadSheet = Empty                  ' (LibreOffice may otherwise hand back an object when there is no table)
    DfLoadGrid ws
    sh = Empty
    ReDim sh(0 To 8)
    nc = dfGridCols
    lastR = dfGridRows
    If nc < 1 Then Exit Function
    ReDim caps(1 To nc)
    top = lastR
    If top > 15 Then top = 15
    For r = 1 To top
        For c = 1 To nc
            caps(c) = UCase$(DfText(DfV(r, c)))
        Next c
        cols = DfWorkingsHeader(caps, nc)
        If cols = 0 Then cols = DfCwnHeader(caps, nc)
        If cols > 0 Then
            headRow = r
            Exit For
        End If
    Next r
    If headRow = 0 Then Exit Function
    mc = DfMaxCol(cols)
    keys = DfKeys(cols)
    DfRowFields cols, keys
    footer = Empty
    ReDim footer(0 To 0)
    ReDim rows(0 To lastR)
    dayWords = Array("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    For r = headRow + 1 To lastR
        Tick r, lastR
        first = ""
        For c = 1 To mc
            t = DfText(DfV(r, c))
            If t <> "" Then
                first = LCase$(t)
                Exit For
            End If
        Next c
        If Not inFooter And InStr(first, "berthing arrangements") > 0 Then
            For i = 0 To 6
                If Left$(first, Len(dayWords(i))) = dayWords(i) Then inFooter = True
            Next i
        End If
        If inFooter Then
            lc = 0
            label = ""
            restCol = 0
            restText = ""
            For c = 1 To mc
                t = DfText(DfV(r, c))
                If t <> "" Then
                    If lc = 0 Then
                        lc = c
                        label = t
                    Else
                        If restCol = 0 Then restCol = c
                        If restText <> "" Then restText = restText & " "
                        restText = restText & t
                    End If
                End If
            Next c
            If lc > 0 Then
                If restCol = 0 Then restCol = lc + 1
                nf = nf + 1
                ReDim Preserve footer(0 To nf)
                footer(nf) = Array(r, label, lc, restCol, restText)
            End If
        Else
            has = False
            For i = 0 To rwTop
                If rwKey(i) <> "loc" Then
                    If DfText(DfV(r, CLng(rwCol(i)))) <> "" Then
                        has = True
                        Exit For
                    End If
                End If
            Next i
            If has Then
                nr = nr + 1
                rows(nr) = r
            End If
        End If
    Next r
    sh(DT_KEY) = UCase$(DfSquash(ws.Name))
    sh(DT_TITLE) = ws.Name
    sh(DT_HEAD) = headRow
    sh(DT_COLS) = cols
    sh(DT_MAX) = mc
    sh(DT_FOOTER) = footer
    sh(DT_NF) = nf
    DfBuildBlocks sh, rows, nr
    DfReadSheet = sh
End Function

Private Sub DfBuildBlocks(sh As Variant, rows() As Long, ByVal nr As Long)
    ' The tab's rows grouped into train blocks with unique keys (model.build_sheet).
    Dim cols As Long, i As Long, r As Long, outId As String, dest As String, inId As String, berthRow As Boolean
    Dim starts() As Long, ends() As Long, berth() As Boolean, ng As Long, curBerth As Boolean, blocks As Variant
    Dim counts As Long, seen As Long, k As String, b As Variant, grp As Variant, j As Long, main As Long
    cols = sh(DT_COLS)
    ReDim starts(0 To nr)
    ReDim ends(0 To nr)
    ReDim berth(0 To nr)
    For i = 1 To nr
        r = rows(i)
        outId = ""
        dest = ""
        inId = ""
        If DfHas(cols, "id") Then outId = DfText(DfV(r, DfNum(cols, "id")))
        If DfHas(cols, "dest") Then dest = DfText(DfV(r, DfNum(cols, "dest")))
        If DfHas(cols, "in_id") Then inId = DfText(DfV(r, DfNum(cols, "in_id")))
        berthRow = (outId = "" And LCase$(Left$(dest, 5)) = "berth")
        If outId <> "" Or ng = 0 Or (berthRow And (inId <> "" Or Not curBerth)) Then
            ng = ng + 1
            starts(ng) = i
            curBerth = (outId = "")
            berth(ng) = curBerth
        End If
        ends(ng) = i
    Next i
    blocks = Empty
    ReDim blocks(0 To ng)
    For i = 1 To ng
        grp = Empty                                     ' (a new array for each block: a ReDim alone clears
        ReDim grp(0 To ends(i) - starts(i) + 1)          ' the last block's rows in LibreOffice)
        For j = starts(i) To ends(i)
            grp(j - starts(i) + 1) = rows(j)
        Next j
        blocks(i) = DfMakeBlock(cols, berth(i), grp, ends(i) - starts(i) + 1)
    Next i
    counts = DfMapNew()
    seen = DfMapNew()
    For i = 1 To ng
        DfAddTo counts, CStr(blocks(i)(DB_KEY)), 1
    Next i
    For i = 1 To ng
        b = blocks(i)
        main = b(DB_MAIN)
        b(DB_ORDER) = i - 1
        k = b(DB_KEY)
        If DfNum(counts, k) > 1 Then k = k & "|" & DfStr(main, "in_id")
        DfAddTo seen, k, 1
        If DfNum(seen, k) = 1 Then b(DB_KEY) = k Else b(DB_KEY) = k & "#" & DfNum(seen, k)
        If DfStr(main, "time") <> "" Then
            b(DB_SORT) = DfRunMinutes(DfStr(main, "time"))
        Else
            b(DB_SORT) = DfRunMinutes(DfStr(main, "inwards"))
        End If
        blocks(i) = b
    Next i
    sh(DT_BLOCKS) = blocks
    sh(DT_NB) = ng
End Sub

Private Function DfDisplayRow(ByVal cols As Long, ByVal r As Long, ByVal outEcs As Boolean) As Long
    ' A row's display text, times as HH.MM / HH+MM (model._display_row), kept in rwText: its number for DfStr.
    Dim i As Long, at As Long, mask As Long, t As String, k As String, inEcs As Boolean, inId As String
    rwN = rwN + 1
    at = rwN * RW_N
    If at + RW_N > UBound(rwText) Then
        ReDim Preserve rwText(0 To 2 * at + RW_N)
    End If
    If rwN > UBound(rwMask) Then
        ReDim Preserve rwMask(0 To 2 * rwN)
    End If
    inEcs = outEcs
    If DfHas(cols, "in_id") Then
        inId = DfText(DfV(r, DfNum(cols, "in_id")))
        If inId <> "" Then inEcs = Ecs(inId)
    End If
    For i = 0 To rwTop
        k = rwKey(i)
        Select Case k
            Case "time": t = DfTimeText(DfV(r, CLng(rwCol(i))), IIf(outEcs, "+", "."))
            Case "dep", "inwards": t = DfTimeText(DfV(r, CLng(rwCol(i))), IIf(inEcs, "+", "."))
            Case Else: t = DfText(DfV(r, CLng(rwCol(i))))
        End Select
        If t <> "" Then rwText(at + rwPlace(i)) = t
        mask = mask Or 2 ^ rwPlace(i)
    Next i
    rwMask(rwN) = mask
    DfDisplayRow = RowHandle(rwN, 0)
End Function

Private Function DfNormalise(ByVal d As Long) As Long
    ' The row's text as compared (model._normalise): lower case, brackets off units, day codes in order (RowText).
    DfNormalise = d - 1
End Function

Private Function DfUnitOf(ByVal r As Long, ByVal raw As Long, ByVal portion As Boolean) As Variant
    ' A unit row (model.UnitRow): its row, its compared fields and its shown text.
    DfUnitOf = Array(r, raw - IIf(portion, 2, 3), raw)
End Function

Private Function DfMakeBlock(ByVal cols As Long, ByVal isBerth As Boolean, rows As Variant, _
                             ByVal nr As Long) As Variant
    ' One train's block (model._build_block).
    Dim b As Variant, r0 As Long, outEcs As Boolean, raw As Long, main As Long, i As Long, r As Long
    Dim d As Long, n As Long, units As Variant, nu As Long, notes As Variant, nn As Long, nw As Variant
    Dim nnw As Long, inIds As Variant, nin As Long, dest As String, destIsNw As Boolean, noteText As String
    Dim j As Long, key As String, baseId As String, vnt As String, idText As String
    b = Empty
    ReDim b(0 To 21)
    r0 = rows(1)
    If DfHas(cols, "id") Then idText = DfText(DfV(r0, DfNum(cols, "id")))
    outEcs = Ecs(idText)
    raw = DfDisplayRow(cols, r0, outEcs)
    main = DfNormalise(raw)
    units = Empty
    ReDim units(0 To 0)
    notes = Empty
    ReDim notes(0 To 0)
    nw = Empty
    ReDim nw(0 To 0)
    inIds = Empty
    ReDim inIds(0 To 0)
    If IsNextWorking(DfStr(raw, "dest")) Then
        DfPush nw, nnw, Array(r0, DfCanonNextWorking(DfStr(raw, "dest")), DfStr(raw, "dest"))
    End If
    For i = 1 To nr
        r = rows(i)
        If i = 1 Then
            d = raw
            n = main
        Else
            d = DfDisplayRow(cols, r, outEcs)
            n = DfNormalise(d)
        End If
        If DfStr(n, "in_id") <> "" Then DfPush inIds, nin, DfStr(n, "in_id")
        dest = DfStr(d, "dest")
        destIsNw = False
        If i > 1 Then
            If IsNextWorking(dest) Then
                DfPush nw, nnw, Array(r, DfCanonNextWorking(dest), dest)
                destIsNw = True
            End If
        End If
        If DfStr(d, "unit") <> "" Or (i = 1 And (DfStr(d, "diag") <> "" Or DfStr(d, "pm") <> "")) Then
            If i = 1 Or destIsNw Then
                DfPush units, nu, DfUnitOf(r, d, False)
            Else
                DfPush units, nu, DfUnitOf(r, d, True)
            End If
        ElseIf i > 1 And Not destIsNw Then
            noteText = dest
            If noteText = "" Then
                For j = 0 To rwTop
                    If rwKey(j) <> "loc" Then
                        If DfStr(d, CStr(rwKey(j))) <> "" Then
                            If noteText <> "" Then noteText = noteText & " "
                            noteText = noteText & DfStr(d, CStr(rwKey(j)))
                        End If
                    End If
                Next j
            End If
            If IsNextWorking(noteText) Then
                DfPush nw, nnw, Array(r, DfCanonNextWorking(noteText), noteText)
            ElseIf noteText <> "" Then
                DfPush notes, nn, Array(r, LCase$(noteText), noteText)
            End If
        End If
    Next i
    If isBerth Then
        baseId = DfStr(main, "in_id")
        If baseId <> "" Then key = "BERTH|" & baseId Else key = "BERTH|" & DfStr(main, "dest")
    Else
        baseId = DfStr(main, "id")
        key = baseId
    End If
    If DfStr(raw, "days") <> "" Then vnt = DfCanonDays(DfStr(raw, "days")) Else vnt = DfNextWorkingDays(nw, nnw)
    If vnt <> "" Then key = key & "|" & LCase$(vnt)
    b(DB_KEY) = key
    b(DB_BASE) = baseId
    b(DB_DAYS) = DfStr(main, "days")
    b(DB_BERTH) = isBerth
    b(DB_START) = r0
    b(DB_END) = rows(nr)
    b(DB_MAIN) = main
    b(DB_RAW) = raw
    b(DB_UNITS) = units
    b(DB_NU) = nu
    b(DB_NOTES) = notes
    b(DB_NN) = nn
    b(DB_NW) = nw
    b(DB_NNW) = nnw
    b(DB_INIDS) = inIds
    b(DB_NIN) = nin
    b(DB_ORDER) = 0
    b(DB_VARIANT) = vnt
    b(DB_SORT) = -1
    b(DB_ROWS) = rows
    b(DB_NROWS) = nr
    DfMakeBlock = b
End Function

Public Function DfLabel(b As Variant) As String
    ' 'XXXX (MO)', or 'YYYY (berths, MO)' (Block.label).
    Dim days As String, head As String, raw As Long
    raw = b(DB_RAW)
    days = DfStr(raw, "days")
    If days = "" Then days = b(DB_VARIANT)
    If b(DB_BERTH) Then
        head = DfStr(raw, "in_id")
        If head = "" Then head = b(DB_BASE)
        If days <> "" Then days = ", " & days
        DfLabel = UCase$(head) & " (berths" & days & ")"
    Else
        head = DfStr(raw, "id")
        If head = "" Then head = b(DB_BASE)
        If days <> "" Then DfLabel = UCase$(head) & " (" & days & ")" Else DfLabel = UCase$(head)
    End If
End Function

' ---------------------------------------------------------------------------------------------------------------
' The days a CWN covers (cwn_compare.days.coverage)
' ---------------------------------------------------------------------------------------------------------------

Private Function DfHasPhrase(ByVal text As String, ByVal phrase As String) As Boolean
    ' `phrase` in `text` with a word boundary each side (\b...\b).
    Dim p As Long, before As String, after As String, okL As Boolean, okR As Boolean
    p = InStr(1, text, phrase, vbBinaryCompare)
    Do While p > 0
        before = ""
        If p > 1 Then before = Mid$(text, p - 1, 1)
        after = Mid$(text, p + Len(phrase), 1)
        okL = (before = "")
        If Not okL Then okL = Not WordChar(before) Or Not WordChar(Left$(phrase, 1))
        okR = (after = "")
        If Not okR Then okR = Not WordChar(after) Or Not WordChar(Right$(phrase, 1))
        If okL And okR Then
            DfHasPhrase = True
            Exit Function
        End If
        p = InStr(p + 1, text, phrase, vbBinaryCompare)
    Loop
End Function

Private Function DfHasRange(ByVal text As String, firsts As Variant, lasts As Variant) As Boolean
    ' first\s*(to|-)\s*last for any of the words given (the text's spaces already collapsed).
    Dim a As Variant, s As Variant, z As Variant
    For Each a In firsts
        For Each s In Array(" to ", "to", " to", "to ", "-", " -", "- ", " - ", ChrW(8211), " " & ChrW(8211) & " ")
            For Each z In lasts
                If DfHasPhrase(text, a & s & z) Then
                    DfHasRange = True
                    Exit Function
                End If
            Next z
        Next s
    Next a
End Function

Private Function DfAnyPhrase(ByVal text As String, words As Variant) As Boolean
    Dim w As Variant
    For Each w In words
        If DfHasPhrase(text, CStr(w)) Then
            DfAnyPhrase = True
            Exit Function
        End If
    Next w
End Function

Private Function DfPastSpaces(ByVal t As String, ByVal p As Long, ByVal more As String) As Long
    ' The place in `t` from `p` on that is neither a space nor one of `more`.
    Dim c As String
    c = Mid$(t, p, 1)
    Do While c <> "" And InStr(" " & vbTab & vbLf & vbCr & ChrW(160) & more, c) > 0
        p = p + 1
        c = Mid$(t, p, 1)
    Loop
    DfPastSpaces = p
End Function

Private Function DfLegendEnd(ByVal low As String, ByVal p As Long) As Long
    ' Where the words that explain a day code end ('- Saturdays only', '= Mondays and Fridays excepted'), from the
    ' place after the code; 0 when they do not explain it.
    Dim c As String, d As Variant, hit As Long, days As Long
    p = DfPastSpaces(low, p, "")
    c = Mid$(low, p, 1)
    If c = "" Then Exit Function
    If InStr("-:=" & ChrW(8211), c) = 0 Then Exit Function
    p = DfPastSpaces(low, p + 1, "")
    Do
        hit = 0
        For Each d In Array("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
            If Mid$(low, p, Len(d)) = d Then hit = p + Len(d)
        Next d
        If hit = 0 Then Exit Do
        days = days + 1
        If Mid$(low, hit, 1) = "s" Then hit = hit + 1
        p = DfPastSpaces(low, hit, ",&")
        If Mid$(low, p, 3) = "and" Then
            hit = DfPastSpaces(low, p + 3, "")
            If hit > p + 3 Then p = hit
        End If
    Loop
    If days = 0 Then Exit Function
    For Each d In Array("only", "excepted", "except", "excluded")
        If Mid$(low, p, Len(d)) = d And Not WordChar(Mid$(low, p + Len(d), 1)) Then
            DfLegendEnd = p + Len(d)
            Exit Function
        End If
    Next d
End Function

Private Function DfNoLegends(ByVal text As String, ByVal codes As Long) As String
    ' `text` without a key to the day codes ('SO - Saturdays only', 'SX = Saturdays excepted'), which says nothing about
    ' the days the CWN is for; the codes explained are put in the map `codes` (days._LEGEND, _not_a_legend).
    Dim low As String, i As Long, j As Long, done As Long, e As Long, out As String, tokens As Variant, suffix As String
    low = LCase$(text)
    done = 1
    i = 1
    Do While i <= Len(low)
        j = i
        Do While Mid$(low, j, 1) >= "a" And Mid$(low, j, 1) <= "z"
            j = j + 1
        Loop
        If j = i Then
            i = i + 1
        Else
            e = 0
            If j - i >= 2 And j - i <= 7 Then
                If i = 1 Then
                    e = DfLegendEnd(low, j)
                ElseIf Not WordChar(Mid$(low, i - 1, 1)) Then
                    e = DfLegendEnd(low, j)
                End If
            End If
            If e = 0 Then
                i = j
            Else
                If DfSplitCode(Mid$(text, i, j - i), tokens, suffix) Then
                    DfPut codes, Mid$(low, i, j - i), Mid$(text, i, j - i)
                    out = out & Mid$(text, done, i - done) & " "
                    done = e
                End If
                i = e
            End If
        End If
    Loop
    DfNoLegends = out & Mid$(text, done)
End Function

Public Function DfIsWorkings(ByVal m As Long) As Boolean
    ' Platform workings, not a CWN: they have columns a CWN never has (model.CWNModel.workings).
    Dim k As Variant, f As Variant
    For Each k In DfKeys(m)
        For Each f In Array("line", "in_line", "op", "cars")
            If DfHas(CLng(dfTab(DfNum(m, CStr(k)))(DT_COLS)), CStr(f)) Then
                DfIsWorkings = True
                Exit Function
            End If
        Next f
    Next k
End Function

Public Function DfCoverage(ByVal m As Long, ByVal hint As String, ByVal path As String) As Long
    ' The days a CWN covers: a workings book's day tabs, else its wording and DAYS codes (days.coverage).
    Dim k As Variant, at As Long, d As Long, tabDays As Long, text As String, nameStem As String
    Dim found As Long, hinted As Boolean, mons As Variant, i As Long, j As Long, hasBlank As Boolean
    Dim parts As Variant, tokens As Variant, suffix As String, listed As Long, toks As Variant, t As String
    Dim code As String, codes As Long, own As Long
    For Each k In DfKeys(m)
        d = DfSheetDay(dfTab(DfNum(m, CStr(k))))
        If d >= 0 Then tabDays = tabDays Or (2 ^ d)
    Next k
    If tabDays <> 0 Then
        DfCoverage = tabDays
        Exit Function
    End If
    nameStem = Mid$(path, InStrRev(path, Application.PathSeparator) + 1)
    If InStrRev(nameStem, ".") > 0 Then nameStem = Left$(nameStem, InStrRev(nameStem, ".") - 1)
    codes = DfMapNew()
    text = LCase$(DfSquash(DfNoLegends(hint, codes) & " " & Replace(nameStem, "_", " ")))
    mons = Array("mon", "mons", "monday", "mondays")
    If DfAnyPhrase(text, Array("daily", "every day", "everyday", "7 day", "7day", "seven day", "sevenday")) Or _
       DfHasRange(text, mons, Array("sun", "suns", "sunday", "sundays")) Then
        found = found Or 127
        hinted = True
    End If
    If DfHasRange(text, mons, Array("sat", "sats", "saturday", "saturdays")) Or _
       DfAnyPhrase(text, Array("mtwthfs", "m-sa")) Then
        found = found Or 63
        hinted = True
    End If
    If DfHasRange(text, mons, Array("fri", "fris", "friday", "fridays")) Or _
       DfAnyPhrase(text, Array("weekday", "weekdays", "m-f")) Then
        found = found Or 31
        hinted = True
    End If
    If DfAnyPhrase(text, Array("saturday", "saturdays", "sat", "sats")) Then
        found = found Or 32
        hinted = True
    End If
    If DfAnyPhrase(text, Array("sunday", "sundays", "sun", "suns")) Then
        found = found Or 64
        hinted = True
    End If
    t = UCase$(nameStem)
    For Each k In Array("_", "-", ".", "(", ")", vbTab)
        t = Replace(t, k, " ")
    Next k
    t = DfSquash(t)
    If t <> "" Then
        toks = Split(t, " ")
        For i = 0 To UBound(toks)
            Select Case toks(i)
                Case "SX", "MF"
                    found = found Or 31
                    hinted = True
                Case "SO", "SAT"
                    found = found Or 32
                    hinted = True
                Case "SUO", "SU", "SUN"
                    found = found Or 64
                    hinted = True
            End Select
        Next i
    End If
    For Each k In DfKeys(m)
        at = DfNum(m, CStr(k))
        For i = 1 To dfTab(at)(DT_NB)
            code = CStr(dfTab(at)(DT_BLOCKS)(i)(DB_DAYS))
            If code = "" Then
                hasBlank = True
            Else
                parts = DfDayParts(code)
                For j = 0 To UBound(parts)
                    If DfSplitCode(CStr(parts(j)), tokens, suffix) Then
                        listed = DfTokensMask(tokens)
                        If suffix = "X" Then found = found Or (31 And Not listed) Else found = found Or listed
                    End If
                Next j
            End If
        Next i
    Next k
    If Not hinted And DfCount(codes) = 1 Then          ' one code explained and no other wording: the CWN's own name
        For Each k In DfKeys(codes)                    ' ('SO - Saturdays only'), unless its trains run on other days
            own = DfCodeDays(DfStr(codes, CStr(k)), 31)
        Next k
        If own > 0 And (found And Not own) = 0 Then
            found = own
            hinted = True
        End If
    End If
    If found = 0 Then
        DfCoverage = 127
    ElseIf hasBlank And Not hinted And (found And 31) <> 0 Then
        DfCoverage = found Or 31
    Else
        DfCoverage = found
    End If
End Function

Public Sub ReadyDiffRead()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
