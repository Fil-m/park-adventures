"""Збірка офлайн-комплекту для телефона: dist/park-offline.tar.gz

У комплекті: застосунок (Django + статика), vendor/ (усі потрібні Python-пакети, чистий Python —
без pip і без інтернету), park_offline.py (запуск https-сервера на телефоні в Termux) і README.txt.
"""
import re
import shutil
import tarfile
import tempfile
from pathlib import Path

import django
import rest_framework
from django.conf import settings
from django.core.management.base import BaseCommand

VENDOR = ["django", "rest_framework", "allauth", "whitenoise", "jwt", "requests", "urllib3",
          "certifi", "idna", "charset_normalizer", "sqlparse", "asgiref", "qrcode"]
# модуль -> назва дистрибутива (щоб покласти й *.dist-info: allauth читає свою версію звідти)
DIST = {"django": "Django", "rest_framework": "djangorestframework", "allauth": "django-allauth",
        "whitenoise": "whitenoise", "jwt": "PyJWT", "requests": "requests", "urllib3": "urllib3",
        "certifi": "certifi", "idna": "idna", "charset_normalizer": "charset-normalizer",
        "sqlparse": "sqlparse", "asgiref": "asgiref", "qrcode": "qrcode"}
# у локалях лишаємо тільки українську та англійську — решта світу офлайн не потрібна
LOCALE_KEEP = {"uk", "en", "__init__.py"}
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store", "*.map")

README = """ПАРКОВІ ПРИГОДИ — гра без інтернету (сервер на телефоні)

1. На телефоні власника має бути Termux (безкоштовно з F-Droid / Play).
   У Termux виконай один раз:
       pkg update && pkg install python openssl
   (потрібен Python 3.12+; `pkg upgrade` оновить)

2. Припиши файл park-offline.tar.gz у теку Завантаження телефона.
   У Termux:
       termux-setup-storage
       cd ~/storage/downloads
       tar xzf park-offline.tar.gz
       cd park-offline
       python park_offline.py

3. Перший запуск спитає email і пароль власника — це твій вхід у гру.
   Скрипт покаже посилання https://<ip>:8443/ і намалює QR для дітей.

4. Увімкни на телефоні точку доступу (хотспот) — діти підключаються до неї
   і відкривають посилання/QR у браузері. Перший раз браузер покаже
   «З'єднання не захищене» → «Додатково» → «Перейти на сайт» (це нормально,
   сертифікат самопідписаний), далі дозволяють камеру.

5. Ти заходиш як власник (email + пароль з п.3) → «Мої групи» → своя група:
   там QR/посилання-запрошення, учасники, налаштування гри, нагороди.

Зупинити сервер: Ctrl+C у Termux.
Дані (БД, секрет, сертифікат) лежать у теці park-offline/data.
Скопіювати гру на інший телефон: просто перенести всю теку park-offline.
"""


class Command(BaseCommand):
    help = "Зібрати офлайн-комплект для телефона (dist/park-offline.tar.gz)"

    def add_arguments(self, parser):
        parser.add_argument("--out", default="", help="куди зберегти tar.gz (типово dist/park-offline.tar.gz)")

    def handle(self, *args, **opts):
        base = Path(settings.BASE_DIR)
        out = Path(opts["out"]) if opts.get("out") else base / "dist" / "park-offline.tar.gz"
        out.parent.mkdir(parents=True, exist_ok=True)
        site_packages = Path(django.__file__).resolve().parent.parent

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "park-offline"
            app = root / "app"
            app.mkdir(parents=True)

            # застосунок
            shutil.copy2(base / "manage.py", app / "manage.py")
            shutil.copy2(base / "requirements.txt", app / "requirements.txt")
            for d in ("parkproject", "game", "staticfiles"):
                shutil.copytree(base / d, app / d, ignore=IGNORE)
            # дрібка: у staticfiles іноді лишаються кеші
            for p in list(app.rglob("__pycache__")):
                shutil.rmtree(p, ignore_errors=True)

            # vendor — чистий Python, працює без pip/інтернету
            vendor = root / "vendor"
            vendor.mkdir(parents=True)
            for name in VENDOR:
                src = site_packages / name
                if not src.exists():
                    self.stderr.write(f"vendor: немає {name} — пропускаю")
                    continue
                dst = vendor / name
                shutil.copytree(src, dst, ignore=IGNORE)
                dist = DIST.get(name, name).lower().replace("_", "-")
                for di in site_packages.iterdir():
                    low = di.name.lower().replace("_", "-")
                    if di.name.endswith(".dist-info") and re.match(re.escape(dist) + r"-\d", low):
                        dst_di = vendor / di.name
                        if not dst_di.exists():
                            shutil.copytree(di, dst_di, ignore=IGNORE)
                for loc in (dst / "conf" / "locale", dst / "locale"):
                    if loc.is_dir():
                        for entry in loc.iterdir():
                            if entry.name not in LOCALE_KEEP:
                                shutil.rmtree(entry, ignore_errors=True) if entry.is_dir() else entry.unlink()

            # лаунчер і README
            shutil.copy2(base / "offline" / "park_offline.py", root / "park_offline.py")
            (root / "README.txt").write_text(README, encoding="utf-8")

            with tarfile.open(out, "w:gz") as tar:
                tar.add(root, arcname="park-offline")

        size = out.stat().st_size / (1024 * 1024)
        self.stdout.write(self.style.SUCCESS(f"Готово: {out} ({size:.1f} МБ)"))
