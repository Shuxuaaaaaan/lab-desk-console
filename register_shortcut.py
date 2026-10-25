import os
import sys

def register_app_shortcut(force: bool = False) -> str | None:
    """在 Windows 开始菜单注册带有 AppUserModelID 的快捷方式，使系统通知正确显示「工位中控台」与精致图标"""
    try:
        import pythoncom
        from win32com.shell import shell
        from win32com.propsys import propsys, pscon

        base_dir = os.path.dirname(os.path.abspath(__file__))
        shortcut_path = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\工位中控台.lnk")

        if not force and os.path.exists(shortcut_path):
            return shortcut_path

        pythonw_path = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pythonw_path):
            pythonw_path = sys.executable

        main_py = os.path.join(base_dir, "main.py")
        ico_path = os.path.join(base_dir, "app_icon.ico")

        shortcut = pythoncom.CoCreateInstance(
            shell.CLSID_ShellLink,
            None,
            pythoncom.CLSCTX_INPROC_SERVER,
            shell.IID_IShellLink
        )
        shortcut.SetPath(pythonw_path)
        shortcut.SetArguments(f'"{main_py}"')
        shortcut.SetWorkingDirectory(base_dir)
        shortcut.SetIconLocation(ico_path, 0)

        # 核心：注入 AppUserModelID 属性，让 Windows 通知中心和任务栏精准匹配应用名称
        property_store = shortcut.QueryInterface(propsys.IID_IPropertyStore)
        prop_var = propsys.PROPVARIANTType("Shuxuan.LabDeskConsole.App")
        property_store.SetValue(pscon.PKEY_AppUserModel_ID, prop_var)
        property_store.Commit()

        persist_file = shortcut.QueryInterface(pythoncom.IID_IPersistFile)
        persist_file.Save(shortcut_path, 0)
        return shortcut_path
    except Exception as e:
        print(f"Failed to register shortcut: {e}")
        return None

if __name__ == "__main__":
    p = register_app_shortcut(force=True)
    print("Registered shortcut:", p)
