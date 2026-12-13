"""Machine Learning code chay (chỉ dùng numpy): Linear Regression (GD + Normal Equation + Ridge), KNN, K-Means, metric, k-fold CV."""
import time

import numpy as np

from . import data as D

NUM_FEATURES = ["age_months", "days_in_store", "vaccine_doses", "neutered", "dewormed"]
CAT_FEATURES = {"breed": list(D.BREEDS), "color": D.COLORS, "sex": D.SEXES, "coat": D.COATS, "health": D.HEALTH}


# ------------------------------------------------------------------ Tiền xử lý
class Preprocessor:
    """Điền thiếu (median/mode) -> one-hot (bỏ cột đầu làm mốc) -> chuẩn hóa z-score cho biến số.
    Mọi thống kê chỉ học từ tập train để tránh rò rỉ dữ liệu (data leakage)."""

    def fit(self, df):
        self.median = {c: float(df[c].median()) for c in NUM_FEATURES}
        self.mode = {c: (df[c].mode().iloc[0] if df[c].notna().any() else CAT_FEATURES[c][0]) for c in CAT_FEATURES}
        filled = self._fill(df)
        self.mean = filled[NUM_FEATURES].mean().to_numpy()
        self.std = filled[NUM_FEATURES].std(ddof=0).replace(0, 1).to_numpy()
        self.names = list(NUM_FEATURES) + [f"{c}={v}" for c, vals in CAT_FEATURES.items() for v in vals[1:]]
        return self

    def _fill(self, df):
        df = df.copy()
        for c in NUM_FEATURES:
            df[c] = df[c].astype(float).fillna(self.median[c])
        for c in CAT_FEATURES:
            df[c] = df[c].fillna(self.mode[c])
        return df

    def transform(self, df):
        df = self._fill(df)
        num = (df[NUM_FEATURES].to_numpy(float) - self.mean) / self.std
        cats = [(df[c].to_numpy() == v).astype(float)[:, None] for c, vals in CAT_FEATURES.items() for v in vals[1:]]
        return np.hstack([num] + cats)


# ------------------------------------------------------------------ Metric
def mae(y, p): return float(np.mean(np.abs(y - p)))
def rmse(y, p): return float(np.sqrt(np.mean((y - p) ** 2)))
def r2(y, p):
    ss = np.sum((y - np.mean(y)) ** 2)
    return float(1 - np.sum((y - p) ** 2) / ss) if ss > 0 else 0.0
def metrics(y, p): return dict(mae=mae(y, p), rmse=rmse(y, p), r2=r2(y, p))
def to_price(y_log): return np.expm1(np.clip(y_log, 0, 25))


# ------------------------------------------------------------------ Linear Regression
class LinearRegressionGD:
    """Hồi quy tuyến tính bằng Gradient Descent. Loss = MSE/2 + (lam/2)·||w||² (Ridge khi lam>0, không phạt bias)."""

    def __init__(self, lr=0.05, epochs=300, lam=0.0):
        self.lr, self.epochs, self.lam = lr, epochs, lam

    def fit(self, X, y, Xv=None, yv=None, snap_X=None, n_frames=0):
        n, d = X.shape
        self.ym, self.ys = float(y.mean()), float(y.std() or 1.0)     # chuẩn hóa nhãn: loss bắt đầu ~0,5 thay vì hàng trăm
        y = (y - self.ym) / self.ys
        self.w, self.b = np.zeros(d), 0.0
        self.history = dict(train=[], val=[], frames=[], frame_epochs=[], diverged=False)
        marks = set(np.unique(np.round(np.linspace(0, 1, n_frames) ** 2 * (self.epochs - 1)).astype(int))) if n_frames else set()
        for e in range(self.epochs):
            err = X @ self.w + self.b - y
            loss = 0.5 * np.mean(err ** 2) + 0.5 * self.lam * np.sum(self.w ** 2)
            if not np.isfinite(loss) or loss > 1e9:
                self.history["diverged"] = True
                break
            self.history["train"].append(float(loss))
            if Xv is not None:
                self.history["val"].append(float(0.5 * np.mean(((self.predict(Xv) - self.ym) / self.ys - (yv - self.ym) / self.ys) ** 2)))
            if e in marks and snap_X is not None:
                self.history["frames"].append(self.predict(snap_X))
                self.history["frame_epochs"].append(e + 1)
            self.w = self.w - self.lr * (X.T @ err / n + self.lam * self.w)
            self.b = self.b - self.lr * err.mean()
        return self

    def predict(self, X): return (X @ self.w + self.b) * self.ys + self.ym


class LinearRegressionNormal:
    """Nghiệm đóng (Normal Equation): w = (XᵀX/n + λI)⁻¹ Xᵀy/n, dùng để đối chiếu với Gradient Descent."""

    def __init__(self, lam=0.0): self.lam = lam

    def fit(self, X, y):
        n = len(X)
        A = np.hstack([X, np.ones((n, 1))])
        reg = self.lam * np.eye(A.shape[1]); reg[-1, -1] = 0
        sol = np.linalg.pinv(A.T @ A / n + reg) @ (A.T @ y / n)
        self.w, self.b = sol[:-1], float(sol[-1])
        return self

    def predict(self, X): return X @ self.w + self.b


# ------------------------------------------------------------------ KNN
class KNNRegressor:
    """KNN hồi quy tự viết. feat=True: nhân mỗi đặc trưng với |hệ số| của Linear Regression (chuẩn hóa về 0..1)
    để các đặc trưng quan trọng (giống, sức khỏe, tuổi) chi phối khoảng cách – hai mô hình bổ sung cho nhau."""

    def __init__(self, k=5, metric="euclid", weighted=False, feat=True):
        self.k, self.metric, self.weighted, self.feat = k, metric, weighted, feat

    def fit(self, X, y):
        self.sc = np.ones(X.shape[1])
        if self.feat:
            w = np.abs(LinearRegressionNormal(0.01).fit(X, y).w)
            self.sc = w / (w.max() or 1.0)
        self.X, self.y = X * self.sc, y
        return self

    def _dist(self, Q):
        diff = (Q * self.sc)[:, None, :] - self.X[None, :, :]
        return np.sqrt((diff ** 2).sum(-1)) if self.metric == "euclid" else np.abs(diff).sum(-1)

    def neighbors(self, Q):
        dist = self._dist(Q)
        k = min(self.k, len(self.X))
        idx = np.argsort(dist, axis=1)[:, :k]
        return idx, np.take_along_axis(dist, idx, 1)

    def predict(self, Q):
        idx, dist = self.neighbors(Q)
        yk = self.y[idx]
        if not self.weighted:
            return yk.mean(1)
        w = 1.0 / (dist + 1e-9)
        return (w * yk).sum(1) / w.sum(1)


def pca2(X, Q=None):
    """PCA 2 chiều bằng SVD – để vẽ không gian đặc trưng nhiều chiều lên mặt phẳng."""
    mu = X.mean(0)
    _, _, vt = np.linalg.svd(X - mu, full_matrices=False)
    proj = lambda A: (A - mu) @ vt[:2].T
    return proj(X), (proj(Q) if Q is not None else None)


# ------------------------------------------------------------------ K-Means
def kmeans(X, k=4, iters=60, seed=0):
    rng = np.random.default_rng(seed)
    centers = [X[rng.integers(len(X))]]
    for _ in range(k - 1):                                    # k-means++ khởi tạo
        d2 = np.min([((X - c) ** 2).sum(1) for c in centers], axis=0)
        centers.append(X[rng.choice(len(X), p=d2 / d2.sum())])
    C = np.array(centers)
    for _ in range(iters):
        labels = np.argmin(((X[:, None] - C[None]) ** 2).sum(-1), axis=1)
        newC = np.array([X[labels == j].mean(0) if np.any(labels == j) else C[j] for j in range(k)])
        if np.allclose(newC, C):
            break
        C = newC
    return labels, C


# ------------------------------------------------------------------ Split + k-fold
def split_idx(n, val_frac=0.2, seed=7):
    perm = np.random.default_rng(seed).permutation(n)
    cut = int(n * (1 - val_frac))
    return perm[:cut], perm[cut:]


def kfold_cv(make_model, X, y_log, k=5, seed=11):
    """k-fold CV tự viết: chia k phần, lần lượt giữ 1 phần làm kiểm định. Trả trung bình và độ lệch chuẩn."""
    folds = np.array_split(np.random.default_rng(seed).permutation(len(X)), k)
    res = []
    for i in range(k):
        va = folds[i]
        tr = np.concatenate([folds[j] for j in range(k) if j != i])
        m = make_model().fit(X[tr], y_log[tr])
        res.append(metrics(to_price(y_log[va]), to_price(m.predict(X[va]))))
    return {key: (float(np.mean([r[key] for r in res])), float(np.std([r[key] for r in res]))) for key in ("mae", "rmse", "r2")}


# ------------------------------------------------------------------ Bộ dữ liệu đã chuẩn bị (có cache theo phiên bản file)
_cache = {}


def prepared():
    ver = D.version()
    if _cache.get("ver") == ver:
        return _cache["ds"]
    df = D.clean(D.load())[0]
    df = df[df["price"] > 0].reset_index(drop=True)
    tr, va = split_idx(len(df))
    pre = Preprocessor().fit(df.iloc[tr])
    X = pre.transform(df)
    y = np.log1p(df["price"].to_numpy(float))        # log-transform vì giá lệch phải; sai số nhân thay vì cộng
    ds = dict(df=df, pre=pre, X=X, y=y, tr=tr, va=va, price=df["price"].to_numpy(float))
    _cache.clear(); _cache.update(ver=ver, ds=ds)
    return ds


def compare():
    """Bảng so sánh: hold-out 20% + 5-fold CV cho từng mô hình."""
    ds = prepared()
    if "compare" in _cache:
        return _cache["compare"]
    X, y, tr, va, price = ds["X"], ds["y"], ds["tr"], ds["va"], ds["price"]
    specs = [("Linear Regression (Gradient Descent)", lambda: _GD(0.1, 600, 0.0)),
             ("Linear Regression (Normal Equation)", lambda: LinearRegressionNormal(0.0)),
             ("Ridge (λ = 0,01)", lambda: LinearRegressionNormal(0.01)),
             ("KNN (K = 5, Euclid, trọng số đặc trưng)", lambda: KNNRegressor(5, "euclid")),
             ("KNN (K = 5, Manhattan, trọng số khoảng cách)", lambda: KNNRegressor(5, "manhattan", True)),
             ("KNN thuần (không trọng số đặc trưng)", lambda: KNNRegressor(5, "euclid", False, False))]
    out = []
    for name, mk in specs:
        t = time.perf_counter()
        m = mk().fit(X[tr], y[tr])
        pred = to_price(m.predict(X[va]))
        ms = (time.perf_counter() - t) * 1000
        out.append(dict(name=name, **metrics(price[va], pred), ms=ms, cv=kfold_cv(mk, X, y)))
    best = max(out, key=lambda r: r["cv"]["r2"][0])
    for r in out:
        r["best"] = r is best
    _cache["compare"] = dict(rows=out, n_val=len(va), n_train=len(tr))
    return _cache["compare"]


class _GD(LinearRegressionGD):
    """Bọc GD để dùng chung giao diện fit(X, y) trong k-fold."""
    def fit(self, X, y, *a, **k): return super().fit(X, y)


_base_model = {}


def base_model():
    """Mô hình dùng cho định giá: Ridge nghiệm đóng, huấn luyện trên TOÀN BỘ dữ liệu; σ lấy từ phần kiểm định."""
    ds = prepared()
    if _base_model.get("ver") != D.version():
        X, y, tr, va = ds["X"], ds["y"], ds["tr"], ds["va"]
        hold = LinearRegressionNormal(0.001).fit(X[tr], y[tr])
        res = y[va] - hold.predict(X[va])
        full = LinearRegressionNormal(0.001).fit(X, y)
        _base_model.update(ver=D.version(), model=full, sigma=float(np.std(res)),
                           r2=r2(ds["price"][va], to_price(hold.predict(X[va]))), n=len(X))
    return _base_model
