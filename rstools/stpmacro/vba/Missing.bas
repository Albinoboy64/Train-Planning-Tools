Attribute VB_Name = "Missing"
Option Explicit

' Train Planning Tools - the STP macro workbook, function 3: missing activities, as the app finds them from an Attune
' XML (rstools/berthing/activities.py, run as the app's next-day workings list runs it; keep the two the same). From
' the planner's STP XML: STABLD where a diagram ends, ATTACH or DETACH where its formation changes within the day or
' overnight at the berth (by each unit's next-day working in Attune's notes, as the chart check finds them:
' ChartIssues.NextDayLinks), CET overnight within the reach CET is done on the road, and CET or WASH where another
' version of the same stand has it and this one stands as long, at the same place and road. Where CET and washing
' can be done comes from the built-in berthing chart's notes, as the app's berthing rules read them with no TPR or
' rule book chosen (rules.prepare's Facilities: the Data sheet's 'facility', 'label' and 'word' rows), and a
' move's units from the version that runs on the same dates (stays.one_date: date splits are not extra units).
' Listed on an Activities sheet (the app's columns and wording) in a new workbook, marked on a new copy of the
' planner's CWN (each train's ID cell filled in the kind's colour, with a note of what is missing) and on a new copy
' of the LTP berthing chart (each berth the app's chart would mark, its label filled with a note of the lines the
' chart's Notes give). The XML is read with MSXML as the app reads it (rstools/attune_xml.py,
' rstools/berthing/xmlread.py and the version chosen for each day, stays._choose).
'
' Not here (the app's alone): the wash timings and CET done on the way in (activities.wash_timing and check's
' cet_times: their times come only from a rule book or TPR, which the macro workbook never holds), the ends of
' roads (the track model and the chart's LE / CE notes: a unit's place on its road is counted from the London end),
' a date split's parts each checked on its own, and the chart's cells for each night (the berth's label is marked).

Private Const MS_MAX_BYTES As Double = 1000000000#       ' an XML read whole into memory (the app streams up to 4 GB)
Private Const K_STABLED As Long = 0, K_CET As Long = 1, K_WASH As Long = 2, K_ATTACH As Long = 3
Private Const K_DETACH As Long = 4
' a finding, as a Variant array
Private Const F_PART As Long = 0, F_KIND As Long = 1, F_KEY As Long = 2, F_DAYS As Long = 3, F_LOC As Long = 4
Private Const F_ROAD As Long = 5, F_IN As Long = 6, F_OUT As Long = 7, F_WHY As Long = 8, F_ENDS As Long = 9
Private Const F_AT As Long = 10                     ' the weekdays it is on, as Y/N flags (for the chart's marks)

' the XML: diagrams, their timed moves and their stops with activities (each list flat, a diagram naming its part)
Private dgKey() As String, dgDays() As String, dgPlan() As String, dgStart() As String, dgEnd() As String
Private dgMove0() As Long, dgMoveN() As Long, dgStop0() As Long, dgStopN() As Long, dgFleet() As String, nDg As Long
Private mvTrain() As String, mvKey() As String, mvFrom() As String, mvTo() As String
Private mvDep() As Long, mvArr() As Long, mvCoupled() As String, nMv As Long
' the dates each diagram works each train on each weekday (coupling.day_ranges): "day|key|train" -> its slot
Private rangeSlot As Object, rangeText() As String, nRangeSlots As Long
' where CET and washing can be done (rules.Facilities): "|TIPLOC<TAB>road|" and "|TIPLOC|" lists
Private fcCetRoads As String, fcCetNamed As String, fcWash As String, fcWashRead As Boolean
Private fcReachKey() As String, fcReach() As Long, nFcReach As Long
' the word lists place names are matched with (rules.words): "|from=to|" and "|word|" lists; each unit type's cars
Private wdSame As String, wdNot As String, wdGeneric As String, wdSide As String, wdCode As String, wdCars As String
' the platforms and roads the XML's units use, as rules.roads_of makes them: TIPLOC, its place's words, its own
' words and the first words of its place's names (each "|word|word|")
Private rdTip() As String, rdPlace() As String, rdOwn() As String, rdFirsts() As String, nRd As Long
Private stAfter() As Long, stIds() As String, nSt As Long
' (a Scripting.Dictionary here maps a key to its slot in an array, added once and only read with .Item: LibreOffice,
' where packaging/macro_check.py runs the macros, neither keeps a value set with d(k) = v nor reads with d(k))
Private trainSlot As Object, trainCalls() As String, nTrainSlots As Long   ' trainKey -> its calls ("loc<TAB>plat" lines)
Private placeSlot As Object, placeNames() As String, nPlaceSlots As Long   ' TIPLOC -> name
Private haveMeta As Boolean, nTrains As Long

' one diagram being read (UnitDiagramParser's state)
Private pDepot As String, pFleet As String, pDepth As Long, pStatic As Boolean, pMoveOpen As Boolean
Private pmFrom As String, pmTo As String, pmDep As String, pmArr As String, pmTrain As String, pmKey As String
Private pcPos() As Long, pcKey() As String, pcN As Long, pcPosNow As Long, pcDepot As String, pcNum As String
Private rmTrain() As String, rmKey() As String, rmFrom() As String, rmTo() As String, rmDep() As Long
Private rmArr() As Long, rmCoupled() As String, rmN As Long
Private rsAfter() As Long, rsIds() As String, rsN As Long

' the diagrams that run each day, (day, diagram) in order
Private bestDay() As Long, bestDg() As Long, nBest As Long
' findings: both parts, in the app's order
Private found() As Variant, nFound As Long
' groups being built (module level: LibreOffice does not hand back an array a procedure was given and resized)
Private gRows() As Variant, gDays() As String, nG As Long, mem() As String, nMem As Long
Private cwnMarks As String, chartMarks As String, chartLines As String
' the chart's berths being marked: sheet and label, the first kind there and its lines
Private bKey() As String, bKind() As Long, bLines() As String, nB As Long

Public Sub FindMissing()
    ' The front sheet's button: the STP XML named on it, its missing activities listed and marked on the CWN.
    Dim xmlPath As String
    xmlPath = FrontPath(9)
    If xmlPath = "" Or Len(Dir$(xmlPath)) = 0 Then
        MsgBox "Choose your STP XML on the " & FRONT & " sheet first.", vbExclamation, "Find missing activities"
        Exit Sub
    End If
    MsgBox MissingFor(xmlPath, FrontPath(10), FrontPath(7), ""), vbInformation, "Find missing activities"
End Sub

Public Function MissingFor(xmlPath As String, chartPath As String, cwnPath As String, outFolder As String) As String
    ' The missing activities of one STP XML: the list saved as a new workbook, and `cwnPath` (blank: none) saved as
    ' a new marked copy, each beside its input (or in `outFolder`). Returns the summary, or what went wrong.
    Dim said As String, listed As String, marked As String, charted As String
    On Error GoTo Failed
    nFound = 0
    ReDim found(0 To 0)
    cwnMarks = ""
    chartMarks = ""
    chartLines = ""
    said = msReadXml(xmlPath)
    If said <> "" Then
        MissingFor = said
        Exit Function
    End If
    msBuildRanges
    msLoadFacilities
    msChoose
    msCheck xmlPath
    msAcrossVersions
    Application.ScreenUpdating = False
    listed = msWriteList(xmlPath, outFolder)
    If cwnPath <> "" Then marked = msMarkCwn(cwnPath, outFolder)
    If chartPath <> "" Then charted = msMarkChart(chartPath, outFolder)
    Application.ScreenUpdating = True
    said = msSummary()
    If said = "" Then said = "No activities are missing from the diagrams."
    said = said & vbLf & "Saved: " & listed
    If marked <> "" Then said = said & vbLf & "Saved: " & marked
    If charted <> "" Then said = said & vbLf & "Saved: " & charted
    MissingFor = said
    Exit Function
Failed:
    Application.ScreenUpdating = True
    Application.DisplayAlerts = True
    MissingFor = "The missing activities could not be found: " & Err.Description
End Function

Public Function LastMissing() As String
    ' The last run's findings, a line each in the Activities sheet's columns (part, problem, location, TIPLOC,
    ' platform or road, diagram, days, train in, train out, why), tab-separated: for packaging/macro_check_fn3.py.
    Dim i As Long, out As String
    For i = 1 To nFound
        out = out & found(i)(F_PART) & vbTab & msKindName(found(i)(F_KIND)) & vbTab & msPlace(found(i)(F_LOC)) & _
              vbTab & found(i)(F_LOC) & vbTab & found(i)(F_ROAD) & vbTab & found(i)(F_KEY) & vbTab & _
              found(i)(F_DAYS) & vbTab & found(i)(F_IN) & vbTab & found(i)(F_OUT) & vbTab & found(i)(F_WHY) & vbLf
    Next i
    LastMissing = out
End Function

Public Function LastCwnMarks() As String
    ' The last run's marks on the CWN, a line each: tab, cell, fill (RRGGBB) and note, tab-separated (the note's
    ' lines joined by ' / ').
    LastCwnMarks = cwnMarks
End Function

Public Function LastChartNotes() As String
    ' The last run's lines for the missing activities the berthing chart marks, as the app's chart lists them in
    ' its Notes (engine._mark_activities), a line each: for packaging/macro_check_fn3.py.
    LastChartNotes = chartLines
End Function

Public Function LastChartFills() As String
    ' The last run's marks on the berthing chart, a line each: sheet, berth label, fill (RRGGBB) and note,
    ' tab-separated (the note's lines joined by ' / ').
    LastChartFills = chartMarks
End Function

' --------------------------------------------------------------------------- the words
Private Function msKindName(k As Long) As String
    msKindName = Choose(k + 1, "Stabled", "CET", "Wash", "Attach", "Detach")
End Function

Private Function msColour(k As Long) As String
    msColour = Choose(k + 1, "FF99CC", "9BC2E6", "92D050", "FFFF00", "FFC000")     ' activities.COLOURS
End Function

Private Function msPlace(tiploc As Variant) As String
    If placeSlot.Exists(CStr(tiploc)) Then
        msPlace = placeNames(placeSlot.Item(CStr(tiploc)))
    Else
        msPlace = CStr(tiploc)
    End If
End Function

Private Function msDayWords(flags As String) As String
    ' 'Monday' for one day, else the days' letters with O ('MTWThFO'), as activities._day_words.
    Dim i As Long, n As Long, last As Long, s As String
    For i = 1 To 7
        If Mid$(flags, i, 1) = "Y" Then
            n = n + 1
            last = i - 1
            s = s & Choose(i, "M", "T", "W", "Th", "F", "S", "Su")
        End If
    Next i
    If n = 1 Then
        msDayWords = DayName(last)
    ElseIf n > 1 Then
        msDayWords = s & "O"
    End If
End Function

Private Function msDates(d As Long) As String
    ' ' (19/05/27 to 15/09/27)' for a diagram of a date split, '' for one without dates (activities._dates).
    Dim a As String, b As String
    If dgStart(d) = "" And dgEnd(d) = "" Then Exit Function
    a = msShortDate(dgStart(d))
    b = msShortDate(dgEnd(d))
    If a <> "" And b <> "" Then msDates = " (" & a & " to " & b & ")"
End Function

Private Function msShortDate(ByVal t As String) As String
    t = Left$(Trim$(t), 10)
    If Len(t) <> 10 Or Mid$(t, 5, 1) <> "-" Or Mid$(t, 8, 1) <> "-" Then Exit Function
    If Not (IsNumeric(Left$(t, 4)) And IsNumeric(Mid$(t, 6, 2)) And IsNumeric(Mid$(t, 9, 2))) Then Exit Function
    msShortDate = Mid$(t, 9, 2) & "/" & Mid$(t, 6, 2) & "/" & Mid$(t, 3, 2)
End Function

Private Function msPlaceWord(n As Long) As String
    If n = 1 Then
        msPlaceWord = "the first unit"
    Else
        msPlaceWord = "the " & n & IIf(n = 2, "nd", IIf(n = 3, "rd", "th")) & " unit"
    End If
End Function

' --------------------------------------------------------------------------- reading the XML
Private Function msAttr(el As Object, attrName As String) As String
    Dim v As Variant
    On Error Resume Next
    v = el.getAttribute(attrName)
    On Error GoTo 0
    If IsNull(v) Or IsEmpty(v) Then msAttr = "" Else msAttr = CStr(v)
End Function

Private Function msIsInt(ByVal t As String) As Boolean
    Dim i As Long
    t = Trim$(t)
    If Left$(t, 1) = "+" Or Left$(t, 1) = "-" Then t = Mid$(t, 2)
    If t = "" Then Exit Function
    For i = 1 To Len(t)
        If Mid$(t, i, 1) < "0" Or Mid$(t, i, 1) > "9" Then Exit Function
    Next i
    msIsInt = True
End Function

Private Function msSecs(ByVal t As String) As Long
    ' '05:34:30' / '05:34' as seconds after midnight; -1 if blank or not a time (clock.xml_secs).
    Dim parts As Variant, i As Long, v(0 To 2) As Long
    msSecs = -1
    If t = "" Then Exit Function
    parts = Split(t, ":")
    For i = 0 To UBound(parts)
        If Not msIsInt(CStr(parts(i))) Then Exit Function
        If i <= 2 Then v(i) = CLng(Trim$(CStr(parts(i))))
    Next i
    msSecs = v(0) * 3600& + v(1) * 60& + v(2)
End Function

Private Function msDaysOfMask(ByVal mask As String) As String
    ' Attune's daysRun as seven Y/N flags, Monday first (days.days_of_mask).
    Dim i As Long, out As String, tail As String
    mask = UCase$(mask)
    out = "NNNNNNN"
    If Len(mask) < 9 Then
        tail = Right$(mask, 7)
        For i = 1 To Len(tail)
            If Mid$(tail, i, 1) = "Y" Then Mid$(out, i, 1) = "Y"
        Next i
    Else
        For i = 0 To 5
            If Mid$(mask, 3 + i, 1) = "Y" Then Mid$(out, i + 1, 1) = "Y"
        Next i
        If Mid$(mask, 2, 1) = "Y" Or Mid$(mask, 9, 1) = "Y" Then Mid$(out, 7, 1) = "Y"
    End If
    msDaysOfMask = out
End Function

Private Function msDiagramKey(depot As String, number As String) As String
    Dim c As String
    c = Left$(number, 1)
    If c >= "A" And c <= "Z" And Len(c) = 1 Then msDiagramKey = number Else msDiagramKey = depot & number
End Function

Private Function msPosition(ByVal t As String) As Long
    If msIsInt(t) Then msPosition = CLng(Trim$(t)) Else msPosition = 0
End Function

Private Function msReadXml(path As String) As String
    ' Read the XML; '' when it can be used, else why not (the app's words).
    Dim doc As Object, name As String, size As Double
    name = Mid$(path, InStrRev(path, Application.PathSeparator) + 1)
    On Error Resume Next
    size = FileLen(path)
    If Err.Number <> 0 Then size = MS_MAX_BYTES + 1
    On Error GoTo 0
    If size > MS_MAX_BYTES Then
        msReadXml = "'" & name & "' is larger than 1,000 MB, the most the macro reads, so it was not read."
        Exit Function
    End If
    Set doc = CreateObject("MSXML2.DOMDocument.6.0")
    doc.async = False
    doc.validateOnParse = False
    doc.resolveExternals = False
    doc.setProperty "ProhibitDTD", True
    If Not doc.Load(path) Then
        msReadXml = "'" & name & "' could not be read as XML (" & Trim$(doc.parseError.reason) & _
                    "). Check it is a complete Attune export."
        Exit Function
    End If
    nDg = 0: nMv = 0: nSt = 0: nTrains = 0: haveMeta = False
    ReDim dgKey(0 To 63): ReDim dgDays(0 To 63): ReDim dgPlan(0 To 63): ReDim dgStart(0 To 63)
    ReDim dgEnd(0 To 63): ReDim dgMove0(0 To 63): ReDim dgMoveN(0 To 63): ReDim dgStop0(0 To 63)
    ReDim dgStopN(0 To 63): ReDim dgFleet(0 To 63)
    ReDim mvTrain(0 To 255): ReDim mvKey(0 To 255): ReDim mvFrom(0 To 255): ReDim mvTo(0 To 255)
    ReDim mvDep(0 To 255): ReDim mvArr(0 To 255): ReDim mvCoupled(0 To 255)
    ReDim stAfter(0 To 255): ReDim stIds(0 To 255)
    Set trainSlot = CreateObject("Scripting.Dictionary")
    Set placeSlot = CreateObject("Scripting.Dictionary")
    nTrainSlots = 0: nPlaceSlots = 0
    ReDim trainCalls(0 To 255): ReDim placeNames(0 To 63)
    If doc.documentElement.baseName = "diagramExchange" Then haveMeta = True
    msCollect doc.documentElement
    If Not haveMeta Then
        msReadXml = "'" & name & "' is not an Attune diagram XML."
    ElseIf nDg = 0 Then
        msReadXml = "'" & name & "' has no unit diagrams, so it cannot show where units berth. Export the XML with " & _
                    "its unit diagrams."
    ElseIf nTrains = 0 Then
        msReadXml = "'" & name & "' has no trains, so the platforms units berth at cannot be found. Export the XML " & _
                    "with its trains as well as its unit diagrams."
    End If
End Function

Private Sub msCollect(n As Object)
    ' Every unit diagram, train and location, as attune_xml.records finds them (nothing inside a diagram but its
    ' own parts).
    Dim c As Object
    For Each c In n.childNodes
        If c.nodeType = 1 Then
            Select Case c.baseName
                Case "unitDiagram": msReadDiagram c
                Case "train": msReadTrain c
                Case "location": msReadLocation c
                Case "diagramExchange"
                    haveMeta = True
                    msCollect c
                Case Else: msCollect c
            End Select
        End If
    Next c
End Sub

Private Function msFound(d As Object, k As String) As Long
    ' k's slot, 0 when it has none yet (the caller adds it: a counter kept at module level is never passed to be
    ' changed, as LibreOffice then loses what is written at the slot).
    If d.Exists(k) Then msFound = d.Item(k)
End Function

Private Sub msReadLocation(el As Object)
    Dim tip As String, desc As String, i As Long
    tip = Trim$(msAttr(el, "tiploc"))
    If tip = "" Then Exit Sub
    desc = msAttr(el, "longDesc")
    If desc = "" Then desc = msAttr(el, "shortDesc")
    If desc = "" Then desc = tip
    i = msFound(placeSlot, tip)
    If i = 0 Then
        nPlaceSlots = nPlaceSlots + 1
        i = nPlaceSlots
        placeSlot.Add tip, i
    End If
    If i > UBound(placeNames) Then
        ReDim Preserve placeNames(0 To 2 * i)
    End If
    placeNames(i) = desc
End Sub

Private Sub msLegs(n As Object, legs As Collection)
    Dim c As Object
    For Each c In n.childNodes
        If c.nodeType = 1 Then
            If c.baseName = "leg" Then
                legs.Add c
            Else
                msLegs c, legs
            End If
        End If
    Next c
End Sub

Private Sub msReadTrain(el As Object)
    ' A train version's calls with their platforms (stationbook._calls: a call's platform is its leg's departure
    ' platform, else the leg before's arrival platform), by its trainKey.
    Dim legs As New Collection, i As Long, calls As String, plat As String, k As String
    k = msAttr(el, "trainKey")
    msLegs el, legs
    If legs.Count = 0 Or k = "" Then Exit Sub
    For i = 1 To legs.Count
        plat = msAttr(legs.Item(i), "depPlat")
        If plat = "" And i > 1 Then plat = msAttr(legs.Item(i - 1), "arrPlat")
        calls = calls & msAttr(legs.Item(i), "origin") & vbTab & plat & vbLf
    Next i
    calls = calls & msAttr(legs.Item(legs.Count), "dest") & vbTab & msAttr(legs.Item(legs.Count), "arrPlat") & vbLf
    i = msFound(trainSlot, k)
    If i = 0 Then
        nTrainSlots = nTrainSlots + 1
        i = nTrainSlots
        trainSlot.Add k, i
    End If
    If i > UBound(trainCalls) Then
        ReDim Preserve trainCalls(0 To 2 * i)
    End If
    trainCalls(i) = calls
    nTrains = nTrains + 1
End Sub

Private Sub msReadDiagram(el As Object)
    ' One <unitDiagram>, read as UnitDiagramParser reads its events, then kept as xmlread.from_records keeps it.
    Dim number As String, days As String, i As Long, kept() As Long, nKept As Long, times() As Long
    Dim carry As Long, last As Long, v As Long, moved As Long, k As Long, j As Long, dkey As String
    pDepot = "": pFleet = "": pDepth = 0: pStatic = False: pMoveOpen = False
    rmN = 0: rsN = 0: pcN = 0
    ReDim rmTrain(0 To 15): ReDim rmKey(0 To 15): ReDim rmFrom(0 To 15): ReDim rmTo(0 To 15)
    ReDim rmDep(0 To 15): ReDim rmArr(0 To 15): ReDim rmCoupled(0 To 15)
    ReDim rsAfter(0 To 15): ReDim rsIds(0 To 15)
    ReDim pcPos(0 To 7): ReDim pcKey(0 To 7)
    number = Trim$(msAttr(el, "id"))
    days = msDaysOfMask(msAttr(el, "daysrun"))
    msVisitKids el
    dkey = msDiagramKey(pDepot, number)
    If dkey = "" Or days = "NNNNNNN" Then Exit Sub
    ' its moves with both times, continued past midnight (attune_xml.timed_moves, clock.unroll)
    ReDim kept(0 To rmN)
    ReDim times(0 To 2 * rmN + 1)
    last = -1: carry = 0
    For i = 1 To rmN
        If rmDep(i) >= 0 And rmArr(i) >= 0 Then
            nKept = nKept + 1
            kept(nKept) = i
            For j = 0 To 1
                If j = 0 Then v = rmDep(i) + carry Else v = rmArr(i) + carry
                moved = v
                If last >= 0 Then
                    If v < last - 21600 Then moved = v + (((last - 21600 - v) + 86399) \ 86400) * 86400
                End If
                carry = carry + moved - v
                last = moved
                times(2 * nKept - 2 + j) = moved
            Next j
        End If
    Next i
    nDg = nDg + 1
    If nDg > UBound(dgKey) Then
        k = 2 * UBound(dgKey)
        ReDim Preserve dgKey(0 To k): ReDim Preserve dgDays(0 To k): ReDim Preserve dgPlan(0 To k)
        ReDim Preserve dgStart(0 To k): ReDim Preserve dgEnd(0 To k): ReDim Preserve dgMove0(0 To k)
        ReDim Preserve dgMoveN(0 To k): ReDim Preserve dgStop0(0 To k): ReDim Preserve dgStopN(0 To k)
        ReDim Preserve dgFleet(0 To k)
    End If
    dgKey(nDg) = dkey
    dgFleet(nDg) = pFleet
    dgDays(nDg) = days
    dgPlan(nDg) = msAttr(el, "type")
    dgStart(nDg) = Trim$(msAttr(el, "startdate"))
    dgEnd(nDg) = Trim$(msAttr(el, "enddate"))
    dgMove0(nDg) = nMv + 1
    dgMoveN(nDg) = nKept
    For j = 1 To nKept
        i = kept(j)
        nMv = nMv + 1
        If nMv > UBound(mvTrain) Then
            k = 2 * UBound(mvTrain)
            ReDim Preserve mvTrain(0 To k): ReDim Preserve mvKey(0 To k): ReDim Preserve mvFrom(0 To k)
            ReDim Preserve mvTo(0 To k): ReDim Preserve mvDep(0 To k): ReDim Preserve mvArr(0 To k)
            ReDim Preserve mvCoupled(0 To k)
        End If
        mvTrain(nMv) = rmTrain(i)
        mvKey(nMv) = rmKey(i)
        mvFrom(nMv) = rmFrom(i)
        mvTo(nMv) = rmTo(i)
        mvDep(nMv) = times(2 * j - 2)
        mvArr(nMv) = times(2 * j - 1)
        mvCoupled(nMv) = rmCoupled(i)
    Next j
    ' its stops with activities, each placed by how many of the kept moves come before it
    dgStop0(nDg) = nSt + 1
    For i = 1 To rsN
        If rsIds(i) <> "" Then
            nSt = nSt + 1
            If nSt > UBound(stAfter) Then
                k = 2 * UBound(stAfter)
                ReDim Preserve stAfter(0 To k): ReDim Preserve stIds(0 To k)
            End If
            v = 0
            For j = 1 To nKept
                If kept(j) <= rsAfter(i) Then v = v + 1
            Next j
            stAfter(nSt) = v
            stIds(nSt) = rsIds(i) & "|"
        End If
    Next i
    dgStopN(nDg) = nSt - dgStop0(nDg) + 1
End Sub

Private Function msCoupledOn(day As Long, d As Long, m As Long) As Variant
    ' Move m's units on a weekday as stays.one_date keeps them for a standard week (coupling.together: date
    ' splits are not extra units), front first.
    Dim parts As Variant, keys As Variant, dates() As Variant, i As Long
    If mvCoupled(m) = "" Then
        msCoupledOn = Array()
        Exit Function
    End If
    parts = Split(mvCoupled(m), vbTab)
    If UBound(parts) < 1 Then
        msCoupledOn = parts
        Exit Function
    End If
    keys = UniqueKeys(parts)
    ReDim dates(0 To UBound(keys))
    For i = 0 To UBound(keys)
        dates(i) = msRanges(day, CStr(keys(i)), mvTrain(m))
    Next i
    msCoupledOn = CoupledTogether(keys, dgKey(d), dates)
End Function

Private Function msUnitsOn(day As Long, d As Long, m As Long) As Long
    ' activities._units: the units on a move, at least 1.
    Dim n As Long
    n = UBound(msCoupledOn(day, d, m)) + 1
    If n < 1 Then n = 1
    msUnitsOn = n
End Function

Private Function msRanges(day As Long, k As String, train As String) As String
    Dim key As String
    key = day & "|" & k & "|" & train
    If rangeSlot.Exists(key) Then
        msRanges = rangeText(rangeSlot.Item(key))
    Else
        msRanges = "|"
    End If
End Function

Private Sub msBuildRanges()
    ' coupling.day_ranges: the dates each diagram works each train on each weekday, from every version.
    Dim d As Long, day As Long, j As Long, r As String, key As String, seen As String, slot As Long
    Set rangeSlot = CreateObject("Scripting.Dictionary")
    nRangeSlots = 0
    ReDim rangeText(0 To 63)
    For d = 1 To nDg
        r = Left$(dgStart(d), 10) & "|" & Left$(dgEnd(d), 10)
        For day = 0 To 6
            If Mid$(dgDays(d), day + 1, 1) = "Y" Then
                seen = vbTab
                For j = dgMove0(d) To dgMove0(d) + dgMoveN(d) - 1
                    If InStr(seen, vbTab & mvTrain(j) & vbTab) = 0 Then
                        seen = seen & mvTrain(j) & vbTab
                        key = day & "|" & dgKey(d) & "|" & mvTrain(j)
                        slot = msFound(rangeSlot, key)
                        If slot = 0 Then
                            nRangeSlots = nRangeSlots + 1
                            slot = nRangeSlots
                            rangeSlot.Add key, slot
                            If slot > UBound(rangeText) Then
                                ReDim Preserve rangeText(0 To 2 * slot)
                            End If
                            rangeText(slot) = r
                        ElseIf InStr(";" & rangeText(slot) & ";", ";" & r & ";") = 0 Then
                            rangeText(slot) = rangeText(slot) & ";" & r
                        End If
                    End If
                Next j
            End If
        Next day
    Next d
End Sub

Private Sub msVisitKids(el As Object)
    Dim c As Object
    For Each c In el.childNodes
        If c.nodeType = 1 Then msVisit c
    Next c
End Sub

Private Sub msVisit(el As Object)
    ' A start event, the element's children, then its end event (UnitDiagramParser.feed).
    Dim tag As String, own As Boolean, ident As String, i As Long, j As Long, t As Long, s As String
    tag = el.baseName
    Select Case tag
        Case "journey"
            pMoveOpen = True
            pmFrom = msAttr(el, "origin"): pmTo = msAttr(el, "dest")
            pmDep = msAttr(el, "dep"): pmArr = msAttr(el, "arr")
            pmTrain = "": pmKey = ""
            pcN = 0
        Case "coupled"
            pDepth = pDepth + 1
            pcPosNow = msPosition(msAttr(el, "position"))
            pcDepot = "": pcNum = ""
        Case "diagStatic"
            pStatic = True
            If pDepth = 0 Then
                rsN = rsN + 1
                If rsN > UBound(rsAfter) Then
                    ReDim Preserve rsAfter(0 To 2 * rsN): ReDim Preserve rsIds(0 To 2 * rsN)
                End If
                rsAfter(rsN) = rmN
                rsIds(rsN) = ""
            End If
    End Select
    msVisitKids el
    own = (pDepth = 0)
    Select Case tag
        Case "depot"
            If Not own Then
                pcDepot = Trim$(msAttr(el, "id"))
            ElseIf pDepot = "" Then
                pDepot = Trim$(msAttr(el, "id"))
            End If
        Case "res"
            If pFleet = "" Then pFleet = Trim$(msAttr(el, "id"))
        Case "diagram"
            If Not own Then pcNum = Trim$(msAttr(el, "id"))
        Case "coupled"
            pcN = pcN + 1
            If pcN > UBound(pcPos) Then
                ReDim Preserve pcPos(0 To 2 * pcN): ReDim Preserve pcKey(0 To 2 * pcN)
            End If
            pcPos(pcN) = pcPosNow
            pcKey(pcN) = msDiagramKey(pcDepot, pcNum)
            pDepth = pDepth - 1
            If pDepth < 0 Then pDepth = 0
        Case "activity"
            ident = Trim$(msAttr(el, "id"))
            If own And ident <> "" Then
                If pStatic And rsN > 0 Then rsIds(rsN) = rsIds(rsN) & "|" & ident
            End If
            If pMoveOpen And msAttr(el, "trainid") <> "" Then
                pmTrain = msAttr(el, "trainid")
                pmKey = msAttr(el, "trainKey")
            End If
        Case "diagStatic"
            pStatic = False
        Case "journey"
            If pMoveOpen Then
                For i = 2 To pcN                        ' (sorted by position, then name, as the app sorts them)
                    t = pcPos(i): s = pcKey(i)
                    j = i - 1
                    Do While j >= 1
                        If pcPos(j) > t Or (pcPos(j) = t And StrComp(pcKey(j), s, vbBinaryCompare) > 0) Then
                            pcPos(j + 1) = pcPos(j): pcKey(j + 1) = pcKey(j)
                            j = j - 1
                        Else
                            Exit Do
                        End If
                    Loop
                    pcPos(j + 1) = t: pcKey(j + 1) = s
                Next i
                rmN = rmN + 1
                If rmN > UBound(rmTrain) Then
                    j = 2 * rmN
                    ReDim Preserve rmTrain(0 To j): ReDim Preserve rmKey(0 To j): ReDim Preserve rmFrom(0 To j)
                    ReDim Preserve rmTo(0 To j): ReDim Preserve rmDep(0 To j): ReDim Preserve rmArr(0 To j)
                    ReDim Preserve rmCoupled(0 To j)
                End If
                rmTrain(rmN) = pmTrain: rmKey(rmN) = pmKey
                rmFrom(rmN) = pmFrom: rmTo(rmN) = pmTo
                rmDep(rmN) = msSecs(pmDep): rmArr(rmN) = msSecs(pmArr)
                s = ""
                For i = 1 To pcN
                    s = s & IIf(i > 1, vbTab, "") & pcKey(i)
                Next i
                rmCoupled(rmN) = s
                pMoveOpen = False
            End If
    End Select
End Sub

' --------------------------------------------------------------------------- the diagram that runs each day
Private Function msRank(plan As String) As Long
    Select Case UCase$(Trim$(plan))
        Case "STP", "S": msRank = 3
        Case "DFT", "DRAFT", "D", "P": msRank = 2
        Case "LTP", "L": msRank = 1
    End Select
End Function

Private Function msDateOf(ByVal t As String, ok As Boolean) As Date
    t = Left$(Trim$(t), 10)
    ok = False
    On Error GoTo Bad
    If Len(t) = 10 And Mid$(t, 3, 1) = "/" And Mid$(t, 6, 1) = "/" Then
        msDateOf = DateSerial(CInt(Mid$(t, 7, 4)), CInt(Mid$(t, 4, 2)), CInt(Left$(t, 2)))
        ok = True
    ElseIf Len(t) = 10 And Mid$(t, 5, 1) = "-" And Mid$(t, 8, 1) = "-" Then
        msDateOf = DateSerial(CInt(Left$(t, 4)), CInt(Mid$(t, 6, 2)), CInt(Mid$(t, 9, 2)))
        ok = True
    End If
    Exit Function
Bad:
    ok = False
End Function

Private Function msValidDays(d As Long) As Long
    Dim a As Date, b As Date, okA As Boolean, okB As Boolean
    a = msDateOf(dgStart(d), okA)
    b = msDateOf(dgEnd(d), okB)
    If okA And okB Then msValidDays = CLng(b - a) + 1
End Function

Private Sub msChoose()
    ' Each (weekday, diagram)'s version (statspack.model.on_day: STP over draft over LTP, then the one valid
    ' longest, then the first), in order of day and diagram.
    Dim day As Long, d As Long, pick As Object, old As Long, i As Long, j As Long, slot As Long, nPick As Long
    Dim sortKey() As String, t As String, td As Long, picked() As Long
    nBest = 0
    ReDim bestDay(0 To nDg * 7 + 1): ReDim bestDg(0 To nDg * 7 + 1): ReDim sortKey(0 To nDg * 7 + 1)
    For day = 0 To 6
        Set pick = CreateObject("Scripting.Dictionary")
        nPick = 0
        ReDim picked(0 To nDg + 1)
        For d = 1 To nDg
            If Mid$(dgDays(d), day + 1, 1) = "Y" Then
                slot = msFound(pick, dgKey(d))
                If slot = 0 Then
                    nPick = nPick + 1
                    slot = nPick
                    pick.Add dgKey(d), slot
                End If
                old = picked(slot)
                If old = 0 Then
                    picked(slot) = d
                ElseIf msRank(dgPlan(d)) > msRank(dgPlan(old)) Or (msRank(dgPlan(d)) = msRank(dgPlan(old)) And _
                                                                   msValidDays(d) > msValidDays(old)) Then
                    picked(slot) = d
                End If
            End If
        Next d
        For slot = 1 To nPick
            nBest = nBest + 1
            bestDay(nBest) = day
            bestDg(nBest) = picked(slot)
            sortKey(nBest) = CStr(day) & vbTab & dgKey(picked(slot))
        Next slot
    Next day
    For i = 2 To nBest                                  ' (by day, then diagram, as check() goes through them)
        t = sortKey(i): td = bestDg(i): d = bestDay(i)
        j = i - 1
        Do While j >= 1
            If StrComp(sortKey(j), t, vbBinaryCompare) > 0 Then
                sortKey(j + 1) = sortKey(j): bestDg(j + 1) = bestDg(j): bestDay(j + 1) = bestDay(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        sortKey(j + 1) = t: bestDg(j + 1) = td: bestDay(j + 1) = d
    Next i
End Sub

' --------------------------------------------------------------------------- the checks
Private Function msActs(d As Long, after As Long) As String
    ' The activities where diagram d stands after `after` of its moves, as '|ID|ID|'.
    Dim i As Long, s As String
    For i = dgStop0(d) To dgStop0(d) + dgStopN(d) - 1
        If stAfter(i) = after Then s = s & Mid$(stIds(i), 1, Len(stIds(i)) - 1)
    Next i
    msActs = s & "|"
End Function

Private Function msHas(acts As String, k As Long) As Boolean
    Select Case k
        Case K_STABLED: msHas = InStr(acts, "|STABLD|") > 0
        Case K_CET: msHas = InStr(acts, "|CET|") > 0
        Case K_WASH: msHas = InStr(acts, "|WASH|") > 0
        Case K_ATTACH: msHas = InStr(acts, "|ATTACH|") > 0 Or InStr(acts, "|ATTTT|") > 0
        Case K_DETACH: msHas = InStr(acts, "|DETACH|") > 0 Or InStr(acts, "|DETTT|") > 0
    End Select
End Function

Private Function msRoad(m As Long, loc As String, arriving As Boolean) As String
    ' The platform or road move m's train uses at `loc`: its last call there arriving, its first leaving
    ' (xmlread.platform).
    Dim lines As Variant, i As Long, parts As Variant, got As String, seen As Boolean
    If Not trainSlot.Exists(mvKey(m)) Then Exit Function
    lines = Split(trainCalls(trainSlot.Item(mvKey(m))), vbLf)
    For i = 0 To UBound(lines)
        If lines(i) <> "" Then
            parts = Split(lines(i), vbTab)
            If parts(0) = loc Then
                If Not seen Or arriving Then got = parts(1)
                seen = True
                If Not arriving Then Exit For
            End If
        End If
    Next i
    msRoad = got
End Function

Private Sub msCheck(xmlPath As String)
    ' activities.check(): STABLD where a diagram ends, ATTACH or DETACH where its formation changes within the day,
    ' then the nights at the berth (msNights), one line for the days that share a problem; then tidied.
    Dim groups As Object, i As Long, n As Long, ua As Long, ub As Long
    Dim d As Long, day As Long, first As Long, last As Long, acts As String, b As Long, a As Long, loc As String
    Set groups = CreateObject("Scripting.Dictionary")
    ReDim gRows(0 To 15): ReDim gDays(0 To 15)
    nG = 0
    For n = 1 To nBest
        d = bestDg(n): day = bestDay(n)
        If dgMoveN(d) > 0 Then
            first = dgMove0(d)
            last = first + dgMoveN(d) - 1
            If Not msHas(msActs(d, dgMoveN(d)), K_STABLED) Then
                msGroup groups, day, Array("Whole timetable", K_STABLED, dgKey(d), "", mvTo(last), _
                        msRoad(last, mvTo(last), True), mvTrain(last), "", "It ends here with no STABLD.", True, "")
            End If
            For i = 1 To dgMoveN(d) - 1
                b = first + i - 1: a = first + i
                acts = msActs(d, i)
                loc = mvFrom(a)
                ua = msUnitsOn(day, d, a)
                ub = msUnitsOn(day, d, b)
                If ua > ub And Not msHas(acts, K_ATTACH) Then
                    msGroup groups, day, Array("Whole timetable", K_ATTACH, dgKey(d), "", loc, _
                            msRoad(a, loc, False), mvTrain(b), mvTrain(a), "It comes in as " & ub & _
                            " and leaves as " & ua & " units, with no ATTACH.", False, "")
                ElseIf ua < ub And Not msHas(acts, K_DETACH) Then
                    msGroup groups, day, Array("Whole timetable", K_DETACH, dgKey(d), "", loc, _
                            msRoad(b, loc, True), mvTrain(b), mvTrain(a), "It comes in as " & ub & _
                            " and leaves as " & ua & " units, with no DETACH.", True, "")
                End If
            Next i
        End If
    Next n
    msNights xmlPath, groups
    Dim t As Variant
    For i = 1 To nG
        t = gRows(i)
        t(F_DAYS) = msDayWords(gDays(i))
        t(F_AT) = gDays(i)
        gRows(i) = t
    Next i
    msTidy gRows, nG
End Sub

Private Sub msNights(xmlPath As String, groups As Object)
    ' activities.check at the berth overnight, by each unit's next-day working in Attune's notes as the chart check
    ' finds them (ChartIssues.NextDayLinks): ATTACH or DETACH where it berths as more or fewer units than it leaves
    ' as (with none in any diagram of either formation there), and CET where CET is done on its road and it stands
    ' within the reach the plan's own CET has there (or, where the chart gives it, 'Max 12 CET', the cars it
    ' reaches), with none.
    Dim links As Variant, lk As Variant, at As Object, i As Long, j As Long, da As Long, dn As Long, o As Long
    Dim acts() As String, together() As String, usable() As Boolean, nL As Long, k As Variant, rk As String
    Dim rKey() As String, rMost() As Long, nR As Long, most As Long, stated As Long, cars As Long
    Dim came As Long, goes As Long, loc As String, road As String, pos As Long, hit As Boolean
    links = NextDayLinks(xmlPath)
    If IsEmpty(links) Then Exit Sub
    nL = UBound(links) + 1
    If nL = 0 Then Exit Sub
    Set at = CreateObject("Scripting.Dictionary")      ' "day|diagram" -> the diagram that runs then
    For i = 1 To nBest
        at.Add bestDay(i) & "|" & dgKey(bestDg(i)), bestDg(i)
    Next i
    ReDim acts(0 To nL): ReDim together(0 To nL): ReDim usable(0 To nL): ReDim rKey(0 To nL): ReDim rMost(0 To nL)
    For i = 0 To nL - 1
        lk = links(i)
        da = 0
        dn = 0
        If at.Exists(lk(0) & "|" & lk(1)) Then da = at.Item(lk(0) & "|" & lk(1))
        If lk(6) <> "" Then
            If at.Exists(lk(5) & "|" & lk(6)) Then dn = at.Item(lk(5) & "|" & lk(6))
        End If
        If da > 0 And dn > 0 Then
            If dgMoveN(da) > 0 And dgMoveN(dn) > 0 Then usable(i) = True
        End If
        If usable(i) Then
            acts(i) = msActs(da, dgMoveN(da)) & msActs(dn, 0)
            together(i) = acts(i)                          ' (an attach or detach may be in any of the formation's)
            For Each k In msCoupledOn(CLng(lk(5)), dn, dgMove0(dn))
                If at.Exists(lk(5) & "|" & k) Then
                    o = at.Item(lk(5) & "|" & k)
                    together(i) = together(i) & msActs(o, 0)
                End If
            Next k
            For Each k In msCoupledOn(CLng(lk(0)), da, dgMove0(da) + dgMoveN(da) - 1)
                If at.Exists(lk(0) & "|" & k) Then
                    o = at.Item(lk(0) & "|" & k)
                    together(i) = together(i) & msActs(o, dgMoveN(o))
                End If
            Next k
            If msHas(acts(i), K_CET) And CStr(lk(3)) <> "" And CLng(lk(4)) > 0 Then
                If msCanCet(CStr(lk(2)), CStr(lk(3))) <> 0 Then
                    rk = lk(2) & vbTab & lk(3)
                    hit = False
                    For j = 0 To nR - 1
                        If rKey(j) = rk Then
                            hit = True
                            If CLng(lk(4)) > rMost(j) Then rMost(j) = CLng(lk(4))
                        End If
                    Next j
                    If Not hit Then
                        rKey(nR) = rk
                        rMost(nR) = CLng(lk(4))
                        nR = nR + 1
                    End If
                End If
            End If
        End If
    Next i
    For i = 0 To nL - 1
        If usable(i) Then
            lk = links(i)
            da = at.Item(lk(0) & "|" & lk(1))
            dn = at.Item(lk(5) & "|" & lk(6))
            loc = CStr(lk(2))
            road = CStr(lk(3))
            pos = CLng(lk(4))
            came = msUnitsOn(CLng(lk(0)), da, dgMove0(da) + dgMoveN(da) - 1)
            goes = msUnitsOn(CLng(lk(5)), dn, dgMove0(dn))
            If goes > came And Not msHas(together(i), K_ATTACH) Then
                msGroup groups, CLng(lk(0)), Array("Whole timetable", K_ATTACH, dgKey(da), "", loc, road, _
                        CStr(lk(7)), CStr(lk(8)), "It berths as " & came & " and leaves as " & goes & _
                        " units, with no ATTACH.", True, "")
            ElseIf goes < came And Not msHas(together(i), K_DETACH) Then
                msGroup groups, CLng(lk(0)), Array("Whole timetable", K_DETACH, dgKey(da), "", loc, road, _
                        CStr(lk(7)), CStr(lk(8)), "It berths as " & came & " and leaves as " & goes & _
                        " units, with no DETACH.", True, "")
            End If
            most = 0
            rk = loc & vbTab & road
            For j = 0 To nR - 1
                If rKey(j) = rk Then most = rMost(j)
            Next j
            stated = msStatedReach(loc, road)
            cars = msCars(dgFleet(da))
            If stated > 0 And cars > 0 And pos > 0 Then  ' (the chart's 'Max 12 CET': the cars it reaches)
                most = stated \ cars
                If most < 1 Then most = 1
            End If
            If msCanCet(loc, road) = 0 Then most = 0
            If most > 0 And pos > 0 Then
                If pos <= most And Not msHas(acts(i), K_CET) Then
                    msGroup groups, CLng(lk(0)), Array("Whole timetable", K_CET, dgKey(da), "", loc, road, _
                            CStr(lk(7)), CStr(lk(8)), "CET is done on this road up to " & msPlaceWord(most) & _
                            " from the end units leave by; this unit stands " & msPlaceWord(pos) & ", with no CET.", _
                            True, "")
                End If
            End If
        End If
    Next i
End Sub

Private Sub msGroup(groups As Object, day As Long, row As Variant)
    Dim k As String, i As Long
    k = row(F_KIND) & vbTab & row(F_KEY) & vbTab & row(F_LOC) & vbTab & row(F_ROAD) & vbTab & row(F_IN) & vbTab & _
        row(F_OUT) & vbTab & row(F_WHY) & vbTab & row(F_ENDS)
    If groups.Exists(k) Then
        i = groups.Item(k)
    Else
        nG = nG + 1
        If nG > UBound(gRows) Then
            ReDim Preserve gRows(0 To 2 * nG): ReDim Preserve gDays(0 To 2 * nG)
        End If
        gRows(nG) = row
        gDays(nG) = "NNNNNNN"
        groups.Add k, nG
        i = nG
    End If
    Mid$(gDays(i), day + 1, 1) = "Y"
End Sub

Private Sub msAcrossVersions()
    ' activities.across_versions(): CET and WASH missing where another version of the same stand (the same diagram
    ' on other days, or the same train in another diagram, at the same place) has it on the same road, and this one
    ' stands as long or longer (overnight as long as any); CET only where it can be done there, WASH only where a
    ' washer can be (msMayHave).
    Dim sDg() As Long, sLoc() As String, sRoad() As String, sIn() As String, sOut() As String, sLen() As Long
    Dim sHasLen() As Boolean, sActs() As String, sEnds() As Boolean, nS As Long
    Dim groups As Object, d As Long, i As Long, n As Long, bm As Long, am As Long, hm As Long
    Dim loc As String, ids As Variant, kind As Long, x As Variant, y As Variant, h As Long
    Dim rows() As Variant, nR As Long, other As String, ok As Boolean, gk As String
    Set groups = CreateObject("Scripting.Dictionary")
    ReDim mem(0 To 15)
    nMem = 0
    ReDim sDg(0 To 15): ReDim sLoc(0 To 15): ReDim sRoad(0 To 15): ReDim sIn(0 To 15): ReDim sOut(0 To 15)
    ReDim sLen(0 To 15): ReDim sHasLen(0 To 15): ReDim sActs(0 To 15): ReDim sEnds(0 To 15)
    ReDim rows(0 To 15)
    For d = 1 To nDg
        For i = 0 To dgMoveN(d)
            bm = 0: am = 0
            If i > 0 Then bm = dgMove0(d) + i - 1
            If i < dgMoveN(d) Then am = dgMove0(d) + i
            If bm > 0 Then
                loc = mvTo(bm)
            ElseIf am > 0 Then
                loc = mvFrom(am)
            Else
                loc = ""
            End If
            If loc <> "" Then
                nS = nS + 1
                If nS > UBound(sDg) Then
                    n = 2 * nS
                    ReDim Preserve sDg(0 To n): ReDim Preserve sLoc(0 To n): ReDim Preserve sRoad(0 To n)
                    ReDim Preserve sIn(0 To n): ReDim Preserve sOut(0 To n): ReDim Preserve sLen(0 To n)
                    ReDim Preserve sHasLen(0 To n): ReDim Preserve sActs(0 To n): ReDim Preserve sEnds(0 To n)
                End If
                sDg(nS) = d: sLoc(nS) = loc
                If bm > 0 Then
                    sRoad(nS) = msRoad(bm, loc, True)
                Else
                    sRoad(nS) = msRoad(am, loc, False)
                End If
                sIn(nS) = "": sOut(nS) = ""
                If bm > 0 Then sIn(nS) = mvTrain(bm)
                If am > 0 Then sOut(nS) = mvTrain(am)
                sHasLen(nS) = (bm > 0 And am > 0)
                If sHasLen(nS) Then sLen(nS) = mvDep(am) - mvArr(bm)
                sActs(nS) = msActs(d, i)
                sEnds(nS) = (am = 0)
                If sIn(nS) <> "" Then
                    gk = "2" & vbTab & loc & vbTab & sIn(nS)
                Else
                    gk = "3" & vbTab & loc & vbTab & vbTab & sOut(nS)
                End If
                msMember groups, gk, nS
                msMember groups, "4" & vbTab & loc & vbTab & "#" & vbTab & dgKey(d) & vbTab & sOut(nS), nS
            End If
        Next i
    Next d
    For i = 1 To nMem
        ids = Split(Mid$(mem(i), 2), ",")
        For kind = K_CET To K_WASH
            For Each x In ids
                n = CLng(x)
                If Not msHas(sActs(n), kind) And msMayHave(kind, sLoc(n), sRoad(n)) Then
                    h = 0
                    For Each y In ids
                        hm = CLng(y)
                        If msHas(sActs(hm), kind) And h = 0 Then
                            ok = (sRoad(hm) = sRoad(n) And sDg(hm) <> sDg(n))
                            If ok And sHasLen(n) Then ok = sHasLen(hm) And sLen(n) >= sLen(hm)
                            If ok Then h = hm
                        End If
                    Next y
                    If h > 0 Then
                        If dgKey(sDg(h)) = dgKey(sDg(n)) Then other = "the same diagram" Else other = dgKey(sDg(h))
                        nR = nR + 1
                        If nR > UBound(rows) Then
                            ReDim Preserve rows(0 To 2 * nR)
                        End If
                        rows(nR) = Array("Across versions", kind, dgKey(sDg(n)), msDayWords(dgDays(sDg(n))), sLoc(n), _
                                         sRoad(n), sIn(n), sOut(n), other & " has " & IIf(kind = K_CET, "CET", "WASH") & _
                                         " here on " & msDayWords(dgDays(sDg(h))) & msDates(sDg(h)) & _
                                         ", standing as long or less; this version" & msDates(sDg(n)) & " has none.", _
                                         sEnds(n), dgDays(sDg(n)))
                    End If
                End If
            Next x
        Next kind
    Next i
    msTidy rows, nR
End Sub

Private Sub msMember(groups As Object, gk As String, n As Long)
    Dim i As Long
    i = msFound(groups, gk)
    If i = 0 Then
        nMem = nMem + 1
        i = nMem
        groups.Add gk, i
    End If
    If i > UBound(mem) Then
        ReDim Preserve mem(0 To 2 * i)
    End If
    mem(i) = mem(i) & "," & n
End Sub

Private Function msLater(x As Variant, y As Variant) As Boolean
    ' activities.tidy's order: location, kind, diagram, days, train in.
    Dim c As Long
    c = StrComp(x(F_LOC), y(F_LOC), vbBinaryCompare)
    If c = 0 Then c = Sgn(x(F_KIND) - y(F_KIND))
    If c = 0 Then c = StrComp(x(F_KEY), y(F_KEY), vbBinaryCompare)
    If c = 0 Then c = StrComp(x(F_DAYS), y(F_DAYS), vbBinaryCompare)
    If c = 0 Then c = StrComp(x(F_IN), y(F_IN), vbBinaryCompare)
    msLater = (c > 0)
End Function

Private Sub msTidy(rows() As Variant, n As Long)
    ' Each problem once (activities.tidy), added to the findings in order.
    Dim i As Long, j As Long, t As Variant, seen As Object, sig As String
    For i = 2 To n
        t = rows(i)
        j = i - 1
        Do While j >= 1
            If msLater(rows(j), t) Then
                rows(j + 1) = rows(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        rows(j + 1) = t
    Next i
    Set seen = CreateObject("Scripting.Dictionary")
    For i = 1 To n
        sig = rows(i)(F_KIND) & vbTab & rows(i)(F_KEY) & vbTab & rows(i)(F_DAYS) & vbTab & rows(i)(F_LOC) & vbTab & _
              rows(i)(F_IN) & vbTab & rows(i)(F_OUT)
        If Not seen.Exists(sig) Then
            seen.Add sig, 1
            nFound = nFound + 1
            ReDim Preserve found(0 To nFound)
            found(nFound) = rows(i)
        End If
    Next i
End Sub

Private Function msSummary() As String
    ' 'N activities could or should be in the diagrams and are not (1 stabled, 2 attach): see the Activities sheet.'
    ' (activities.summary; '' when none).
    Dim counts(0 To 4) As Long, i As Long, total As Long, s As String
    For i = 1 To nFound
        counts(found(i)(F_KIND)) = counts(found(i)(F_KIND)) + 1
    Next i
    For i = 0 To 4
        If counts(i) > 0 Then
            total = total + counts(i)
            s = s & IIf(s = "", "", ", ") & CStr(counts(i)) & " " & _
                IIf(i = K_CET, msKindName(i), LCase$(msKindName(i)))
        End If
    Next i
    If total = 0 Then Exit Function
    msSummary = Plural(total, "activity", "activities") & " could or should be in the diagrams and " & _
                IIf(total = 1, "is", "are") & " not (" & s & "): see the Activities sheet."
End Function

' --------------------------------------------------------------------------- where CET and washing can be done
Private Function msDataRows(kind As String) As Variant
    ' Every Data sheet row of a kind (rstools.stpmacro.data_lines), each its next five columns as text.
    Dim ws As Worksheet, r As Long, last As Long, out() As Variant, n As Long
    msDataRows = Array()
    On Error Resume Next
    Set ws = ThisWorkbook.Worksheets(DATA_SHEET)
    On Error GoTo 0
    If ws Is Nothing Then Exit Function
    last = LastRow(ws)
    ReDim out(0 To 0)
    For r = 1 To last
        If CStr(ws.Cells(r, 1).Value) = kind Then
            ReDim Preserve out(0 To n)
            out(n) = Array(CStr(ws.Cells(r, 2).Value), CStr(ws.Cells(r, 3).Value), CStr(ws.Cells(r, 4).Value), _
                           CStr(ws.Cells(r, 5).Value), CStr(ws.Cells(r, 6).Value))
            n = n + 1
        End If
    Next r
    If n > 0 Then
        msDataRows = out
    End If
End Function

Private Function msIsLetter(ch As String) As Boolean
    msIsLetter = (Len(ch) = 1 And ch >= "a" And ch <= "z")
End Function

Private Function msIsDigit(ch As String) As Boolean
    msIsDigit = (Len(ch) = 1 And ch >= "0" And ch <= "9")
End Function

Private Function msAllDigits(t As String) As Boolean
    Dim i As Long
    If t = "" Then Exit Function
    For i = 1 To Len(t)
        If Not msIsDigit(Mid$(t, i, 1)) Then Exit Function
    Next i
    msAllDigits = True
End Function

Private Function msSame(w As String) As String
    ' rules._SAME: an abbreviation made whole ('sdg' -> 'siding').
    Dim p As Long, rest As String
    msSame = w
    p = InStr(wdSame, "|" & w & "=")
    If p > 0 Then
        rest = Mid$(wdSame, p + Len(w) + 2)
        msSame = Left$(rest, InStr(rest, "|") - 1)
    End If
End Function

Private Function msTokens(ByVal t As String) As Variant
    ' A lower-case text split at everything but a-z and 0-9 (re.split(r"[^a-z0-9]+", ...), blanks left out).
    Dim i As Long, ch As String, cur As String, out As String
    For i = 1 To Len(t)
        ch = Mid$(t, i, 1)
        If msIsLetter(ch) Or msIsDigit(ch) Then
            cur = cur & ch
        ElseIf cur <> "" Then
            out = out & cur & " "
            cur = ""
        End If
    Next i
    If cur <> "" Then out = out & cur & " "
    If out = "" Then
        msTokens = Array()
    Else
        msTokens = Split(Trim$(out), " ")
    End If
End Function

Private Function msWords(ByVal text As String) As String
    ' rules.words: a name's words, abbreviations made whole and little words left out, as "|word|word|".
    Dim t As String, i As Long, ch As String, u As String, x As Variant, w As String, out As String
    t = LCase$(Replace(text, ChrW(8217), "'"))
    For i = 1 To Len(t)              ' (a space between a letter and a number, and a number and two letters)
        ch = Mid$(t, i, 1)
        If i > 1 Then
            If msIsLetter(Mid$(t, i - 1, 1)) And msIsDigit(ch) Then
                u = u & " "
            ElseIf msIsDigit(Mid$(t, i - 1, 1)) And msIsLetter(ch) Then
                If msIsLetter(Mid$(t, i + 1, 1)) Then u = u & " "
            End If
        End If
        u = u & ch
    Next i
    out = "|"
    For Each x In msTokens(u)
        w = CStr(x)
        If Not msAllDigits(w) Then
            If Len(w) > 1 Then
                If msAllDigits(Left$(w, Len(w) - 1)) Then w = Right$(w, 1)      ' ('3a': a number and its part)
            End If
            w = msSame(w)
            If InStr(wdNot, "|" & w & "|") = 0 And InStr(out, "|" & w & "|") = 0 Then out = out & w & "|"
        End If
    Next x
    msWords = out
End Function

Private Function msFirstWord(ByVal name As String) As String
    ' rules.roads_of's first(): a name's first word, made whole.
    Dim x As Variant
    For Each x In msTokens(LCase$(name))
        msFirstWord = msSame(CStr(x))
        Exit Function
    Next x
End Function

Private Function msCodeWords(ByVal code As String) As String
    ' rules.code_words: an XML platform or road code's words ('4' -> platform, 'S2' -> siding, 'UGL' -> up goods
    ' loop), as "|word|".
    Dim c As String, i As Long, j As Long, n As Long, named As String, p As Long, rest As String, x As Variant
    c = UCase$(Trim$(code))
    n = Len(c)
    i = 1
    Do While i <= n
        If Not msIsDigit(Mid$(c, i, 1)) Then Exit Do
        i = i + 1
    Loop
    If i > 1 And (i > n Or (i = n And msIsLetter(LCase$(Mid$(c, n, 1))))) Then
        msCodeWords = "|platform|"
        Exit Function
    End If
    named = ""
    j = 1
    Do While j <= n
        If Not msIsLetter(LCase$(Mid$(c, j, 1))) Then Exit Do
        j = j + 1
    Loop
    i = j
    Do While i <= n
        If Not msIsDigit(Mid$(c, i, 1)) Then Exit Do
        i = i + 1
    Loop
    If j > 1 And i > j And (i > n Or (i = n And msIsLetter(LCase$(Mid$(c, n, 1))))) Then
        c = Left$(c, j - 1)
        If Left$(c, 1) = "S" Then
            named = "siding"
        Else
            named = LCase$(c)
        End If
    Else
        named = LCase$(c)
    End If
    p = InStr(wdCode, "|" & c & "=")
    If p > 0 Then
        rest = Mid$(wdCode, p + Len(c) + 2)
        named = Left$(rest, InStr(rest, "|") - 1)
    End If
    msCodeWords = "|"
    For Each x In Split(named, " ")
        If x <> "" Then msCodeWords = msCodeWords & x & "|"
    Next x
End Function

Private Sub msLoadFacilities()
    ' rules.prepare's Facilities with no TPR or rule book chosen: the built-in berthing chart's CET roads and
    ' washers (the Data sheet's 'facility' rows) placed on the platforms and roads the XML's units use (roads_of,
    ' place_all, at_place, facilities). Shunt times for washing and CET on the way in come only from a rule book.
    Dim pairs As Object, prTip() As String, prCode() As String, nPr As Long, d As Long, m As Long, j As Long
    Dim labels As Variant, x As Variant, y As Variant, tip As String, code As String, name As String, pw As String
    Dim fn As String, labelled As Boolean, got As String, star As Boolean, tips As String, c As Variant, n As Long
    Dim k As Long, hit As Boolean, one As Variant
    fcCetRoads = "|": fcCetNamed = "|": fcWash = "|": fcWashRead = False
    nFcReach = 0
    ReDim fcReachKey(0 To 15): ReDim fcReach(0 To 15)
    wdSame = "|": wdNot = "|": wdGeneric = "|": wdSide = "|": wdCode = "|": wdCars = "|"
    For Each x In msDataRows("word")
        Select Case x(0)
            Case "same": wdSame = wdSame & x(1) & "=" & x(2) & "|"
            Case "not": wdNot = wdNot & x(1) & "|"
            Case "generic": wdGeneric = wdGeneric & x(1) & "|"
            Case "side": wdSide = wdSide & x(1) & "|"
            Case "code": wdCode = wdCode & x(1) & "=" & x(2) & "|"
        End Select
    Next x
    For Each x In msDataRows("cars")
        wdCars = wdCars & x(0) & "=" & x(1) & "|"
    Next x
    ' the platforms and roads the XML's units use, every version (rules.prepare's pairs)
    Set pairs = CreateObject("Scripting.Dictionary")
    ReDim prTip(0 To 63): ReDim prCode(0 To 63)
    For d = 1 To nDg
        For m = dgMove0(d) To dgMove0(d) + dgMoveN(d) - 1
            For j = 0 To 1
                If j = 0 Then
                    tip = mvTo(m)
                    code = msRoad(m, tip, True)
                Else
                    tip = mvFrom(m)
                    code = msRoad(m, tip, False)
                End If
                If tip <> "" Then
                    If Not pairs.Exists(tip & vbTab & code) Then
                        pairs.Add tip & vbTab & code, nPr
                        If nPr > UBound(prTip) Then
                            ReDim Preserve prTip(0 To 2 * nPr): ReDim Preserve prCode(0 To 2 * nPr)
                        End If
                        prTip(nPr) = tip
                        prCode(nPr) = code
                        nPr = nPr + 1
                    End If
                End If
            Next j
        Next m
    Next d
    ' each as a road: by the chart's own name for it where its berth list has one (rules.roads_of)
    labels = msDataRows("label")
    nRd = 0
    ReDim rdTip(0 To nPr + 1): ReDim rdPlace(0 To nPr + 1): ReDim rdOwn(0 To nPr + 1): ReDim rdFirsts(0 To nPr + 1)
    For j = 0 To nPr - 1
        tip = prTip(j)
        code = prCode(j)
        name = msPlace(tip)
        pw = msWords(name)
        fn = msFirstWord(name)
        labelled = False
        For Each x In labels
            If x(0) = tip And (x(1) = code Or x(1) = "*") Then
                msAddRoad tip, msWords(x(2)) & pw, msWords(x(3)) & IIf(code = "", pw, ""), _
                          "|" & msFirstWord(CStr(x(2))) & "|" & fn & "|"
                labelled = True
            End If
        Next x
        If Not labelled Then
            If code = "" Then
                msAddRoad tip, pw, pw, "|" & fn & "|"
            Else
                msAddRoad tip, pw, msCodeWords(code), "|" & fn & "|"
            End If
        End If
    Next j
    ' each rule placed, and what it says (rules.place_all, facilities)
    For Each x In msDataRows("facility")
        tip = x(2)
        got = "|"
        star = False
        For Each c In Split(x(3), ";")
            If c = "*" Then
                star = True
            ElseIf c <> "" Then
                got = got & tip & vbTab & c & "|"
            End If
        Next c
        If star Then
            hit = False
            For j = 0 To nPr - 1
                If prTip(j) = tip Then
                    got = got & tip & vbTab & prCode(j) & "|"
                    hit = True
                End If
            Next j
            If Not hit Then got = got & tip & vbTab & "|"
        End If
        tips = msAtPlace(CStr(x(1))) & tip & "|"
        Select Case x(0)
            Case "cet_road"
                If got <> "|" Then
                    fcCetRoads = fcCetRoads & got
                    fcCetNamed = fcCetNamed & tips
                    n = Val(x(4))
                    If n > 0 Then
                        For Each one In Split(Mid$(got, 2, Len(got) - 2), "|")
                            hit = False
                            For k = 0 To nFcReach - 1
                                If fcReachKey(k) = one Then
                                    hit = True
                                    If n > fcReach(k) Then fcReach(k) = n
                                End If
                            Next k
                            If Not hit Then
                                If nFcReach > UBound(fcReachKey) Then
                                    ReDim Preserve fcReachKey(0 To 2 * nFcReach): ReDim Preserve fcReach(0 To 2 * nFcReach)
                                End If
                                fcReachKey(nFcReach) = one
                                fcReach(nFcReach) = n
                                nFcReach = nFcReach + 1
                            End If
                        Next one
                    End If
                End If
            Case "wash_at"
                fcWashRead = True
                fcWash = fcWash & tips
        End Select
    Next x
End Sub

Private Sub msAddRoad(tip As String, place As String, own As String, firsts As String)
    If nRd > UBound(rdTip) Then
        ReDim Preserve rdTip(0 To 2 * nRd): ReDim Preserve rdPlace(0 To 2 * nRd)
        ReDim Preserve rdOwn(0 To 2 * nRd): ReDim Preserve rdFirsts(0 To 2 * nRd)
    End If
    rdTip(nRd) = tip
    rdPlace(nRd) = place
    rdOwn(nRd) = own
    rdFirsts(nRd) = firsts
    nRd = nRd + 1
End Sub

Private Function msAtPlace(place As String) As String
    ' rules.at_place: every TIPLOC of a place, in a source's words, found by its first word ("|TIPLOC|").
    Dim pw As String, first As String, x As Variant, need As String, i As Long, ok As Boolean, out As String
    pw = msWords(place)
    For Each x In msTokens(LCase$(place))
        If first = "" And InStr(pw, "|" & msSame(CStr(x)) & "|") > 0 Then first = msSame(CStr(x))
    Next x
    out = "|"
    If first <> "" Then
        For Each x In Split(Mid$(pw, 2), "|")
            If x <> "" And InStr(wdGeneric, "|" & x & "|") = 0 And InStr(wdSide, "|" & x & "|") = 0 Then
                need = need & x & "|"
            End If
        Next x
        For i = 0 To nRd - 1
            If InStr(rdFirsts(i), "|" & first & "|") > 0 Then
                ok = True
                For Each x In Split(need, "|")
                    If x <> "" Then
                        If InStr(rdPlace(i) & rdOwn(i), "|" & x & "|") = 0 Then ok = False
                    End If
                Next x
                If ok And InStr(out, "|" & rdTip(i) & "|") = 0 Then out = out & rdTip(i) & "|"
            End If
        Next i
    End If
    msAtPlace = out
End Function

Private Function msCanCet(loc As String, road As String) As Long
    ' Facilities.can_cet: 1 on a CET road, 0 at a place whose CET roads are named on any other, -1 where no source
    ' says (CET done on the way in is a rule book's).
    msCanCet = -1
    If InStr(fcCetNamed, "|" & loc & "|") > 0 Then
        If InStr(fcCetRoads, "|" & loc & vbTab & road & "|") > 0 Then
            msCanCet = 1
        Else
            msCanCet = 0
        End If
    End If
End Function

Private Function msCanWash(loc As String) As Long
    ' Facilities.can_wash: 1 at a place with a washer, 0 elsewhere once a source names washers, -1 where none does.
    msCanWash = -1
    If InStr(fcWash, "|" & loc & "|") > 0 Then
        msCanWash = 1
    ElseIf fcWashRead Then
        msCanWash = 0
    End If
End Function

Private Function msMayHave(kind As Long, loc As String, road As String) As Boolean
    ' Whether across_versions looks for CET or WASH at a stand there.
    msMayHave = True
    If kind = K_CET Then
        If msCanCet(loc, road) = 0 Then msMayHave = False
    ElseIf kind = K_WASH Then
        If msCanWash(loc) = 0 Then msMayHave = False
    End If
End Function

Private Function msStatedReach(loc As String, road As String) As Long
    ' Facilities.cet_reach: the cars the chart says CET reaches on a road ('Max 12 CET'), 0 when none.
    Dim k As Long
    For k = 0 To nFcReach - 1
        If fcReachKey(k) = loc & vbTab & road Then msStatedReach = fcReach(k)
    Next k
End Function

Private Function msCars(fleet As String) As Long
    ' berthing.chart.Units: a unit type's cars from the fleet table, 0 when not known.
    Dim p As Long, rest As String
    If fleet = "" Or UCase$(fleet) = "MAINT" Then Exit Function
    p = InStr(wdCars, "|" & fleet & "=")
    If p > 0 Then
        rest = Mid$(wdCars, p + Len(fleet) + 2)
        msCars = Val(Left$(rest, InStr(rest, "|") - 1))
    End If
End Function

' --------------------------------------------------------------------------- the outputs
Private Function msOutPath(source As String, outFolder As String, suffix As String) As String
    Dim sep As String
    sep = Application.PathSeparator
    If outFolder = "" Then
        msOutPath = NewPath(source, suffix)
    Else
        If Right$(outFolder, 1) = sep Then
            msOutPath = NewPath(outFolder & Mid$(source, InStrRev(source, sep) + 1), suffix)
        Else
            msOutPath = NewPath(outFolder & sep & Mid$(source, InStrRev(source, sep) + 1), suffix)
        End If
    End If
End Function

Private Function msNoteLine(i As Long) As String
    ' The line the app's berthing chart puts in its Notes for a missing activity (berthing.engine._mark_activities).
    Dim s As String
    s = msPlace(found(i)(F_LOC))
    If found(i)(F_ROAD) <> "" Then s = s & ", " & found(i)(F_ROAD)
    s = s & ", " & found(i)(F_DAYS) & ": " & found(i)(F_KEY) & " ("
    If found(i)(F_IN) <> "" And found(i)(F_OUT) <> "" Then
        s = s & found(i)(F_IN) & " to " & found(i)(F_OUT)
    Else
        s = s & found(i)(F_IN) & found(i)(F_OUT)
    End If
    msNoteLine = s & "): " & msKindName(found(i)(F_KIND)) & " " & ChrW(8211) & " " & found(i)(F_WHY)
End Function

Private Function msWriteList(xmlPath As String, outFolder As String) As String
    ' The Activities sheet (the app's heading, columns and colours) in a new workbook; its path.
    Dim wb As Workbook, ws As Worksheet, i As Long, c As Long, heads As Variant, path As String
    Set wb = Workbooks.Add
    Set ws = wb.Worksheets(1)
    ws.Name = "Activities"
    ws.Cells(1, 1).Value = "Activities the diagrams could or should have"
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Size = 13
    ws.Cells(2, 1).Value = "STABLD where a diagram ends; ATTACH or DETACH where its formation changes within the " & _
        "day; CET or WASH where another version of the same stand has it and this one stands as long, at the same " & _
        "place and road."
    ws.Cells(2, 1).Font.Italic = True
    heads = Array("Part", "Problem", "Location", "TIPLOC", "Platform or road", "Diagram", "Days", "Train in", _
                  "Train out", "Why")
    For c = 0 To 9
        ws.Cells(3, c + 1).Value = heads(c)
        ws.Cells(3, c + 1).Font.Bold = True
    Next c
    If nFound = 0 Then ws.Cells(4, 1).Value = "None identified"
    For i = 1 To nFound
        ws.Range(ws.Cells(i + 3, 1), ws.Cells(i + 3, 10)).NumberFormat = "@"
        ws.Cells(i + 3, 1).Value = found(i)(F_PART)
        ws.Cells(i + 3, 2).Value = msKindName(found(i)(F_KIND))
        ws.Cells(i + 3, 3).Value = msPlace(found(i)(F_LOC))
        ws.Cells(i + 3, 4).Value = found(i)(F_LOC)
        ws.Cells(i + 3, 5).Value = found(i)(F_ROAD)
        ws.Cells(i + 3, 6).Value = found(i)(F_KEY)
        ws.Cells(i + 3, 7).Value = found(i)(F_DAYS)
        ws.Cells(i + 3, 8).Value = found(i)(F_IN)
        ws.Cells(i + 3, 9).Value = found(i)(F_OUT)
        ws.Cells(i + 3, 10).Value = found(i)(F_WHY)
        ws.Range(ws.Cells(i + 3, 1), ws.Cells(i + 3, 10)).Interior.Color = HexColour(msColour(found(i)(F_KIND)))
    Next i
    ws.Columns(1).ColumnWidth = 18
    ws.Columns(3).ColumnWidth = 26
    ws.Columns(5).ColumnWidth = 14
    ws.Columns(10).ColumnWidth = 90
    path = msOutPath(xmlPath, outFolder, "missing activities")
    Application.DisplayAlerts = False
    wb.SaveAs path, 51
    Application.DisplayAlerts = True
    wb.Close False
    msWriteList = path
End Function

Private Function msMarkChart(chartPath As String, outFolder As String) As String
    ' A new copy of the LTP berthing chart marked as the app's chart marks missing activities
    ' (engine._mark_activities): for each diagram's arrival at, and departure from, its own berth, the first missing
    ' activity there in kind order. Each berth's label (placed by the Data sheet's berth list, as the chart check
    ' places them) is filled in its first one's colour, with a note of their lines as the chart's Notes word them.
    ' Its path.
    Dim firstOf As Object, k As Long, i As Long, day As Long, key As String, n As Long, d As Long, m As Long
    Dim shown() As Boolean, j As Long
    Dim lines() As String, nLines As Long, wb As Workbook, ws As Worksheet, sh As Worksheet, rr As Long
    Dim sheetName As String, lbl As String, c As Range, saved As String
    Set firstOf = CreateObject("Scripting.Dictionary")
    For k = K_STABLED To K_DETACH
        For i = 1 To nFound
            If found(i)(F_KIND) = k Then
                For day = 0 To 6
                    If Mid$(found(i)(F_AT), day + 1, 1) = "Y" Then
                        key = day & "|" & found(i)(F_KEY) & "|" & IIf(found(i)(F_ENDS), "1", "0") & "|" & _
                              found(i)(F_LOC)
                        If Not firstOf.Exists(key) Then firstOf.Add key, i
                    End If
                Next day
            End If
        Next i
    Next k
    ReDim shown(0 To nFound)
    ReDim bKey(0 To 15): ReDim bKind(0 To 15): ReDim bLines(0 To 15)
    nB = 0
    For n = 1 To nBest
        d = bestDg(n)
        day = bestDay(n)
        If dgMoveN(d) > 0 Then
            m = dgMove0(d) + dgMoveN(d) - 1             ' (where it arrives, then where it leaves from)
            key = day & "|" & dgKey(d) & "|1|" & mvTo(m)
            If firstOf.Exists(key) Then
                i = firstOf.Item(key)
                shown(i) = True
                msOnBerth BerthOnChart(mvTo(m), msRoad(m, mvTo(m), True)), i
            End If
            m = dgMove0(d)
            key = day & "|" & dgKey(d) & "|0|" & mvFrom(m)
            If firstOf.Exists(key) Then
                i = firstOf.Item(key)
                shown(i) = True
                msOnBerth BerthOnChart(mvFrom(m), msRoad(m, mvFrom(m), False)), i
            End If
        End If
    Next n
    ReDim lines(0 To nFound)
    For i = 1 To nFound
        If shown(i) Then
            lines(nLines) = msLineKey(i)
            nLines = nLines + 1
        End If
    Next i
    msSortText lines, nLines
    For i = 0 To nLines - 1
        chartLines = chartLines & IIf(i = 0, "", vbLf) & Mid$(lines(i), InStrRev(lines(i), Chr$(1)) + 1)
    Next i
    Set wb = Workbooks.Open(chartPath, False, True)
    For j = 0 To nB - 1
        sheetName = Left$(bKey(j), InStr(bKey(j), vbTab) - 1)
        lbl = Mid$(bKey(j), InStr(bKey(j), vbTab) + 1)
        Set ws = Nothing
        For Each sh In wb.Worksheets
            If ChartNorm(sh.Name) = ChartNorm(sheetName) Then
                Set ws = sh
                Exit For
            End If
        Next sh
        If Not ws Is Nothing Then
            For rr = 1 To LastRow(ws)
                If ChartNorm(CellText(ws.Cells(rr, 1).Value)) = ChartNorm(lbl) Then
                    Set c = ws.Cells(rr, 1)
                    c.Interior.Color = HexColour(msColour(bKind(j)))
                    Note c, bLines(j)
                    chartMarks = chartMarks & ws.Name & vbTab & CellText(c.Value) & vbTab & msColour(bKind(j)) & _
                                 vbTab & Replace(bLines(j), vbLf, " / ") & vbLf
                    Exit For
                End If
            Next rr
        End If
    Next j
    saved = msOutPath(chartPath, outFolder, "missing activities")
    Application.DisplayAlerts = False
    wb.SaveAs saved, 51                                ' (a new file: the planner's chart is opened read-only)
    Application.DisplayAlerts = True
    wb.Close False
    msMarkChart = saved
End Function

Private Sub msOnBerth(berth As Variant, i As Long)
    ' A shown missing activity on its berth: the berth's first kind and its lines (in the Notes' order).
    Dim k As String, j As Long, at As Long, keyed() As String, n As Long, x As Variant
    If IsEmpty(berth) Then Exit Sub
    k = berth(0) & vbTab & berth(1)
    at = -1
    For j = 0 To nB - 1
        If bKey(j) = k Then at = j
    Next j
    If at < 0 Then
        If nB > UBound(bKey) Then
            ReDim Preserve bKey(0 To 2 * nB): ReDim Preserve bKind(0 To 2 * nB): ReDim Preserve bLines(0 To 2 * nB)
        End If
        at = nB
        bKey(at) = k
        bKind(at) = found(i)(F_KIND)
        bLines(at) = ""
        nB = nB + 1
    End If
    If found(i)(F_KIND) < bKind(at) Then bKind(at) = found(i)(F_KIND)
    ' the lines, each once, sorted as the Notes sort them
    ReDim keyed(0 To 0)
    If bLines(at) <> "" Then
        For Each x In Split(bLines(at), vbLf)
            ReDim Preserve keyed(0 To n)
            keyed(n) = msTextKey(CStr(x))
            n = n + 1
        Next x
    End If
    For Each x In Split(bLines(at) & vbLf, vbLf)
        If x = msNoteLine(i) Then Exit Sub
    Next x
    ReDim Preserve keyed(0 To n)
    keyed(n) = msLineKey(i)
    n = n + 1
    msSortText keyed, n
    bLines(at) = ""
    For j = 0 To n - 1
        bLines(at) = bLines(at) & IIf(j = 0, "", vbLf) & Mid$(keyed(j), InStrRev(keyed(j), Chr$(1)) + 1)
    Next j
End Sub

Private Function msLineKey(i As Long) As String
    ' A finding's Notes line, after what the Notes sort by (place name, diagram, days).
    msLineKey = msPlace(found(i)(F_LOC)) & Chr$(1) & found(i)(F_KEY) & Chr$(1) & found(i)(F_DAYS) & Chr$(1) & _
                msNoteLine(i)
End Function

Private Function msTextKey(ByVal line As String) As String
    ' A line already on a berth, keyed again for sorting by its own words (place, diagram, days lead it).
    Dim i As Long
    For i = 1 To nFound
        If msNoteLine(i) = line Then
            msTextKey = msLineKey(i)
            Exit Function
        End If
    Next i
    msTextKey = line & Chr$(1) & Chr$(1) & Chr$(1) & line
End Function

Private Sub msSortText(items() As String, n As Long)
    Dim i As Long, j As Long, t As String
    For i = 1 To n - 1
        t = items(i)
        j = i - 1
        Do While j >= 0
            If StrComp(items(j), t, vbBinaryCompare) > 0 Then
                items(j + 1) = items(j)
                j = j - 1
            Else
                Exit Do
            End If
        Loop
        items(j + 1) = t
    Next i
End Sub

Private Function msSheetPlace(ws As Worksheet) As String
    ' The TIPLOC a CWN tab is for: its name's first word ('HOVEY36'), or the one in brackets in A1.
    Dim a As String, p As Long, q As Long
    a = CellText(ws.Cells(1, 1).Value)
    p = InStrRev(a, "(")
    q = InStrRev(a, ")")
    If p > 0 And q > p + 1 Then
        msSheetPlace = UCase$(Mid$(a, p + 1, q - p - 1))
    Else
        msSheetPlace = UCase$(Split(Trim$(ws.Name) & " ", " ")(0))
    End If
End Function

Private Function msMarkCwn(cwnPath As String, outFolder As String) As String
    ' A new copy of the CWN with each missing activity's train marked: the ID cell of the train it arrives on (or
    ' leaves on, for one at the start of a stand) on the location's tab (every tab when the location has none),
    ' filled in the kind's colour with a note of each line, as the chart's Notes word them. Its path.
    Dim wb As Workbook, ws As Worksheet, r As Long, c As Long, idCol As Long, head As Long, i As Long
    Dim rowsOf As Object, marks As Object, k As Long, x As Variant, parts As Variant, slot As Long
    Dim rowsText() As String, nRows As Long, noteText() As String, fillOf() As String, cellOf() As String, nMarks As Long
    Dim train As String, hits As String, here As String, addr As String, place As String, saved As String
    Set wb = Workbooks.Open(cwnPath, False, True)
    Set rowsOf = CreateObject("Scripting.Dictionary")     ' headcode -> "tab<TAB>row<TAB>col<TAB>TIPLOC" lines
    ReDim rowsText(0 To 63)
    For Each ws In wb.Worksheets
        head = 0: idCol = 0
        For r = 1 To 15
            For c = 1 To 30
                If UCase$(CellText(ws.Cells(r, c).Value)) = "ID" Then
                    head = r: idCol = c
                    Exit For
                End If
            Next c
            If head > 0 Then Exit For
        Next r
        If idCol > 0 Then
            place = msSheetPlace(ws)
            For r = head + 1 To LastRow(ws)
                train = UCase$(Left$(CellText(ws.Cells(r, idCol).Value), 4))
                If train <> "" Then
                    addr = ws.Name & vbTab & r & vbTab & idCol & vbTab & place & vbLf
                    slot = msFound(rowsOf, train)
                    If slot = 0 Then
                        nRows = nRows + 1
                        slot = nRows
                        rowsOf.Add train, slot
                    End If
                    If slot > UBound(rowsText) Then
                        ReDim Preserve rowsText(0 To 2 * slot)
                    End If
                    rowsText(slot) = rowsText(slot) & addr
                End If
            Next r
        End If
    Next ws
    Set marks = CreateObject("Scripting.Dictionary")      ' "tab<TAB>row<TAB>col" -> its slot (note, fill)
    ReDim noteText(0 To 63): ReDim fillOf(0 To 63): ReDim cellOf(0 To 63)
    For i = 1 To nFound
        If found(i)(F_ENDS) Then train = found(i)(F_IN) Else train = found(i)(F_OUT)
        If train = "" Then train = found(i)(F_IN) & found(i)(F_OUT)
        train = UCase$(Left$(train, 4))
        hits = "": here = ""
        If train <> "" And rowsOf.Exists(train) Then
            For Each x In Split(rowsText(rowsOf.Item(train)), vbLf)
                If x <> "" Then
                    parts = Split(x, vbTab)
                    addr = parts(0) & vbTab & parts(1) & vbTab & parts(2)
                    hits = hits & addr & vbLf
                    If parts(3) = UCase$(found(i)(F_LOC)) Then here = here & addr & vbLf
                End If
            Next x
        End If
        If here <> "" Then hits = here
        For Each x In Split(hits, vbLf)
            If x <> "" Then
                slot = msFound(marks, CStr(x))
                If slot = 0 Then
                    nMarks = nMarks + 1
                    slot = nMarks
                    marks.Add CStr(x), slot
                End If
                If slot > UBound(noteText) Then
                    ReDim Preserve noteText(0 To 2 * slot): ReDim Preserve fillOf(0 To 2 * slot)
                    ReDim Preserve cellOf(0 To 2 * slot)
                End If
                If noteText(slot) = "" Then
                    noteText(slot) = msNoteLine(i)
                    fillOf(slot) = msColour(found(i)(F_KIND))
                    cellOf(slot) = CStr(x)
                Else
                    noteText(slot) = noteText(slot) & vbLf & msNoteLine(i)
                End If
            End If
        Next x
    Next i
    For k = 1 To nMarks
        parts = Split(cellOf(k), vbTab)
        Set ws = wb.Worksheets(CStr(parts(0)))
        ws.Cells(CLng(parts(1)), CLng(parts(2))).Interior.Color = HexColour(fillOf(k))
        Note ws.Cells(CLng(parts(1)), CLng(parts(2))), noteText(k)
        cwnMarks = cwnMarks & parts(0) & vbTab & ws.Cells(CLng(parts(1)), CLng(parts(2))).Address(False, False) & _
                   vbTab & fillOf(k) & vbTab & Replace(noteText(k), vbLf, " / ") & vbLf
    Next k
    saved = msOutPath(cwnPath, outFolder, "missing activities")
    Application.DisplayAlerts = False
    wb.SaveAs saved, 51                                ' (a new file: the planner's own is opened read-only)
    Application.DisplayAlerts = True
    wb.Close False
    msMarkCwn = saved
End Function
