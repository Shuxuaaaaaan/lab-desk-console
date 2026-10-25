Set WshShell = CreateObject("WScript.Shell")
strScriptDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strScriptDir
' 静默启动 LabDeskConsole，指定完整解释器路径，无黑框弹窗
WshShell.Run """C:\Users\Shuxuan\AppData\Local\Programs\Python\Python312\pythonw.exe"" main.py", 0, False
