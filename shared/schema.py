"""Hằng số + bộ sinh dữ liệu mẫu DÙNG CHUNG cho cả app quản trị và app bán hàng."""
import numpy as np
import pandas as pd

# Giá nền tham chiếu theo giống (đ) – dùng để SINH dữ liệu mẫu
BREEDS = {
    "Mèo ta / Mướp": 1_200_000,
    "Mèo ta lai Anh": 2_400_000,
    "Anh lông ngắn": 4_200_000,
    "Anh lông dài": 4_800_000,
    "Scottish Fold": 5_000_000,
}
COLORS = ["Xám xanh", "Vàng / Cam", "Trắng tuyết", "Mướp vằn", "Tam thể"]
COATS = ["Lông ngắn", "Lông vừa", "Lông dài"]
SEXES = ["Đực", "Cái"]
HEALTH = ["Khỏe", "Bệnh nhẹ", "Bệnh nặng"]
STATUS = ["Đang nuôi", "Đang giữ", "Đã có chủ"]   # "Đang giữ": khách đã đặt giữ ở app bán hàng

COLS = ["id", "name", "breed", "age_months", "color", "sex", "coat", "health",
        "vaccine_doses", "neutered", "dewormed", "days_in_store",
        "intake_cost", "medical_cost", "price", "status"]
NUM_COLS = ["age_months", "vaccine_doses", "neutered", "dewormed",
            "days_in_store", "intake_cost", "medical_cost", "price"]
LABELS = {
    "id": "Mã hồ sơ", "name": "Tên", "breed": "Giống mèo", "age_months": "Tuổi (tháng)",
    "color": "Màu lông", "sex": "Giới tính", "coat": "Độ dài lông", "health": "Sức khỏe",
    "vaccine_doses": "Số mũi vaccine", "neutered": "Triệt sản", "dewormed": "Tẩy giun",
    "days_in_store": "Số ngày ở cửa hàng", "intake_cost": "Giá nhập từ trạm",
    "medical_cost": "Chi phí y tế", "price": "Giá bán", "status": "Trạng thái",
}
# Chi phí chuẩn (đ) – dùng chung cho sinh dữ liệu và mô phỏng chi phí
VACCINE_COST, NEUTER_COST, DEWORM_COST = 220_000, 450_000, 80_000
TREATMENT_COST = {"Khỏe": 0, "Bệnh nhẹ": 300_000, "Bệnh nặng": 900_000}
FOOD_PER_DAY, LITTER_PER_DAY = 25_000, 10_000

PET_NAMES = ["Bông", "Mướp", "Cam", "Tuyết", "Mây", "Mít", "Bơ", "Sữa", "Xoài", "Gạo", "Nếp", "Lu",
             "Mochi", "Kem", "Đậu", "Na", "Bí", "Susu", "Nút", "Ú", "Tũn", "Mun", "Khói", "Hạt Dẻ"]


def medical_cost(doses, neutered, dewormed, health):
    return doses * VACCINE_COST + neutered * NEUTER_COST + dewormed * DEWORM_COST + TREATMENT_COST[health]


def generate(n=300, seed=42):
    """Sinh dữ liệu giả có quy luật (giá phụ thuộc giống, tuổi, màu, lông, sức khỏe, số ngày) + nhiễu + ô thiếu."""
    rng = np.random.default_rng(seed)
    rows = []
    breeds = list(BREEDS)
    for i in range(n):
        breed = rng.choice(breeds, p=[.34, .22, .18, .13, .13])
        age = int(np.clip(rng.gamma(2.2, 6.5) + 2, 2, 84))
        color = rng.choice(COLORS)
        sex = rng.choice(SEXES)
        coat = "Lông dài" if breed == "Anh lông dài" else rng.choice(COATS, p=[.62, .26, .12])
        health = rng.choice(HEALTH, p=[.74, .19, .07])
        doses = int(rng.choice([0, 1, 2, 3], p=[.15, .25, .45, .15]))
        neutered = int(rng.random() < (.55 if age > 7 else .1))
        dewormed = int(rng.random() < .8)
        days = int(np.clip(rng.gamma(1.8, 11), 1, 90))

        age_f = 1.18 if age <= 6 else 1.0 if age <= 18 else 0.82 if age <= 36 else 0.66
        color_f = {"Trắng tuyết": 1.10, "Xám xanh": 1.06, "Tam thể": 1.04}.get(color, 1.0)
        coat_f = {"Lông dài": 1.08, "Lông vừa": 1.03}.get(coat, 1.0)
        health_f = {"Khỏe": 1.0, "Bệnh nhẹ": .82, "Bệnh nặng": .58}[health]
        stock_f = 0.95 ** (days // 30)
        price = BREEDS[breed] * age_f * color_f * coat_f * health_f * stock_f
        price += doses * 200_000 + neutered * 400_000 + dewormed * 70_000      # cửa hàng tính lại phần lớn chi phí y tế vào giá
        price *= float(np.exp(rng.normal(0, .07)))
        price = int(round(price / 50_000) * 50_000)
        intake = int(round(BREEDS[breed] * rng.uniform(.18, .32) / 50_000) * 50_000)
        rows.append(dict(
            id=f"CAT-{i + 1:03d}", name=rng.choice(PET_NAMES), breed=breed, age_months=age, color=color,
            sex=sex, coat=coat, health=health, vaccine_doses=doses, neutered=neutered, dewormed=dewormed,
            days_in_store=days, intake_cost=intake, medical_cost=medical_cost(doses, neutered, dewormed, health),
            price=price, status="Đã có chủ" if rng.random() < .55 else "Đang nuôi"))
    df = pd.DataFrame(rows, columns=COLS)
    for col, frac in (("color", .035), ("age_months", .025)):      # cố tình làm thiếu để thực hành làm sạch
        idx = rng.choice(n, int(n * frac), replace=False)
        df[col] = df[col].astype(object) if col == "color" else df[col].astype(float)
        df.loc[idx, col] = np.nan
    return df


