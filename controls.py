"""Button layouts and server-side state for the Telegram seller."""
import os
import re
import time
from catalog import read, save, stock_text, parse_stock
import orders

OWNER = os.getenv("ADMIN_USERNAME","elijahich").strip().lstrip("@").lower()
HOME = "⌂ Меню"
DRAFT = "Мой черновик"
CARPET = "Фон фото"
SET = "Загрузить палас"
RESET = "Вернуть стандартный"
REMOVE = "Удалить черновик"
UPDATE = "Обновить меню"
READY = "Остатки готовы"
ONE = "Единый размер"
SIZES = "Ещё размер"
COLORS = "Ещё цвет"
ZERO = "Убрать размер"
PALETTE = ["Чёрный","Белый","Серый","Графит","Бежевый","Коричневый","Синий","Голубой","Красный","Зелёный","Розовый","Хаки"]
CLOTHES = ["XS","S","M","L","XL","XXL","XXXL"]
CHANGES = {"accepted":"Подтвердить","cancel":"Отменить заказ","sent":"Передать в доставку","done":"Завершить"}


def web(title, address):
    return {"text":title,"web_app":{"url":address}}


def rows(values,n):
    return [values[i:i+n] for i in range(0,len(values),n)]


def authorized(db, uid, admins):
    return uid in admins or read(db,"owner_id")==uid


def request_access(db, uid, username, url):
    if not OWNER or username.lower()!=OWNER or read(db,"owner_id"):
        return None
    save(db,"owner_request",dict(uid=uid,name=OWNER,expires=int(time.time())+900))
    return (f"Привет, @{OWNER}! Ваш Telegram ID — {uid}.\n\nОткройте кабинет, войдите по паролю и подтвердите этот номер в разделе «Доступ». Затем вернитесь сюда и обновите меню. Заявка действует 15 минут.",
            [[web("Привязать Telegram",url+"/admin?tab=access")],[UPDATE],[web("Открыть магазин",url)]])


def owner_action(db, action, uid):
    if action=="unlink":
        if not uid or read(db,"owner_id")!=uid:
            raise ValueError("Привязка уже изменилась")
        save(db,"owner_id",None)
        for key in ("reply:","background:","flow:","approval:"):
            save(db,key+uid,None)
    else:
        pending=read(db,"owner_request")
        if (not pending or pending["name"]!=OWNER or pending["uid"]!=uid or
                pending["expires"]<=time.time() or read(db,"owner_id")):
            raise ValueError("Заявка устарела. Обновите меню в боте и проверьте ID.")
        save(db,"owner_id",uid)
    save(db,"owner_request",None)


def picker(d):
    p=d["product"]
    state=d.setdefault("picker",{})
    variants=p.get("variants",{})
    color=state.get("color")
    size=state.get("size")
    body=("Сейчас в карточке\n"+stock_text(p)+"\n\n") if variants else ""
    if not color:
        body+="Выберите цвет или отправьте свой. Можно сразу прислать список остатков."
        buttons=rows(list(dict.fromkeys([*variants,*PALETTE])),3)
    elif not size:
        body+=f"{color} · Выберите размер или отправьте свой."
        choices=[str(i) for i in range(35,48)] if p["category"]=="footwear" else CLOTHES
        buttons=rows(choices,4)+[[ONE,COLORS]]
    else:
        current=variants.get(color,{}).get(size)
        body+=f"{color} · {ONE if size=='one_size' else size}\nВыберите количество в наличии."
        if current is not None:
            body+=f" Сейчас {current} шт."
        buttons=rows([str(i) for i in range(1,11)],5)+[[SIZES,COLORS]]
        if current is not None:
            buttons.append([ZERO])
    if variants and not size:
        buttons.insert(0,[READY])
    return body,buttons


def pick(d,text):
    p=d["product"]
    state=d.setdefault("picker",{})
    if text==READY and p.get("variants") and not state.get("size"):
        d.pop("picker",None)
        return True
    if text==COLORS:
        state.clear()
    elif text==SIZES:
        state.pop("size",None)
    elif ":" in text:
        if len(text)>1000:
            raise ValueError("До 1000 символов")
        p["variants"]=parse_stock(text)
        d.pop("picker",None)
        return True
    elif not state.get("color"):
        if not text or len(text)>40 or "\n" in text:
            raise ValueError("Выберите один цвет")
        state["color"]=text
    elif not state.get("size"):
        s="one_size" if text==ONE else text.upper()
        if not s or not re.fullmatch(r"[^,=:\s]{1,16}",s):
            raise ValueError("Выберите один размер")
        state["size"]=s
    else:
        c,s=state["color"],state["size"]
        variants={k:dict(v) for k,v in p.get("variants",{}).items()}
        if text==ZERO:
            variants.get(c,{}).pop(s,None)
            if not variants.get(c):
                variants.pop(c,None)
        elif re.fullmatch(r"[0-9]{1,5}",text):
            variants.setdefault(c,{})[s]=int(text)
        else:
            raise ValueError("Выберите количество или введите число")
        if len(stock_text(dict(variants=variants)))>1000:
            raise ValueError("Слишком много вариантов для одной карточки")
        p["variants"]=variants
        state.pop("size",None)
    return False


def order_list(db,url,notice=""):
    waiting=orders.recent(db,"new")[:8]
    accepted=orders.recent(db,"accepted")[:4]
    sent=orders.recent(db,"sent")[:3]
    buttons=[[f"№{o['number']} · {o['title']} · {o['total']} ₽"] for o in waiting+accepted+sent]
    body="Выберите заказ" if buttons else "Открытых заказов пока нет"
    return notice+body,buttons+[[web("Все заказы",url+"/admin?tab=orders")],[HOME]]


def order_panel(db,uid,text,url):
    key="approval:"+uid
    match=re.fullmatch(r"№([0-9]{1,12}) · .+",text)
    if match:
        number=int(match[1])
        row=db.execute("SELECT id,created,status,items,total FROM orders WHERE id=?",(number,)).fetchone()
        if not row:
            return order_list(db,url)
        order=orders.decode(row)
        save(db,key,dict(number=number,status=order["status"]))
        lines=[f"{i['name']} · {i['color']} / {i['size']} × {i['quantity']}" for i in order["items"]]
        msg=f"№{number} · {order['title']} · {order['date']}\n"+"\n".join(lines)[:3300]+f"\n\nИтого {order['total']} ₽"
        return msg,[[CHANGES[k]+f" №{number}"] for k in orders.NEXT.get(order["status"],[])]+[["Заказы",HOME]]
    ref=read(db,key)
    if not ref:
        return None
    number=ref["number"]
    for change in orders.NEXT.get(ref["status"],[]):
        label=CHANGES[change]+f" №{number}"
        if text==label:
            ref["change"]=change
            save(db,key,ref)
            reason={"accepted":"Остатки будут списаны. Сверьте номер с покупателем.",
                    "cancel":"Подтверждённые позиции вернутся в продажу.",
                    "sent":"После отправки отмена недоступна.","done":"Заказ перейдёт в завершённые."}
            return label+"?\n"+reason[change],[["Да · "+label],["Заказы",HOME]]
        if text=="Да · "+label and ref.get("change")==change:
            save(db,key,None)
            row=db.execute("SELECT status FROM orders WHERE id=?",(number,)).fetchone()
            if not row or row[0]!=ref["status"]:
                return order_list(db,url,"Статус уже изменился.\n")
            db.execute("SAVEPOINT order_change")
            try:
                orders.transition(db,number,change)
            except ValueError as exc:
                db.execute("ROLLBACK TO order_change")
                return order_list(db,url,str(exc)+"\n")
            finally:
                db.execute("RELEASE order_change")
            return order_list(db,url,f"№{number} · {orders.STATES[change]}\n")
    return None

