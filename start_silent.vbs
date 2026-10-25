Set WshShell = CreateObject("WScript.Shell")
strScriptDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strScriptDir
' 静默启动 LabDeskConsole，无黑框弹窗
WshShell.Run "pythonw.exe main.py", 0, False
