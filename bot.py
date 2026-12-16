"""Telegram webhook and explicit one-time registration."""
import json
import os
import re
import urllib.request
import uuid
from io import BytesIO
from PIL import Image
import photo_studio
import controls as ui

from catalog import description, CATEGORIES, DEFAULTS, database, parse_stock, publish, read, save, stock_text, upload

TOKEN = os.getenv("BOT_TOKEN", "")
URL = os.getenv("SHOP_URL", "").rstrip("/")
SECRET = os.getenv("WEBHOOK_SECRET", "")
ADMINS = set(os.getenv("ADMIN_IDS", "").replace(",", " ").split())
STEPS = ["Фото", "Название", "Цена", "Категория", "Остатки", "Описание", "Витрина", "Проверка"]
CANCEL = "Отменить"
BACK = "Назад"
ADD = "＋ Новый товар"
AUTO = "Составить автоматически"
POST = "Опубликовать"
DONE = "Фото готовы"
FEATURE = "В новинки"
REGULAR = "Только в каталог"
ORIGINAL = "Оставить оригинал"
RUG = "На палас"
BY_CATEGORY = "Назвать по категории"


def api(method, **data):
    request = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
                                     json.dumps(data).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.load(response)["result"]


def download(file_id):
    path = api("getFile", file_id=file_id)["file_path"]
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{TOKEN}/{path}", timeout=15) as response:
        return upload(response.read(10_000_001))


def preview(uid, url):
    # Upload bytes directly, including when the shop is behind a proxy.
    image = BytesIO()
    with Image.open(photo_studio.media_path(url)) as photo:
        photo.thumbnail((1080,1080))
        photo.convert("RGB").save(image,"JPEG",quality=92)
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{uid}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="cover.jpg"\r\n'
            'Content-Type: image/jpeg\r\n\r\n').encode() + image.getvalue() + f'\r\n--{boundary}--\r\n'.encode()
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/sendPhoto",body,
                               {"Content-Type": "multipart/form-data; boundary="+boundary})
    with urllib.request.urlopen(req,timeout=12) as response:
        response.read()


def menu(admin, manager, message="Secret Stuff  /  Магазин\n\nОткрой каталог или напиши менеджеру по поводу размера и доставки."):
    if not admin:
        return message+"\n\nМенеджер — @"+manager,[[ui.web("Открыть магазин",URL)]]
    if message.startswith("Secret Stuff"):
        message="Secret Stuff · Управление\n\nВыберите раздел или пришлите фото для нового товара. Кнопка «Меню» сохранит черновик."
    return message,[[ADD,ui.DRAFT],["Заказы",ui.web("Товары и цены",URL+"/admin?tab=stock")],
                    [ui.CARPET,ui.web("Оформление",URL+"/admin?tab=appearance")],
                    [ui.web("Кабинет",URL+"/admin"),ui.web("Открыть магазин",URL)]]


def prompt(draft, warning=""):
    p = draft["product"]
    step = draft["step"]
    keys = []
    if step == 0:
        body = f"Пришлите до 12 фото, можно альбомом. Первое станет обложкой. Получено {len(p['images'])}."
        if p["images"]:
            keys = [[DONE], ["Убрать последнее фото"]]
    elif step == 1:
        body = "Пришлите название или используйте название категории."
        keys = [[BY_CATEGORY]]
    elif step == 2:
        body = "Выберите цену или отправьте свою в рублях."
        keys = [["1990","2490","2990"],["3490","3990","4990"]]
    elif step == 3:
        body = "Выберите раздел"
        names = list(CATEGORIES.values())
        keys = [names[i:i+2] for i in range(0,len(names),2)]
    elif step == 4:
        body,keys = ui.picker(draft)
    elif step == 5:
        body = "Пришлите описание или соберите его из названия, цветов и размеров."
        keys = [[AUTO]]
    elif step == 6:
        body = "Показать товар на главной?"
        keys = [[FEATURE], [REGULAR]]
    else:
        body = (f"{p['name']} · {p['price']:,} ₽\n{CATEGORIES[p['category']]} · "
                f"{FEATURE if p['featured'] else REGULAR}\nФото — {len(p['images'])}\n\n"
                f"{stock_text(p)}\n\n{p['description']}")
        keys = [[POST], ["Изменить название", "Изменить цену"], ["Изменить остатки", "Изменить описание"],["Изменить раздел","Изменить размещение"]]
    if step in (0,7) and draft.get("cover") and p["images"]:
        applied=p["images"][0]==draft["cover"]
        body += "\n\nОбложка — " + ("на паласе" if applied else "исходный кадр")
        keys.append([ORIGINAL if applied else RUG])
    return (warning + f"\n{step+1}/8  ·  {STEPS[step]}\n\n" + body).strip(), keys + [([BACK] if step else []) + [ui.HOME,ui.REMOVE]]


def advance(d, text, photo):
    p = d["product"]
    step = d["step"]
    if text == BACK:
        if step==4 and d.get("picker"):
            state=d["picker"]
            state.pop("size" if "size" in state else "color",None)
            return
        if d.pop("edit",False) and p.get("variants"):
            d["step"]=7
            return
        d["step"] = max(step-1, 0)
        d.pop("edit", None)
        return
    if step == 0:
        if photo and len(p["images"]) < 12:
            p["images"].append(photo)
            return
        if text == "Убрать последнее фото" and p["images"]:
            p["images"].pop()
            if not p["images"]:
                for k in ("original","cover","fast"):
                    d.pop(k,None)
            return
        if text != DONE or not p["images"]:
            raise ValueError("Добавьте фото и нажмите «Фото готовы»")
    elif step == 1:
        if not 1 <= len(text) <= 100:
            raise ValueError("Нужно название до 100 символов")
        p["by_category"]=text==BY_CATEGORY
        p["name"] = CATEGORIES.get(p.get("category"),text) if p["by_category"] else text
    elif step == 2:
        amount = text.replace(" ", "").replace("₽", "")
        if not re.fullmatch("[1-9][0-9]{0,7}", amount):
            raise ValueError("Нужна целая положительная цена")
        p["price"] = int(amount)
    elif step == 3:
        if text not in CATEGORIES.values():
            raise ValueError("Выберите категорию кнопкой")
        p["category"] = next(k for k,v in CATEGORIES.items() if v == text)
        if p.get("by_category"):
            p["name"]=text
    elif step == 4:
        if not ui.pick(d,text):
            return
    elif step == 5:
        if not 1 <= len(text) <= 1500:
            raise ValueError("Нужно описание до 1500 символов")
        p["auto"] = text == AUTO
        p["description"] = text
    elif step == 6:
        if text not in (FEATURE, REGULAR):
            raise ValueError("Выберите размещение")
        p["featured"] = text == FEATURE
    else:
        edits = {"Изменить название":1, "Изменить цену":2, "Изменить остатки":4, "Изменить описание":5,"Изменить раздел":3,"Изменить размещение":6}
        if text in edits:
            d.update(step=edits[text], edit=True)
        return
    d["step"] = 7 if d.pop("edit", False) else step + 1
    if d["step"] == 7 and p.get("auto"):
        p["description"] = description(p)


def deliver(uid, message_id, reply):
    message, keys, *photos = reply
    if photos:
        try:
            preview(uid,photos[0])
        except (OSError,ValueError):
            message+="\nНе удалось отправить превью. Нажмите «Мой черновик» в меню."
    keyboard = [[{"text":b} if isinstance(b,str) else b for b in row] for row in keys]
    api("sendMessage", chat_id=uid, text=message, reply_markup={"keyboard":keyboard,"resize_keyboard":True,"is_persistent":True})
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if read(db, "last:"+uid)==message_id:
            db.execute("DELETE FROM settings WHERE key=?",("reply:"+uid,))


def handle(update):
    m = update.get("message", {})
    if m.get("chat", {}).get("type") != "private":
        return
    uid = str(m["from"]["id"])
    username = m["from"].get("username","")
    key = "draft:" + uid
    text = m.get("text", "").strip()
    photo = None
    cover = None
    show = None
    note = ""
    background_key="background:"+uid
    error = ""
    with database() as db:
        admin=ui.authorized(db,uid,ADMINS)
        last=read(db,"last:"+uid,-1)
        pending=read(db,"reply:"+uid)
        setting_background=admin and read(db,background_key,False)
        carpet=read(db,"carpet")
    if m["message_id"]<=last:
        if m["message_id"]==last and pending and admin:
            deliver(uid,last,pending)
        return
    if admin and m.get("photo"):
        with database() as db:
            draft = read(db,key)
            if m["message_id"] <= read(db, "last:"+uid, -1):
                return
        if setting_background or not draft or (draft["step"] == 0 and len(draft["product"]["images"]) < 12):
            try:
                photo = download(m["photo"][-1]["file_id"])
                if not setting_background and (not draft or not draft["product"]["images"]):
                    cover=photo_studio.try_cover(photo,carpet)
                    if not cover:
                        note="Не удалось отделить вещь. Оставил оригинал. Для лучшего результата снимите сверху на контрастном фоне.\n"
            except ValueError as exc:
                error = str(exc)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if m["message_id"] <= read(db, "last:"+uid, -1):
            return
        save(db, "last:"+uid, m["message_id"])
        admin=ui.authorized(db,uid,ADMINS)
        manager = read(db,"theme",DEFAULTS)["manager"]
        flow_key="flow:"+uid
        flow=read(db,flow_key)
        if admin:
            text={ui.DRAFT:"/draft",ui.SET:"/carpet",ui.HOME:"/start",ui.UPDATE:"/start"}.get(text,text)
            if text in ("/start","/new",ADD,"/draft",ui.CARPET,"Заказы","/orders","/carpet"):
                save(db,flow_key,None)
                save(db,"approval:"+uid,None)
                flow=None
            if text=="/start":
                save(db,background_key,False)
                setting_background=False
        draft = read(db,key)
        if admin and not setting_background and m.get("photo") and not draft:
            draft = {"step":0, "product":{"images":[]}}
        if not admin:
            reply=ui.request_access(db,uid,username,URL) or menu(False,manager)
        elif text=="/resetcarpet" or (flow=="reset" and text=="Да, вернуть стандартный"):
            save(db,flow_key,None)
            save(db,"carpet",None)
            save(db,background_key,False)
            reply=menu(True,manager,"Возвращён стандартный палас для новых товаров.")
        elif text==ui.CARPET:
            reply=("Фон обложки · "+("Свой палас" if carpet else "Стандартный палас")+"\nЗаменится только фон новых товаров.",[[ui.SET],[ui.RESET],[ui.HOME]])
        elif text==ui.RESET:
            save(db,flow_key,"reset")
            reply=("Вернуть стандартный фон для новых обложек?",[["Да, вернуть стандартный"],[ui.HOME]])
        elif text=="/carpet":
            save(db,background_key,True)
            reply=("Пришлите одно фото пустого паласа сверху. Фон станет общим для новых товаров. Черновик сохранится.",[[CANCEL]])
        elif setting_background:
            if text in (CANCEL,"/cancel","/start"):
                save(db,background_key,False)
                reply=menu(True,manager,"Фон не изменён.")
            elif photo and not m.get("media_group_id"):
                save(db,"carpet",photo)
                save(db,background_key,False)
                reply=menu(True,manager,"Фон сохранён. Продолжить можно кнопкой «Мой черновик».")
            else:
                reply=(error or "Нужно одно фото пустого паласа без альбома.",[[CANCEL]])
        elif text in ("/start","/help"):
            reply = menu(True,manager)
        elif text in ("/orders","Заказы"):
            reply=ui.order_list(db,URL)
        elif (order_reply:=ui.order_panel(db,uid,text,URL)) is not None:
            reply=order_reply
        elif text==ui.REMOVE and draft:
            save(db,flow_key,"remove")
            reply=("Удалить черновик? Опубликованные товары останутся.",[["Да, удалить"],[ui.DRAFT,ui.HOME]])
        elif text in ("/cancel", CANCEL) or (text=="Да, удалить" and flow=="remove"):
            save(db,flow_key,None)
            save(db,key,None)
            reply = menu(True,manager,"Черновик удалён")
        elif flow in ("reset","remove"):
            reply=menu(True,manager,"Изменения не применены.")
            save(db,flow_key,None)
        elif text=="/draft" and not draft:
            reply=menu(True,manager,"Черновика пока нет. Нажмите «＋ Новый товар».")
        elif text in ("/new",ADD) and draft:
            reply=("Уже есть черновик. Продолжить или удалить?",[[ui.DRAFT],[ui.REMOVE,ui.HOME]])
        elif text in ("/new",ADD) and not draft:
            draft = {"step":0, "product":{"images":[]}}
            save(db,key,draft)
            reply = prompt(draft)
        elif not draft:
            reply = menu(True,manager)
        elif text=="/draft":
            reply=prompt(draft)
            if draft["product"]["images"]:
                show=draft["product"]["images"][0]
        elif text in (ORIGINAL,RUG) and draft["step"] in (0,7) and draft.get("cover"):
            show=draft["original" if text==ORIGINAL else "cover"]
            draft["product"]["images"][0]=show
            save(db,key,draft)
            reply=prompt(draft)
        elif draft["step"] == 7 and not draft["product"].get("images"):
            draft["step"]=0
            save(db,key,draft)
            reply=prompt(draft,"Добавьте фото перед публикацией.")
        elif draft["step"] == 7 and text == POST:
            pid = publish(db,draft["product"])
            if draft.get("original"):
                save(db,"source:"+str(pid),draft["original"])
            save(db,key,None)
            reply = menu(True,manager,f"Готово! Товар №{pid} опубликован\n{URL}/product/{pid}")
        else:
            try:
                if error:
                    raise ValueError(error)
                if draft["step"] == 0 and text == DONE and draft.get("fast") and draft["product"]["images"]:
                    draft["step"] = 5
                    advance(draft,AUTO,None)
                elif text not in ("/draft","/new",ADD):
                    advance(draft,text,photo)
                if cover:
                    draft.update(cover=cover,original=photo)
                    draft["product"]["images"][0]=cover
                    show=cover
                if (text=="/draft" or draft["step"]==7) and draft["product"]["images"]:
                    show=draft["product"]["images"][0]
                caption = m.get("caption","").strip().splitlines()
                if photo and len(caption)>=4:
                    fast = {"step":1, "product":{}}
                    try:
                        for value in [*caption[:3], "\n".join(caption[3:])]:
                            if value.strip()==BACK:
                                raise ValueError("Некорректная подпись")
                            advance(fast,value.strip(),None)
                    except ValueError:
                        save(db,key,draft)
                        raise ValueError("Фото добавлено. Подпись не распознана, продолжите по шагам.")
                    draft["product"].update(fast["product"])
                    draft["fast"] = True
                save(db,key,draft)
                reply = prompt(draft,note)
            except ValueError as exc:
                reply = prompt(draft,str(exc)+"\n")
        if show:
            reply=(*reply,show)
        save(db,"reply:"+uid,reply)
    deliver(uid,m["message_id"],reply)


if __name__ == "__main__":
    if not (TOKEN and (ADMINS or ui.OWNER) and URL.startswith("https://") and re.fullmatch("[A-Za-z0-9_-]{32,256}",SECRET)):
        raise SystemExit("Проверьте BOT_TOKEN, ADMIN_IDS, SHOP_URL и WEBHOOK_SECRET")
    api("setMyCommands", commands=[dict(command="start",description="Открыть магазин"),dict(command="help",description="Помощь и контакты")])
    api("setChatMenuButton", menu_button={"type":"web_app","text":"Магазин","web_app":{"url":URL}})
    api("setWebhook", url=URL+"/telegram", secret_token=SECRET, max_connections=1, allowed_updates=["message"])
    print("Telegram подключён")
