"""
Send files and folders to the Windows Recycle Bin.
"""
import ctypes
import os


def is_in_use(path):
    """
    Windows refuses to rename a folder while a program has something open inside,
    so renaming it there and back tells, without touching the content.
    """
    probe = path + ".ezlife-check"
    try:
        os.rename(path, probe)
        os.rename(probe, path)
        return False
    except OSError:
        return True


def recycle(paths):
    """
    Send to the Recycle Bin. If something does not fit there, Windows asks the
    user before deleting it for good (FOF_WANTNUKEWARNING).
    """
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        if ctypes.sizeof(ctypes.c_void_p) == 4:
            _pack_ = 1   # shellapi.h packs its structures only on 32-bit
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
            ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
            ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    fo_delete = 3
    silent, no_confirmation, allow_undo, no_error_ui, want_nuke_warning = 0x4, 0x10, 0x40, 0x400, 0x4000
    # List of full paths separated by NUL; create_unicode_buffer adds the final one
    names = ctypes.create_unicode_buffer("\0".join(os.path.abspath(p) for p in paths) + "\0")
    operation = SHFILEOPSTRUCTW()
    operation.wFunc = fo_delete
    operation.pFrom = ctypes.addressof(names)
    operation.fFlags = silent | no_confirmation | allow_undo | no_error_ui | want_nuke_warning

    ole32 = ctypes.windll.ole32
    initialized = ole32.CoInitializeEx(None, 2) >= 0   # apartment threaded, as the shell asks
    try:
        return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    finally:
        if initialized:
            ole32.CoUninitialize()
