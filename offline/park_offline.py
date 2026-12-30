#!/usr/bin/env python3
"""Офлайн-сервер гри «Паркові пригоди» на телефоні (Termux).

Запуск у Termux:
    cd park-offline
    python park_offline.py

Піднімає https://<ip телефона>:8443/ і працює без інтернету: усі, хто в тій самій
вайфай-мережі (наприклад, точка доступу телефона власника), заходять і грають.
"""
import argparse
import getpass
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = HERE / "app"
VENDOR_DIR = HERE / "vendor"
DATA_DIR = HERE / "data"
DEFAULT_PORT = 8443


# ------------------------------------------------------------------ мережа
def _is_private(ip):
    return ip.startswith("192.168.") or ip.startswith("10.") or re.match(r"^172\.(1[6-9]|2\d|3[01])\.", ip)


def _sort_key(ip):
    if ip.startswith("192.168."):
        return (0, ip)
    if ip.startswith("10."):
        return (1, ip)
    if ip.startswith("172."):
        return (2, ip)
    return (3, ip)


def find_ips():
    """IP-адреси телефона в локальній мережі (для посилання дітям)."""
    ips = []

    def add(ip):
        if ip and not ip.startswith("127.") and ip not in ips and not ip.startswith("169.254."):
            if _is_private(ip):
                ips.append(ip)

    for cmd in (["ip", "-4", "-o", "addr", "show"], ["ifconfig"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
        except Exception:
            continue
        for m in re.finditer(r"inet\s+(?:addr:)?(\d+\.\d+\.\d+\.\d+)", out):
            add(m.group(1))
    try:
        for res in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(res[4][0])
    except Exception:
        pass
    ips.sort(key=_sort_key)
    return ips


# ------------------------------------------------------------------ сертифікат / секрет
def ensure_secret():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    f = DATA_DIR / "secret_key.txt"
    if not f.exists() or not f.read_text().strip():
        f.write_text(secrets.token_urlsafe(48))
    return f.read_text().strip()


def ensure_cert(ips):
    """Самопідписаний https-сертифікат із SAN на IP телефона (камера потребує https)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cert = DATA_DIR / "cert.pem"
    key = DATA_DIR / "key.pem"
    sig = DATA_DIR / "cert_ips.txt"
    want = ",".join(sorted(set(ips) | {"127.0.0.1"}))
    if cert.exists() and key.exists() and sig.exists() and sig.read_text().strip() == want:
        return cert, key
    openssl = None
    for cand in ("openssl", "/data/data/com.termux/files/usr/bin/openssl"):
        try:
            subprocess.run([cand, "version"], capture_output=True, timeout=5, check=True)
            openssl = cand
            break
        except Exception:
            continue
    if not openssl:
        raise SystemExit("Немає openssl. Виконай у Termux:  pkg install openssl  — і запусти ще раз.")
    san = ",".join([f"IP:{ip}" for ip in sorted(set(ips) | {"127.0.0.1"})] + ["DNS:localhost"])
    cnf = DATA_DIR / "openssl.cnf"
    cnf.write_text(
        "[req]\n"
        "distinguished_name = dn\n"
        "x509_extensions = v3\n"
        "prompt = no\n"
        "[dn]\n"
        "CN = park-offline\n"
        "[v3]\n"
        f"subjectAltName = {san}\n"
        "basicConstraints = CA:FALSE\n"
        "keyUsage = digitalSignature, keyEncipherment\n"
        "extendedKeyUsage = serverAuth\n"
    )
    r = subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
         "-out", str(cert), "-days", "3650", "-config", str(cnf)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise SystemExit("Не вдалося створити сертифікат:\n" + (r.stderr or "")[-800:])
    sig.write_text(want)
    return cert, key


# ------------------------------------------------------------------ Django
def bootstrap(owner_email, owner_password, owner_name=""):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "parkproject.settings")
    os.environ.setdefault("DJANGO_DEBUG", "0")
    os.environ["DJANGO_ALLOWED_HOSTS"] = "*"
    os.environ["OWNER_EMAILS"] = owner_email
    import django
    django.setup()
    from django.contrib.auth.models import User
    from django.core.management import call_command
    from django.utils import timezone
    from game.models import GameGroup, Membership, Profile

    call_command("migrate", verbosity=0, interactive=False)

    owner = User.objects.filter(email__iexact=owner_email).first()
    if owner is None:
        username = owner_email
        while User.objects.filter(username=username).exists():
            username = owner_email[:120] + "_" + secrets.token_hex(2)
        owner = User(username=username, email=owner_email,
                     first_name=owner_name, is_staff=True, is_superuser=True)
        owner.set_password(owner_password)
        owner.save()
        created = True
    else:
        created = False
    prof, _ = Profile.objects.get_or_create(user=owner)
    prof.role = Profile.ROLE_OWNER
    prof.save()

    group = GameGroup.objects.filter(moderator=owner).first()
    if group is None:
        group = GameGroup.objects.create(name="Парк", moderator=owner)
    mem, _ = Membership.objects.get_or_create(group=group, user=owner, defaults={"can_play": True})
    # раунд починаємо з чистого аркуша при кожному запуску сервера
    group.round_started_at = timezone.now()
    group.save(update_fields=["round_started_at"])
    return owner, group, created


# ------------------------------------------------------------------ запуск
def print_qr(text):
    try:
        import qrcode
        q = qrcode.QRCode(border=1)
        q.add_data(text)
        q.make(fit=True)
        try:
            q.print_ascii(tty=True, invert=True)
        except Exception:
            q.print_ascii(invert=True)
    except Exception as e:  # pragma: no cover
        print("  (QR не намальовано: %s)" % e)


def main():
    sys.path.insert(0, str(APP_DIR))
    sys.path.insert(0, str(VENDOR_DIR))

    ap = argparse.ArgumentParser(description="Паркові пригоди — офлайн-сервер на телефоні")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PARK_PORT", DEFAULT_PORT)))
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--owner-email", default=os.environ.get("PARK_OWNER_EMAIL", ""))
    ap.add_argument("--owner-password", default=os.environ.get("PARK_OWNER_PASSWORD", ""))
    ap.add_argument("--owner-name", default=os.environ.get("PARK_OWNER_NAME", ""))
    ap.add_argument("--no-serve", action="store_true", help="тільки підготувати БД і вийти (для тестів)")
    args = ap.parse_args()

    if sys.version_info < (3, 12):
        print("Потрібен Python 3.12+ (Django %s). У Termux:  pkg update && pkg upgrade && pkg install python" % "6.x")
        sys.exit(1)

    # дані (БД, секрет, сертифікат) — у теці data поруч із скриптом
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.environ["PARK_OFFLINE"] = "1"
    os.environ["DJANGO_SECRET_KEY"] = ensure_secret()
    os.environ.setdefault("DJANGO_DB_PATH", str(DATA_DIR / "db.sqlite3"))

    ips = find_ips()
    shown_ips = ips or ["192.168.43.1"]
    port = args.port
    origins = ",".join([f"https://{ip}:{port}" for ip in shown_ips] + [f"https://{ip}" for ip in shown_ips]
                       + [f"https://127.0.0.1:{port}", "http://127.0.0.1:8000", "http://localhost:8000"])
    os.environ["DJANGO_CSRF_TRUSTED_ORIGINS"] = origins
    cert, key = ensure_cert(shown_ips)

    # власник
    need_owner = not (DATA_DIR / "db.sqlite3").exists()
    email = args.owner_email.strip().lower()
    password = args.owner_password
    if need_owner or not email:
        if not email:
            try:
                email = input("Email власника [moskalenko.t.o@gmail.com]: ").strip().lower() or "moskalenko.t.o@gmail.com"
            except EOFError:
                email = "moskalenko.t.o@gmail.com"
        if not password:
            if sys.stdin.isatty():
                while True:
                    p1 = getpass.getpass("Пароль власника (мін. 8 символів): ")
                    p2 = getpass.getpass("Ще раз: ")
                    if len(p1) < 8:
                        print("  Замало — треба мінімум 8 символів.")
                        continue
                    if p1 != p2:
                        print("  Не співпало, спробуй ще.")
                        continue
                    password = p1
                    break
            else:
                password = secrets.token_urlsafe(9)
                print("Пароль власника (збережи!):", password)

    owner, group, created = bootstrap(email, password or "offline-owner-pass", args.owner_name)

    base = f"https://{shown_ips[0]}:{port}"
    join_url = f"{base}/?join={group.join_code}"
    print()
    print("=" * 62)
    print("  ПАРКОВІ ПРИГОДИ — гра на телефоні (інтернет не потрібен)")
    print("=" * 62)
    print(" 1. Увімкни на телефоні точку доступу (хотспот). Діти підключаються")
    print("    до неї своїми телефонами.")
    print()
    print(" Ти (власник):  " + f"{base}/")
    print(" Діти (вхід у гру):  " + join_url)
    print()
    if not ips:
        print(" ⚠ Не вдалося визначити IP телефона — якщо посилання не відкривається,")
        print("   увімкни точку доступу і перезапусти скрипт (Ctrl+C, потім знову).")
    else:
        print(" IP телефона: " + ", ".join(ips))
    print()
    print(" Перший вхід: браузер покаже «З'єднання не захищене» →")
    print("   «Додатково» → «Перейти на сайт» (це нормально: сертифікат свій).")
    print(" Потім дозволь камеру — сканер працює.")
    print()
    print(" Email власника: " + email + ("  (акаунт створено щойно)" if created and need_owner else ""))
    print(" Зупинити сервер: Ctrl+C")
    print()
    try:
        print(" QR для дітей (приєднання до групи «%s»):" % group.name)
        print_qr(join_url)
    except BrokenPipeError:
        pass
    sys.stdout.flush()

    if args.no_serve:
        print("--no-serve: готово.")
        return

    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server
    from socketserver import ThreadingMixIn
    from django.core.wsgi import get_wsgi_application

    django_app = get_wsgi_application()

    def app(environ, start_response):
        environ["wsgi.url_scheme"] = "https"
        environ["HTTP_X_FORWARDED_PROTO"] = "https"
        return django_app(environ, start_response)

    class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
        daemon_threads = True
        allow_reuse_address = True

    class QuietHandler(WSGIRequestHandler):
        def log_message(self, *a):
            pass

    httpd = make_server(args.bind, port, app, server_class=ThreadedWSGIServer, handler_class=QuietHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert), str(key))
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    # якщо в Termux є віджет Termux:Widget — кладемо готовий ярлик «Парк пригоди»
    shortcuts = Path.home() / ".shortcuts"
    if shortcuts.is_dir():
        try:
            (shortcuts / "Парк пригоди.sh").write_text(
                "#!/data/data/com.termux/files/usr/bin/bash\n"
                f"cd \"{HERE}\"\n"
                "exec python park_offline.py\n"
            )
            print(" Ярлик для Termux:Widget створено: «Парк пригоди» (виведи віджет на робочий стіл).")
        except Exception:
            pass
    print(" Сервер працює. Не закривай Termux (можна згорнути).")
    sys.stdout.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер зупинено.")


if __name__ == "__main__":
    main()
