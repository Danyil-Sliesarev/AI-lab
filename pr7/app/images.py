"""Підготовка зображення до надсилання моделі.

Файл, який надіслав користувач, — недовірені байти: це може бути не
зображення, зображення завбільшки 40 мегапікселів, фото, повернуте на
бік (орієнтація записана в EXIF, а не в пікселях), або знімок 300 × 200,
на якому цифр не розібрати. Модуль вирішує, що з цього можна віддати
моделі і в якому вигляді. Про модель він не знає: повертає підготовлені
байти й відомості про них, а як вкласти їх у запит — справа `app/llm.py`.

Функція `prepare` — заготовка. Рішення з розділу 2 практичної роботи:

* що вважати неприйнятним файлом і яку помилку повернути: не
  зображення, порожній файл, завеликий файл, завеликий у пікселях;
* чи враховувати орієнтацію з EXIF (фото з телефона);
* до якого розміру зменшувати і чи зменшувати взагалі — ціна зображення
  в токенах росте з роздільністю, а дрібний шрифт зі зменшенням
  зливається;
* у якому форматі надсилати: PNG без втрат чи JPEG, який менший;
* чи відсіювати завідомо непридатні знімки ще до моделі (надто малі,
  надто розмиті) — і що тоді сказати користувачеві.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

UPLOAD_MAX_BYTES = int(float(os.getenv("UPLOAD_MAX_MB", "10")) * 1024 * 1024)
IMAGE_MAX_SIDE = int(os.getenv("IMAGE_MAX_SIDE", "1600"))


class ImageError(Exception):
    """Файл не можна віддати моделі. Повідомлення — для користувача."""


@dataclass
class PreparedImage:
    """Зображення, готове до надсилання.

    `data` і `mime` — те, що піде моделі. `original` і `sent` — розміри
    до й після підготовки, наприклад `{"width": 1240, "height": 1754,
    "bytes": 179639}`: сторінка показує їх поруч із токенами, щоб було
    видно, скільки коштує роздільність.
    """

    data: bytes
    mime: str
    original: dict
    sent: dict


def prepare(content: bytes) -> PreparedImage:
    """Перевірити байти, що надійшли, і підготувати зображення для моделі.

    Непридатний файл — `ImageError` з поясненням, що не так.
    """
    import io
    import os
    from PIL import Image, ImageOps, UnidentifiedImageError
    max_bytes=int(os.getenv("UPLOAD_MAX_MB","10"))*1024*1024
    if not content or len(content)>max_bytes:
        raise ImageError("Файл порожній або перевищує ліміт.")
    try:
        with Image.open(io.BytesIO(content)) as src:
            if src.format not in {"JPEG","PNG","WEBP"} or src.width*src.height>30_000_000:
                raise ImageError("Потрібне PNG, JPEG або WebP до 30 Мп.")
            original={"width":src.width,"height":src.height,"bytes":len(content)}
            image=ImageOps.exif_transpose(src).convert("RGB")
            side=int(os.getenv("IMAGE_MAX_SIDE","1600"))
            image.thumbnail((side,side),Image.Resampling.LANCZOS)
            buffer=io.BytesIO()
            image.save(buffer,format="JPEG",quality=88,optimize=True)
            data=buffer.getvalue()
            return PreparedImage(data,"image/jpeg",original,{"width":image.width,"height":image.height,"bytes":len(data)})
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError):
        raise ImageError("Не вдалося прочитати зображення.") from None
