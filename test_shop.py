"""Run with python -m unittest test_shop in a fresh process."""
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


class ShopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        env = patch.dict(os.environ, DATA_DIR=temp.name, ADMIN_IDS="42",
                         ADMIN_PASSWORD="local-test", SHOP_URL="", BOT_TOKEN="fake",
                         WEBHOOK_SECRET="a"*40)
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        cls.module = app
        cls.client = app.app.test_client()

    def test_access(self):
        self.assertEqual(self.client.post("/telegram",json={}).status_code,403)
        self.assertEqual(self.client.post("/admin",data={"action":"product"}).status_code,403)
        self.assertNotIn(b'name="stock"',self.client.get("/admin").data)

    def test_catalog(self):
        import catalog
        with catalog.database() as db:
            items = catalog.catalog(db)
        self.assertTrue(items)
        for p in items:
            self.assertTrue(p["images"])
            self.assertEqual(p["variants"], catalog.parse_stock(catalog.stock_text(p)))
            self.assertEqual(self.client.get("/product/"+str(p["id"])).status_code,200)

    def test_publish(self):
        import bot, catalog
        with catalog.database() as db:
            count = len(catalog.catalog(db))
        photo = (Path(__file__).parent/"static"/"logo.png").read_bytes()
        with patch.object(bot,"api"), patch.object(bot,"preview"), patch.object(bot,"download",side_effect=lambda _:catalog.upload(photo)):
            for user in (75,42):
                for i,text in enumerate(["",bot.DONE,bot.FEATURE,bot.POST,bot.POST],1):
                    msg = {"chat":{"type":"private"},"from":{"id":user},"text":text,"message_id":i}
                    if i==1:
                        msg.update(photo=[{"file_id":"test"}],caption="Test\n3500\nХуди\nБелый: M=2")
                    result = self.client.post("/telegram",json={"message":msg},
                              headers={"X-Telegram-Bot-Api-Secret-Token":bot.SECRET})
                    self.assertEqual(result.status_code,200)
        with catalog.database() as db:
            items = catalog.catalog(db)
        self.assertEqual(len(items),count+1)
        self.assertEqual(items[0]["variants"],{"Белый":{"M":2}})
        with self.client.get(items[0]['images'][0]) as response:
            self.assertEqual(response.status_code,200)

    def test_inventory(self):
        import orders, catalog
        with catalog.database() as db:
            p=catalog.catalog(db)[0]
        c=next(iter(p["variants"]))
        s,n=next(iter(p["variants"][c].items()))
        line=dict(id=p['id'],price=p['price'],color=c,size=s,quantity=n)
        for bad in (dict(line,quantity=-1), dict(line,price=1)):
            with self.assertRaises(ValueError):
                orders.request_order("a"*32,[bad])
        first=orders.request_order("a"*32,[line])
        self.assertEqual(first,orders.request_order("a"*32,[line]))
        second=orders.request_order("b"*32,[line])
        def change(order,status):
            with catalog.database() as db:
                db.execute("BEGIN IMMEDIATE")
                orders.transition(db,order["number"],status)
        change(first,"accepted")
        with self.assertRaises(ValueError):
            change(second,"accepted")
        change(first,"cancel")
        with self.assertRaises(ValueError):
            change(first,"cancel")
        change(second,"accepted")
        change(second,"cancel")
        with catalog.database() as db:
            self.assertEqual(catalog.catalog(db)[0]["variants"],p["variants"])

    def test_parallel_checkout(self):
        import catalog, orders, secrets
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with catalog.database() as db:
            p=next(p for p in catalog.catalog(db) if p["id"]==74)
        c=next(iter(p["variants"]))
        s,n=next(iter(p["variants"][c].items()))
        line=dict(id=p["id"],price=p["price"],color=c,size=s,quantity=n)
        batch=[orders.request_order(secrets.token_hex(16),[line]) for _ in range(2)]
        gate=Barrier(2)
        def confirm(o):
            gate.wait(timeout=8)
            try:
                with catalog.database() as db:
                    db.execute("BEGIN IMMEDIATE")
                    orders.transition(db,o["number"],"accepted")
                return o["number"]
            except ValueError:
                return None
        with ThreadPoolExecutor(2) as pool:
            confirmed=[num for num in pool.map(confirm,batch) if num]
        self.assertEqual(len(confirmed),1)
        with catalog.database() as db:
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaises(ValueError):
                orders.check_returns(db,p["id"],{})
            orders.transition(db,confirmed[0],"cancel")
            orders.check_returns(db,p["id"],{})
            actual=next(q for q in catalog.catalog(db) if q["id"]==74)
            self.assertEqual(actual["variants"],p["variants"])

    def test_bot_delivery(self):
        import bot, catalog
        def send(i,text="",photo=False):
            m=dict(chat={"type":"private"},**{"from":{"id":940}},message_id=i,text=text)
            if photo:
                m.update(photo=[dict(file_id="test")],caption="Новая вещь\n890\nХуди\nБелый: M=1")
            bot.handle({"message":m})
        with patch.object(bot,"ADMINS",{"940"}), patch.object(bot,"preview"), patch.object(bot,"download",return_value="/static/logo.png"), patch.object(bot,"api") as api:
            send(1,photo=True)
            send(2,"Убрать последнее фото")
            send(3,bot.DONE)
            with catalog.database() as db:
                self.assertEqual(catalog.read(db,"draft:940")["step"],0)
            send(4,photo=True)
            send(5,bot.DONE)
            send(6,bot.REGULAR)
            with catalog.database() as db:
                count=len(catalog.catalog(db))
            api.side_effect=OSError("offline")
            with self.assertRaises(OSError):
                send(7,bot.POST)
            api.side_effect=None
            send(7,bot.POST)
            self.assertIn("опубликован",api.call_args.kwargs["text"])
            replies=api.call_count
            send(7,bot.POST)
            self.assertEqual(api.call_count,replies)
            with catalog.database() as db:
                self.assertEqual(len(catalog.catalog(db)),count+1)

    def test_order_api(self):
        import catalog,secrets
        with catalog.database() as db:
            p=catalog.catalog(db)[0]
        c=next(iter(p["variants"]))
        s=next(iter(p["variants"][c]))
        line=dict(id=p["id"],price=p["price"],size=s,quantity=1,color=c)
        token=secrets.token_hex(16)
        def order(lines):
            return self.client.post("/api/order",json=dict(token=token,lines=lines))
        for value in [[],[line,line],[None],[dict(line,quantity=True)],[dict(line,quantity=0)]]:
            self.assertEqual(order(value).status_code,409)
        result=order([line]).get_json()["order"]
        self.assertEqual(order([line]).get_json()["order"],result)
        self.assertEqual(order([dict(line,quantity=2)]).status_code,409)
        self.assertEqual(order(None).get_json()["order"],result)
        with patch.dict(os.environ,ADMIN_PASSWORD=""):
            self.assertEqual(order([line]).status_code,409)
            self.assertEqual(self.client.get("/admin").status_code,503)

    def test_catalog_assets(self):
        import catalog
        from PIL import Image
        with catalog.database() as db:
            paths={src for p in catalog.catalog(db) for src in p["images"]+p["lookbook_images"]}
        for src in paths:
            if src.startswith("/static/"):
                with Image.open(catalog.ROOT/src.lstrip("/")) as img:
                    img.verify()
        for name in catalog.CATEGORIES:
            self.assertEqual(self.client.get("/category/"+name).status_code,200)
        self.assertEqual(self.client.get("/product/99999999").status_code,404)

    def test_carpet(self):
        import catalog, bot, photo_studio
        from PIL import Image
        raw=(catalog.ROOT/"static"/"protocolgrey1.png").read_bytes()
        source=catalog.upload(raw)
        def send(i,text=""):
            m={"chat":{"type":"private"},"from":{"id":844},"message_id":i,"text":text}
            if not text:
                m["photo"]=[{"file_id":"test"}]
            bot.handle({"message":m})
        def draft():
            with catalog.database() as db:
                return catalog.read(db,"draft:844")
        with patch.object(bot,"ADMINS",{"844"}), patch.object(bot,"download",return_value=source), patch.object(bot,"api"), patch.object(bot,"preview") as preview:
            send(1)
            transformed=draft()["product"]["images"][0]
            self.assertNotEqual(transformed,source)
            preview.assert_called_once_with("844",transformed)
            with Image.open(photo_studio.media_path(transformed)) as im:
                self.assertEqual(im.size,(1200,1200))
            send(2,bot.ORIGINAL)
            self.assertEqual(draft()["product"]["images"],[source])
            send(3,bot.RUG)
            send(4)
            self.assertEqual(draft()["product"]["images"],[transformed,source])
            send(5,"/carpet")
            send(6)
            with catalog.database() as db:
                self.assertEqual(catalog.read(db,"carpet"),source)
            send(7,"/resetcarpet")
            send(8,bot.CANCEL)
            with patch.object(photo_studio,"try_cover",return_value=None):
                send(9)
                self.assertEqual(draft()["product"]["images"],[source])
        with patch("urllib.request.urlopen") as http:
            bot.preview("844",transformed)
            request=http.call_args.args[0]
            self.assertIn(b"image/jpeg",request.data)
            self.assertIn(b"844",request.data)

    def test_admin_pairing(self):
        import bot,controls,catalog
        client=self.module.app.test_client()
        def send(uid,i,name):
            with patch.object(bot,"api") as api:
                bot.handle({"message":{"chat":{"type":"private"},"from":{"id":uid,"username":name},"text":controls.UPDATE,"message_id":i}})
                return str(api.call_args.kwargs["reply_markup"])
        def submit(**values):
            with client.session_transaction() as s:
                values["csrf"]=s["csrf"]
            return client.post("/admin?tab=access",data=values,follow_redirects=True)
        with patch.object(controls,"OWNER","elijahich"):
            self.assertNotIn("Привязать",send(812,1,"guest"))
            self.assertIn("Привязать",send(817,1,"Elijahich"))
            client.get("/admin?tab=access")
            self.assertIn("Подтвердить @elijahich",submit(password="local-test").text)
            submit(action="link",uid="812")
            self.assertNotIn(bot.ADD,send(812,2,"guest"))
            submit(action="link",uid="817")
            self.assertIn(bot.ADD,send(817,2,"changed"))
            self.assertNotIn(bot.ADD,send(812,3,"elijahich"))
            submit(action="unlink",uid="817")
            self.assertNotIn(bot.ADD,send(817,3,"changed"))

    def test_button_wizard(self):
        import bot,controls as ui,catalog
        def send(i,t):
            msg={"chat":{"type":"private"},"from":{"id":938},"message_id":i,"text":t}
            if not t:
                msg["photo"]=[{"file_id":"test"}]
            bot.handle({"message":msg})
        steps=[bot.ADD,"",bot.DONE,bot.BY_CATEGORY,"3990","Худи","Белый","M","3",ui.HOME,ui.DRAFT,"L","1",ui.COLORS,"Чёрный","M","2",ui.READY,bot.AUTO,bot.FEATURE,bot.POST]
        with patch.object(bot,"ADMINS",{"938"}),patch.object(bot,"api") as api,patch.object(bot,"preview"),patch.object(bot,"download",return_value="/static/logo.png"),patch.object(bot.photo_studio,"try_cover",return_value=None):
            for i,t in enumerate(steps,1):
                if i>1 and t:
                    buttons=[b["text"] for row in api.call_args.kwargs["reply_markup"]["keyboard"] for b in row]
                    self.assertIn(t,buttons)
                send(i,t)
            with catalog.database() as db:
                p=catalog.catalog(db)[0]
            self.assertEqual(p["name"],"Худи")
            self.assertEqual(p["variants"],{"Белый":{"M":3,"L":1},"Чёрный":{"M":2}})

    def test_order_buttons(self):
        import controls,orders,catalog,secrets
        key=secrets.token_hex(16)
        with catalog.database() as db:
            p=next(x for x in catalog.catalog(db) if x["id"]==74)
        c=next(iter(p["variants"]))
        s=next(iter(p["variants"][c]))
        o=orders.request_order(key,[dict(id=p["id"],color=c,size=s,quantity=1,price=p["price"])])
        def press(db,t):
            return controls.order_panel(db,"456",t,"https://example.org")[1]
        for change in ("Подтвердить","Отменить заказ"):
            with catalog.database() as db:
                db.execute("BEGIN IMMEDIATE")
                rows=controls.order_list(db,"https://example.org")[1]
                label=next(r[0] for r in rows if str(r[0]).startswith(f"№{o['number']} ·"))
                actions=press(db,label)
                target=next(r[0] for r in actions if r[0].startswith(change))
                confirm=press(db,target)[0][0]
                press(db,confirm)
                self.assertIsNone(controls.order_panel(db,"456",confirm,""))
        self.assertEqual(orders.request_order(key)["status"],"cancel")
