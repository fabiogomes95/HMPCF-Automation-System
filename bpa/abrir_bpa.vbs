' Atalho "HMPCF - BPA": liga o BPA local (porta 8503) sem janela e abre o
' sistema do servidor no navegador. Faz o mesmo que o iniciar.bat, so que
' escondido. Se o BPA ja estiver rodando, o executar.py percebe e sai sozinho.
' O endereco do servidor vem do POSTGRES_HOST do bpa\.env. Sem ele, abre as
' telas do proprio notebook (modo offline).
Option Explicit

Const URL_OFFLINE = "http://127.0.0.1:8503/ui/"
Const URL_BPA = "http://127.0.0.1:8503/api/status"

Dim fso, sh, pasta, i, urlSistema
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)

Function EnderecoDoSistema()
    Dim arq, re, achados, servidor
    EnderecoDoSistema = URL_OFFLINE
    On Error Resume Next
    Set arq = fso.OpenTextFile(pasta & "\.env", 1)
    If Err.Number <> 0 Then Exit Function
    Set re = New RegExp
    re.Pattern = "^[^#\r\n]*POSTGRES_HOST[ \t]*=[ \t]*[""']?([A-Za-z0-9.-]+)"
    re.Multiline = True
    re.Global = True
    Set achados = re.Execute(arq.ReadAll)
    arq.Close
    If Err.Number = 0 Then
        If achados.Count > 0 Then
            servidor = achados(achados.Count - 1).SubMatches(0)
            EnderecoDoSistema = "http://" & servidor & ":8001/"
        End If
    End If
    On Error GoTo 0
End Function

Function BpaNoAr()
    Dim http
    BpaNoAr = False
    On Error Resume Next
    Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
    http.setTimeouts 1000, 1000, 2000, 2000
    http.Open "GET", URL_BPA, False
    http.Send
    If Err.Number = 0 Then BpaNoAr = (http.Status > 0)
    On Error GoTo 0
End Function

If Not BpaNoAr() Then
    sh.CurrentDirectory = pasta
    ' 0 = sem janela, False = nao espera terminar
    sh.Run """" & pasta & "\.venv\Scripts\pythonw.exe"" executar.py", 0, False
    ' Espera o BPA responder (ate ~40s) pra tela ja abrir com ele ligado
    For i = 1 To 40
        If BpaNoAr() Then Exit For
        WScript.Sleep 1000
    Next
End If

urlSistema = EnderecoDoSistema()

' Chrome se tiver; senao o navegador padrao
On Error Resume Next
sh.Run "chrome """ & urlSistema & """", 1, False
If Err.Number <> 0 Then
    Err.Clear
    sh.Run """" & urlSistema & """", 1, False
End If
