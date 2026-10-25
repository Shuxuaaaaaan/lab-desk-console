Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
strScriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
strMainPy = fso.BuildPath(strScriptDir, "main.py")
strPythonw = "C:\Users\Shuxuan\AppData\Local\Programs\Python\Python312\pythonw.exe"

WshShell.CurrentDirectory = strScriptDir
WshShell.Run """" & strPythonw & """ """ & strMainPy & """", 0, False
