"""
Path resolution utilities for SavannaCode / GiraffeCode.
Handles development, PyInstaller frozen executables, and Android builds.
"""
import os
import sys


def is_android():
    """Returns True when running inside a Python-for-Android / Buildozer runtime."""
    return bool(os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_ARGUMENT"))


def get_base_data_dir():
    r"""
    Returns directory where user data/saves should persist.
    - If Android: saves in ANDROID_PRIVATE app data directory.
    - If portable/dev: saves in project or executable directory if writable.
    - If installed in read-only location (e.g. C:\Program Files): saves in %APPDATA%\SavannaCode.
    """
    android_data = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_ARGUMENT")
    if android_data and os.path.exists(android_data):
        return android_data

    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        test_file = os.path.join(exe_dir, ".perm_test")
        try:
            with open(test_file, "w") as f:
                f.write("")
            os.remove(test_file)
            return exe_dir
        except (OSError, PermissionError):
            appdata = os.getenv("APPDATA") or os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
            savanna_dir = os.path.join(appdata, "SavannaCode")
            try:
                os.makedirs(savanna_dir, exist_ok=True)
                return savanna_dir
            except Exception:
                return exe_dir
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_path(relative_path):
    """Get absolute path to resource, works for dev, PyInstaller, and Android."""
    android_app = os.environ.get("ANDROID_APP_PATH") or os.environ.get("ANDROID_ARGUMENT")
    if android_app:
        candidate = os.path.join(android_app, relative_path)
        if os.path.exists(candidate):
            return candidate
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)
