import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DATA_DIR") or ROOT / "instance")
DATA.mkdir(parents=True, exist_ok=True)
CATEGORIES = dict(hoodies="Худи", footwear="Обувь", jeans="Джинсы", pants="Штаны",
                  puffer="Пуховики", windbreakers="Ветровки", shorts="Шорты",
                  bags="Сумки", accessories="Аксессуары", clothing="Одежда", sale="Распродажа")
CATEGORIES["t-shirts"] = "Футболки"
DEFAULTS = dict(winter=True, snow=True, accent="#175bd4", title="Новинки",
                announcement="", manager="secret_manager_1", columns=4)


@contextmanager
def database():
    db = sqlite3.connect(DATA / "shop.db", timeout=15)
    try:
        with db:
            yield db
    finally:
        db.close()


def save(db, key, value):
    db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value, ensure_ascii=False)))


def read(db, key, default=None):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def assets(raw):
    aliases = {"lanvin1.png": "lanvin.png", "stuss2.png": "stuss2.jpg",
               "truejdop3.png": "truejdop (3).jpg", "truejdop4.png": "truejdop (4).jpg"}
    names = re.sub(r"\.png(?=essdopsha)", ".png,", raw or "").split(",")
    names = [aliases.get(n.strip(), n.strip()) for n in names]
    return ["/static/" + n for n in names if (ROOT / "static" / n).is_file()]


def initialize():
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT)")
        if read(db, "imported"):
            return
        book = load_workbook(ROOT / "products.xlsx", read_only=True, data_only=True)
        rows = iter(book.active.values)
        headers = next(rows)
        items = [dict(zip(headers, r)) for r in rows if r[0] is not None]
        book.close()
        next_id = max(p["id"] for p in items) + 1
        used = set()
        for i, p in enumerate(items):
            pid = p["id"]
            if pid in used:
                pid, next_id = next_id, next_id + 1
            used.add(pid)
            item = dict(name=p["name"].strip(), price=int(p["price"]), category=p["category"],
                        variants=json.loads(p["variants"]), images=assets(p["images"]),
                        lookbook_images=assets(p.get("lookbook_images")), featured=bool(p["featured"]),
                        description=p.get("description") or "", position=i, hidden=False)
            db.execute("INSERT INTO products VALUES (?,?)", (pid, json.dumps(item)))
        save(db, "imported", True)


def catalog(db, admin=False):
    items = [dict(json.loads(data), id=i) for i, data in db.execute("SELECT id,data FROM products")]
    return sorted((p for p in items if admin or not p["hidden"]), key=lambda p: p["position"])


def parse_stock(raw):
    result = {}
    for line in raw.strip().splitlines():
        if not line.strip():
            continue
        color, sep, pairs = line.partition(":")
        color = color.strip()
        if not sep or not color or len(color) > 40 or color in result:
            raise ValueError("Укажите каждый цвет один раз. Пример — Чёрный: S=2 M=4")
        sizes = {}
        for pair in pairs.replace(",", " ").split():
            size, _, count = pair.partition("=")
            size = "one_size" if size.lower() in ("one", "one_size") else size.upper()
            if not size or len(size) > 16 or size in sizes or not re.fullmatch(r"[0-9]{1,5}", count):
                raise ValueError("Укажите размер и остаток. Пример — M=3 или ONE=1")
            sizes[size] = int(count)
        if not sizes:
            raise ValueError("Добавьте размеры и остатки")
        result[color] = sizes
    if not result:
        raise ValueError("Добавьте хотя бы один цвет")
    return result


def stock_text(p):
    return "\n".join(c + ": " + " ".join(f"{s}={n}" for s,n in sizes.items())
                     for c,sizes in p["variants"].items())


def description(p):
    lines=[]
    for color, sizes in p["variants"].items():
        available = ["единый размер" if s=="one_size" else s for s,n in sizes.items() if n]
        if available:
            lines.append(color + " — " + ", ".join(available))
    return p["name"] + "\n" + ("\n".join(lines) or "Временно нет в наличии")


def publish(db, product):
    if not product.get("images"):
        raise ValueError("Добавьте хотя бы одно фото")
    data = dict(product, position=db.execute("SELECT -coalesce(max(id),0)-1 FROM products").fetchone()[0],
                hidden=False, lookbook_images=[])
    return db.execute("INSERT INTO products(data) VALUES (?)", (json.dumps(data),)).lastrowid


def upload(content):
    if len(content) > 10_000_000:
        raise ValueError("Фото больше 10 МБ")
    try:
        with Image.open(BytesIO(content)) as img:
            if img.width * img.height > 25_000_000:
                raise ValueError("Слишком большое разрешение")
            img.thumbnail((1800, 1800))
            name = uuid.uuid4().hex + ".webp"
            ImageOps.exif_transpose(img).convert("RGB").save(DATA / name, quality=89)
            return "/media/" + name
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError("Не удалось открыть фото") from exc
