"""Windows' own functions the app calls directly, each with its argument and result types (5.0.28, the audit of
5.0.24's idea): without them ctypes guesses, passing a handle or pointer as a 32-bit number, which is cut short on
64-bit Windows. The copies are the app's own (WinDLL, not ctypes.windll, which every library in the process shares).

    from rstools import winapi
    winapi.dll("kernel32").GetDriveTypeW("C:\\\\")

A function not listed here is not there (AttributeError): add it with its types. Modules with prototypes of their own
for one job (winshell, winocr, filecrypt, install, cores, livefeed.recording) keep them beside the code. Off Windows,
dll() raises AttributeError, as ctypes.windll does. ctypes is loaded on the first call: start-up does not need it."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Callable, Dict

_dlls: Dict[str, SimpleNamespace] = {}


def _kernel32(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {
        "OpenProcess": (W.HANDLE, W.DWORD, W.BOOL, W.DWORD), "CloseHandle": (W.BOOL, W.HANDLE),
        "GetExitCodeProcess": (W.BOOL, W.HANDLE, ptr),
        "QueryFullProcessImageNameW": (W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, ptr),
        "GetCurrentProcess": (W.HANDLE,), "SetPriorityClass": (W.BOOL, W.HANDLE, W.DWORD),
        "CreateToolhelp32Snapshot": (W.HANDLE, W.DWORD, W.DWORD),
        "Process32First": (W.BOOL, W.HANDLE, ptr), "Process32Next": (W.BOOL, W.HANDLE, ptr),
        "AttachConsole": (W.BOOL, W.DWORD), "GlobalMemoryStatusEx": (W.BOOL, ptr),
        "GetSystemPowerStatus": (W.BOOL, ptr), "GetDriveTypeW": (W.UINT, W.LPCWSTR), "LocalFree": (ptr, ptr)}


def _user32(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {
        "EnumWindows": (W.BOOL, ptr, W.LPARAM), "EnumChildWindows": (W.BOOL, W.HWND, ptr, W.LPARAM),
        "GetWindowTextW": (c.c_int, W.HWND, W.LPWSTR, c.c_int), "GetWindowTextLengthW": (c.c_int, W.HWND),
        "GetClassNameW": (c.c_int, W.HWND, W.LPWSTR, c.c_int),
        "GetWindowThreadProcessId": (W.DWORD, W.HWND, ptr), "IsWindowVisible": (W.BOOL, W.HWND),
        "FlashWindowEx": (W.BOOL, ptr), "SystemParametersInfoW": (W.BOOL, W.UINT, W.UINT, ptr, W.UINT)}


def _ole32(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {
        "CoInitializeEx": (c.c_long, ptr, W.DWORD), "CLSIDFromString": (c.c_long, W.LPCWSTR, ptr),
        "CoCreateInstance": (c.c_long, ptr, ptr, W.DWORD, ptr, ptr), "CoTaskMemFree": (None, ptr),
        "CoUninitialize": (None,)}


def _shell32(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {
        "SHGetKnownFolderPath": (c.c_long, ptr, W.DWORD, W.HANDLE, ptr),
        "SHChangeNotify": (None, c.c_long, W.UINT, ptr, ptr)}


def _crypt32(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {"CryptProtectData": (W.BOOL, ptr, W.LPCWSTR, ptr, ptr, ptr, W.DWORD, ptr),
            "CryptUnprotectData": (W.BOOL, ptr, ptr, ptr, ptr, ptr, W.DWORD, ptr)}


def _wintrust(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {"WinVerifyTrust": (c.c_long, W.HWND, ptr, ptr)}


def _dwmapi(W: Any, ptr: Any, c: Any) -> Dict[str, tuple]:
    return {"DwmSetWindowAttribute": (c.c_long, W.HWND, W.DWORD, ptr, W.DWORD)}


# each DLL's functions: name -> (the result's type, then each argument's); `ptr` is any pointer or byref()
PROTOTYPES: Dict[str, Callable[[Any, Any, Any], Dict[str, tuple]]] = {
    "kernel32": _kernel32, "user32": _user32, "ole32": _ole32, "shell32": _shell32, "crypt32": _crypt32,
    "wintrust": _wintrust, "dwmapi": _dwmapi}


def dll(name: str) -> Any:
    """The DLL's functions listed above, with their types set (loaded once)."""
    got = _dlls.get(name)
    if got is None:
        import ctypes
        from ctypes import wintypes
        lib = ctypes.WinDLL(name)
        got = SimpleNamespace()
        for fn_name, (result, *args) in PROTOTYPES[name](wintypes, ctypes.c_void_p, ctypes).items():
            fn = getattr(lib, fn_name)
            fn.argtypes, fn.restype = args, result
            setattr(got, fn_name, fn)
        _dlls[name] = got
    return got
