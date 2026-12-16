"""Order snapshots. Stock changes only on an explicit manager decision."""
import hashlib
import json
import re
import time
from datetime import datetime, timezone, timedelta

from catalog import database, catalog

STATES = {"new":"Ожидает подтверждения", "accepted":"Подтверждён", "sent":"Передан в доставку",
          "done":"Получен", "cancel":"Отменён"}
NEXT = {"new":["accepted","cancel"], "accepted":["sent","done","cancel"], "sent":["done"]}


def setup():
    with database() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE, created INTEGER,
            status TEXT, items TEXT, total INTEGER)""")


def decode(row):
    number, created, status, items, total = row
    stamp = datetime.fromtimestamp(created, timezone(timedelta(hours=3)))
    return dict(number=number, date=stamp.strftime("%d.%m.%Y · %H:%M"), status=status,
                title=STATES[status], items=json.loads(items), total=total)


def recent(db, status=None, before=2**62):
    rows=db.execute("""SELECT id,created,status,items,total FROM orders
                       WHERE (? IS NULL OR status=?) AND id<? ORDER BY id DESC LIMIT 30""",
                    (status,status,before))
    return [decode(row) for row in rows]


def request_order(token, lines=None, client=None):
    if not isinstance(token,str) or not re.fullmatch("[a-f0-9]{32}",token):
        raise ValueError("Обновите страницу заказа")
    digest=hashlib.sha256(token.encode()).hexdigest()
    with database() as db:
        if lines is not None:
            db.execute("BEGIN IMMEDIATE")
        query="SELECT id,created,status,items,total FROM orders WHERE token=?"
        existing=db.execute(query,(digest,)).fetchone()
        if existing:
            previous=decode(existing)
            if lines is not None:
                keys=("id","price","quantity","size","color")
                if not isinstance(lines,list) or len(lines)!=len(previous["items"]) or any(
                    not isinstance(line,dict) or any(line.get(k)!=item[k] for k in keys)
                    for line,item in zip(lines,previous["items"])):
                    raise ValueError("Состав заявки изменился. Проверьте историю заказов.")
            return previous
        if lines is None:
            return None
        if not isinstance(lines,list) or not 1<=len(lines)<=40:
            raise ValueError("В одном заказе может быть от 1 до 40 позиций")
        if client:
            db.execute("CREATE TABLE IF NOT EXISTS attempts(client TEXT, created INTEGER)")
            db.execute("DELETE FROM attempts WHERE created<?",(int(time.time())-600,))
            if db.execute("SELECT count(*) FROM attempts WHERE client=?",(client,)).fetchone()[0]>=12:
                raise ValueError("Слишком много заявок. Попробуйте через 10 минут.")
            db.execute("INSERT INTO attempts VALUES (?,?)",(client,int(time.time())))
        products={p["id"]:p for p in catalog(db)}
        items=[]
        seen=set()
        for line in lines:
            if not isinstance(line,dict):
                raise ValueError("Проверьте корзину")
            pid,color,size,qty,price=(line.get(k) for k in ("id","color","size","quantity","price"))
            if type(pid)!=int or type(qty)!=int or qty<1 or not isinstance(color,str) or not isinstance(size,str):
                raise ValueError("Проверьте вариант и количество")
            p=products.get(pid)
            key=pid,color,size
            if not p or key in seen or p["price"]!=price or p["variants"].get(color,{}).get(size,0)<qty:
                raise ValueError("Изменилась цена или наличие. Обновите корзину.")
            seen.add(key)
            items.append(dict(id=pid,name=p["name"],price=p["price"],color=color,size=size,quantity=qty))
        total=sum(i["price"]*i["quantity"] for i in items)
        db.execute("INSERT INTO orders(token,created,status,items,total) VALUES(?,?,'new',?,?)",
                   (digest,int(time.time()),json.dumps(items,ensure_ascii=False),total))
        return decode(db.execute(query,(digest,)).fetchone())


def check_returns(db, pid, variants):
    reserved={}
    for (items,) in db.execute("SELECT items FROM orders WHERE status='accepted'"):
        for item in json.loads(items):
            if item["id"]==pid:
                key=item["color"],item["size"]
                reserved[key]=reserved.get(key,0)+item["quantity"]
    for (color,size),qty in reserved.items():
        remaining=variants.get(color,{}).get(size)
        if remaining is None or remaining+qty>99999:
            raise ValueError(f"По варианту {color} / {size} есть подтверждённый заказ. Сохраните вариант и место для возврата {qty} шт.")


def transition(db, number, status):
    # Caller holds BEGIN IMMEDIATE throughout the stock check and update.
    row=db.execute("SELECT status,items FROM orders WHERE id=?",(number,)).fetchone()
    if not row or status not in NEXT.get(row[0],[]):
        raise ValueError("Статус уже изменился. Проверьте заказ.")
    sign=-1 if status=="accepted" else 1 if status=="cancel" and row[0]=="accepted" else 0
    if sign:
        for line in json.loads(row[1]):
            pid,c,s,n=(line[k] for k in ("id","color","size","quantity"))
            p=json.loads(db.execute("SELECT data FROM products WHERE id=?",(pid,)).fetchone()[0])
            sizes=p["variants"].get(c,{})
            if s not in sizes or (sign<0 and (p["hidden"] or sizes[s]<n or p["price"]!=line["price"])):
                raise ValueError(f"Проверьте цену и остаток №{pid}, {c}, {s}. Заказ не изменён.")
            sizes[s]+=sign*n
            if p.get("auto"):
                from catalog import description
                p["description"]=description(p)
            db.execute("UPDATE products SET data=? WHERE id=?",(json.dumps(p),pid))
    db.execute("UPDATE orders SET status=? WHERE id=?",(status,number))

