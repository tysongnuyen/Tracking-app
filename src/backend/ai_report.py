"""Chuẩn bị thời lượng để phân loại theo yêu cầu khi người dùng tạo báo cáo."""
from collections import defaultdict
from datetime import date, timedelta
import math

from shared.dashboard_model import BROWSER_NAMES, display_name


CATEGORIES = {
    "entertainment": "Giải trí",
    "work_study": "Làm việc & học tập",
    "social_media": "Mạng xã hội",
}


def _seconds(row):
    value = float(row.get("screen", 0))
    return value if math.isfinite(value) and value > 0 else 0.0


def activity_report(store, start_day, end_day):
    """Chụp số liệu focus trong khoảng ngày, tính website bên trong browser.

    Chạy ở process chính giữ Store. Khóa Store giữ số liệu nhất quán trong
    lúc đọc. Website được giới hạn theo tổng browser mỗi ngày để tổng thời
    lượng của báo cáo luôn bằng tổng app. Phần browser thiếu tên miền được
    giữ trong missing_seconds để người dùng thấy phần dữ liệu còn thiếu.
    """
    start, end = date.fromisoformat(start_day), date.fromisoformat(end_day)
    if not start <= end or (end - start).days >= 30:
        raise ValueError("Chọn khoảng từ 1 đến 30 ngày.")
    usage = defaultdict(float)
    total = missing = 0.0
    with store.lock:
        day = start
        while day <= end:
            day_text = day.isoformat()
            for row in store.report(day_text):
                seconds = _seconds(row)
                if row["kind"] != "app" or not seconds:
                    continue
                total += seconds
                name = row["name"]
                if name not in BROWSER_NAMES:
                    usage[("app", name, "")] += seconds
                    continue
                websites = [website for website in store.browser_report(day_text, name)
                            if website.get("browser") == name]
                known = sum(_seconds(website) for website in websites)
                scale = min(1.0, seconds / known) if known else 1.0
                for website in websites:
                    usage[("web", website["name"], name)] += _seconds(website) * scale
                missing += max(0.0, seconds - known)
            day += timedelta(days=1)
    items = [dict(kind=kind, name=name, browser=browser, seconds=seconds)
             for (kind, name, browser), seconds in usage.items() if seconds > 0]
    items.sort(key=lambda item: (-item["seconds"], item["kind"], item["name"], item["browser"]))
    return dict(start_day=start_day, end_day=end_day, items=items,
                total_seconds=total, missing_seconds=missing)


def target_key(item):
    """Cùng tên miền trên nhiều browser chỉ cần hỏi model một lần."""
    return item["kind"], item["name"]


def classification_targets(items):
    """Bỏ các mục trùng; chỉ gửi tên app hoặc tên miền tới API."""
    unique = {}
    for item in items:
        key = target_key(item)
        unique[key] = dict(kind=item["kind"], name=item["name"],
                           display_name=display_name(item["name"]) if item["kind"] == "app" else item["name"])
    return list(unique.values())


def summarize(snapshot, answers):
    """Ghép nhãn AI với thời lượng đã ghi và tính tỷ lệ bằng Python."""
    total = snapshot["total_seconds"]
    groups = {key: dict(label=label, seconds=0.0, items=[]) for key, label in CATEGORIES.items()}
    for item in snapshot["items"]:
        answer = answers[target_key(item)]
        group = groups[answer["choice"]]
        detail = dict(item, confidence=answer["confidence"])
        group["items"].append(detail)
        group["seconds"] += item["seconds"]
    for group in groups.values():
        group["percent"] = group["seconds"] / total * 100 if total else 0.0
    return groups
