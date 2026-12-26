"""
Start programs through the Windows shell: EZLife itself as administrator for one
specific job (Windows asks the user), or another program with its own window.
The app never runs elevated: only the short-lived copy that does the job.
"""
import ctypes
import os
import subprocess
import sys

_SEE_MASK_NOCLOSEPROCESS = 0x40
_SEE_MASK_FLAG_NO_UI = 0x400
_SW_HIDE = 0
_SW_SHOWNORMAL = 1
_ERROR_CANCELLED = 1223
_INFINITE = 0xFFFFFFFF


class ElevationCancelled(Exception):
    """The user said no to the Windows administrator prompt."""


def _shell_execute(file, params, verb=None, show=_SW_SHOWNORMAL, directory=None):
    """Start a program and return its process handle (None if Windows gives none)."""
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
            ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
            ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE),
        ]

    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = _SEE_MASK_NOCLOSEPROCESS | _SEE_MASK_FLAG_NO_UI
    info.lpVerb = verb
    info.lpFile = file
    info.lpParameters = params
    info.lpDirectory = directory
    info.nShow = show

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error == _ERROR_CANCELLED:
            raise ElevationCancelled("Administrator permission was not given")
        raise ctypes.WinError(error)
    return info.hProcess


def _kernel32():
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel32.SetDllDirectoryW.argtypes = [wintypes.LPCWSTR]
    return kernel32


def run_self_elevated(args):
    """Run EZLife_Config with `args` as administrator and wait for it to finish."""
    if not getattr(sys, "frozen", False):
        main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
        args = [main_py, *args]
    process = _shell_execute(sys.executable, subprocess.list2cmdline(args), "runas", _SW_HIDE)
    kernel32 = _kernel32()
    kernel32.WaitForSingleObject(process, _INFINITE)
    kernel32.CloseHandle(process)


def launch(file, params, directory=None):
    """
    Start another program with its own window, in `directory` if given. Windows
    asks for administrator permission by itself when that program needs it.

    Returns:
        int or None: its process id
    """
    kernel32 = _kernel32()
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        kernel32.SetDllDirectoryW(None)   # PyInstaller's DLL folder would be inherited
    try:
        process = _shell_execute(file, params, directory=directory)
    finally:
        if bundle:
            kernel32.SetDllDirectoryW(bundle)
    if not process:
        return None
    pid = kernel32.GetProcessId(process)
    kernel32.CloseHandle(process)
    return pid or None
