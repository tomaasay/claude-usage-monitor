Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)

' EN: Prefer pythonw.exe from PATH to avoid a console window.
' ES: Se prefiere pythonw.exe desde PATH para evitar ventana de consola.
Dim pythonw
On Error Resume Next
Dim oExec : Set oExec = shell.Exec("where pythonw.exe")
If Not IsNull(oExec) Then pythonw = Trim(oExec.StdOut.ReadLine())
On Error GoTo 0

' EN: Fallback to common Python install folders.
' ES: Respaldo con carpetas comunes de instalacion de Python.
If pythonw = "" Then
    Dim candidates(7)
    candidates(0) = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python314\pythonw.exe")
    candidates(1) = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe")
    candidates(2) = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe")
    candidates(3) = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe")
    candidates(4) = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Python\pythoncore-3.14-64\pythonw.exe")
    candidates(5) = "C:\Python314\pythonw.exe"
    candidates(6) = "C:\Python312\pythonw.exe"
    candidates(7) = "C:\Python311\pythonw.exe"
    Dim i
    For i = 0 To 7
        If fso.FileExists(candidates(i)) Then
            pythonw = candidates(i)
            Exit For
        End If
    Next
End If

If pythonw = "" Then
    MsgBox "Python not found. Install Python 3.10+ from python.org and add it to PATH.", 16, "Claude Usage Monitor"
    WScript.Quit 1
End If

Dim args
args = ""
For i = 0 To WScript.Arguments.Count - 1
    args = args & " " & """" & Replace(WScript.Arguments(i), """", """""") & """"
Next

shell.CurrentDirectory = scriptDir
shell.Run """" & pythonw & """ """ & scriptDir & "\main.py""" & args, 0, False
