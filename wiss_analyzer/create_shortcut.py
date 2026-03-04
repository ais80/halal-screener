"""
Create a desktop shortcut for the WISS Analyzer GUI.

Supports Windows (.lnk) and Linux (.desktop).

Usage:
    python create_shortcut.py
"""

import os
import subprocess
import sys
from pathlib import Path


def _get_desktop() -> Path:
    """Return the desktop directory path for the current platform."""
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            )
            raw = winreg.QueryValueEx(key, "Desktop")[0]
            desktop = Path(os.path.expandvars(raw))
            if desktop.is_dir():
                return desktop
        except Exception:
            pass
        return Path(os.environ.get("USERPROFILE", "~")) / "Desktop"
    else:
        # Linux: check XDG, fall back to ~/Desktop
        try:
            result = subprocess.run(
                ["xdg-user-dir", "DESKTOP"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0 and result.stdout.strip():
                p = Path(result.stdout.strip())
                if p.is_dir():
                    return p
        except Exception:
            pass
        return Path.home() / "Desktop"


def _create_windows_shortcut(tool_dir: Path, bat_path: Path, icon_path: Path, desktop: Path):
    """Create a .lnk shortcut on Windows."""
    shortcut_path = desktop / "WISS Analyzer.lnk"

    # Try win32com (pywin32) first
    try:
        import win32com.client

        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(shortcut_path))
        shortcut.TargetPath = str(bat_path)
        shortcut.WorkingDirectory = str(tool_dir)
        shortcut.Description = "WISS Investment Analyzer"
        if icon_path.exists():
            shortcut.IconLocation = str(icon_path)
        shortcut.save()
        print(f"Shortcut created: {shortcut_path}")
        return
    except ImportError:
        pass

    # Fallback: use PowerShell
    try:
        ps_script = (
            f'$ws = New-Object -ComObject WScript.Shell; '
            f'$sc = $ws.CreateShortcut("{shortcut_path}"); '
            f'$sc.TargetPath = "{bat_path}"; '
            f'$sc.WorkingDirectory = "{tool_dir}"; '
            f'$sc.Description = "WISS Investment Analyzer"; '
        )
        if icon_path.exists():
            ps_script += f'$sc.IconLocation = "{icon_path}"; '
        ps_script += "$sc.Save()"

        subprocess.run(
            ["powershell", "-Command", ps_script],
            check=True, capture_output=True, text=True,
        )
        print(f"Shortcut created: {shortcut_path}")
    except Exception as e:
        print(f"Could not create shortcut: {e}")
        print(f"\nManual alternative:")
        print(f"  1. Right-click desktop -> New -> Shortcut")
        print(f"  2. Target: {bat_path}")
        print(f"  3. Name: WISS Analyzer")
        if icon_path.exists():
            print(f"  4. Change Icon -> Browse -> {icon_path}")
        sys.exit(1)


def _create_linux_shortcut(tool_dir: Path, sh_path: Path, icon_path: Path, desktop: Path):
    """Create a .desktop launcher on Linux."""
    shortcut_path = desktop / "wiss-analyzer.desktop"

    icon_line = ""
    if icon_path.exists():
        icon_line = f"Icon={icon_path}"
    else:
        icon_line = "Icon=utilities-terminal"

    content = f"""[Desktop Entry]
Type=Application
Name=WISS Investment Analyzer
Comment=WISS Investment Analyzer — Desktop GUI
Exec={sh_path}
Path={tool_dir}
{icon_line}
Terminal=false
Categories=Office;Finance;
"""

    shortcut_path.write_text(content)
    shortcut_path.chmod(0o755)
    print(f"Desktop shortcut created: {shortcut_path}")

    # Also install to ~/.local/share/applications for app menu
    app_dir = Path.home() / ".local" / "share" / "applications"
    try:
        app_dir.mkdir(parents=True, exist_ok=True)
        app_entry = app_dir / "wiss-analyzer.desktop"
        app_entry.write_text(content)
        print(f"App menu entry created: {app_entry}")
    except Exception:
        pass


def create_shortcut():
    """Create a desktop shortcut for the current platform."""
    tool_dir = Path(__file__).resolve().parent.parent
    icon_path = Path(__file__).resolve().parent / "app_icon.ico"
    desktop = _get_desktop()

    if sys.platform == "win32":
        bat_path = tool_dir / "WISS Analyzer.bat"
        if not bat_path.exists():
            print(f"ERROR: {bat_path} not found.")
            sys.exit(1)
        _create_windows_shortcut(tool_dir, bat_path, icon_path, desktop)
    else:
        sh_path = tool_dir / "wiss_analyzer.sh"
        if not sh_path.exists():
            print(f"ERROR: {sh_path} not found.")
            sys.exit(1)
        _create_linux_shortcut(tool_dir, sh_path, icon_path, desktop)


if __name__ == "__main__":
    create_shortcut()
