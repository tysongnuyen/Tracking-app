"""Lưu API key của Tracking trong Windows Credential Manager của người dùng."""
import os

import win32cred
import win32timezone  # CredRead nạp ngầm module này. Import ở đây để PyInstaller đóng gói vào EXE.
from pywintypes import error as WindowsError


TARGET = "TrackingAppPython/TypeSafe"


def saved_key():
    """Đọc riêng credential của Tracking. Lỗi 1168 nghĩa là chưa lưu key."""
    try:
        record = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)
    except WindowsError as exc:
        if exc.winerror == 1168:
            return ""
        raise RuntimeError("Không đọc được API key trong Windows Credential Manager.") from None
    try:
        return record["CredentialBlob"].decode("utf-16-le")
    except (KeyError, UnicodeError, AttributeError):
        raise RuntimeError("Hãy lưu lại API key trong Cài đặt.") from None


def report_key():
    """Chỉ lấy key khi có mục mới cần phân loại."""
    return saved_key() or os.environ.get("TYPESAFE_API_KEY", "").strip()


def save_key(value):
    """Key dùng trên máy này, theo tài khoản Windows hiện tại."""
    key = value.strip()
    if not key or len(key) > 2560 or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("API key không hợp lệ. Hãy kiểm tra lại.")
    try:
        win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC, TargetName=TARGET,
                                UserName="TypeSafe", CredentialBlob=key,
                                Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)
    except WindowsError:
        raise RuntimeError("Không lưu được API key trong Windows Credential Manager.") from None


def remove_key():
    """Xóa credential do Tracking tạo, giữ nguyên các credential khác."""
    try:
        win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC)
    except WindowsError as exc:
        if exc.winerror != 1168:
            raise RuntimeError("Không xóa được API key trong Windows Credential Manager.") from None
