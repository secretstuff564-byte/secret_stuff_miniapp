"""Make one square catalogue cover from a Telegram flat-lay picture."""
from functools import lru_cache
from pathlib import Path
import hashlib
import logging
import re
import uuid

from PIL import Image, ImageFilter, ImageOps
from catalog import DATA

ROOT = Path(__file__).resolve().parent
SIDE = 1200


@lru_cache(maxsize=1)
def session():
    import onnxruntime as ort
    model = (ROOT / "u2netp.onnx").read_bytes()
    if hashlib.sha256(model).hexdigest() != "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8":
        raise ValueError("Проверьте целостность модели")
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = 2
    settings.inter_op_num_threads = 1
    return ort.InferenceSession(model, settings, providers=["CPUExecutionProvider"])


def mask_for(image):
    import numpy as np
    net = session()
    pixels = np.asarray(image.resize((320,320), Image.Resampling.LANCZOS), dtype=np.float32)
    pixels /= max(float(pixels.max()),1)
    pixels -= np.array([.485,.456,.406], dtype=np.float32)
    pixels /= np.array([.229,.224,.225], dtype=np.float32)
    prediction = net.run([net.get_outputs()[0].name], {
        net.get_inputs()[0].name: pixels.transpose(2,0,1)[None]
    })[0][0,0]
    fraction = float((prediction>.5).mean())
    if not .035 < fraction < .94 or not np.isfinite(prediction).all() or prediction.max()<.76:
        raise ValueError("Не удалось уверенно выделить вещь")
    alpha = np.clip((prediction-.25)/.50,0,1)
    small = Image.fromarray((alpha*255).astype('uint8'))
    return small.resize(image.size, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(1.0))


def media_path(url):
    if not re.fullmatch(r"/media/[a-f0-9]{32}\.webp",url):
        raise ValueError("Неверный путь к фото")
    return DATA / url.split("/")[-1]


def cover(url, carpet=None):
    with Image.open(media_path(url)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    mask = mask_for(image)
    box = mask.point(lambda v: 255 if v>100 else 0).getbbox()
    if not box:
        raise ValueError("Пустой контур")
    image.putalpha(mask)
    item = image.crop(box)
    ratio = SIDE*.88/max(item.size)
    item = item.resize(tuple(max(1,round(v*ratio)) for v in item.size),Image.Resampling.LANCZOS)
    bg = media_path(carpet) if carpet else ROOT/"static"/"carpet.png"
    with Image.open(bg) as rug:
        result=ImageOps.fit(rug.convert("RGB"),(SIDE,SIDE),method=Image.Resampling.LANCZOS)
    x,y=(SIDE-item.width)//2,(SIDE-item.height)//2
    shadow=Image.new("L",result.size)
    shadow.paste(item.getchannel("A"),(x+4,y+11))
    shadow=shadow.filter(ImageFilter.GaussianBlur(12)).point(lambda n: n*.47)
    result.paste((15,9,12),(0,0,SIDE,SIDE),shadow)
    result.paste(item,(x,y),item)
    name=uuid.uuid4().hex+".webp"
    result.save(DATA/name,quality=94,method=4)
    return "/media/"+name


def try_cover(url, carpet=None):
    try:
        return cover(url,carpet)
    except Exception as exc:
        logging.getLogger(__name__).warning("Cover unavailable (%s)", type(exc).__name__)
        return None

