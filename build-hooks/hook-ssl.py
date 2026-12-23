"""Đóng gói file chứng chỉ bổ sung nếu Python dùng để build có cung cấp."""
from pathlib import Path
import ssl

certificate_file = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
datas = [(str(certificate_file), ".")] if certificate_file.is_file() else []
