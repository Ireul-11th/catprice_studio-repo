"""CatPrice Studio – App BÁN HÀNG (giao diện khách mua mèo).

Chạy:  python app.py   rồi mở  http://127.0.0.1:5000
"""
import re
import uuid
from datetime import datetime
from pathlib import Path

from flask import (Flask, abort, jsonify, redirect, render_template, request,
                   session, url_for)

import data
from data import db

BASE = Path(__file__).parent
HOLD_HOURS = db.HOLD_HOURS
PER_PAGE = 24

app = Flask(__name__)
app.secret_key = "catprice-dev-key-doi-khi-trien-khai"


# ------------------------------------------------------------ tiện ích
@app.template_filter("vnd")
def vnd(n):
    return f"{int(n):,}".replace(",", ".") + "đ"


@app.template_filter("dmy")
def dmy(d):
    return d.strftime("%d/%m/%Y")


def reserved_ids():
    """Mèo đang được giữ (status 'Đang giữ' trong database chung, tự nhả sau 48 giờ)."""
    return db.held_ids()


# ------------------------------------------------------------ giỏ hàng
# session["cart"] = {"cat:cam": 1, "bundle:cam": 1, "combo:y-te": 2}
def cart_payload():
    cart = session.get("cart", {})
    items, total, count = [], 0, 0
    for key, qty in cart.items():
        kind, _, ident = key.partition(":")
        if kind in ("cat", "bundle"):
            c = data.get_cat(ident)
            if not c:
                continue
            if kind == "cat":
                name, sub, price = c["name"], f"{c['breed']} · {c['age_label']}", c["price"]
            else:
                name, sub, price = f"{c['name']} + gói tháng đầu", "Mèo + vaccine nhắc lại + cát + hạt", c["bundle_price"]
            items.append(dict(key=key, type=kind, id=ident, name=name, sub=sub, price=price, qty=1,
                              bg=c["bg"], fur=c["fur"]))
        elif kind == "combo":
            cb = data.get_combo(ident)
            if not cb:
                continue
            items.append(dict(key=key, type="combo", id=ident, name=cb["name"], sub="Combo chăm sóc",
                              price=cb["price"], qty=qty, bg="#DCEBE5", fur="#245B52"))
    for it in items:
        total += it["price"] * it["qty"]
        count += it["qty"]
    return dict(items=items, total=total, total_text=vnd(total), count=count)


def cart_cat_ids(cart=None):
    cart = session.get("cart", {}) if cart is None else cart
    return [k.partition(":")[2] for k in cart if k.startswith(("cat:", "bundle:"))]


@app.route("/api/cart")
def api_cart():
    return jsonify(cart_payload())


@app.route("/api/cart", methods=["POST"])
def api_cart_change():
    body = request.get_json(silent=True) or {}
    kind, ident, op = body.get("type"), body.get("id"), body.get("op", "add")
    cart = dict(session.get("cart", {}))
    key = f"{kind}:{ident}"

    if kind in ("cat", "bundle"):
        c = data.get_cat(ident)
        if not c:
            return jsonify(error="Không tìm thấy bé mèo này."), 404
        if op == "add":
            if ident in reserved_ids():
                return jsonify(error=f"{c['name']} đang được khách khác giữ."), 409
            cart.pop(f"cat:{ident}", None)
            cart.pop(f"bundle:{ident}", None)
            cart[key] = 1
        elif op == "remove":
            cart.pop(key, None)
    elif kind == "combo":
        if not data.get_combo(ident):
            return jsonify(error="Không tìm thấy combo."), 404
        if op == "add":
            cart[key] = min(cart.get(key, 0) + 1, 9)
        elif op == "dec":
            cart[key] = cart.get(key, 0) - 1
            if cart[key] <= 0:
                cart.pop(key)
        elif op == "remove":
            cart.pop(key, None)
    else:
        return jsonify(error="Yêu cầu không hợp lệ."), 400

    session["cart"] = cart
    return jsonify(cart_payload())


@app.context_processor
def inject_globals():
    return dict(store=data.STORE, reserved=reserved_ids(), cart_count=cart_payload()["count"],
                current=request.endpoint)


# ------------------------------------------------------------ trang
def sorted_new(cats):
    return sorted(cats, key=lambda c: c["days"])


@app.route("/")
def home():
    all_cats = data.get_cats()
    reserved = reserved_ids()
    avail = [c for c in all_cats if c["id"] not in reserved]
    healthy = sorted_new([c for c in avail if c["health_ok"]]) or sorted_new(all_cats)
    return render_template("home.html", featured=sorted_new(all_cats)[:4], available_count=len(avail),
                           combos=data.COMBOS, hero=healthy[0] if healthy else None)


@app.route("/meo")
def cats():
    a = request.args
    reserved = reserved_ids()
    all_cats = data.get_cats()
    result = list(all_cats)
    price_min, price_max = data.price_range(all_cats)

    breed = a.get("giong", "")
    if breed:
        result = [c for c in result if c["breed"] == breed]
    age = a.get("tuoi", "")
    if age:
        result = [c for c in result if c["age_group"] == age]
    gender = a.get("gioitinh", "")
    if gender in ("Đực", "Cái"):
        result = [c for c in result if c["gender"] == gender]
    try:
        max_price = int(a.get("giatoida", price_max))
    except ValueError:
        max_price = price_max
    result = [c for c in result if c["price"] <= max_price]
    if a.get("tiem"):
        result = [c for c in result if c["vaccinated"]]
    if a.get("trietsan"):
        result = [c for c in result if c["neutered"]]

    sort = a.get("sapxep", "moi-nhat")
    if sort == "gia-tang":
        result.sort(key=lambda c: c["price"])
    elif sort == "gia-giam":
        result.sort(key=lambda c: -c["price"])
    else:
        result = sorted_new(result)

    filters = dict(giong=breed, tuoi=age, gioitinh=gender, giatoida=max_price,
                   tiem=bool(a.get("tiem")), trietsan=bool(a.get("trietsan")), sapxep=sort)
    active = bool(breed or age or gender or max_price < price_max or a.get("tiem") or a.get("trietsan"))

    total = len(result)
    pages = max(1, -(-total // PER_PAGE))
    try:
        page = min(max(int(a.get("trang", 1)), 1), pages)
    except ValueError:
        page = 1

    def page_url(n):
        return url_for("cats", **{**{k: v for k, v in a.items() if k != "trang"}, "trang": n})

    return render_template("cats.html", cats=result[(page - 1) * PER_PAGE: page * PER_PAGE], total=total, page=page,
                           pages=pages, page_url=page_url, f=filters, active=active, breeds=data.breeds(),
                           age_groups=data.AGE_GROUPS, price_min=price_min, price_max=price_max)


@app.route("/meo/<cid>")
def cat_detail(cid):
    c = data.get_cat(cid)
    if not c:
        abort(404)
    others = [x for x in sorted_new(data.get_cats()) if x["id"] != cid][:3]
    return render_template("cat_detail.html", c=c, others=others, bundle_items=data.BUNDLE_ITEMS)


@app.route("/combo")
def combos():
    return render_template("combos.html", combos=data.COMBOS)


PHONE_RE = re.compile(r"^(0|\+84)\d{9}$")


@app.route("/lien-he", methods=["GET", "POST"])
def contact():
    in_cart = cart_cat_ids()
    selected = request.values.get("meo") or (in_cart[0] if in_cart else "")
    form = dict(ten="", sdt="", meo=selected, ngay="", ghichu="")
    errors = {}

    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in form}
        phone = re.sub(r"[\s.\-]", "", form["sdt"])
        if len(form["ten"]) < 2:
            errors["ten"] = "Vui lòng nhập họ và tên."
        if not PHONE_RE.match(phone):
            errors["sdt"] = "Số điện thoại chưa đúng (ví dụ 0903 456 789)."
        if form["meo"] and form["meo"] in reserved_ids():
            errors["meo"] = "Bé này đang được khách khác giữ, bạn chọn bé khác nhé."
        if not errors:
            cart = session.get("cart", {})
            cats_held = set(cart_cat_ids(cart))
            if form["meo"]:
                cats_held.add(form["meo"])
            rid = uuid.uuid4().hex[:6].upper()
            record = dict(id=rid, time=datetime.now().isoformat(timespec="seconds"), name=form["ten"],
                          phone=phone, visit=form["ngay"], note=form["ghichu"], cats=sorted(cats_held),
                          cart=cart_payload()["items"], total=cart_payload()["total"])
            clash = db.create_reservation(record)
            if clash:
                errors["meo"] = f"{clash} vừa được khách khác giữ hoặc không còn ở cửa hàng, bạn chọn bé khác nhé."
            else:
                session["cart"] = {}
                return redirect(url_for("thanks", ma=rid))

    return render_template("contact.html", form=form, errors=errors, cats=data.get_cats())


@app.route("/cam-on")
def thanks():
    rec = db.get_reservation(request.args.get("ma", ""))
    if not rec:
        return redirect(url_for("home"))
    held = [c for c in data.get_cats() if c["id"] in rec["cats"]]
    return render_template("thanks.html", r=rec, held=held, hours=HOLD_HOURS)


@app.errorhandler(404)
def not_found(_):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True, port=5001)   # app quản trị chạy ở cổng 5000
