Attribute VB_Name = "XmlRead"
Option Explicit

' Train Planning Tools - the STP macro workbook: reading an Attune XML, as the app reads it (rstools/attune_xml.py,
' rstools/days.py), for the functions that need one. Excel's own XML reader (MSXML 6) with document type
' declarations refused, as the app refuses them (rstools/safexml.py). The whole file is read into memory (the app
' streams it), so the macros read one of up to 1,000 MB, not the app's 4 GB.

Public Const XML_MAX_BYTES As Double = 1000000000#
Public Const XML_MAX_BYTES_32 As Double = 200000000#  ' 32-bit Excel: a 191 MB XML took 1.5 to 1.7 GB (5.0.40)

Private xrPath As String, xrDoc As Object        ' the last XML read, while a function runs (XmlShared)

Public Function XmlShared(path As String, problem As String) As Object
    ' The XML, read once for a function's run however many parts of it need it (XmlForget at the end). A module's
    ' object may be emptied by LibreOffice, so a missing one is read again.
    problem = ""
    If xrDoc Is Nothing Or LCase$(xrPath) <> LCase$(path) Then
        Set xrDoc = XmlLoad(path, problem)
        xrPath = path
    End If
    Set XmlShared = xrDoc
End Function

Public Sub XmlForget()
    Set xrDoc = Nothing
    xrPath = ""
End Sub

Public Function XmlLoad(path As String, problem As String) As Object
    ' The XML read into a document, or Nothing with `problem` saying why in the app's words.
    Dim d As Object, size As Double, shown As String, near As String, loaded As Boolean
    shown = Mid$(path, InStrRev(path, Application.PathSeparator) + 1)
    problem = ""
    On Error Resume Next
    size = CreateObject("Scripting.FileSystemObject").GetFile(path).Size   ' (FileLen stops at 2 GB)
    If Err.Number <> 0 Then
        Err.Clear
        On Error GoTo 0
        problem = NoFile(path)
        Exit Function
    End If
    On Error GoTo 0
    If size > XML_MAX_BYTES Then
        problem = "'" & shown & "' is larger than 1,000 MB, the most the macro reads, so it was not read."
        Exit Function
    End If
    If size > XML_MAX_BYTES_32 And Not Excel64() Then
        problem = "'" & shown & "' is " & Format$(size / 1000000, "#,##0") & " MB, and this PC's 32-bit Excel " & _
                  "can read one of up to " & Format$(XML_MAX_BYTES_32 / 1000000, "0") & " MB, so it was not read. " & _
                  "Use a PC with 64-bit Excel, or export a smaller XML (fewer days or a smaller area)."
        Exit Function
    End If
    Set d = CreateObject("MSXML2.DOMDocument.6.0")
    d.async = False
    d.validateOnParse = False
    d.resolveExternals = False
    d.setProperty "ProhibitDTD", True
    near = NearCopy(path)
    loaded = d.Load(near)
    DropLocal near
    If Not loaded Then
        If d.parseError.errorCode = &H8007000E Or InStr(LCase$(d.parseError.reason), "memory") > 0 Or _
           InStr(LCase$(d.parseError.reason), "storage") > 0 Then
            problem = "Excel ran out of memory reading '" & shown & "', so it was not read. Close other " & _
                      "workbooks and try again, or export a smaller XML (fewer days or a smaller area)."
        Else
            problem = "'" & shown & "' could not be read as XML (" & Trim$(d.parseError.reason) & _
                      "). Check it is a complete Attune export."
        End If
        Exit Function
    End If
    Set XmlLoad = d
End Function

Public Function NotAttune(ByVal path As String) As String
    ' (these three in the app's words: rstools/berthing/xmlread.py)
    NotAttune = "'" & FileNameOf(path) & "' is not an Attune diagram XML. Choose the diagram XML exported from Attune."
End Function

Public Function NoDiagrams(ByVal path As String) As String
    NoDiagrams = "'" & FileNameOf(path) & "' has no unit diagrams, which this task needs. Export the XML from " & _
                 "Attune with its unit diagrams."
End Function

Public Function NoTrains(ByVal path As String) As String
    NoTrains = "'" & FileNameOf(path) & "' has no trains, which this task needs. Export the XML from Attune with " & _
               "its trains as well as its unit diagrams."
End Function

Private Function Excel64() As Boolean
    #If Win64 Then
        Excel64 = True
    #End If
End Function

Public Function Attr(ByVal el As Object, ByVal attrName As String) As String
    ' An attribute's text ('' when it is not there).
    Dim v As Variant
    On Error Resume Next
    v = el.getAttribute(attrName)
    On Error GoTo 0
    If Not IsNull(v) And Not IsEmpty(v) Then Attr = CStr(v)
End Function

Public Function IsWhole(ByVal t As String) As Boolean
    ' A whole number, as Python's int() reads one: spaces round it and a sign allowed.
    Dim i As Long
    t = Trim$(t)
    If Left$(t, 1) = "+" Or Left$(t, 1) = "-" Then t = Mid$(t, 2)
    If t = "" Then Exit Function
    For i = 1 To Len(t)
        If Mid$(t, i, 1) < "0" Or Mid$(t, i, 1) > "9" Then Exit Function
    Next i
    IsWhole = True
End Function

Public Function XmlSecs(ByVal t As String) As Long
    ' '05:34:30' / '05:34' as seconds after midnight; -1 if blank or not a time (rstools.clock.xml_secs: each part
    ' a whole number, the first three used).
    Dim parts As Variant, i As Long, v(0 To 2) As Long
    XmlSecs = -1
    If t = "" Then Exit Function
    parts = Split(t, ":")
    For i = 0 To UBound(parts)
        If Not IsWhole(CStr(parts(i))) Then Exit Function
        If Len(Trim$(CStr(parts(i)))) > 6 Then Exit Function   ' (a damaged time, not an overflow)
        If i <= 2 Then v(i) = CLng(Trim$(CStr(parts(i))))
    Next i
    XmlSecs = v(0) * 3600& + v(1) * 60& + v(2)
End Function

Public Function MaskDays(ByVal mask As String) As String
    ' Attune's daysRun mask as seven '1' / '0', Monday first (rstools.days.days_of_mask: the 2nd character is
    ' Sunday, the 3rd to 8th Monday to Saturday, the 9th Sunday too).
    Dim m As String, out As String, i As Long
    m = UCase$(mask)
    out = "0000000"
    If Len(m) < 9 Then
        If Len(m) > 7 Then m = Right$(m, 7)
        For i = 1 To Len(m)
            If Mid$(m, i, 1) = "Y" Then Mid$(out, i, 1) = "1"
        Next i
    Else
        For i = 0 To 5
            If Mid$(m, 3 + i, 1) = "Y" Then Mid$(out, i + 1, 1) = "1"
        Next i
        If Mid$(m, 2, 1) = "Y" Or Mid$(m, 9, 1) = "Y" Then Mid$(out, 7, 1) = "1"
    End If
    MaskDays = out
End Function

Public Function CodeDays(ByVal code As String) As String
    ' A days-run code ('TO', 'ThO', 'SX', 'MSX', 'Su', 'MTWThF') as seven '1' / '0', Monday first; '' when it is
    ' not a day code (rstools.days.days_of_code: 'X' excepts days from Monday to Saturday).
    Dim c As String, body As String, suffix As String, i As Long, two As String, one As String
    Dim got As String, d As Long
    c = Trim$(code)
    If c = "" Then Exit Function
    If LCase$(c) = "su" Or LCase$(c) = "suo" Then
        CodeDays = "0000001"
        Exit Function
    End If
    body = c
    If Len(c) > 1 And InStr("OXox", Right$(c, 1)) > 0 Then
        suffix = UCase$(Right$(c, 1))
        body = Left$(c, Len(c) - 1)
    End If
    got = "0000000"
    i = 1
    If Len(body) = 0 Then Exit Function
    Do While i <= Len(body)
        two = LCase$(Mid$(body, i, 2))
        one = LCase$(Mid$(body, i, 1))
        d = -1
        If Len(two) = 2 Then
            Select Case two
                Case "su": d = 6
                Case "sa": d = 5
                Case "th": d = 3
                Case "tu": d = 1
            End Select
        End If
        If d >= 0 Then
            i = i + 2
        Else
            Select Case one
                Case "m": d = 0
                Case "t": d = 1
                Case "w": d = 2
                Case "f": d = 4
                Case "s": d = 5
            End Select
            If d < 0 Then Exit Function                  ' (not a day code)
            i = i + 1
        End If
        Mid$(got, d + 1, 1) = "1"
    Loop
    If suffix = "X" Then
        For d = 0 To 5
            If Mid$(got, d + 1, 1) = "1" Then Mid$(got, d + 1, 1) = "0" Else Mid$(got, d + 1, 1) = "1"
        Next d
        Mid$(got, 7, 1) = "0"
    End If
    If got = "0000000" Then Exit Function
    CodeDays = got
End Function

Public Function NextDayOf(ByVal fromDay As Long, ByVal code As String) As Long
    ' The day a unit next works after `fromDay`, on a day its next-day note's code allows (the next day when it
    ' gives none; rstools.berthing.stays._next_day).
    Dim allowed As String, k As Long
    allowed = CodeDays(code)
    If allowed = "" Then
        allowed = "0000000"
        Mid$(allowed, ((fromDay + 1) Mod 7) + 1, 1) = "1"
    End If
    For k = 1 To 7
        If Mid$(allowed, ((fromDay + k) Mod 7) + 1, 1) = "1" Then
            NextDayOf = (fromDay + k) Mod 7
            Exit Function
        End If
    Next k
End Function

Public Function PlanRank(ByVal plan As String) As Long
    ' STP over draft over LTP (rstools.statspack.model.plan_rank).
    Select Case UCase$(Trim$(plan))
        Case "STP", "S": PlanRank = 3
        Case "DFT", "DRAFT", "D", "P": PlanRank = 2
        Case "LTP", "L": PlanRank = 1
    End Select
End Function

Public Function ValidDays(ByVal startText As String, ByVal endText As String) As Long
    ' How many days a version is valid for ('yyyy-mm-dd' or 'dd/mm/yyyy'); 0 when either is not given.
    Dim a As Variant, b As Variant
    a = DateOf(startText)
    b = DateOf(endText)
    If IsEmpty(a) Or IsEmpty(b) Then Exit Function
    ValidDays = CLng(b) - CLng(a) + 1
End Function

Private Function DateOf(ByVal t As String) As Variant
    Dim s As String
    s = Left$(Trim$(t), 10)
    If Len(s) <> 10 Then Exit Function
    On Error GoTo Bad
    If Mid$(s, 5, 1) = "-" And Mid$(s, 8, 1) = "-" Then
        DateOf = DateSerial(CLng(Left$(s, 4)), CLng(Mid$(s, 6, 2)), CLng(Right$(s, 2)))
    ElseIf Mid$(s, 3, 1) = "/" And Mid$(s, 6, 1) = "/" Then
        DateOf = DateSerial(CLng(Right$(s, 4)), CLng(Mid$(s, 4, 2)), CLng(Left$(s, 2)))
    End If
    Exit Function
Bad:
    DateOf = Empty
End Function

Public Function DiagramKey(ByVal depot As String, ByVal number As String) As String
    ' Depot + number ('BI' + '7'), or the id alone when it already starts with a capital letter (diagram_key).
    If Len(number) > 0 And Asc(Left$(number, 1)) >= 65 And Asc(Left$(number, 1)) <= 90 Then
        DiagramKey = number
    Else
        DiagramKey = depot & number
    End If
End Function

Public Function LocalName(node As Object) As String
    ' An element's name without its namespace prefix ('a:train' -> 'train').
    Dim n As String
    n = node.nodeName
    If InStr(n, ":") > 0 Then n = Mid$(n, InStr(n, ":") + 1)
    LocalName = n
End Function

Public Function ElementsNamed(node As Object, wanted As String) As Collection
    ' Every element named `wanted` under node, in document order, by its name without a namespace prefix. (An
    ' Attune export has a default namespace, and getElementsByTagName finds nothing in it when run from
    ' LibreOffice.) Elements inside one found are not searched.
    Dim found As New Collection
    Gather node, wanted, found
    Set ElementsNamed = found
End Function

Private Sub Gather(node As Object, wanted As String, found As Collection)
    Dim ch As Object
    For Each ch In node.childNodes
        If ch.nodeType = 1 Then
            If LocalName(ch) = wanted Then
                found.Add ch
            Else
                Gather ch, wanted, found
            End If
        End If
    Next ch
End Sub

Public Sub ReadyXmlRead()
    ' Run by Front.SetUp as the workbook is made, so that Excel compiles this module then (Front.CompileAll).
End Sub
