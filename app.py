import json
import os
import re
import secrets
import hashlib
import orders
import controls
import time
from datetime import timedelta

from flask import Flask, abort, flash, redirect, render_template, request, send_from_directory, session

import bot
from catalog import (CATEGORIES, DATA, DEFAULTS, catalog, database, initialize, description,
                     parse_stock, read, save, stock_text)

app = Flask(__name__)
app.json.sort_keys = False
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bot.URL.startswith("https://"),
                  MAX_CONTENT_LENGTH=1024*1024, PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
initialize()
orders.setup()


def revision(p):
    raw=json.dumps({k:v for k,v in p.items() if k!="id"},sort_keys=True,ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


@app.post("/api/order")
def order():
    data=request.get_json()
    if not isinstance(data,dict):
        abort(400)
    try:
        if data.get("lines") is not None and not os.getenv("ADMIN_PASSWORD"):
            return {"error":"Оформление доступно через менеджера"},409
        client=hashlib.sha256((app.secret_key+(request.remote_addr or "")+request.user_agent.string).encode()).hexdigest()
        result=orders.request_order(data.get("token"),data.get("lines"),client)
    except ValueError as exc:
        return {"error":str(exc)},409
    return {"order":result}


@app.get("/media/<name>")
def media(name):
    if not re.fullmatch("[a-f0-9]{32}.webp", name):
        abort(404)
    return send_from_directory(DATA, name)


@app.get("/")
@app.get("/category/<cat>")
@app.get("/product/<int:pid>")
@app.get("/<any(cart,favorites,sale,clothing,footwear,bags,accessories,catalog):cat>")
def shop(cat="", pid=None):
    with database() as db:
        products = catalog(db)
        theme = read(db,"theme",DEFAULTS)
    if pid is not None and not any(p["id"] == pid for p in products):
        abort(404)
    if cat and cat not in CATEGORIES and cat not in ("cart","favorites","catalog"):
        abort(404)
    return render_template("shop.html", products=products, theme=theme, cats=CATEGORIES, cat=cat, pid=pid,
                           accept_orders=bool(os.getenv("ADMIN_PASSWORD")))


@app.post("/telegram")
def telegram():
    if not bot.TOKEN or len(bot.SECRET)<32 or not secrets.compare_digest(
            request.headers.get("X-Telegram-Bot-Api-Secret-Token","").encode(),bot.SECRET.encode()):
        abort(403)
    try:
        data=request.get_json()
        if not isinstance(data,dict):
            abort(400)
        bot.handle(data)
    except OSError:
        return "Telegram unavailable", 502
    return "ok"


@app.after_request
def protect(response):
    if request.path in ("/admin","/api/order"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
    return response


@app.route("/admin",methods=["GET","POST"])
def admin():
    tab=request.args.get("tab","orders")
    if tab not in ("orders","stock","appearance","access"):
        tab="orders"
    password = os.getenv("ADMIN_PASSWORD","")
    if not password:
        return "Кабинет выключен. Укажите ADMIN_PASSWORD на сервере.", 503
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)
    if request.method == "POST":
        f = request.form
        if not secrets.compare_digest(f.get("csrf","").encode(), session["csrf"].encode()):
            abort(403)
        if not session.get("admin"):
            if secrets.compare_digest(f.get("password","").encode(), password.encode()):
                session.clear()
                session.permanent = True
                session["admin"] = True
            else:
                flash("Неверный пароль")
            return redirect("/admin?tab="+tab)
        if f["action"] == "logout":
            session.clear()
            return redirect("/admin")
        try:
            with database() as db:
                db.execute("BEGIN IMMEDIATE")
                if f["action"] in ("link","unlink"):
                    controls.owner_action(db,f["action"],f.get("uid"))
                elif f["action"] == "order":
                    orders.transition(db,int(f["number"]),f["status"])
                elif f["action"] == "theme":
                    manager = f["manager"].strip().lstrip("@")
                    if not (re.fullmatch(r"\w{5,32}",manager,re.ASCII) and
                            re.fullmatch("#[0-9a-fA-F]{6}", f["accent"]) and f["columns"] in ("3","4","5")):
                        raise ValueError("Проверьте цвет, сетку и имя менеджера")
                    save(db,"theme",dict(winter="winter" in f,snow="snow" in f,manager=manager,
                         title=f["title"].strip()[:50] or DEFAULTS["title"], announcement=f["announcement"].strip()[:100],
                         accent=f["accent"], columns=int(f["columns"])))
                elif f["action"] == "product":
                    pid = int(f["id"])
                    row = db.execute("SELECT data FROM products WHERE id=?",(pid,)).fetchone()
                    if not row:
                        abort(404)
                    p = json.loads(row[0])
                    if revision(p)!=f.get("revision"):
                        raise ValueError("Товар уже изменён. Проверьте актуальные остатки перед сохранением.")
                    if not f["name"].strip() or f["category"] not in CATEGORIES or not 0<int(f["price"])<10**8:
                        raise ValueError("Проверьте название, категорию и цену")
                    variants=parse_stock(f["stock"])
                    orders.check_returns(db,pid,variants)
                    body=f["description"].replace("\r\n","\n").strip()
                    auto=p.get("auto",False) and body==p["description"].strip()
                    if len(f["name"].strip())>100 or len(body)>4000:
                        raise ValueError("Название до 100 символов, описание до 4000.")
                    p.update(name=f["name"].strip(), price=int(f["price"]), category=f["category"],
                             description=body, variants=variants,
                             featured="featured" in f, hidden="hidden" in f, auto=auto)
                    if auto:
                        p["description"]=description(p)
                    db.execute("UPDATE products SET data=? WHERE id=?", (json.dumps(p),pid))
                else:
                    abort(400)
            flash("Сохранено")
        except ValueError as exc:
            flash(str(exc))
        target={"theme":"appearance","product":"stock","link":"access","unlink":"access"}.get(f["action"],"orders")
        return redirect("/admin?tab="+target)
    with database() as db:
        state=request.args.get("state")
        if state not in orders.STATES:
            state=None
        before=request.args.get("before",2**62,type=int)
        history=orders.recent(db,state,max(0,min(before,2**62))) if session.get("admin") else []
        pending=read(db,"owner_request") if session.get("admin") else None
        if pending and (pending["expires"]<=time.time() or pending["name"]!=controls.OWNER):
            pending=None
        return render_template("studio.html", theme=read(db,"theme",DEFAULTS), cats=CATEGORIES,
                               pending=pending, linked=read(db,"owner_id") if session.get("admin") else None,
                               owner=controls.OWNER, tab=tab, admins=bot.ADMINS,
                               history=history, states=orders.STATES, steps=orders.NEXT,
                               revision=revision, state=state,
                               products=catalog(db, True) if session.get("admin") else [], stock_text=stock_text)


if __name__ == "__main__":
    app.run()
