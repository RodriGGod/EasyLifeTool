"""
Run EZLife itself as administrator for one specific job (Windows asks the user).
The app never runs elevated: only the short-lived copy that does the job.
"""
import ctypes
import os
import subprocess
import sys

_SEE_MASK_NOCLOSEPROCESS = 0x40
_SW_HIDE = 0
_ERROR_CANCELLED = 1223
_INFINITE = 0xFFFFFFFF


class ElevationCancelled(Exception):
    """The user said no to the Windows administrator prompt."""


def run_self_elevated(args):
    """Run EZLife_Config with `args` as administrator and wait for it to finish."""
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

    if not getattr(sys, "frozen", False):
        main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
        args = [main_py, *args]

    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = _SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = sys.executable
    info.lpParameters = subprocess.list2cmdline(args)
    info.nShow = _SW_HIDE

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error == _ERROR_CANCELLED:
            raise ElevationCancelled("Administrator permission was not given")
        raise ctypes.WinError(error)
    kernel32.WaitForSingleObject(info.hProcess, _INFINITE)
    kernel32.CloseHandle(info.hProcess)
