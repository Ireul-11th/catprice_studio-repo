"""CatPrice Studio – Quản trị dữ liệu mèo cứu hộ. Chạy: python app.py  rồi mở http://127.0.0.1:5000"""
import io
import time

import numpy as np
import pandas as pd
from flask import Flask, Response, jsonify, redirect, render_template, request

from core import data as D
from core import ml, pricing

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024


@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify(error=str(e)), 400


def num(d, key, default, lo, hi, cast=float):
    try:
        v = cast(d.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"Giá trị «{key}» không hợp lệ")
    return min(max(v, lo), hi)


# ------------------------------------------------------------------ Trang
NAV = [("data", "Quản trị dữ liệu", "database"), ("explore", "Khám phá dữ liệu", "bar-chart-3"),
       ("train", "Huấn luyện mô hình", "cpu"), ("predict", "Dự đoán giá", "tag"),
       ("strategy", "Chiến lược & chi phí", "line-chart")]


def page(name, title, sub):
    return render_template(f"{name}.html", active=name, title=title, sub=sub, nav=NAV, opts=dict(
        breeds=list(D.BREEDS), colors=D.COLORS, coats=D.COATS, sexes=D.SEXES, health=D.HEALTH, status=D.STATUS))


@app.route("/")
def home(): return redirect("/data")
@app.route("/data")
def p_data(): return page("data", "Quản trị dữ liệu", "Thêm, sửa, nhập/xuất hồ sơ mèo cứu hộ và kiểm tra chất lượng dữ liệu")
@app.route("/explore")
def p_explore(): return page("explore", "Khám phá dữ liệu", "Thống kê mô tả, phân phối giá và mối tương quan giữa các biến")
@app.route("/train")
def p_train(): return page("train", "Huấn luyện mô hình", "Xem Gradient Descent học từng vòng lặp và KNN chọn láng giềng")
@app.route("/predict")
def p_predict(): return page("predict", "Dự đoán giá", "Nhập thông tin mèo để có giá đề xuất, khung thị trường và cấu thành giá")
@app.route("/strategy")
def p_strategy(): return page("strategy", "Chiến lược & chi phí nuôi", "Lộ trình giảm giá, combo, phân khúc mèo và điểm hòa vốn")


# ------------------------------------------------------------------ CRUD
@app.get("/api/cats")
def cats_list():
    df = D.load()
    q = (request.args.get("q") or "").strip().lower()
    if q:
        mask = df["id"].astype(str).str.lower().str.contains(q, regex=False) | df["name"].astype(str).str.lower().str.contains(q, regex=False)
        df = df[mask]
    for col in ("breed", "health", "status"):
        v = request.args.get(col)
        if v:
            df = df[df[col] == v]
    if request.args.get("missing") == "1":
        df = df[df.isna().any(axis=1)]
    sort = request.args.get("sort", "id")
    if sort in D.COLS:
        df = df.sort_values(sort, ascending=request.args.get("dir", "asc") == "asc", na_position="last", kind="stable")
    per = num(request.args, "per", 12, 5, 100, int)
    page_n = num(request.args, "page", 1, 1, 10 ** 6, int)
    total = len(df)
    chunk = df.iloc[(page_n - 1) * per: page_n * per]
    return jsonify(rows=D.to_records(chunk), total=total, page=page_n, pages=max(1, -(-total // per)),
                   quality=D.quality(D.load()))


@app.post("/api/cats")
def cats_create():
    rec = D.parse_record(request.get_json(force=True))
    rec["id"] = D.next_id(D.load())
    D.db.insert_cat(rec)
    return jsonify(ok=True, id=rec["id"])


@app.put("/api/cats/<cid>")
def cats_update(cid):
    rec = D.parse_record(request.get_json(force=True))
    if not D.db.update_cat(cid, rec):
        return jsonify(error="Không tìm thấy hồ sơ"), 404
    return jsonify(ok=True)


@app.delete("/api/cats/<cid>")
def cats_delete(cid):
    if not D.db.delete_cat(cid):
        return jsonify(error="Không tìm thấy hồ sơ"), 404
    return jsonify(ok=True)


# ------------------------------------------------------------------ Đặt giữ từ app bán hàng
@app.get("/api/reservations")
def reservations():
    return jsonify(rows=D.db.list_reservations("active"))


@app.post("/api/reservations/<rid>/<action>")
def reservation_close(rid, action):
    if action not in ("sold", "release"):
        return jsonify(error="Thao tác không hợp lệ"), 400
    if not D.db.close_reservation(rid, sold=action == "sold"):
        return jsonify(error="Đơn giữ không còn hiệu lực"), 404
    return jsonify(ok=True)


@app.post("/api/import")
def import_csv():
    f = request.files.get("file")
    if not f:
        raise ValueError("Chưa chọn tệp CSV")
    try:
        new = pd.read_csv(io.BytesIO(f.read()), encoding="utf-8-sig")
    except Exception:
        raise ValueError("Không đọc được tệp. Hãy dùng CSV mã hóa UTF-8")
    required = {"breed", "age_months", "health", "days_in_store", "price"}
    if required - set(new.columns):
        raise ValueError("Thiếu cột bắt buộc: " + ", ".join(sorted(required - set(new.columns))))
    for c in D.COLS:
        if c not in new.columns:
            new[c] = np.nan
    new["status"] = new["status"].fillna("Đang nuôi")
    new["name"] = new["name"].fillna("Chưa đặt tên")
    new["vaccine_doses"] = new["vaccine_doses"].fillna(0)
    for c in ("neutered", "dewormed"):
        new[c] = new[c].fillna(0)
    bad = ~new["breed"].isin(D.BREEDS)
    dropped = int(bad.sum())
    new = new[~bad]
    replace = request.form.get("mode") == "replace"
    cur = pd.DataFrame(columns=D.COLS) if replace else D.load()
    start = int(D.next_id(cur).split("-")[1]) if len(cur) else 1
    new = new.copy()
    new["id"] = [f"CAT-{start + i:03d}" for i in range(len(new))]
    for c in D.NUM_COLS:
        new[c] = pd.to_numeric(new[c], errors="coerce")
    new["medical_cost"] = new["medical_cost"].astype(float)
    hole = new["medical_cost"].isna()
    if hole.any():                                   # tự tính chi phí y tế cho dòng chưa có
        new.loc[hole, "medical_cost"] = [D.medical_cost(r.vaccine_doses, r.neutered, r.dewormed, r.health if r.health in D.HEALTH else "Khỏe")
                                          for r in new[hole].itertuples()]
    D.save(pd.concat([cur, new[D.COLS]], ignore_index=True))
    return jsonify(ok=True, added=len(new), dropped=dropped, replaced=replace)


@app.get("/api/export")
def export_csv():
    out = D.load().to_csv(index=False).encode("utf-8-sig")        # utf-8-sig để Excel đọc đúng tiếng Việt
    return Response(out, mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=rescue_cats.csv"})


@app.post("/api/clean")
def clean():
    df, report = D.clean(D.load())
    D.save(df)
    return jsonify(ok=True, report=report, quality=D.quality(df))


@app.post("/api/generate")
def generate():
    n = num(request.get_json(force=True) or {}, "n", 300, 50, 2000, int)
    D.save(D.generate(n, seed=int(time.time()) % 10 ** 6))
    return jsonify(ok=True, n=n)


# ------------------------------------------------------------------ Khám phá
@app.get("/api/explore")
def explore():
    raw = D.load()
    ds = ml.prepared()
    df = ds["df"]
    desc_cols = ["age_months", "days_in_store", "medical_cost", "intake_cost", "price"]
    desc = []
    for c in desc_cols:
        v = raw[c].dropna().to_numpy(float)
        desc.append(dict(col=D.LABELS[c], mean=v.mean(), std=v.std(ddof=1), median=float(np.median(v)), min=v.min(), max=v.max(), n=len(v)))
    price = df["price"].to_numpy(float)
    counts, edges = np.histogram(price, bins=12)
    boxes = []
    for b in D.BREEDS:
        v = np.sort(df.loc[df["breed"] == b, "price"].to_numpy(float))
        if len(v) < 4:
            continue
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        lo_f, hi_f = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        inside = v[(v >= lo_f) & (v <= hi_f)]
        boxes.append(dict(label=b, q1=q1, med=med, q3=q3, lo=inside.min(), hi=inside.max(), out=v[(v < lo_f) | (v > hi_f)].tolist(), n=len(v)))
    corr_cols = ["age_months", "days_in_store", "medical_cost", "intake_cost", "price"]
    M = df[corr_cols].astype(float)
    M = M.fillna(M.median())
    corr = np.corrcoef(M.to_numpy().T)
    return jsonify(shape=[len(raw), len(raw.columns)], quality=D.quality(raw), head=D.to_records(raw.head(5)), desc=desc,
                   hist=dict(counts=counts.tolist(), edges=edges.tolist(), median=float(np.median(price)), mean=float(price.mean())),
                   boxes=boxes, corr=dict(labels=[D.LABELS[c] for c in corr_cols], m=corr.round(2).tolist()),
                   missing=D.quality(raw)["missing_by_col"])


# ------------------------------------------------------------------ Huấn luyện
def _sample(arr, n):
    if len(arr) <= n:
        return [float(x) for x in arr]
    idx = np.unique(np.linspace(0, len(arr) - 1, n).astype(int))
    return [float(arr[i]) for i in idx]


@app.post("/api/train")
def train():
    body = request.get_json(force=True)
    ds = ml.prepared()
    X, y, tr, va, price = ds["X"], ds["y"], ds["tr"], ds["va"], ds["price"]
    lr = num(body, "lr", 0.05, 0.0001, 5.0)
    epochs = num(body, "epochs", 200, 10, 2000, int)
    lam = num(body, "lam", 0.0, 0.0, 10.0)
    t = time.perf_counter()
    m = ml.LinearRegressionGD(lr, epochs, lam).fit(X[tr], y[tr], X[va], y[va], X[va], n_frames=70)
    ms = (time.perf_counter() - t) * 1000
    h = m.history
    pred = ml.to_price(m.predict(X[va])) if not h["diverged"] else np.full(len(va), np.nan)
    ne = ml.LinearRegressionNormal(lam).fit(X[tr], y[tr])
    ne_pred = ml.to_price(ne.predict(X[va]))
    frames = [ml.to_price(f).round(-3).astype(int).tolist() for f in h["frames"]]
    names = ds["pre"].names
    order = np.argsort(-np.abs(ne.w))[:8]
    return jsonify(
        history=dict(train=_sample(h["train"], 300), val=_sample(h["val"], 300), n=len(h["train"])),
        diverged=h["diverged"], actual=price[va].round(-3).astype(int).tolist(), frames=frames,
        frame_epochs=h["frame_epochs"], ms=ms,
        gd=metrics_json(price[va], pred), normal=metrics_json(price[va], ne_pred),
        weights=[dict(name=names[i], gd=float(m.w[i]) if not h["diverged"] else None, ne=float(ne.w[i])) for i in order],
        n_train=len(tr), n_val=len(va))


def metrics_json(y, p):
    if np.isnan(p).any():
        return dict(mae=None, rmse=None, r2=None)
    return ml.metrics(y, p)


@app.post("/api/knn")
def knn():
    body = request.get_json(force=True)
    ds = ml.prepared()
    X, y, tr, va, price, df = ds["X"], ds["y"], ds["tr"], ds["va"], ds["price"], ds["df"]
    k = num(body, "k", 5, 1, 30, int)
    metric = "manhattan" if body.get("metric") == "manhattan" else "euclid"
    weighted, feat = bool(body.get("weighted")), bool(body.get("feat", True))
    m = ml.KNNRegressor(k, metric, weighted, feat).fit(X[tr], y[tr])
    qi = int(num(body, "query", 0, 0, len(va) - 1, int))
    q = X[va][qi:qi + 1]
    idx, dist = m.neighbors(q)
    pts, qp = ml.pca2(m.X, q * m.sc)
    pred_all = ml.to_price(m.predict(X[va]))
    cols = ["name", "breed", "age_months", "color", "health", "price"]
    nb = df.iloc[tr[idx[0]]][cols]
    return jsonify(points=pts.round(3).tolist(), prices=price[tr].round(-3).astype(int).tolist(), query=qp[0].round(3).tolist(),
                   neighbors=idx[0].tolist(), dist=dist[0].round(3).tolist(), pred=float(ml.to_price(m.predict(q))[0]),
                   actual=float(price[va][qi]), metrics=ml.metrics(price[va], pred_all),
                   n_query=len(va), query_info=D.to_records(df.iloc[[va[qi]]][cols])[0], rows=D.to_records(nb))


@app.get("/api/compare")
def compare(): return jsonify(ml.compare())


# ------------------------------------------------------------------ Định giá, chi phí, chiến lược
@app.post("/api/predict")
def predict():
    b = request.get_json(force=True)
    rec = D.parse_record({**b, "price": None, "status": "Đang nuôi"})
    rec["age_months"] = rec["age_months"] if rec["age_months"] is not None else 12
    rec["color"] = rec["color"] or D.COLORS[0]
    my = b.get("my_price")
    rec["my_price"] = float(my) if my not in (None, "") else None
    return jsonify(pricing.recommend(rec))


@app.post("/api/cost")
def cost():
    b = request.get_json(force=True)
    p = dict(days=num(b, "days", 45, 1, 365, int), intake=num(b, "intake", 1_200_000, 0, 1e8, int),
             food=num(b, "food", 25_000, 0, 1e6, int), litter=num(b, "litter", 10_000, 0, 1e6, int),
             vaccine_doses=num(b, "vaccine_doses", 2, 0, 3, int), dewormed=num(b, "dewormed", 1, 0, 1, int),
             neutered=num(b, "neutered", 0, 0, 1, int), market=num(b, "market", 3_500_000, 1, 1e9, int),
             health=b.get("health") if b.get("health") in D.HEALTH else "Khỏe")
    return jsonify(pricing.cost_simulation(p))


@app.get("/api/strategy")
def strategy(): return jsonify(pricing.strategy())


if __name__ == "__main__":
    D.load()                                 # tạo dữ liệu mẫu ở lần chạy đầu
    app.run(debug=True, port=5000)   # app bán hàng chạy ở cổng 5001
