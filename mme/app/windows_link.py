# mme/app/windows_link.py
"""A Windows shortcut (.lnk), made with the system's own IShellLinkW: names in any alphabet, which the scripting object
WScript.Shell cannot write. Imported on Windows only; nothing here runs elsewhere."""

from __future__ import annotations

import ctypes
import uuid
from pathlib import Path

_FOLDERS = {"Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Programs": "A77F5D77-2E2B-44C3-A6A2-ABA601054A51"}
_SHELL_LINK = "00021401-0000-0000-C000-000000000046"
_ISHELL_LINK_W = "000214F9-0000-0000-C000-000000000046"
_IPERSIST_FILE = "0000010B-0000-0000-C000-000000000046"
_CREATE = 0x8000  # KF_FLAG_CREATE: the folder is made when it is missing
# The places of the methods in the tables of the two interfaces (shobjidl_core.h, objidl.h).
_QUERY, _RELEASE = 0, 2
_DESCRIPTION, _WORKING_FOLDER, _ARGUMENTS, _ICON, _PATH = 7, 9, 11, 17, 20
_SAVE = 6


def _guid(text: str):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _call(pointer: ctypes.c_void_p, place: int, *arguments, kinds=()) -> None:
    """The method at `place` of a COM object; OSError when Windows refuses."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    method = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *kinds)(table[place])
    method(pointer, *arguments)


def _release(pointer: ctypes.c_void_p) -> None:
    if pointer:
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[_RELEASE])(pointer)


def folder(name: str) -> Path:
    """The person's own “Desktop” or “Programs” (the Start menu), wherever Windows keeps it (OneDrive included)."""
    ask = ctypes.WinDLL("shell32").SHGetKnownFolderPath
    ask.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    ask.restype = ctypes.HRESULT
    free = ctypes.WinDLL("ole32").CoTaskMemFree
    free.argtypes, free.restype = [ctypes.c_void_p], None
    found = ctypes.c_void_p()
    try:
        ask(_guid(_FOLDERS[name]), _CREATE, None, ctypes.byref(found))
        return Path(ctypes.wstring_at(found))
    finally:
        free(found)


def write(link: Path, program: str, arguments: str, working_folder: str, icon: str, description: str) -> None:
    """Writes (or replaces) the shortcut `link`; OSError when Windows refuses."""
    ole = ctypes.WinDLL("ole32")
    ole.CoInitializeEx.argtypes, ole.CoInitializeEx.restype = [ctypes.c_void_p, ctypes.c_ulong], ctypes.c_long
    ole.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
                                     ctypes.POINTER(ctypes.c_void_p)]
    ole.CoCreateInstance.restype = ctypes.HRESULT
    text = (ctypes.c_wchar_p,)
    started = ole.CoInitializeEx(None, 2) >= 0  # (already started another way on this thread: used as it is)
    shell, file = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole.CoCreateInstance(_guid(_SHELL_LINK), None, 1, _guid(_ISHELL_LINK_W), ctypes.byref(shell))
        _call(shell, _PATH, program, kinds=text)
        _call(shell, _ARGUMENTS, arguments, kinds=text)
        _call(shell, _WORKING_FOLDER, working_folder, kinds=text)
        _call(shell, _ICON, icon, 0, kinds=(ctypes.c_wchar_p, ctypes.c_int))
        _call(shell, _DESCRIPTION, description, kinds=text)
        _call(shell, _QUERY, _guid(_IPERSIST_FILE), ctypes.byref(file),
              kinds=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
        _call(file, _SAVE, str(link), 1, kinds=(ctypes.c_wchar_p, ctypes.c_int))
    finally:
        _release(file)
        _release(shell)
        if started:
            ole.CoUninitialize()
