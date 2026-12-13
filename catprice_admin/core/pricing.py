"""Nghiệp vụ định giá: công thức lai ML + quy tắc, mô phỏng chi phí nuôi, chiến lược giảm giá/combo/phân khúc."""
import numpy as np
import pandas as pd

from . import data as D
from . import ml

HEALTH_FACTOR = {"Khỏe": 1.0, "Bệnh nhẹ": 0.80, "Bệnh nặng": 0.55}
STOCK_DROP, STOCK_STEP = 0.05, 30          # mỗi 30 ngày giảm 5%
PROFIT_MARGIN = 0.08
CARE_PER_DAY = D.FOOD_PER_DAY + D.LITTER_PER_DAY


def stock_factor(days): return (1 - STOCK_DROP) ** (int(days) // STOCK_STEP)


def _row(inp, **override):
    r = dict(age_months=inp["age_months"], days_in_store=inp["days_in_store"], vaccine_doses=inp["vaccine_doses"],
             neutered=inp["neutered"], dewormed=inp["dewormed"], breed=inp["breed"], color=inp["color"],
             sex=inp["sex"], coat=inp["coat"], health=inp["health"])
    r.update(override)
    return pd.DataFrame([r])


def recommend(inp):
    """Giá đề xuất = max(Giá sàn, Giá nền(ML) × HS sức khỏe × HS tồn kho) + Chi phí cố định + Lợi nhuận."""
    ds, bm = ml.prepared(), ml.base_model()
    pre, model, sigma = ds["pre"], bm["model"], bm["sigma"]

    # Giá nền = dự đoán cho mèo cùng giống/tuổi/màu/lông NHƯNG khỏe mạnh, mới nhập, chưa làm thủ tục y tế
    base = float(ml.to_price(model.predict(pre.transform(_row(inp, health="Khỏe", days_in_store=0,
                                                              vaccine_doses=0, neutered=0, dewormed=0))))[0])
    hf, sf = HEALTH_FACTOR[inp["health"]], stock_factor(inp["days_in_store"])
    r3 = lambda v: float(round(v, -3))                      # làm tròn nghìn đồng để các dòng cộng khớp nhau
    base = r3(base)
    adjusted = r3(base * hf * sf)
    floor = r3(inp["intake_cost"] + inp["days_in_store"] * CARE_PER_DAY)
    core = max(floor, adjusted)
    fixed = inp["vaccine_doses"] * D.VACCINE_COST + inp["neutered"] * D.NEUTER_COST + inp["dewormed"] * D.DEWORM_COST \
        + D.TREATMENT_COST[inp["health"]]
    profit = r3((core + fixed) * PROFIT_MARGIN)
    price = core + fixed + profit

    market = r3(float(ml.to_price(model.predict(pre.transform(_row(inp))))[0]))  # giá thị trường theo mô hình đầy đủ
    low, high = r3(market * np.exp(-sigma)), r3(market * np.exp(sigma))
    total_cost = floor + fixed
    steps = [("Giá nền (ML)", base, "total"), ("Hệ số sức khỏe", r3(base * hf) - base, "delta"),
             ("Hệ số tồn kho", adjusted - r3(base * hf), "delta")]
    if floor > adjusted:
        steps.append(("Nâng lên giá sàn", floor - adjusted, "delta"))
    steps += [("Chi phí cố định", fixed, "delta"), ("Lợi nhuận", profit, "delta"), ("Giá đề xuất", price, "total")]
    out = dict(price=price, base=base, floor=floor, fixed=fixed, profit=profit, market=market, low=low, high=high,
               confidence=max(0, min(99, round(bm["r2"] * 100))), margin_pct=profit / price * 100,
               floor_applied=floor > adjusted, health_factor=hf, stock_factor=sf, total_cost=total_cost,
               steps=[dict(label=a, value=float(b), kind=c) for a, b, c in steps],
               margin_status="Có lời" if price - total_cost > 0.05 * total_cost else "Sắp hòa vốn" if price > total_cost else "Đang lỗ")
    out["warning"] = None
    if price > high:
        out["warning"] = ("Giá sàn (nhập + chi phí nuôi) đang cao hơn giá thị trường dự đoán. Nếu bán theo thị trường sẽ lỗ — "
                          "cân nhắc giảm giá để hòa vốn và giải phóng chuồng." if floor > adjusted else
                          "Giá đề xuất vượt khung thị trường — cân nhắc giảm lợi nhuận hoặc bán kèm combo để khách thấy hợp lý hơn.")
    own = inp.get("my_price")
    if own:
        out["check"] = ("Quá rẻ" if own < low else "Quá đắt" if own > high else "Giá hợp lý")
        out["check_msg"] = {"Quá rẻ": "Thấp hơn khoảng thị trường — có thể bạn đang bỏ lỡ lợi nhuận.",
                            "Quá đắt": "Cao hơn khoảng thị trường — mèo có thể ở lâu hơn và tốn thêm chi phí nuôi.",
                            "Giá hợp lý": "Nằm trong khoảng thị trường dự đoán."}[out["check"]]
        out["check_under_cost"] = own < total_cost
    return out


# ------------------------------------------------------------------ Mô phỏng chi phí nuôi
def cost_simulation(p):
    days = int(p["days"])
    events = {}
    sched = {"Tiêm phòng": [5, 26, 47][:p["vaccine_doses"]], "Tẩy giun": [3] if p["dewormed"] else [],
             "Triệt sản": [32] if p["neutered"] else [], "Điều trị": [14] if p["health"] != "Khỏe" else []}
    price_of = {"Tiêm phòng": D.VACCINE_COST, "Tẩy giun": D.DEWORM_COST, "Triệt sản": D.NEUTER_COST,
                "Điều trị": D.TREATMENT_COST[p["health"]]}
    for kind, ds_ in sched.items():
        for d in ds_:
            events.setdefault(d, []).append((kind, price_of[kind]))
    cum, total, series, be = p["intake"], p["intake"], [], None
    food = litter = med = 0
    series.append(cum)
    for d in range(1, days + 1):
        food += p["food"]; litter += p["litter"]
        cum += p["food"] + p["litter"]
        for kind, c in events.get(d, []):
            cum += c; med += c
        series.append(cum)
        if be is None and cum >= p["market"]:
            be = d
    return dict(series=series, break_even=be, total=cum, loss=max(0, cum - p["market"]),
                breakdown=dict(food=food, litter=litter, medical=med, intake=p["intake"]),
                events=[dict(day=d, kind=k, cost=c) for d, lst in sorted(events.items()) if d <= days for k, c in lst])


# ------------------------------------------------------------------ Chiến lược kinh doanh
COMBOS = [  # (tên, mô tả, [(hạng mục, giá lẻ, giá vốn)], thủ tục y tế đi kèm)
    ("Gói Cơ bản", "Mèo + 1 mũi vaccine + cát 5kg", [("Vaccine 1 mũi", 300_000, 220_000), ("Cát 5kg", 120_000, 70_000)]),
    ("Gói Tiêu chuẩn", "Mèo + 2 mũi vaccine + cát + hạt 2kg", [("Vaccine 2 mũi", 600_000, 440_000), ("Cát 5kg", 120_000, 70_000), ("Hạt 2kg", 260_000, 170_000)]),
    ("Gói Trọn gói", "Mèo + vaccine + triệt sản + cát + thức ăn 1 tháng", [("Vaccine 2 mũi", 600_000, 440_000), ("Triệt sản", 650_000, 450_000), ("Cát 5kg", 120_000, 70_000), ("Hạt 1 tháng", 700_000, 450_000)]),
]
COMBO_DISCOUNT = 0.10

ADVICE = {
    "Mèo cần chăm sóc": "Ưu tiên điều trị rồi mới niêm yết; bán kèm gói y tế để bù chi phí. Không giảm giá sâu trước khi khỏi.",
    "Tồn kho lâu": "Kích hoạt lộ trình giảm giá theo ngày và ghép combo để giữ biên lợi nhuận dương, tránh nuôi quá mốc hòa vốn.",
    "Giống ngoại giá cao": "Giữ giá niêm yết chuẩn, đăng ảnh/video chất lượng cao, bán kèm Gói Tiêu chuẩn để tăng lợi nhuận mỗi đơn.",
    "Mèo ta phổ thông": "Bán nhanh với giá dễ tiếp cận, ghép Gói Cơ bản; vòng quay chuồng nhanh quan trọng hơn biên lợi nhuận.",
}


def strategy():
    df = ml.prepared()["df"].copy()
    df["profit"] = df["price"] - df["intake_cost"] - df["medical_cost"] - df["days_in_store"] * CARE_PER_DAY
    avg_margin = float((df["price"] - df["intake_cost"] - df["medical_cost"]).mean())
    break_even_days = int(max(1, avg_margin // CARE_PER_DAY))
    ladder = [dict(range="0 – 29 ngày", discount=0, note="Giữ nguyên giá đề xuất, ưu tiên khách xem trực tiếp."),
              dict(range="Sau 30 ngày", discount=5, note="Ưu đãi nhẹ hoặc tặng kèm cát vệ sinh 5kg."),
              dict(range="Sau 60 ngày", discount=10, note="Ghép combo phụ kiện để giữ biên lợi nhuận dương."),
              dict(range="Từ 90 ngày", discount=15, note="Ưu tiên tìm mái ấm nhanh, chấp nhận hòa vốn.")]
    by_days = []
    for lo, hi in ((0, 14), (15, 29), (30, 59), (60, 999)):
        g = df[(df["days_in_store"] >= lo) & (df["days_in_store"] <= hi)]
        by_days.append(dict(label=f"{lo}–{hi} ngày" if hi < 999 else f"{lo}+ ngày", n=len(g),
                            profit=float(g["profit"].mean()) if len(g) else 0.0))

    avg_price = float(df["price"].mean())
    combos = []
    for name, desc, items in COMBOS:
        retail = sum(i[1] for i in items); cost = sum(i[2] for i in items)
        combo_acc = retail * (1 - COMBO_DISCOUNT)
        cat_profit = float(df["profit"].mean())                                    # lợi nhuận TB của riêng con mèo
        sep, comb = cat_profit + retail - cost, cat_profit + combo_acc - cost      # bán lẻ vs bán combo (giảm 10% phụ kiện)
        combos.append(dict(name=name, desc=desc, price=avg_price + combo_acc, retail=avg_price + retail,
                           saving_pct=COMBO_DISCOUNT * 100, margin_combo=float(comb / (avg_price + combo_acc) * 100),
                           margin_retail=float(sep / (avg_price + retail) * 100), profit_combo=float(comb), profit_retail=float(sep),
                           extra_profit=float(comb - cat_profit)))

    # Phân khúc bằng K-Means tự viết
    h = df["health"].map({"Khỏe": 0, "Bệnh nhẹ": 1, "Bệnh nặng": 2}).to_numpy(float)
    F = np.column_stack([df["age_months"].fillna(df["age_months"].median()), df["price"], df["days_in_store"], h])
    Z = (F - F.mean(0)) / (F.std(0) + 1e-9)
    labels, C = ml.kmeans(Z, 4, seed=3)
    names, left = {}, set(range(4))
    for key, picker in (("Mèo cần chăm sóc", lambda j: C[j, 3]), ("Tồn kho lâu", lambda j: C[j, 2]),
                        ("Giống ngoại giá cao", lambda j: C[j, 1])):
        j = max(left, key=picker); names[j] = key; left.discard(j)
    for j in left:
        names[j] = "Mèo ta phổ thông"
    clusters = []
    for j in range(4):
        g = df[labels == j]
        clusters.append(dict(name=names[j], share=float(len(g) / len(df) * 100), n=len(g),
                             age=float(g["age_months"].mean()), price=float(g["price"].mean()), days=float(g["days_in_store"].mean()),
                             advice=ADVICE[names[j]]))
    clusters.sort(key=lambda c: -c["share"])
    return dict(avg_margin=avg_margin, break_even_days=break_even_days, care_per_day=CARE_PER_DAY, ladder=ladder,
                by_days=by_days, combos=combos, clusters=clusters)
