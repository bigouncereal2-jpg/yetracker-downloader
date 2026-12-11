import os
import sys


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def resource_root() -> str:
    if is_frozen():
        return str(getattr(sys, "_MEIPASS"))
    return os.path.dirname(os.path.abspath(__file__))


def data_root() -> str:
    if is_frozen():
        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        root = os.path.join(local_app, "YeTrackerStudio")
        os.makedirs(root, exist_ok=True)
        return root
    return os.path.dirname(os.path.abspath(__file__))


def cache_root() -> str:
    path = os.path.join(data_root(), "cache")
    os.makedirs(path, exist_ok=True)
    return path
