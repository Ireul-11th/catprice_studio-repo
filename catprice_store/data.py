"""Dữ liệu cho app bán hàng: mèo đọc từ SQLite DÙNG CHUNG với app quản trị (shared/db.py).

Combo / thông tin cửa hàng vẫn khai báo ở đây. Giao diện bán hàng KHÔNG hiển thị giá vốn / lợi nhuận.
"""
from datetime import date, timedelta
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # import thư mục `shared` dùng chung
from shared import db   # noqa: E402

STATIC_CATS = Path(__file__).parent / "static" / "img" / "cats"

STORE = {
    "name": "CatPrice Studio",
    "address": "142 Nguyễn Đình Chiểu, Phường Võ Thị Sáu, Quận 3, TP.HCM",
    "phone": "0903 456 789",
    "hours": "Thứ 2 – Chủ nhật: 09:00 – 20:30",
}

COMBOS = [
    dict(id="khoi-dau", name="Combo Khởi Đầu Êm Ấm", price=490_000, old=600_000, icon="package",
         desc="Cát đậu nành 6L, khay vệ sinh thành cao, xẻng lọc và bát ăn gốm đôi."),
    dict(id="y-te", name="Combo Y Tế 1 Năm", price=650_000, old=800_000, icon="heart",
         desc="Gói tiêm nhắc lại hàng năm, 4 kỳ tẩy giun và 2 lần khám tổng quát định kỳ."),
    dict(id="don-be", name="Combo Đón Bé Về Nhà", price=890_000, old=1_100_000, icon="bag",
         desc="Lồng vận chuyển thoáng khí, hạt dinh dưỡng 2kg, cát đậu nành 6L và cần câu mèo."),
]

BUNDLE_EXTRA = 450_000      # giá gói chuẩn bị tháng đầu khi mua kèm mèo
BUNDLE_LIST_EXTRA = 770_000  # giá lẻ của gói đó
BUNDLE_ITEMS = ["Gói vaccine nhắc lại & tẩy giun 6 tháng", "Cát đậu nành khử mùi 10L + Hạt dinh dưỡng 2kg"]

AGE_GROUPS = [("con", "Mèo con", 0, 11), ("thanh-nien", "Thanh niên", 12, 35),
              ("truong-thanh", "Trưởng thành", 36, 95), ("gia", "Già", 96, 999)]


# ---------------------------------------------------------------- helpers
def age_label(c):
    m = c["age_months"]
    if m is None:
        return "Chưa rõ tuổi"
    if m < 12:
        return f"{m} tháng"
    y = m / 12
    return (f"{int(y)} tuổi" if m % 12 == 0 else f"{y:.1f}".replace(".", ",") + " tuổi")


def age_group(c):
    for key, _, lo, hi in AGE_GROUPS:
        if c["age_months"] is not None and lo <= c["age_months"] <= hi:
            return key


def _photo(cid):
    for ext in ("jpg", "jpeg", "png", "webp"):
        if (STATIC_CATS / f"{cid}.{ext}").exists():
            return f"img/cats/{cid}.{ext}"
    return None


def _journey(c):
    arr = c["arrival"]
    evs = [(0, "Về cửa hàng", "Tiếp nhận từ trạm cứu hộ, tách khu cách ly theo dõi 7 ngày đầu."),
           (4, "Tiêm mũi 1", "Tiêm vaccine 4 bệnh cơ bản, bé ăn uống tốt, không sốt."),
           (8, "Tẩy giun", "Uống thuốc tẩy giun phổ rộng và kiểm tra phân bình thường."),
           (16, "Khám sức khỏe", "Xét nghiệm máu tổng quát và siêu âm định kỳ đạt chỉ số tốt.")]
    if c["neutered"]:
        evs.append((28, "Triệt sản", "Phẫu thuật triệt sản nhẹ nhàng, vết mổ lành hoàn toàn sau 7 ngày."))
    evs += c.get("extra", [])
    evs = [e for e in sorted(evs) if e[0] <= c["days"]]
    return [dict(title=t, text=x, date=arr + timedelta(days=d)) for d, t, x in evs]


VISIBLE = ("Đang nuôi", "Đang giữ")        # mèo "Đã có chủ" không hiện ở cửa hàng

# Bảng màu minh họa theo màu lông trong dữ liệu: (fur, light, mark)
PALETTE = {
    "Xám xanh": ("#8E9EA4", "#C9D3D6", "#8E9EA4"), "Vàng / Cam": ("#E9A15F", "#FBE7CD", "#C77A35"),
    "Trắng tuyết": ("#F2EBDF", "#FFFFFF", "#E3D7C4"), "Mướp vằn": ("#B49A7A", "#EFE3D0", "#7D6648"),
    "Tam thể": ("#D9A066", "#FFFFFF", "#3F4A47"),
}
DEFAULT_COLOR = ("#B8B0A4", "#EEE9E0", "#8A8276")
EYES = ["#9BB66B", "#C9A24A", "#7FA9C2", "#D8B04A"]
BGS = ["#DCEBE5", "#FFF2D8", "#EEF3EE", "#FCEBDD"]
HEALTH_TEXT = {"Khỏe": "Khỏe mạnh", "Bệnh nhẹ": "Đang theo dõi sức khỏe", "Bệnh nặng": "Cần chăm sóc y tế đặc biệt"}


def _h(cid, n):
    return int(hashlib.md5(cid.encode()).hexdigest(), 16) % n


def _story(c):
    n = c["name"]
    if c["health"] != "Khỏe mạnh" and not c["health_ok"]:
        care = f"{n} cần người nuôi kiên nhẫn và lịch thăm khám đều đặn; đổi lại bé rất biết ơn."
    elif c["age_months"] is not None and c["age_months"] < 12:
        care = f"{n} còn nhỏ, tò mò và đang lớn nhanh, rất hợp với gia đình có thời gian chơi cùng bé."
    elif c["age_months"] is not None and c["age_months"] >= 72:
        care = f"{n} đã trưởng thành, điềm đạm và thích những góc nằm yên tĩnh."
    else:
        care = f"{n} lanh lợi, thích làm quen và rất hợp với gia đình mới."
    return (f"{n} được cứu hộ rồi chăm sóc tại CatPrice Studio {c['days']} ngày qua. "
            f"{care} Hồ sơ sức khỏe và lịch tiêm của bé luôn được cập nhật khi bạn đến xem.")


def _row_to_cat(r):
    """Biến 1 dòng trong database chung thành dict mà template đang dùng."""
    cid = r["id"]
    age = int(r["age_months"]) if r["age_months"] is not None else None
    fur, light, mark = PALETTE.get(r["color"], DEFAULT_COLOR)
    coat = r["coat"] or "Lông ngắn"
    pattern = "tabby" if r["color"] == "Mướp vằn" else "bicolor" if r["color"] == "Tam thể" \
        else "fluffy" if coat == "Lông dài" else "solid"
    neutered = bool(r["neutered"])
    c = dict(id=cid, code=cid, name=r["name"] or "Chưa đặt tên", breed=r["breed"] or "Mèo ta", age_months=age,
             gender=r["sex"] or "—", color=r["color"] or "Chưa rõ màu", coat=coat, weight=None,
             price=int(r["price"] or 0), days=int(r["days_in_store"] or 0),
             vaccinated=(r["vaccine_doses"] or 0) > 0, neutered=neutered,
             neuter_note="" if neutered else ("Chờ đủ tháng triệt sản" if age is not None and age < 7 else ""),
             health=HEALTH_TEXT.get(r["health"], "Khỏe mạnh"), health_ok=r["health"] == "Khỏe",
             pattern=pattern, fur=fur, light=light, mark=mark, eye=EYES[_h(cid, 4)], bg=BGS[_h(cid, 4)],
             status=r["status"], extra=[])
    c["story"] = _story(c)
    return c


def _decorate(c):
    c["arrival"] = date.today() - timedelta(days=c["days"])
    c["age_label"] = age_label(c)
    c["age_group"] = age_group(c)
    c["photo"] = _photo(c["id"])
    c["journey"] = _journey(c)
    c["bundle_price"] = c["price"] + BUNDLE_EXTRA
    c["bundle_list"] = c["price"] + BUNDLE_LIST_EXTRA
    return c


def get_cats():
    """Đọc mới từ DB mỗi lần gọi để luôn khớp với app quản trị."""
    db.release_expired()
    return [_decorate(_row_to_cat(r)) for r in db.cats_by_status(VISIBLE) if r["price"]]


def get_cat(cid):
    return next((c for c in get_cats() if c["id"] == cid), None)


def breeds():
    return sorted({c["breed"] for c in get_cats()})


def price_range(cats):
    if not cats:
        return 0, 1_000_000
    lo, hi = min(c["price"] for c in cats), max(c["price"] for c in cats)
    return int(lo // 100_000 * 100_000), int(-(-hi // 100_000) * 100_000)


_COMBO_BY_ID = {c["id"]: c for c in COMBOS}


def get_combo(cid):
    return _COMBO_BY_ID.get(cid)
