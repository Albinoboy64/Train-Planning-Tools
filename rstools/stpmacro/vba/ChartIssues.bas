Attribute VB_Name = "ChartIssues"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 4: berthing chart issues for an STP week. The planner's
' STP Attune XML is checked as the app's berthing chart checks it by default (Next-day workings: Attune's notes,
' checked against the berths; rstools/berthing/nextday.py work_out in 'attune' mode and engine._mark_next; keep
' the two the same): each location's week is played through and every unit Attune's next-day notes send on is
' looked for where it berthed. A working is flagged when its unit berthed on another road, is of another unit
' type, or is not there at all, and when Attune's notes name a diagram the XML does not have. Saves a new copy of
' the LTP berthing chart with a Chart Checks sheet listing them, and each berth they are on filled light orange
' with a note (where the Data sheet's berth list places it).
' Left out (the app needs the track model and the places of timing points for these): which end of a road a
' unit is at (the app's 'Not at the London end...' and 'order' flags).

Private Const CI_WEEK As Long = 604800
Private Const CI_DAY As Long = 86400
Private Const CI_FLAG_FILL As String = "FCE4D6"      ' chart.FLAG_FILL, light orange

' a diagram: Array(key, fleet, days "1010101", plan rank, days valid, notes(), moves(), moves kept, first date,
' last date)
Private Const DG_KEY As Long = 0, DG_FLEET As Long = 1, DG_DAYS As Long = 2, DG_RANK As Long = 3
Private Const DG_VALID As Long = 4, DG_NOTES As Long = 5, DG_MOVES As Long = 6, DG_NMOVES As Long = 7
Private Const DG_START As Long = 8, DG_END As Long = 9
' a move: Array(train, trainKey, origin, dest, dep, arr, coupled())
Private Const MV_TRAIN As Long = 0, MV_TKEY As Long = 1, MV_FROM As Long = 2, MV_TO As Long = 3
Private Const MV_DEP As Long = 4, MV_ARR As Long = 5, MV_COUPLED As Long = 6
' an event: Array(when, arriving, loc, road, train, units() of Array(key, fleet), day)
Private Const EV_WHEN As Long = 0, EV_ARR As Long = 1, EV_LOC As Long = 2, EV_ROAD As Long = 3
Private Const EV_TRAIN As Long = 4, EV_UNITS As Long = 5, EV_DAY As Long = 6
' a unit in a yard: Array(day, key, fleet, road, week)
Private Const UN_DAY As Long = 0, UN_KEY As Long = 1, UN_FLEET As Long = 2, UN_ROAD As Long = 3, UN_WEEK As Long = 4
' a link (a unit's night): Array(day, key, fleet, loc, road, arrived, train in, next day, next key, attune, flags)
Private Const LK_DAY As Long = 0, LK_KEY As Long = 1, LK_FLEET As Long = 2, LK_LOC As Long = 3, LK_ROAD As Long = 4
Private Const LK_ARRIVED As Long = 5, LK_TIN As Long = 6, LK_NDAY As Long = 7, LK_NKEY As Long = 8
Private Const LK_ATTUNE As Long = 9, LK_FLAGS As Long = 10, LK_POS As Long = 11, LK_TOUT As Long = 12

Private ciDiags() As Variant
Private ciNDiags As Long
Private ciTrains As Long            ' (maps, below) trainKey -> calls() of Array(loc, plat)
Private ciNames As Long             ' TIPLOC -> name
Private ciBest As Long              ' "day|key" -> diagram index, in the app's order
Private ciDays(6) As Boolean        ' weekdays the XML has diagrams for
Private ciLinks As Long             ' "day|key" -> link
Private ciRanges As Long            ' "day|key|train" -> the dates it works it, 'start|end' joined by ';'
Private ciTwice As Long             ' "day|key" -> the stays Attune's notes send there
Private ciFlags As Collection       ' workings nothing could be found for
Private ciRows As Collection        ' the findings: Array(loc, road, day, key, fleet, train in, words)
Private ciSummary As String
Private ciMarks As String           ' the berths marked: sheet and label, a line each
Private ciLines As String           ' the findings' words, each after a line break (kept as text: LibreOffice
                                    ' empties the module's Collections when another workbook opens)
Private ciError As String
Private ciLocked As String           ' tabs of the chart protected with a password, so not marked (', ' between)

' Maps (key -> value, in the order keys were first put), the module's own. Not Scripting.Dictionary: in LibreOffice,
' where packaging/macro_check_fn4.py runs the macros, one can add a key and read it back but not change its value
' (Missing.bas uses one that way). A Collection finds each key's slot (keys are matched without regard to case, as
' Excel's are); the slots of a map are linked in order.
Private ciIdx() As Variant
Private ciHead() As Long, ciTail() As Long, ciCnt() As Long
Private ciKey() As String, ciVal() As Variant, ciNxt() As Long
Private ciNMaps As Long, ciNSlots As Long

Public Sub CheckChart()
    ' The front sheet's button: the LTP berthing chart and the STP XML named on it, checked; a new copy saved.
    Dim chart As String, xmlPath As String, said As String
    If Busy("Check the berthing chart") Then Exit Sub
    On Error GoTo Stopped
    chart = ChosenFile(10, "your LTP berthing chart and your STP XML", "Check the berthing chart")
    If chart = "" Then Exit Sub
    xmlPath = ChosenFile(9, "your LTP berthing chart and your STP XML", "Check the berthing chart")
    If xmlPath = "" Then Exit Sub
    Ready "Check the berthing chart"
    said = ChartIssuesFor(chart, xmlPath, "")
    RunDone "Check the berthing chart"
    Tell said, "Check the berthing chart"
    Exit Sub
Stopped:                                             ' (never left with Excel's calculation off)
    Halted "Check the berthing chart", Err.Description
End Sub

Public Function ChartIssuesFor(chartPath As String, xmlPath As String, outPath As String) As String
    ' Check the STP XML's next-day workings and save a copy of the chart with them (`outPath` blank: beside the
    ' chart, '... (chart checks).xlsx'). Returns the summary and where it was saved, or what went wrong.
    Dim wb As Workbook, saved As String, rows As Variant
    On Error GoTo Failed
    ciSummary = ""
    ciLines = ""
    ciMarks = ""
    ciLocked = ""
    Set ciRows = New Collection
    ChartIssuesFor = OpenAlready(chartPath)
    If ChartIssuesFor <> "" Then Exit Function
    Progress "reading the XML"
    If Not CiReadXml(xmlPath) Then
        ChartIssuesFor = ciError
        XmlForget
        Exit Function
    End If
    XmlForget                                        ' (all that is needed is read: the XML's memory given back)
    Progress "checking the next-day workings"
    CiBuildRanges
    CiChoose
    CiWorkOut
    CiFindings
    rows = CiRowList()                                ' (before the chart opens: see ciLines)
    CiForget
    Application.ScreenUpdating = False
    Progress "marking the chart"
    Set wb = OpenInput(chartPath, True)              ' (its own macros off)
    CiMarkBerths wb, rows
    CiWriteList wb, rows
    saved = outPath
    If saved = "" Then saved = NewPath(chartPath, "chart checks")
    SaveNew wb, saved                                ' (a new file, never over one: the planner's chart is read-only)
    Application.ScreenUpdating = True
    ChartIssuesFor = ciSummary
    If ciLocked <> "" Then ChartIssuesFor = ChartIssuesFor & vbLf & _
        LockedSaid("The chart's", ciLocked, "marked")
    ChartIssuesFor = ChartIssuesFor & vbLf & "Saved: " & saved
    Exit Function
Failed:
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    ChartIssuesFor = CouldNot("The berthing chart could not be checked", Err.Description)
    XmlForget
    CiForget
    CloseQuietly wb
End Function

Public Sub CiForget()
    ' The diagrams, trains and maps let go of, once a run has what it needs of them.
    CiResetMaps
    ciNDiags = 0
    ReDim ciDiags(0 To 0)
End Sub

Public Function ChartIssuesLastFindings() As String
    ' The last check's summary line, then each finding as the app's Notes list it, a line each: for
    ' packaging/macro_check_fn4.py, which compares them with the app's.
    ChartIssuesLastFindings = ciSummary & ciLines
End Function

Public Function ChartIssuesLastMarks() As String
    ' The berths the last check marked on the chart, each its sheet and label (tab between), a line each.
    ChartIssuesLastMarks = ciMarks
End Function

' ------------------------------------------------------------------------------------------------ maps
Private Sub CiResetMaps()
    ciNMaps = 0
    ciNSlots = 0
    ReDim ciIdx(0 To 15)
    ReDim ciHead(0 To 15)
    ReDim ciTail(0 To 15)
    ReDim ciCnt(0 To 15)
    ReDim ciKey(0 To 1023)
    ReDim ciVal(0 To 1023)
    ReDim ciNxt(0 To 1023)
End Sub

Private Function CiNewMap() As Long
    ' A new, empty map; its number.
    ciNMaps = ciNMaps + 1
    If ciNMaps > UBound(ciIdx) Then
        ReDim Preserve ciIdx(0 To 2 * ciNMaps)
        ReDim Preserve ciHead(0 To 2 * ciNMaps)
        ReDim Preserve ciTail(0 To 2 * ciNMaps)
        ReDim Preserve ciCnt(0 To 2 * ciNMaps)
    End If
    Set ciIdx(ciNMaps) = New Collection
    ciHead(ciNMaps) = 0
    ciTail(ciNMaps) = 0
    ciCnt(ciNMaps) = 0
    CiNewMap = ciNMaps
End Function

Private Sub CiClear(ByVal m As Long)
    Set ciIdx(m) = New Collection
    ciHead(m) = 0
    ciTail(m) = 0
    ciCnt(m) = 0
End Sub

Private Function CiSlot(ByVal m As Long, ByVal k As String) As Long
    ' The slot of key `k` in map `m`; 0 when it has none.
    Dim v As Variant
    CiSlot = 0
    On Error GoTo Nope
    v = ciIdx(m).Item("k" & k)
    CiSlot = CLng(v)
    Exit Function
Nope:
    CiSlot = 0
End Function

Private Function CiHas(ByVal m As Long, ByVal k As String) As Boolean
    CiHas = CiSlot(m, k) > 0
End Function

Private Function CiGet(ByVal m As Long, ByVal k As String, Optional ByVal fallback As Variant = "") As Variant
    Dim sl As Long
    sl = CiSlot(m, k)
    If sl > 0 Then CiGet = ciVal(sl) Else CiGet = fallback
End Function

Private Sub CiPut(ByVal m As Long, ByVal k As String, ByVal v As Variant)
    ' Key `k` of map `m` set to `v` (a new key goes last; a key already there keeps its place).
    Dim sl As Long
    sl = CiSlot(m, k)
    If sl = 0 Then
        ciNSlots = ciNSlots + 1
        If ciNSlots > UBound(ciKey) Then
            ReDim Preserve ciKey(0 To 2 * ciNSlots)
            ReDim Preserve ciVal(0 To 2 * ciNSlots)
            ReDim Preserve ciNxt(0 To 2 * ciNSlots)
        End If
        sl = ciNSlots
        ciKey(sl) = k
        ciNxt(sl) = 0
        ciIdx(m).Add sl, "k" & k
        If ciTail(m) > 0 Then ciNxt(ciTail(m)) = sl Else ciHead(m) = sl
        ciTail(m) = sl
        ciCnt(m) = ciCnt(m) + 1
    End If
    ciVal(sl) = v
End Sub

Private Sub CiAppend(ByVal m As Long, ByVal k As String, ByVal item As Variant)
    ' `item` added at the end of the list kept under key `k` (a Variant array).
    Dim a As Variant, n As Long
    If CiHas(m, k) Then
        a = CiGet(m, k)
        n = UBound(a) + 1
        ReDim Preserve a(0 To n)
    Else
        ReDim a(0 To 0)
        n = 0
    End If
    a(n) = item
    CiPut m, k, a
End Sub

Private Function CiCount(ByVal m As Long) As Long
    CiCount = ciCnt(m)
End Function

Private Function CiKeys(ByVal m As Long) As Variant
    ' The map's keys, in order (an empty array for none).
    Dim out() As String, sl As Long, i As Long
    If ciCnt(m) = 0 Then
        CiKeys = Array()
        Exit Function
    End If
    ReDim out(0 To ciCnt(m) - 1)
    sl = ciHead(m)
    Do While sl > 0
        out(i) = ciKey(sl)
        i = i + 1
        sl = ciNxt(sl)
    Loop
    CiKeys = out
End Function

' ------------------------------------------------------------------------------------------------ the XML
Private Function CiReadXml(ByVal path As String) As Boolean
    ' The trains' platforms, the locations' names and every unit diagram (rstools/berthing/xmlread.py).
    ' Elements are found by their names without a namespace (local-name()), as the app and XmlRead find them.
    Dim d As Object, n As Object, ends As Long, i As Long, done As Long, some As Boolean
    ciError = ""
    ciNDiags = 0
    ReDim ciDiags(0 To 0)
    CiResetMaps
    ciTrains = CiNewMap()
    ciNames = CiNewMap()
    Set d = XmlShared(path, ciError)
    If d Is Nothing Then Exit Function
    If d.documentElement Is Nothing Then
        ciError = NotAttune(path)
        Exit Function
    End If
    If d.documentElement.baseName <> "diagramExchange" Then
        ciError = NotAttune(path)
        Exit Function
    End If
    For Each n In d.selectNodes("//*[local-name()='location']")
        If Trim$(Attr(n, "tiploc")) <> "" Then
            CiPut ciNames, Trim$(Attr(n, "tiploc")), CiParted(CiFirstOf(Attr(n, "longDesc"), _
                                                                 Attr(n, "shortDesc"), Trim$(Attr(n, "tiploc"))))
        End If
    Next n
    For Each n In d.selectNodes("//*[local-name()='unitDiagram']")
        done = done + 1
        Tick done, 0
        CiReadDiagram n
    Next n
    ' the platforms of the trains the diagrams start and end with: no others are looked up (CiEvents)
    ends = CiNewMap()
    For i = 0 To ciNDiags - 1
        If ciDiags(i)(DG_NMOVES) > 0 Then
            CiPut ends, CStr(ciDiags(i)(DG_MOVES)(0)(MV_TKEY)), True
            CiPut ends, CStr(ciDiags(i)(DG_MOVES)(ciDiags(i)(DG_NMOVES) - 1)(MV_TKEY)), True
        End If
    Next i
    For Each n In d.selectNodes("//*[local-name()='trainList']/*[local-name()='train']")
        done = done + 1
        Tick done, 0
        CiReadTrain n, ends, some
    Next n
    If ciNDiags = 0 Then
        ciError = NoDiagrams(path)
        Exit Function
    End If
    If Not some Then
        ciError = NoTrains(path)
        Exit Function
    End If
    CiReadXml = True
End Function

Private Function CiFirstOf(ByVal a As String, ByVal b As String, ByVal c As String) As String
    If a <> "" Then
        CiFirstOf = a
    ElseIf b <> "" Then
        CiFirstOf = b
    Else
        CiFirstOf = c
    End If
End Function

Private Sub CiReadTrain(ByVal n As Object, ByVal ends As Long, some As Boolean)
    ' A train's calls, each its place and platform (stationbook._calls): the platform it leaves from, or arrives
    ' at for the last call. Kept only for a train in `ends`; `some` says there was a train at all.
    Dim legs As Object, i As Long, calls() As Variant, k As String, plat As String
    k = Attr(n, "trainKey")
    Set legs = n.selectNodes("*[local-name()='leg']")
    If k = "" Or legs.Length = 0 Then Exit Sub
    some = True
    If Not CiHas(ends, k) Then Exit Sub
    ReDim calls(0 To legs.Length)
    For i = 0 To legs.Length - 1
        plat = Attr(legs.Item(i), "depPlat")
        If plat = "" And i > 0 Then plat = Attr(legs.Item(i - 1), "arrPlat")
        calls(i) = Array(Attr(legs.Item(i), "origin"), plat)
    Next i
    calls(legs.Length) = Array(Attr(legs.Item(legs.Length - 1), "dest"), _
                               Attr(legs.Item(legs.Length - 1), "arrPlat"))
    CiPut ciTrains, k, calls
End Sub

Private Function CiInCoupled(ByVal n As Object) As Boolean
    ' Whether a node is inside a <coupled> block (another unit's) of its diagram.
    Dim p As Object
    Set p = n.parentNode
    Do While Not p Is Nothing
        If p.nodeType <> 1 Then Exit Do
        If p.baseName = "coupled" Then
            CiInCoupled = True
            Exit Function
        End If
        If p.baseName = "unitDiagram" Then Exit Function
        Set p = p.parentNode
    Loop
End Function

Private Function CiSecs(ByVal text As String) As Variant
    ' clock.xml_secs (XmlSecs), with Null when blank or not a time.
    Dim t As Long
    CiSecs = Null
    t = XmlSecs(text)
    If t >= 0 Then CiSecs = t
End Function

Private Function CiAllDigits(ByVal s As String) As Boolean
    Dim i As Long
    s = Trim$(s)
    If s = "" Then Exit Function
    For i = 1 To Len(s)
        If Mid$(s, i, 1) < "0" Or Mid$(s, i, 1) > "9" Then Exit Function
    Next i
    CiAllDigits = True
End Function

Private Function CiRollOn(ByVal sec As Long, ByVal last As Variant) As Long
    ' clock.roll_on: moved on whole days until no more than six hours before the time before it.
    Dim lim As Long
    If IsNull(last) Then
        CiRollOn = sec
        Exit Function
    End If
    lim = CLng(last) - 6 * 3600
    If sec >= lim Then
        CiRollOn = sec
    Else
        CiRollOn = sec + ((lim - sec + CI_DAY - 1) \ CI_DAY) * CI_DAY
    End If
End Function

Private Sub CiReadDiagram(ByVal n As Object)
    ' One <unitDiagram> (attune_xml.UnitDiagramParser and xmlread.from_records): its depot, unit type, days,
    ' moves with both times continued past midnight, and the notes where it ends.
    Dim depot As String, fleet As String, days As String, x As Object, c As Object, moves() As Variant
    Dim notes() As Variant, nNotes As Long, nm As Long, dep As Variant, arr As Variant, last As Variant
    Dim train As String, tkey As String, cps As Variant
    Dim valid As Long, key As String, carried As Long, v As Long
    For Each x In n.selectNodes(".//*[local-name()='depot']")
        If Not CiInCoupled(x) Then
            depot = Trim$(Attr(x, "id"))
            Exit For
        End If
    Next x
    Set x = n.selectSingleNode(".//*[local-name()='res']")
    If Not x Is Nothing Then fleet = Trim$(Attr(x, "id"))
    days = MaskDays(Attr(n, "daysrun"))
    key = DiagramKey(depot, Trim$(Attr(n, "id")))
    If key = "" Or days = "0000000" Then Exit Sub
    ReDim notes(0 To 0)
    For Each x In n.selectNodes(".//*[local-name()='diagStatic']//*[local-name()='text']")
        If Not CiInCoupled(x) And Trim$(x.Text) <> "" Then
            ReDim Preserve notes(0 To nNotes)
            notes(nNotes) = Trim$(x.Text)
            nNotes = nNotes + 1
        End If
    Next x
    ReDim moves(0 To 0)
    last = Null
    carried = 0                                          ' (the days added so far: clock.unroll carries them on)
    For Each x In n.selectNodes(".//*[local-name()='journey']")
        dep = CiSecs(Attr(x, "dep"))
        arr = CiSecs(Attr(x, "arr"))
        If Not IsNull(dep) And Not IsNull(arr) Then
            train = ""
            tkey = ""
            For Each c In x.selectNodes(".//*[local-name()='activity']")
                If Attr(c, "trainid") <> "" Then
                    train = Attr(c, "trainid")
                    tkey = Attr(c, "trainKey")
                End If
            Next c
            cps = CiCoupled(x)
            v = CLng(dep) + carried
            dep = CiRollOn(v, last)
            carried = carried + CLng(dep) - v
            last = dep
            v = CLng(arr) + carried
            arr = CiRollOn(v, last)
            carried = carried + CLng(arr) - v
            last = arr
            ReDim Preserve moves(0 To nm)
            moves(nm) = Array(train, tkey, Attr(x, "origin"), Attr(x, "dest"), CLng(dep), CLng(arr), cps)
            nm = nm + 1
        End If
    Next x
    valid = ValidDays(Attr(n, "startdate"), Attr(n, "enddate"))
    If ciNDiags > UBound(ciDiags) Then
        ReDim Preserve ciDiags(0 To 2 * ciNDiags)
    End If
    If nNotes = 0 Then
        ciDiags(ciNDiags) = Array(key, fleet, days, PlanRank(Attr(n, "type")), valid, Array(), moves, nm, _
                                  Left$(Trim$(Attr(n, "startdate")), 10), Left$(Trim$(Attr(n, "enddate")), 10))
    Else
        ciDiags(ciNDiags) = Array(key, fleet, days, PlanRank(Attr(n, "type")), valid, notes, moves, nm, _
                                  Left$(Trim$(Attr(n, "startdate")), 10), Left$(Trim$(Attr(n, "enddate")), 10))
    End If
    ciNDiags = ciNDiags + 1
End Sub

Private Function CiPosition(ByVal t As String) As Long
    ' A <coupled> block's position (attune_xml._position): 0 when missing, not a whole number or damaged (too long
    ' for a number: no overflow).
    If IsWhole(t) And Len(Trim$(t)) <= 9 Then CiPosition = CLng(Trim$(t))
End Function

Private Function CiCoupled(ByVal x As Object) As Variant
    ' A journey's coupled units, each its diagram key, in position order, then by key (sorted((position, key)) in
    ' attune_xml.UnitDiagramParser, as Missing.bas sorts them). Built
    ' fresh each call: in LibreOffice an array kept in another and then changed changes the kept one too.
    Dim c As Object, y As Object, cps() As Variant, pos() As Long, np As Long, i As Long, j As Long
    Dim t As Long, v As Variant
    Dim cDepot As String, cNum As String
    For Each c In x.selectNodes("*[local-name()='coupled']")
        cDepot = ""
        cNum = ""
        Set y = c.selectSingleNode(".//*[local-name()='depot']")
        If Not y Is Nothing Then cDepot = Trim$(Attr(y, "id"))
        Set y = c.selectSingleNode(".//*[local-name()='diagram']")
        If Not y Is Nothing Then cNum = Trim$(Attr(y, "id"))
        ReDim Preserve cps(0 To np)
        ReDim Preserve pos(0 To np)
        cps(np) = DiagramKey(cDepot, cNum)
        pos(np) = CiPosition(Attr(c, "position"))
        np = np + 1
    Next c
    If np = 0 Then
        CiCoupled = Array()
        Exit Function
    End If
    For i = 1 To np - 1
        For j = i To 1 Step -1
            If pos(j) < pos(j - 1) Or (pos(j) = pos(j - 1) And _
               StrComp(CStr(cps(j)), CStr(cps(j - 1)), vbBinaryCompare) < 0) Then
                t = pos(j): pos(j) = pos(j - 1): pos(j - 1) = t
                v = cps(j): cps(j) = cps(j - 1): cps(j - 1) = v
            Else
                Exit For
            End If
        Next j
    Next i
    CiCoupled = cps
End Function

' ------------------------------------------------------------------------------------------------ the week
Private Sub CiChoose()
    ' Each weekday's diagram for each number (statspack.model.on_day): the stronger plan, then the one valid
    ' longer, else the first.
    Dim day As Long, i As Long, here As Long, k As Variant, old As Long, dk As String
    ciBest = CiNewMap()
    For day = 0 To 6
        ciDays(day) = False
        here = CiNewMap()
        For i = 0 To ciNDiags - 1
            If Mid$(ciDiags(i)(DG_DAYS), day + 1, 1) = "1" Then
                dk = ciDiags(i)(DG_KEY)
                If Not CiHas(here, dk) Then
                    CiPut here, dk, i
                Else
                    old = CiGet(here, dk)
                    If ciDiags(i)(DG_RANK) > ciDiags(old)(DG_RANK) Or (ciDiags(i)(DG_RANK) = ciDiags(old)(DG_RANK) _
                       And ciDiags(i)(DG_VALID) > ciDiags(old)(DG_VALID)) Then CiPut here, dk, i
                End If
            End If
        Next i
        For Each k In CiKeys(here)
            CiPut ciBest, day & "|" & k, CiGet(here, CStr(k))
            ciDays(day) = True
        Next k
    Next day
End Sub

Private Function CiDayOf(ByVal k As String) As Long
    CiDayOf = CLng(Left$(k, InStr(k, "|") - 1))
End Function

Private Function CiDiagOf(ByVal k As String) As String
    CiDiagOf = Mid$(k, InStr(k, "|") + 1)
End Function

Private Function CiPlatform(ByVal tkey As String, ByVal loc As String, ByVal arriving As Boolean) As String
    ' xmlread.platform: the platform of the train's last call at `loc` when arriving, its first when leaving.
    Dim calls As Variant, i As Long
    If Not CiHas(ciTrains, tkey) Then Exit Function
    calls = CiGet(ciTrains, tkey)
    If arriving Then
        For i = UBound(calls) To 0 Step -1
            If calls(i)(0) = loc Then
                CiPlatform = calls(i)(1)
                Exit Function
            End If
        Next i
    Else
        For i = 0 To UBound(calls)
            If calls(i)(0) = loc Then
                CiPlatform = calls(i)(1)
                Exit Function
            End If
        Next i
    End If
End Function

Private Function CiRoadOf(ByVal plat As String) As String
    ' nextday.road_of: '7F' (the front of platform 7) is platform 7.
    Dim t As String, i As Long, ch As String, prev As String
    For i = 1 To Len(plat)                            ' (runs of spaces as one, none at the ends)
        ch = Mid$(plat, i, 1)
        If IsSpace(ch) Then ch = " "
        If Not (ch = " " And (prev = " " Or t = "")) Then t = t & ch
        prev = ch
    Next i
    t = UCase$(Trim$(t))
    If Len(t) > 1 Then                                ' (VBA's And does not stop at the first False)
        If Right$(t, 1) = "F" And Mid$(t, Len(t) - 1, 1) >= "0" And Mid$(t, Len(t) - 1, 1) <= "9" Then
            t = Left$(t, Len(t) - 1)
        End If
    End If
    CiRoadOf = t
End Function

Private Function CiNote(ByVal text As String, ByRef diag As String, ByRef code As String) As Boolean
    ' stays._NOTE: 'BI8 05+03TO (R)' -> the next diagram ('BI8') and its days code ('TO').
    Dim i As Long, n As Long, letters As String, digits As String, ch As String
    i = 1
    n = Len(text)
    Do While i <= n
        If Not IsSpace(Mid$(text, i, 1)) Then Exit Do
        i = i + 1
    Loop
    Do While i <= n And Len(letters) < 4
        ch = Mid$(text, i, 1)
        If Asc(ch) < 65 Or Asc(ch) > 90 Then Exit Do
        letters = letters & ch
        i = i + 1
    Loop
    If letters = "" Then Exit Function
    Do While i <= n
        If Not IsSpace(Mid$(text, i, 1)) Then Exit Do
        i = i + 1
    Loop
    Do While i <= n
        ch = Mid$(text, i, 1)
        If ch < "0" Or ch > "9" Then Exit Do
        digits = digits & ch
        i = i + 1
    Loop
    If digits = "" Then Exit Function
    If i <= n Then
        ch = Mid$(text, i, 1)
        If Asc(ch) >= 65 And Asc(ch) <= 90 Then
            digits = digits & ch
            i = i + 1
        End If
    End If
    If i > n Then Exit Function
    If Not IsSpace(Mid$(text, i, 1)) Then Exit Function
    Do While i <= n
        If Not IsSpace(Mid$(text, i, 1)) Then Exit Do
        i = i + 1
    Loop
    ' (\d{1,2})[:+.](\d{2})
    If i > n Then Exit Function
    If Mid$(text, i, 1) < "0" Or Mid$(text, i, 1) > "9" Then Exit Function
    i = i + 1
    If i <= n Then
        If Mid$(text, i, 1) >= "0" And Mid$(text, i, 1) <= "9" Then i = i + 1
    End If
    If i > n Then Exit Function
    If InStr(":+.", Mid$(text, i, 1)) = 0 Then Exit Function
    i = i + 1
    If i + 1 > n Then Exit Function
    If Not (Mid$(text, i, 1) >= "0" And Mid$(text, i, 1) <= "9" And Mid$(text, i + 1, 1) >= "0" And _
            Mid$(text, i + 1, 1) <= "9") Then Exit Function
    i = i + 2
    Do While i <= n
        If Not IsSpace(Mid$(text, i, 1)) Then Exit Do
        i = i + 1
    Loop
    code = ""
    Do While i <= n
        ch = Mid$(text, i, 1)
        If Not ((ch >= "A" And ch <= "Z") Or (ch >= "a" And ch <= "z")) Then Exit Do
        code = code & ch
        i = i + 1
    Loop
    diag = letters & digits
    CiNote = True
End Function

Private Function CiFirstNote(ByVal notes As Variant, ByVal at As Long, ByRef diag As String, _
                             ByRef code As String, Optional ByVal loc As String = "") As Boolean
    ' stays.next_note: of the notes naming a next-day diagram (one per day code, e.g. MSX and SO, each on a line
    ' of its own or not), the one whose day comes soonest after day at; of two for one day, one whose diagram
    ' starts at loc (where the unit berths) first, then one whose day code names it before one with none; and
    ' (18 Dec 2026) one whose diagram runs on its day before one whose does not.
    Dim i As Long, j As Long, parts As Variant, d As String, c As String, gap As Long, rank As Long, best As Long
    Dim nk As String, nd As Long
    best = 9999
    For i = 0 To UBound(notes)
        parts = Split(Replace(CStr(notes(i)), vbCr, ""), vbLf)
        For j = 0 To UBound(parts)
            If CiNote(CStr(parts(j)), d, c) Then
                gap = (NextDayOf(at, c) - at + 7) Mod 7
                If gap = 0 Then gap = 7
                rank = gap * 4
                If c = "" Then rank = rank + 1
                nk = NextDayOf(at, c) & "|" & d
                If Not CiHas(ciBest, nk) Then
                    rank = rank + 100
                ElseIf loc <> "" Then
                    nd = CLng(CiGet(ciBest, nk))
                    If ciDiags(nd)(DG_NMOVES) > 0 Then
                        If ciDiags(nd)(DG_MOVES)(0)(MV_FROM) <> loc Then rank = rank + 2
                    End If
                End If
                If rank < best Then
                    best = rank
                    diag = d
                    code = c
                    CiFirstNote = True
                End If
            End If
        Next j
    Next i
End Function

Private Function CiAttuneNext(ByVal k As String) As String
    ' nextday.attune_next: the "day|key" Attune's notes send a unit to (through diagrams it only stands in), or "".
    Dim at As Long, notes As Variant, hop As Long, diag As String, code As String, nday As Long, nk As String
    at = CiDayOf(k)
    notes = ciDiags(CiGet(ciBest, CStr(k)))(DG_NOTES)
    For hop = 1 To 7
        If Not CiFirstNote(notes, at, diag, code, CiEndsAt(CStr(k))) Then Exit Function
        nday = NextDayOf(at, code)
        nk = nday & "|" & diag
        If Not CiHas(ciBest, nk) Then Exit Function
        If ciDiags(CiGet(ciBest, nk))(DG_NMOVES) > 0 Then
            CiAttuneNext = nk
            Exit Function
        End If
        at = nday
        notes = ciDiags(CiGet(ciBest, nk))(DG_NOTES)
    Next hop
End Function

Private Function CiEndsAt(ByVal k As String) As String
    ' Where diagram "day|key" ends (its last move's place), "" with no moves: next_note's here.
    Dim i As Long, n As Long
    i = CLng(CiGet(ciBest, k))
    n = ciDiags(i)(DG_NMOVES)
    If n > 0 Then CiEndsAt = ciDiags(i)(DG_MOVES)(n - 1)(MV_TO)
End Function

Private Function CiAttuneMissing(ByVal k As String) As String
    ' nextday.attune_missing: the diagram Attune's notes name next when the XML has its day but not it.
    Dim diag As String, code As String, nday As Long, nk As String
    If Not CiFirstNote(ciDiags(CiGet(ciBest, CStr(k)))(DG_NOTES), CiDayOf(k), diag, code, CiEndsAt(CStr(k))) Then _
        Exit Function
    nday = NextDayOf(CiDayOf(k), code)
    nk = nday & "|" & diag
    If ciDays(nday) And Not CiHas(ciBest, nk) Then CiAttuneMissing = nk
End Function

Private Function CiLabel(ByVal k As String) As String
    ' nextday._label: 'BI8 (Tue)'.
    CiLabel = CiDiagOf(k) & " (" & Left$(DayName(CiDayOf(k)), 3) & ")"
End Function

Private Function CiRoadWords(ByVal road As String, ByVal loc As String) As String
    ' nextday.road_words: a plain number is a platform, but a road at a place named as a siding, yard or depot.
    If road = "" Then
        CiRoadWords = "an unnamed road"
    ElseIf CiAllDigits(road) And Not CiNotStation(CiName(loc)) Then
        CiRoadWords = "platform " & road
    Else
        CiRoadWords = "road " & road
    End If
End Function

Private Function CiNotStation(ByVal name As String) As Boolean
    ' nextday.not_a_station: a word of NOT_A_STATION in the name, its full stops out, single letters joined up.
    Dim w As Variant, t As String, run As String, words As String
    words = " "
    For Each w In Split(Replace(LCase$(name), ".", "") & " ", " ")
        t = CStr(w)
        Do While Len(t) > 0 And InStr("(),-", Left$(t, 1)) > 0
            t = Mid$(t, 2)
        Loop
        Do While Len(t) > 0 And InStr("(),-", Right$(t, 1)) > 0
            t = Left$(t, Len(t) - 1)
        Loop
        If Len(t) = 1 Then
            run = run & t
        ElseIf CStr(w) <> "" Or Len(run) > 0 Then
            If Len(run) > 0 Then words = words & run & " ": run = ""
            If Len(t) > 1 Then words = words & t & " "
        End If
    Next w
    If Len(run) > 0 Then words = words & run & " "
    For Each w In Split("sdg sdgs siding sidings sidin sid yard depot shed chs t&rsmd tmd emud cs csd carriage", " ")
        If InStr(words, " " & CStr(w) & " ") > 0 Then CiNotStation = True: Exit Function
    Next w
End Function

Private Function CiParted(ByVal s As String) As String
    ' xmlread.RUN_TOGETHER: a space where Attune ran two words together ('Three BridgesTilgate Sdgs'): three
    ' small letters, then a capital and a small letter.
    Dim i As Long, out As String
    For i = 1 To Len(s)
        If i >= 4 And i < Len(s) Then
            If CiAsciiLower(Mid$(s, i - 3, 1)) And CiAsciiLower(Mid$(s, i - 2, 1)) And _
               CiAsciiLower(Mid$(s, i - 1, 1)) And CiAsciiUpper(Mid$(s, i, 1)) And _
               CiAsciiLower(Mid$(s, i + 1, 1)) Then out = out & " "
        End If
        out = out & Mid$(s, i, 1)
    Next i
    CiParted = out
End Function

Private Function CiAsciiLower(ByVal c As String) As Boolean
    CiAsciiLower = AscW(c) >= 97 And AscW(c) <= 122
End Function

Private Function CiAsciiUpper(ByVal c As String) As Boolean
    CiAsciiUpper = AscW(c) >= 65 And AscW(c) <= 90
End Function

Private Function CiEvents() As Variant
    ' nextday.events: every diagram's last arrival and first departure, as the trains that make them.
    Dim groups As Long, info As Long, k As Variant, di As Long, m As Variant, side As Long, g As String
    Dim p As Long, units As Variant, out() As Variant, n As Long, loc As String, it As Variant, i As Long
    Dim j As Long, tmp As Variant, day As Long, when As Long, tk As String
    groups = CiNewMap()
    info = CiNewMap()
    For side = 1 To 2                                 ' (arrivals first, then departures, as the app lists them)
        For Each k In CiKeys(ciBest)
            di = CLng(CiGet(ciBest, CStr(k)))
            If ciDiags(di)(DG_NMOVES) > 0 And UCase$(ciDiags(di)(DG_FLEET)) <> "MAINT" Then
                day = CiDayOf(CStr(k))
                If side = 1 Then
                    m = ciDiags(di)(DG_MOVES)(ciDiags(di)(DG_NMOVES) - 1)
                    loc = m(MV_TO)
                Else
                    m = ciDiags(di)(DG_MOVES)(0)
                    loc = m(MV_FROM)
                End If
                tk = m(MV_TKEY)
                If tk = "" Then tk = m(MV_TRAIN)
                g = side & "|" & day & "|" & tk & "|" & loc
                p = CiPosIn(m(MV_COUPLED), CStr(ciDiags(di)(DG_KEY)), day, CStr(m(MV_TRAIN)))
                CiAppend groups, g, Array(p, ciDiags(di)(DG_KEY), ciDiags(di)(DG_FLEET))
                If side = 1 Then when = m(MV_ARR) Else when = m(MV_DEP)
                CiPut info, g, Array(when, Array(m(MV_TRAIN), m(MV_TKEY)), day, loc)
            End If
        Next k
    Next side
    ReDim out(0 To CiCount(groups))
    n = 0
    For Each k In CiKeys(groups)
        it = CiGet(info, CStr(k))
        units = CiGet(groups, CStr(k))
        For i = 1 To UBound(units)                    ' (sorted by place on the train, then diagram)
            For j = i To 1 Step -1
                If units(j)(0) < units(j - 1)(0) Or (units(j)(0) = units(j - 1)(0) And _
                   StrComp(units(j)(1), units(j - 1)(1), vbBinaryCompare) < 0) Then
                    tmp = units(j): units(j) = units(j - 1): units(j - 1) = tmp
                Else
                    Exit For
                End If
            Next j
        Next i
        For i = 0 To UBound(units)
            units(i) = Array(units(i)(1), units(i)(2))
        Next i
        out(n) = Array(it(2) * CI_DAY + it(0), Left$(k, 1) = "1", it(3), _
                       CiRoadOf(CiPlatform(CStr(it(1)(MV_TKEY)), CStr(it(3)), Left$(k, 1) = "1")), _
                       it(1)(MV_TRAIN), units, it(2))
        n = n + 1
    Next k
    If n = 0 Then
        CiEvents = Array()
    Else
        ReDim Preserve out(0 To n - 1)
        CiEvents = out
    End If
End Function

Private Function CiPlace(ByVal roads As Long, ByVal road As String, ByVal idx As Long) As Long
    ' _Yard.position for a road played from its London end (no ends known): 1 for the unit nearest that end.
    Dim lst As Variant, x As Long
    lst = CiGet(roads, road, Array())
    For x = 0 To UBound(lst)
        If lst(x) = idx Then
            CiPlace = x + 1
            Exit Function
        End If
    Next x
End Function

Private Sub CiBuildRanges()
    ' coupling.day_ranges: the dates each diagram works each train on each weekday, from every version.
    Dim i As Long, day As Long, j As Long, dk As String, days As String, r As String, k As String, seen As String, t As String
    ciRanges = CiNewMap()
    For i = 0 To ciNDiags - 1
        Tick i, ciNDiags
        r = ciDiags(i)(DG_START) & "|" & ciDiags(i)(DG_END)
        dk = ciDiags(i)(DG_KEY)
        days = ciDiags(i)(DG_DAYS)
        For day = 0 To 6
            If Mid$(days, day + 1, 1) = "1" Then
                seen = vbTab
                For j = 0 To ciDiags(i)(DG_NMOVES) - 1
                    t = ciDiags(i)(DG_MOVES)(j)(MV_TRAIN)
                    If InStr(seen, vbTab & t & vbTab) = 0 Then
                        seen = seen & t & vbTab
                        k = day & "|" & dk & "|" & t
                        If Not CiHas(ciRanges, k) Then
                            CiPut ciRanges, k, r
                        ElseIf InStr(";" & CStr(CiGet(ciRanges, k)) & ";", ";" & r & ";") = 0 Then
                            CiPut ciRanges, k, CStr(CiGet(ciRanges, k)) & ";" & r
                        End If
                    End If
                Next j
            End If
        Next day
    Next i
End Sub

Private Function CiPosIn(ByVal coupled As Variant, ByVal own As String, ByVal day As Long, ByVal train As String) _
        As Long
    ' A unit's place on a coupled move (nextday.events), the move's units as stays.one_date keeps them.
    Dim keys As Variant, dates() As Variant, i As Long, n As Long
    keys = coupled
    If UBound(coupled) >= 1 Then
        keys = UniqueKeys(coupled)
        n = UBound(keys)
        ReDim dates(0 To n)
        For i = 0 To n
            dates(i) = CStr(CiGet(ciRanges, day & "|" & keys(i) & "|" & train, "|"))
        Next i
        keys = CoupledTogether(keys, own, dates)
    End If
    For i = 0 To UBound(keys)
        If keys(i) = own Then
            CiPosIn = i
            Exit Function
        End If
    Next i
End Function

Public Function UniqueKeys(ByVal keys As Variant) As Variant
    ' The keys each once, in their order.
    Dim out() As Variant, n As Long, i As Long, j As Long, dup As Boolean
    If UBound(keys) < 0 Then
        UniqueKeys = Array()
        Exit Function
    End If
    ReDim out(0 To UBound(keys))
    For i = 0 To UBound(keys)
        dup = False
        For j = 0 To n - 1
            If out(j) = keys(i) Then dup = True
        Next j
        If Not dup Then
            out(n) = keys(i)
            n = n + 1
        End If
    Next i
    ReDim Preserve out(0 To n - 1)
    UniqueKeys = out
End Function

Public Function CoupledTogether(ByVal keys As Variant, ByVal own As String, ByVal dates As Variant) As Variant
    ' coupling.together for a standard week (no date given): `keys` (front first, each once) as the units that
    ' run together with `own`; dates(i) holds keys(i)'s date ranges, 'start|end' joined by ';' ('|' when not
    ' known: open). A unit whose dates never meet own's is left out, and of units whose dates never meet each
    ' other only the one with the most dates keeps its place. Shared by the missing activities (Missing.bas).
    Dim n As Long, i As Long, j As Long, k As Long, ownAt As Long, mine As String, ok As Boolean
    Dim order() As Long, firsts() As String, nO As Long, slotOf() As Long, nSlots As Long, s As Long
    Dim lead() As Long, best As Double, sp As Double, out() As Variant, m As Long, t As Long, ts As String
    n = UBound(keys) + 1
    If n < 2 Then
        CoupledTogether = keys
        Exit Function
    End If
    ownAt = -1
    For i = 0 To n - 1
        If keys(i) = own Then ownAt = i
    Next i
    mine = "|"
    If ownAt >= 0 Then mine = dates(ownAt)
    ReDim order(0 To n)
    ReDim firsts(0 To n)
    For i = 0 To n - 1                                  ' (the rest never run with this unit)
        If i <> ownAt Then
            If Not CiDisjoint(CStr(dates(i)), mine) Then
                order(nO) = i
                firsts(nO) = CiFirstDate(CStr(dates(i)))
                nO = nO + 1
            End If
        End If
    Next i
    For i = 1 To nO - 1                                 ' (by first date, then place in the list)
        For j = i To 1 Step -1
            If StrComp(firsts(j), firsts(j - 1), vbBinaryCompare) < 0 Or (firsts(j) = firsts(j - 1) And _
               order(j) < order(j - 1)) Then
                t = order(j): order(j) = order(j - 1): order(j - 1) = t
                ts = firsts(j): firsts(j) = firsts(j - 1): firsts(j - 1) = ts
            Else
                Exit For
            End If
        Next j
    Next i
    ReDim slotOf(0 To n)
    For i = 0 To n - 1
        slotOf(i) = -1
    Next i
    If ownAt >= 0 Then
        slotOf(ownAt) = 0
        nSlots = 1
    End If
    For i = 0 To nO - 1
        k = order(i)
        For s = 0 To nSlots - 1
            ok = True
            For j = 0 To n - 1
                If slotOf(j) = s Then
                    If j = ownAt Then
                        ok = False
                    ElseIf Not CiDisjoint(CStr(dates(k)), CStr(dates(j))) Then
                        ok = False
                    End If
                End If
            Next j
            If ok Then Exit For
        Next s
        If s >= nSlots Then
            s = nSlots
            nSlots = nSlots + 1
        End If
        slotOf(k) = s
    Next i
    ReDim lead(0 To nSlots)
    For s = 0 To nSlots - 1
        lead(s) = -1
        best = -1
        For j = 0 To n - 1
            If slotOf(j) = s Then
                If j = ownAt Then
                    lead(s) = j
                    best = 1E+300
                Else
                    sp = CiSpanOf(CStr(dates(j)))
                    If sp > best Then
                        lead(s) = j
                        best = sp
                    End If
                End If
            End If
        Next j
    Next s
    ReDim out(0 To n - 1)
    For j = 0 To n - 1
        If slotOf(j) >= 0 Then
            If lead(slotOf(j)) = j Then
                out(m) = keys(j)
                m = m + 1
            End If
        End If
    Next j
    ReDim Preserve out(0 To m - 1)
    CoupledTogether = out
End Function

Private Function CiDisjoint(ByVal a As String, ByVal b As String) As Boolean
    ' coupling.disjoint: whether two sets of dates never meet (a blank date is open, so it meets everything).
    Dim x As Variant, y As Variant, p As Variant, q As Variant, apart As Boolean
    For Each x In Split(a, ";")
        p = Split(x & "|", "|")
        For Each y In Split(b, ";")
            q = Split(y & "|", "|")
            apart = False
            If p(1) <> "" And q(0) <> "" Then
                If StrComp(p(1), q(0), vbBinaryCompare) < 0 Then apart = True
            End If
            If q(1) <> "" And p(0) <> "" Then
                If StrComp(q(1), p(0), vbBinaryCompare) < 0 Then apart = True
            End If
            If Not apart Then Exit Function
        Next y
    Next x
    CiDisjoint = True
End Function

Private Function CiFirstDate(ByVal a As String) As String
    ' min(r[0] for r in ranges)
    Dim x As Variant, first As Boolean
    first = True
    For Each x In Split(a, ";")
        If first Then
            CiFirstDate = Split(x & "|", "|")(0)
            first = False
        ElseIf StrComp(Split(x & "|", "|")(0), CiFirstDate, vbBinaryCompare) < 0 Then
            CiFirstDate = Split(x & "|", "|")(0)
        End If
    Next x
End Function

Private Function CiSpanOf(ByVal a As String) As Double
    ' sum(coupling.span(r) for r in ranges): the dates each range holds (an open one more than any other).
    Dim x As Variant, p As Variant, da As Variant, db As Variant
    For Each x In Split(a, ";")
        p = Split(x & "|", "|")
        da = CiIsoDate(CStr(p(0)))
        db = CiIsoDate(CStr(p(1)))
        If IsNull(da) Or IsNull(db) Then
            CiSpanOf = CiSpanOf + 1000000#
        Else
            CiSpanOf = CiSpanOf + CDbl(db - da) + 1
        End If
    Next x
End Function

Private Function CiIsoDate(ByVal t As String) As Variant
    ' date.fromisoformat for 'yyyy-mm-dd'; Null otherwise.
    CiIsoDate = Null
    If Len(t) <> 10 Or Mid$(t, 5, 1) <> "-" Or Mid$(t, 8, 1) <> "-" Then Exit Function
    If Not (CiAllDigits(Left$(t, 4)) And CiAllDigits(Mid$(t, 6, 2)) And CiAllDigits(Right$(t, 2))) Then Exit Function
    If CLng(Mid$(t, 6, 2)) < 1 Or CLng(Mid$(t, 6, 2)) > 12 Or CLng(Right$(t, 2)) < 1 Then Exit Function
    If Month(DateSerial(CLng(Left$(t, 4)), CLng(Mid$(t, 6, 2)), CLng(Right$(t, 2)))) <> CLng(Mid$(t, 6, 2)) Then
        Exit Function
    End If
    CiIsoDate = DateSerial(CLng(Left$(t, 4)), CLng(Mid$(t, 6, 2)), CLng(Right$(t, 2)))
End Function

Public Function NextDayLinks(xmlPath As String) As Variant
    ' Each unit's night as nextday.work_out gives it in 'attune' mode without the ends of roads: Array(day,
    ' diagram, TIPLOC, road, its place on the road when it leaves (1: nearest the London end; 0: it does not
    ' leave), next day (-1: none), next diagram, train in, train out), in the app's order (place, day, road,
    ' arrival, diagram); Empty when the XML cannot be read (NextDayProblem says why). Shared by the missing
    ' activities (Missing.bas), which has read the XML already (XmlShared).
    Dim k As Variant, lk As Variant, out() As Variant, n As Long, i As Long
    Dim sorted() As Variant, places() As String, idx() As Long
    NextDayLinks = Empty
    If Not CiReadXml(xmlPath) Then Exit Function
    CiBuildRanges
    CiChoose
    CiWorkOut
    ReDim out(0 To CiCount(ciLinks))
    ReDim sorted(0 To CiCount(ciLinks))
    ReDim places(0 To CiCount(ciLinks))
    ReDim idx(0 To CiCount(ciLinks))
    For Each k In CiKeys(ciLinks)
        lk = CiGet(ciLinks, CStr(k))
        out(n) = Array(lk(LK_DAY), lk(LK_KEY), lk(LK_LOC), lk(LK_ROAD), lk(LK_POS), lk(LK_NDAY), lk(LK_NKEY), _
                       lk(LK_TIN), lk(LK_TOUT), lk(LK_ARRIVED))
        places(n) = lk(LK_LOC) & Chr$(1) & NumKey(CLng(lk(LK_DAY))) & lk(LK_ROAD) & Chr$(1) & _
                    NumKey(CLng(lk(LK_ARRIVED))) & lk(LK_KEY)
        n = n + 1
    Next k
    If n = 0 Then
        NextDayLinks = Array()
        Exit Function
    End If
    SortKeys places, idx, n
    ReDim Preserve sorted(0 To n - 1)
    For i = 0 To n - 1
        sorted(i) = out(idx(i))
    Next i
    NextDayLinks = sorted
End Function

Public Function NextDayProblem() As String
    ' Why NextDayLinks gave Empty: the XML's problem, in the app's words.
    NextDayProblem = ciError
End Function

Public Function BerthOnChart(ByVal loc As String, ByVal plat As String) As Variant
    ' The chart's (sheet, berth label) for a TIPLOC and an XML platform or road, from the Data sheet's berth
    ' list (as the chart check finds them); Empty when none. Shared by the missing activities (Missing.bas).
    BerthOnChart = CiBerthOf(loc, CiRoadOf(plat))
End Function

Public Function ChartNorm(ByVal text As String) As String
    ChartNorm = CiNorm(text)
End Function

Private Sub CiWorkOut()
    ' nextday.work_out in 'attune' mode: each location's week played three times over (the middle one kept),
    ' each departing unit looked for where Attune's notes say it berthed.
    Dim evs As Variant, attune As Long, wanted As Long, twice As Long, keys As Variant, k As Variant
    Dim i As Long, n As Long, locs As Long, loc As String, here() As Long, nextEv() As Long, lastEv() As Long, whens() As String, order() As Long, np As Long
    Dim w As Long, e As Variant, roads As Long, blanks() As Long, nb As Long, bi As Long, d As Long
    Dim when As Long, u As Variant, found() As Long, why() As String, nu As Long, src As String, r As Variant
    Dim idx As Variant, taken As String, lk As Variant, key As String, fleet As String, afterBlank As Boolean
    Dim rd As String, s As String, a As Long, b As Long, pool() As Variant, npool As Long
    Dim nk As String, lst As Variant, x As Long, pos() As Long
    ciLinks = CiNewMap()
    ciTwice = CiNewMap()
    Set ciFlags = New Collection
    evs = CiEvents()
    attune = CiNewMap()
    For Each k In CiKeys(ciBest)
        If ciDiags(CiGet(ciBest, CStr(k)))(DG_NMOVES) > 0 Then CiPut attune, CStr(k), CiAttuneNext(CStr(k))
    Next k
    ' wanted_by: the first (in day and diagram order) that names each
    keys = CiSorted(CiKeys(attune), True)
    wanted = CiNewMap()
    twice = ciTwice
    For i = 0 To UBound(keys)
        s = CiGet(attune, keys(i))
        If s <> "" Then
            CiAppend twice, s, keys(i)
            If Not CiHas(wanted, s) Then CiPut wanted, s, keys(i)
        End If
    Next i
    ' the locations, in order
    ReDim nextEv(0 To UBound(evs))
    ReDim lastEv(0 To UBound(evs))
    locs = CiNewMap()                                 ' (each with its events, in their order)
    For i = 0 To UBound(evs)
        s = CStr(evs(i)(EV_LOC))
        If CiHas(locs, s) Then
            n = CLng(CiGet(locs, s))
            nextEv(lastEv(n)) = i + 1
            lastEv(n) = i
        Else
            CiPut locs, s, i
            lastEv(i) = i
        End If
    Next i
    keys = CiSorted(CiKeys(locs), False)
    ReDim pool(0 To 0)
    npool = 0
    For a = 0 To UBound(keys)
        loc = keys(a)
        ' played: (time, departure?, week, event) for each week, stable-sorted by time then arrivals first
        np = 0
        ReDim here(0 To UBound(evs))
        n = 0
        i = CLng(CiGet(locs, loc))
        Do While i >= 0
            here(n) = i
            n = n + 1
            i = nextEv(i) - 1
        Loop
        ReDim Preserve here(0 To n - 1)
        ReDim whens(0 To 3 * (UBound(here) + 1))
        ReDim order(0 To 3 * (UBound(here) + 1))
        For w = 0 To 2
            For i = 0 To UBound(here)
                whens(np) = NumKey(CLng(evs(here(i))(EV_WHEN)) + w * CI_WEEK) & IIf(evs(here(i))(EV_ARR), "0", "1")
                np = np + 1
            Next i
        Next w
        SortKeys whens, order, np
        roads = CiNewMap()
        nb = 0
        ReDim blanks(0 To 21)
        For w = 0 To 2
            For d = 0 To 6
                If Not ciDays(d) Then
                    blanks(nb) = w * CI_WEEK + d * CI_DAY + 43200
                    nb = nb + 1
                End If
            Next d
        Next w
        bi = 0
        For b = 0 To np - 1
            Tick a, UBound(keys)
            w = order(b) \ (UBound(here) + 1)
            e = evs(here(order(b) Mod (UBound(here) + 1)))
            when = e(EV_WHEN) + w * CI_WEEK
            Do While bi < nb
                If blanks(bi) > when Then Exit Do
                bi = bi + 1
                CiClear roads
            Loop
            If e(EV_ARR) Then
                rd = e(EV_ROAD)
                For Each u In e(EV_UNITS)
                    If npool > UBound(pool) Then
                        ReDim Preserve pool(0 To 2 * npool)
                    End If
                    pool(npool) = Array(e(EV_DAY), u(0), u(1), rd, w)
                    ' (the newest in front)
                    CiPut roads, rd, CiInFront(CiGet(roads, rd, Array()), npool)
                    If w = 1 Then
                        nk = e(EV_DAY) & "|" & u(0)
                        CiPut ciLinks, nk, Array(e(EV_DAY), u(0), u(1), loc, rd, e(EV_WHEN) - e(EV_DAY) * CI_DAY, _
                                                 e(EV_TRAIN), -1, "", CStr(CiGet(attune, nk, "")), "", 0, "")
                    End If
                    npool = npool + 1
                Next u
            Else
                nu = UBound(e(EV_UNITS)) + 1
                ReDim found(0 To nu - 1)
                ReDim why(0 To nu - 1)
                ReDim pos(0 To nu - 1)
                taken = "|"
                For i = 0 To nu - 1
                    key = e(EV_UNITS)(i)(0)
                    fleet = e(EV_UNITS)(i)(1)
                    src = CStr(CiGet(wanted, e(EV_DAY) & "|" & key, ""))
                    found(i) = -1
                    If src <> "" Then
                        For Each r In CiKeys(roads)
                            lst = CiGet(roads, CStr(r))
                            For x = 0 To UBound(lst)
                                idx = lst(x)
                                If pool(idx)(UN_DAY) & "|" & pool(idx)(UN_KEY) = src And _
                                   InStr(taken, "|" & idx & "|") = 0 Then
                                    found(i) = idx
                                    Exit For
                                End If
                            Next x
                            If found(i) >= 0 Then Exit For
                        Next r
                    End If
                    why(i) = "none"
                    If found(i) >= 0 Then
                        why(i) = ""
                        taken = taken & found(i) & "|"
                        If pool(found(i))(UN_ROAD) <> e(EV_ROAD) Then
                            If pool(found(i))(UN_ROAD) <> "" And e(EV_ROAD) <> "" Then why(i) = "road"
                        End If
                        If pool(found(i))(UN_FLEET) <> fleet And why(i) = "" Then why(i) = "fleet"
                        pos(i) = CiPlace(roads, CStr(pool(found(i))(UN_ROAD)), found(i))
                    End If
                Next i
                For i = 0 To nu - 1
                    key = e(EV_UNITS)(i)(0)
                    fleet = e(EV_UNITS)(i)(1)
                    If found(i) < 0 Then
                        afterBlank = False
                        For d = 1 To 3
                            If Not ciDays(((e(EV_DAY) - d) Mod 7 + 7) Mod 7) Then afterBlank = True
                        Next d
                        If w = 1 And CiHas(wanted, e(EV_DAY) & "|" & key) And Not afterBlank Then
                            s = CiLabel(e(EV_DAY) & "|" & key) & " " & e(EV_TRAIN) & " from " & loc
                            If e(EV_ROAD) <> "" Then s = s & " road " & e(EV_ROAD)
                            ciFlags.Add s & ": no " & fleet & " unit berthed there to work it."
                        End If
                    Else
                        u = pool(found(i))
                        CiTake roads, CStr(u(UN_ROAD)), found(i)
                        nk = u(UN_DAY) & "|" & u(UN_KEY)
                        If u(UN_WEEK) = 1 And CiHas(ciLinks, nk) Then
                            lk = CiGet(ciLinks, nk)
                            If lk(LK_NKEY) = "" Then
                                lk(LK_NDAY) = e(EV_DAY)
                                lk(LK_NKEY) = key
                                lk(LK_POS) = pos(i)
                                lk(LK_TOUT) = e(EV_TRAIN)
                                If why(i) = "road" Then
                                    s = "Berthed on " & CiRoadWords(CStr(u(UN_ROAD)), loc) & ", but " & e(EV_TRAIN) & _
                                        " leaves from " & CiRoadWords(CStr(e(EV_ROAD)), loc) & "."
                                    lk(LK_FLAGS) = CiJoin(lk(LK_FLAGS), s)
                                ElseIf why(i) = "fleet" Then
                                    lk(LK_FLAGS) = CiJoin(lk(LK_FLAGS), "A " & u(UN_FLEET) & " unit, but " & _
                                        CiLabel(e(EV_DAY) & "|" & key) & " needs a " & fleet & ".")
                                End If
                                CiPut ciLinks, nk, lk
                            End If
                        End If
                    End If
                Next i
            End If
        Next b
    Next a
    ' after the week: units Attune sends on that nothing took, and next workings not in the XML
    For Each k In CiKeys(ciLinks)
        lk = CiGet(ciLinks, CStr(k))
        If lk(LK_NKEY) = "" And lk(LK_ATTUNE) <> "" And ciDays((lk(LK_DAY) + 1) Mod 7) Then
            lk(LK_FLAGS) = CiJoin(lk(LK_FLAGS), CiNotTaken(lk))
        End If
        If lk(LK_ATTUNE) = "" Then
            s = CiAttuneMissing(CStr(k))
            If s <> "" Then lk(LK_FLAGS) = CiJoin(lk(LK_FLAGS), "Its next working in Attune's notes, " & _
                                                  CiLabel(s) & ", is not in the XML.")
        End If
        CiPut ciLinks, CStr(k), lk
    Next k
End Sub

Private Function CiInFront(ByVal lst As Variant, ByVal item As Variant) As Variant
    ' A new list: `item`, then `lst` (made fresh: see CiCoupled).
    Dim nl() As Variant, x As Long
    ReDim nl(0 To UBound(lst) + 1)
    nl(0) = item
    For x = 0 To UBound(lst)
        nl(x + 1) = lst(x)
    Next x
    CiInFront = nl
End Function

Private Function CiSorted(ByVal keys As Variant, ByVal byDay As Boolean) As Variant
    ' The keys in order: (day, diagram) when `byDay`, else as text.
    Dim out() As String, by() As String, idx() As Long, i As Long, n As Long
    n = UBound(keys) + 1
    If n = 0 Then
        out = Split("", "|")
        CiSorted = out
        Exit Function
    End If
    ReDim out(0 To n - 1)
    ReDim by(0 To n - 1)
    ReDim idx(0 To n - 1)
    For i = 0 To n - 1
        by(i) = keys(i)
        If byDay Then by(i) = NumKey(CiDayOf(CStr(keys(i)))) & CiDiagOf(CStr(keys(i)))
    Next i
    SortKeys by, idx, n
    For i = 0 To n - 1
        out(i) = keys(idx(i))
    Next i
    CiSorted = out
End Function

Private Sub CiTake(ByVal roads As Long, ByVal road As String, ByVal idx As Long)
    ' The unit `idx` taken off its road.
    Dim lst As Variant, nl() As Variant, i As Long, n As Long
    If Not CiHas(roads, road) Then Exit Sub
    lst = CiGet(roads, road)
    If UBound(lst) < 1 Then
        CiPut roads, road, Array()
        Exit Sub
    End If
    ReDim nl(0 To UBound(lst) - 1)
    For i = 0 To UBound(lst)
        If lst(i) <> idx And n <= UBound(nl) Then
            nl(n) = lst(i)
            n = n + 1
        End If
    Next i
    CiPut roads, road, nl
End Sub

Private Function CiJoin(ByVal flags As Variant, ByVal text As String) As String
    If flags = "" Then CiJoin = text Else CiJoin = flags & vbLf & text
End Function

Private Function CiNotTaken(ByVal lk As Variant) As String
    ' nextday._not_taken.
    Dim target As String, i As Long, other As Variant, k As String
    k = lk(LK_ATTUNE)
    target = CiLabel(k)
    If CiHas(ciBest, k) Then
        i = CLng(CiGet(ciBest, CStr(k)))
        If ciDiags(i)(DG_NMOVES) > 0 Then
            If ciDiags(i)(DG_MOVES)(0)(MV_FROM) <> lk(LK_LOC) Then
                CiNotTaken = "Attune's notes send it to " & target & ", which starts at " & _
                             ciDiags(i)(DG_MOVES)(0)(MV_FROM) & ", not here."
                Exit Function
            End If
        End If
    End If
    If CiHas(ciTwice, k) Then
        For Each other In CiGet(ciTwice, k)
            If other <> lk(LK_DAY) & "|" & lk(LK_KEY) Then
                CiNotTaken = "Attune's notes send it to " & target & ", as they do " & CiLabel(CStr(other)) & "."
                Exit Function
            End If
        Next other
    End If
    CiNotTaken = "Nothing takes it out again during the week (Attune's notes send it to " & target & ")."
End Function

Private Sub CiFindings()
    ' engine._mark_next: a line for each stay (in day, arrival and diagram order) whose working does not work at
    ' the berth, then the workings nothing was found for, and the summary line.
    Dim keys() As String, by() As String, idx() As Long, n As Long, k As Variant, i As Long, j As Long
    Dim di As Long, lk As Variant
    Dim faults As String, f As Variant, place As String, nf As Long
    n = 0
    ReDim keys(0 To CiCount(ciBest))
    ReDim by(0 To CiCount(ciBest))
    ReDim idx(0 To CiCount(ciBest))
    For Each k In CiKeys(ciBest)
        di = CLng(CiGet(ciBest, CStr(k)))
        j = ciDiags(di)(DG_NMOVES)
        If j > 0 Then                                 ' (stays.build's order: day, the last arrival, then diagram)
            keys(n) = CStr(k)
            by(n) = NumKey(CiDayOf(CStr(k))) & NumKey(CLng(ciDiags(di)(DG_MOVES)(j - 1)(MV_ARR))) & CiDiagOf(CStr(k))
            n = n + 1
        End If
    Next k
    SortKeys by, idx, n
    For i = 0 To n - 1
        If CiHas(ciLinks, keys(idx(i))) Then
            lk = CiGet(ciLinks, keys(idx(i)))
            faults = ""
            If lk(LK_FLAGS) <> "" Then
                For Each f In Split(lk(LK_FLAGS), vbLf)
                    If Left$(f, 19) <> "Attune's notes send" Then faults = faults & IIf(faults = "", "", " ") & f
                Next f
            End If
            If faults <> "" Then
                place = CiName(CStr(lk(LK_LOC)))
                If lk(LK_ROAD) <> "" Then place = place & ", " & CiRoadWords(CStr(lk(LK_ROAD)), CStr(lk(LK_LOC)))
                ciRows.Add Array(lk(LK_LOC), lk(LK_ROAD), lk(LK_DAY), lk(LK_KEY), lk(LK_FLEET), lk(LK_TIN), _
                                 place & ", " & DayName(CLng(lk(LK_DAY))) & " night: " & lk(LK_KEY) & " (" & _
                                 lk(LK_FLEET) & ") in on " & lk(LK_TIN) & ": " & faults)
                nf = nf + 1
            End If
        End If
    Next i
    For Each f In ciFlags
        ciRows.Add Array("", "", -1, "", "", "", f)
    Next f
    For Each f In ciRows
        ciLines = ciLines & vbLf & f(6)
    Next f
    nf = nf + ciFlags.Count
    ciSummary = "Attune's next-day workings were checked against the berths."
    If nf > 0 Then
        ciSummary = ciSummary & " " & Plural(nf, "working") & " " & IIf(nf = 1, "does", "do") & _
                    " not work at the berth: units marked in light orange, each listed below."
    Else
        ciSummary = ciSummary & " Every one works at the berth."
    End If
End Sub

Private Function CiName(ByVal loc As String) As String
    CiName = CiGet(ciNames, loc, loc)
End Function

' ------------------------------------------------------------------------------------------------ the copy
Private Function CiBerthOf(ByVal loc As String, ByVal road As String) As Variant
    ' The chart's (sheet, berth label) for a TIPLOC and road, from the Data sheet's berth list (the app's
    ' Berthing locations: kind 'berth', TIPLOC, road code, sheet, label; '*' any road there); Empty when none.
    Dim got As Variant
    Dim key2 As String
    CiBerthOf = Empty
    key2 = road
    If key2 = "" Then key2 = "*"
    got = DataValue("berth", loc, key2, 4, "")
    If CStr(got) = "" And key2 <> "*" Then
        key2 = "*"
        got = DataValue("berth", loc, key2, 4, "")
    End If
    If CStr(got) = "" Then Exit Function
    CiBerthOf = Array(CStr(got), CStr(DataValue("berth", loc, key2, 5, "")))
End Function

Private Function CiRowList() As Variant
    ' The findings as a plain list, each with its place's name and its berth on the chart (sheet, label) where
    ' the Data sheet gives one: Array(loc, road, day, key, fleet, train in, words, name, berth or Empty).
    Dim out() As Variant, r As Variant, n As Long, at As Variant
    If ciRows.Count = 0 Then
        CiRowList = Array()
        Exit Function
    End If
    ReDim out(0 To ciRows.Count - 1)
    For Each r In ciRows
        at = Empty
        If r(2) >= 0 Then at = CiBerthOf(CStr(r(0)), CStr(r(1)))
        out(n) = Array(r(0), r(1), r(2), r(3), r(4), r(5), r(6), CiName(CStr(r(0))), at)
        n = n + 1
    Next r
    CiRowList = out
End Function

Private Function CiNorm(ByVal text As String) As String
    ' mapping.norm: sheet names and berth labels compared loosely (case, spaces, '_' and '.' do not matter, nor
    ' the space in 'Plat 1').
    Dim t As String
    t = LCase$(Replace(Replace(text, "_", " "), ".", " "))
    t = Replace(Replace(Replace(t, vbTab, " "), vbCr, " "), vbLf, " ")
    Do While InStr(t, "  ") > 0
        t = Replace(t, "  ", " ")
    Loop
    t = Trim$(t)
    If t Like "plat#*" Then t = "plat " & Mid$(t, 5)
    If t Like "platform#*" Then t = "platform " & Mid$(t, 9)
    CiNorm = t
End Function

Private Sub CiMarkBerths(ByVal wb As Workbook, ByVal rows As Variant)
    ' Each finding's berth label on the chart filled light orange, with a note of every finding there. (Plain
    ' lists, not the module's maps: the chart is open.)
    Dim r As Variant, ws As Worksheet, c As Range, rr As Long, k As String, i As Long, n As Long
    Dim keys() As String, texts() As String, found As Long, sh As Worksheet
    Dim last As Long, grid As Variant, want As String
    ReDim keys(0 To 0)
    ReDim texts(0 To 0)
    For Each r In rows
        If r(2) >= 0 And Not IsEmpty(r(8)) Then
            k = r(8)(0) & "|" & r(8)(1)
            found = -1
            For i = 0 To n - 1
                If keys(i) = k Then found = i
            Next i
            If found < 0 Then
                ReDim Preserve keys(0 To n)
                ReDim Preserve texts(0 To n)
                keys(n) = k
                texts(n) = ""
                found = n
                n = n + 1
            End If
            texts(found) = CiJoin(texts(found), CStr(r(6)))
        End If
    Next r
    For i = 0 To n - 1
        k = keys(i)
        Set ws = Nothing
        For Each sh In wb.Worksheets
            If CiNorm(sh.Name) = CiNorm(Left$(k, InStr(k, "|") - 1)) Then
                Set ws = sh
                Exit For
            End If
        Next sh
        If Not ws Is Nothing Then
            If Not Writable(ws) Then
                If InStr(", " & ciLocked & ", ", ", " & ws.Name & ", ") = 0 Then _
                    ciLocked = ciLocked & IIf(ciLocked = "", "", ", ") & ws.Name
                Set ws = Nothing
            End If
        End If
        If Not ws Is Nothing Then
            last = LastTextRow(ws)
            ReadGrid ws, last, 2, grid
            want = CiNorm(Mid$(k, InStr(k, "|") + 1))
            For rr = 1 To last
                If CiNorm(CellText(grid(rr, 1))) = want Then
                    Set c = ws.Cells(rr, 1)
                    c.Interior.Color = HexColour(CI_FLAG_FILL)
                    Note c, SafeText(texts(i))
                    ciMarks = ciMarks & IIf(ciMarks = "", "", vbLf) & ws.Name & vbTab & CellText(c.Value)
                    Exit For
                End If
            Next rr
        End If
    Next i
End Sub

Private Sub CiWriteList(ByVal wb As Workbook, ByVal rows As Variant)
    ' The Chart Checks sheet: a heading, the summary, then a row for each finding.
    Dim ws As Worksheet, r As Variant, i As Long, heads As Variant, c As Long, vals As Variant
    Set ws = wb.Worksheets.Add(After:=wb.Worksheets(wb.Worksheets.Count))
    ws.Name = FreeSheetName(wb, "Chart Checks")      ' (a chart checked before keeps its first results)
    ws.Cells(1, 1).Value = "STP next-day workings " & ChrW(8211) & " checked against the berths"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 13
    PutText ws.Cells(2, 1), ciSummary
    ws.Cells(2, 1).Font.Italic = True
    heads = Array("Location", "Platform or road", "Night", "Diagram", "Unit type", "Train in", "Details")
    For c = 0 To 6
        ws.Cells(3, c + 1).Value = heads(c)
        ws.Cells(3, c + 1).Font.Bold = True
    Next c
    If UBound(rows) < 0 Then ws.Cells(4, 1).Value = "None identified"
    ReDim vals(1 To UBound(rows) + 2, 1 To 7)
    For Each r In rows
        i = i + 1
        If r(2) >= 0 Then
            vals(i, 1) = CStr(r(7))                    ' (the XML's words as text: never a formula or a number)
            vals(i, 2) = CStr(r(1))
            vals(i, 3) = DayName(CLng(r(2)))
            vals(i, 4) = CStr(r(3))
            vals(i, 5) = CStr(r(4))
            vals(i, 6) = CStr(r(5))
        End If
        vals(i, 7) = CStr(r(6))
    Next r
    PutBlock ws, 4, 1, vals, i, 7
    If i > 0 Then ws.Range(ws.Cells(4, 1), ws.Cells(i + 3, 7)).Interior.Color = HexColour(CI_FLAG_FILL)
    ws.Columns(1).ColumnWidth = 24
    ws.Columns(7).ColumnWidth = 100
End Sub

Public Sub ReadyChartIssues()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
