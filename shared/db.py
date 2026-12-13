"""SQLite dùng chung cho app quản trị và app bán hàng (data/catprice.db)."""
import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from .schema import COLS, NUM_COLS, generate

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "catprice.db"
OLD_CSV = Path(__file__).resolve().parent.parent / "catprice_admin" / "data" / "rescue_cats.csv"
HOLD_HOURS = 48
_init_lock = threading.Lock()
_ready = False

TEXT_COLS = [c for c in COLS if c not in NUM_COLS and c != "id"]
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS cats (
  id TEXT PRIMARY KEY,
  {", ".join(f"{c} TEXT" for c in TEXT_COLS)},
  {", ".join(f"{c} REAL" for c in NUM_COLS)}
);
CREATE TABLE IF NOT EXISTS reservations (
  id TEXT PRIMARY KEY, time TEXT NOT NULL, name TEXT, phone TEXT, visit TEXT, note TEXT,
  cats TEXT NOT NULL, cart TEXT, total INTEGER, state TEXT NOT NULL DEFAULT 'active'
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v INTEGER);
INSERT OR IGNORE INTO meta VALUES ('rev', 0), ('seeded', 0);
"""


def connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    return con


def init():
    """Tạo bảng; lần đầu thì nạp CSV cũ (nếu có) hoặc sinh 300 hồ sơ mẫu."""
    global _ready
    if _ready:
        return
    with _init_lock:
        if _ready:
            return
        with connect() as con:
            con.executescript(SCHEMA)
            if not con.execute("SELECT v FROM meta WHERE k='seeded'").fetchone()[0]:
                df = pd.read_csv(OLD_CSV) if OLD_CSV.exists() else generate(300)
                _write_df(con, df)
                con.execute("UPDATE meta SET v=1 WHERE k='seeded'")
        _ready = True


def _bump(con):
    con.execute("UPDATE meta SET v=v+1 WHERE k='rev'")


def version():
    """Đổi mỗi khi dữ liệu mô hình bị sửa (đổi trạng thái giữ chỗ KHÔNG tính)."""
    init()
    with connect() as con:
        return con.execute("SELECT v FROM meta WHERE k='rev'").fetchone()[0]


def _clean(v):
    return None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)


def _write_df(con, df):
    con.execute("DELETE FROM cats")
    con.executemany(f"INSERT INTO cats ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                    [tuple(_clean(v) for v in row) for row in df[COLS].itertuples(index=False)])
    _bump(con)


# ------------------------------------------------------------ mèo
def load_df():
    init()
    with connect() as con:
        df = pd.read_sql_query("SELECT * FROM cats ORDER BY id", con)
    for c in COLS:
        if c not in df.columns:
            df[c] = None
    for c in NUM_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df[COLS]


def replace_all(df):
    """Dùng cho nhập CSV / làm sạch / tạo dữ liệu mẫu (thay cả bảng)."""
    init()
    with connect() as con:
        _write_df(con, df)


def insert_cat(rec):
    init()
    with connect() as con:
        con.execute(f"INSERT INTO cats ({','.join(rec)}) VALUES ({','.join('?' * len(rec))})", list(rec.values()))
        _bump(con)


def update_cat(cid, rec):
    init()
    with connect() as con:
        cur = con.execute(f"UPDATE cats SET {','.join(f'{k}=?' for k in rec)} WHERE id=?", [*rec.values(), cid])
        _bump(con)
        return cur.rowcount


def delete_cat(cid):
    init()
    with connect() as con:
        cur = con.execute("DELETE FROM cats WHERE id=?", (cid,))
        _bump(con)
        return cur.rowcount


def cats_by_status(statuses):
    """Danh sách dict (None cho ô thiếu) – app bán hàng dùng."""
    init()
    q = ",".join("?" * len(statuses))
    with connect() as con:
        return [dict(r) for r in con.execute(f"SELECT * FROM cats WHERE status IN ({q})", list(statuses))]


# ------------------------------------------------------------ đặt giữ
def release_expired():
    """Hết 48 giờ chưa chốt thì trả mèo về 'Đang nuôi'."""
    init()
    limit = (datetime.now() - timedelta(hours=HOLD_HOURS)).isoformat(timespec="seconds")
    with connect() as con:
        for r in con.execute("SELECT id, cats FROM reservations WHERE state='active' AND time < ?", (limit,)).fetchall():
            _finish(con, r["id"], json.loads(r["cats"]), "expired", "Đang nuôi")


def _finish(con, rid, cat_ids, state, cat_status):
    con.execute("UPDATE reservations SET state=? WHERE id=?", (state, rid))
    con.executemany("UPDATE cats SET status=? WHERE id=? AND status='Đang giữ'", [(cat_status, c) for c in cat_ids])


def held_ids():
    release_expired()
    with connect() as con:
        return {r[0] for r in con.execute("SELECT id FROM cats WHERE status='Đang giữ'")}


def create_reservation(rec):
    """Giữ chỗ nguyên tử: nếu có bé nào không còn 'Đang nuôi' thì hủy cả đơn. Trả về tên bé bị vướng (hoặc None)."""
    init()
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")
        for cid in rec["cats"]:
            r = con.execute("SELECT name, status FROM cats WHERE id=?", (cid,)).fetchone()
            if not r or r["status"] != "Đang nuôi":
                con.rollback()
                return r["name"] if r else cid
        con.executemany("UPDATE cats SET status='Đang giữ' WHERE id=?", [(c,) for c in rec["cats"]])
        con.execute("INSERT INTO reservations (id,time,name,phone,visit,note,cats,cart,total) VALUES (?,?,?,?,?,?,?,?,?)",
                    (rec["id"], rec["time"], rec["name"], rec["phone"], rec["visit"], rec["note"],
                     json.dumps(rec["cats"]), json.dumps(rec["cart"], ensure_ascii=False), rec["total"]))
        con.commit()
    return None


def get_reservation(rid):
    init()
    with connect() as con:
        r = con.execute("SELECT * FROM reservations WHERE id=?", (rid,)).fetchone()
    return _res(r) if r else None


def list_reservations(state="active"):
    release_expired()
    with connect() as con:
        rows = con.execute("SELECT * FROM reservations WHERE state=? ORDER BY time DESC", (state,)).fetchall()
    return [_res(r) for r in rows]


def close_reservation(rid, sold):
    """Admin chốt: sold=True → 'Đã có chủ', False → trả về 'Đang nuôi'."""
    init()
    with connect() as con:
        r = con.execute("SELECT cats, state FROM reservations WHERE id=?", (rid,)).fetchone()
        if not r or r["state"] != "active":
            return False
        _finish(con, rid, json.loads(r["cats"]), "sold" if sold else "released", "Đã có chủ" if sold else "Đang nuôi")
    return True


def _res(r):
    d = dict(r)
    d["cats"] = json.loads(d["cats"])
    d["cart"] = json.loads(d["cart"] or "[]")
    d["expires"] = (datetime.fromisoformat(d["time"]) + timedelta(hours=HOLD_HOURS)).isoformat(timespec="minutes")
    return d
