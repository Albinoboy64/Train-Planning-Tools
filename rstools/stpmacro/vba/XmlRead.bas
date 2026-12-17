Attribute VB_Name = "XmlRead"
Option Explicit

' Train Planning Tools - the STP macro workbook: reading an Attune XML, as the app reads it (rstools/attune_xml.py,
' rstools/days.py), for the functions that need one. Excel's own XML reader (MSXML 6) with document type
' declarations refused, as the app refuses them (rstools/safexml.py), and the app's size limit.

Public Const XML_MAX_BYTES As Double = 4294967296#    ' an Attune XML (rstools/limits.py, XML_MAX_BYTES: 4 GB)

Public Function XmlLoad(path As String, problem As String) As Object
    ' The XML read into a document, or Nothing with `problem` saying why in the app's words.
    Dim d As Object, size As Double, shown As String
    shown = Mid$(path, InStrRev(path, Application.PathSeparator) + 1)
    problem = ""
    On Error Resume Next
    size = CreateObject("Scripting.FileSystemObject").GetFile(path).Size
    If Err.Number <> 0 Then
        Err.Clear
        size = FileLen(path)
    End If
    If Err.Number <> 0 Then
        Err.Clear
        On Error GoTo 0
        problem = "'" & shown & "' could not be opened."
        Exit Function
    End If
    On Error GoTo 0
    If size > XML_MAX_BYTES Then
        problem = "'" & shown & "' is larger than an Attune XML can be (4 GB), so it was not read."
        Exit Function
    End If
    Set d = CreateObject("MSXML2.DOMDocument.6.0")
    d.async = False
    d.validateOnParse = False
    d.resolveExternals = False
    d.setProperty "ProhibitDTD", True
    If Not d.Load(path) Then
        problem = "'" & shown & "' could not be read as XML (" & Trim$(d.parseError.reason) & _
                  "). Check it is a complete Attune export."
        Exit Function
    End If
    Set XmlLoad = d
End Function

Public Function Attr(el As Object, attrName As String) As String
    ' An attribute's text ('' when it is not there).
    Dim v As Variant
    v = el.getAttribute(attrName)
    If Not IsNull(v) Then Attr = CStr(v)
End Function

Public Function XmlSecs(t As String) As Long
    ' 'HH:MM' or 'HH:MM:SS' as seconds after midnight; -1 for anything else (rstools.clock.xml_secs).
    Dim parts As Variant, i As Long, s As String
    XmlSecs = -1
    s = Trim$(t)
    If s = "" Then Exit Function
    parts = Split(s, ":")
    If UBound(parts) < 1 Or UBound(parts) > 2 Then Exit Function
    For i = 0 To UBound(parts)
        If Len(parts(i)) = 0 Or Not IsNumeric(parts(i)) Then Exit Function
    Next i
    XmlSecs = CLng(parts(0)) * 3600 + CLng(parts(1)) * 60
    If UBound(parts) = 2 Then XmlSecs = XmlSecs + CLng(parts(2))
End Function

Public Function MaskDays(mask As String) As String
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

Public Function CodeDays(code As String) As String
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

Public Function NextDayOf(fromDay As Long, code As String) As Long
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

Public Function PlanRank(plan As String) As Long
    ' STP over draft over LTP (rstools.statspack.model.plan_rank).
    Select Case UCase$(Trim$(plan))
        Case "STP", "S": PlanRank = 3
        Case "DFT", "DRAFT", "D", "P": PlanRank = 2
        Case "LTP", "L": PlanRank = 1
    End Select
End Function

Public Function ValidDays(startText As String, endText As String) As Long
    ' How many days a version is valid for ('yyyy-mm-dd' or 'dd/mm/yyyy'); 0 when either is not given.
    Dim a As Variant, b As Variant
    a = DateOf(startText)
    b = DateOf(endText)
    If IsEmpty(a) Or IsEmpty(b) Then Exit Function
    ValidDays = CLng(b) - CLng(a) + 1
End Function

Private Function DateOf(t As String) As Variant
    Dim s As String
    s = Left$(Trim$(t), 10)
    If Len(s) <> 10 Then Exit Function
    On Error GoTo Bad
    If Mid$(s, 5, 1) = "-" Then
        DateOf = DateSerial(CLng(Left$(s, 4)), CLng(Mid$(s, 6, 2)), CLng(Right$(s, 2)))
    ElseIf Mid$(s, 3, 1) = "/" Then
        DateOf = DateSerial(CLng(Right$(s, 4)), CLng(Mid$(s, 4, 2)), CLng(Left$(s, 2)))
    End If
    Exit Function
Bad:
    DateOf = Empty
End Function

Public Function DiagramKey(depot As String, number As String) As String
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
