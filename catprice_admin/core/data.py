"""Lớp dữ liệu: đọc/ghi CSV, sinh dữ liệu mẫu, kiểm tra chất lượng, làm sạch."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))      # để import được thư mục `shared` dùng chung
from shared import db                                              # noqa: E402
from shared.schema import *                                        # noqa: E402,F401,F403  (BREEDS, COLS, generate, ...)
from shared.schema import COLS, NUM_COLS, LABELS, HEALTH, COLORS, COATS, SEXES, STATUS, BREEDS, medical_cost  # noqa: E402


def load():
    return db.load_df()


def save(df):
    """Thay cả bảng (nhập CSV / làm sạch / tạo mẫu). Sửa từng dòng dùng db.insert_cat/update_cat/delete_cat."""
    db.replace_all(df)


def version():
    """Dấu vân tay dữ liệu – dùng để biết khi nào cần huấn luyện lại."""
    return db.version()


def to_records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def next_id(df):
    nums = pd.to_numeric(df["id"].astype(str).str.extract(r"(\d+)$")[0], errors="coerce").dropna()
    return f"CAT-{int(nums.max() if len(nums) else 0) + 1:03d}"


def parse_record(d):
    """Kiểm tra và ép kiểu một hồ sơ gửi từ form. Ném ValueError với thông báo tiếng Việt."""
    def num(key, lo, hi, required=True, integer=True):
        v = d.get(key)
        if v in (None, ""):
            if required:
                raise ValueError(f"Thiếu «{LABELS[key]}»")
            return None
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"«{LABELS[key]}» phải là số")
        if not lo <= x <= hi:
            raise ValueError(f"«{LABELS[key]}» phải trong khoảng {lo:g}–{hi:g}")
        return int(x) if integer else x

    def cat(key, options, required=True):
        v = (d.get(key) or "").strip()
        if not v and not required:
            return None
        if v not in options:
            raise ValueError(f"«{LABELS[key]}» không hợp lệ")
        return v

    health = cat("health", HEALTH)
    doses = num("vaccine_doses", 0, 3)
    neutered, dewormed = num("neutered", 0, 1), num("dewormed", 0, 1)
    rec = dict(
        name=(d.get("name") or "").strip()[:30] or "Chưa đặt tên",
        breed=cat("breed", BREEDS), age_months=num("age_months", 0, 240, required=False),
        color=cat("color", COLORS, required=False), sex=cat("sex", SEXES), coat=cat("coat", COATS),
        health=health, vaccine_doses=doses, neutered=neutered, dewormed=dewormed,
        days_in_store=num("days_in_store", 0, 1000), intake_cost=num("intake_cost", 0, 100_000_000),
        price=num("price", 0, 1_000_000_000, required=False), status=cat("status", STATUS))
    mc = d.get("medical_cost")
    rec["medical_cost"] = int(float(mc)) if mc not in (None, "") else medical_cost(doses, neutered, dewormed, health)
    return rec


def quality(df):
    miss = (df.isna().mean() * 100).round(1)
    price = df["price"].dropna()
    q1, q3 = price.quantile([.25, .75]) if len(price) else (0, 0)
    iqr = q3 - q1
    outliers = int(((price < q1 - 1.5 * iqr) | (price > q3 + 1.5 * iqr)).sum()) if len(price) else 0
    cols = [c for c in COLS if c != "id"]
    return dict(rows=len(df), cols=len(COLS), n_numeric=len(NUM_COLS), n_categorical=len(COLS) - len(NUM_COLS),
                missing_pct=float(df.isna().sum().sum() / max(df.size, 1) * 100),
                missing_cells=int(df.isna().sum().sum()),
                missing_by_col={c: float(v) for c, v in miss.items() if v > 0},
                duplicates=int(df.duplicated(subset=cols).sum()), outliers=outliers,
                mean_price=float(price.mean()) if len(price) else 0, median_price=float(price.median()) if len(price) else 0,
                sold=int((df["status"] == "Đã có chủ").sum()), in_store=int((df["status"] == "Đang nuôi").sum()),
                held=int((df["status"] == "Đang giữ").sum()))


def clean(df):
    """Làm sạch: bỏ dòng trùng, bỏ dòng thiếu giá, điền thiếu (median theo giống cho số, mode theo giống cho chữ)."""
    report = []
    n0 = len(df)
    cols = [c for c in COLS if c != "id"]
    df = df.drop_duplicates(subset=cols).copy()
    if n0 - len(df):
        report.append(f"Đã bỏ {n0 - len(df)} dòng trùng lặp")
    n1 = len(df)
    df = df[df["price"].notna()].copy()
    if n1 - len(df):
        report.append(f"Đã bỏ {n1 - len(df)} dòng không có giá bán (không dùng được để huấn luyện)")
    for c in ["age_months", "days_in_store", "intake_cost", "vaccine_doses", "neutered", "dewormed", "medical_cost"]:
        k = int(df[c].isna().sum())
        if k:
            fill = df.groupby("breed")[c].transform("median").fillna(df[c].median())
            df[c] = df[c].fillna(fill)
            report.append(f"Điền {k} ô thiếu ở «{LABELS[c]}» bằng trung vị theo giống")
    for c in ["color", "coat", "sex", "health", "breed"]:
        k = int(df[c].isna().sum())
        if k:
            mode = df[c].mode()
            df[c] = df[c].fillna(mode.iloc[0] if len(mode) else "Chưa rõ")
            report.append(f"Điền {k} ô thiếu ở «{LABELS[c]}» bằng giá trị phổ biến nhất")
    return df, report or ["Dữ liệu đã sạch, không cần thay đổi"]
