Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strScriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
strMainPy = fso.BuildPath(strScriptDir, "main.py")
strVenvPy = fso.BuildPath(strScriptDir, ".venv\Scripts\pythonw.exe")

If fso.FileExists(strVenvPy) Then
    strPythonw = strVenvPy
Else
    strPythonw = "pythonw.exe"
End If

WshShell.CurrentDirectory = strScriptDir
WshShell.Run """" & strPythonw & """ """ & strMainPy & """", 0, False
