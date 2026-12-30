# Паркові пригоди

Сімейна гра в парку: гравці шукають QR-коди, збирають ресурси (дерево, залізо, золото), будують замок, кузню й магію, крафтять щити, мечі, еліксир і Flash та б'ються з драконом.

Окремий проєкт (Django + DRF + Vue 3 SPA), винесений з EME (`Fil-m/eme`, застосунок `park_adventures`). Оригінал гри — репозиторій `YelyzavetaAndriievska/parkAdventures`.

Жива версія: https://park.116-203-217-173.sslip.io/

## Що вміє

- **Реєстрація/вхід**: Google, Facebook, Telegram (django-allauth) — або звичайна реєстрація через email + пароль (форма внизу екрана входу). Акаунт створюється одразу, без підтвердження пошти. Email з `OWNER_EMAILS` отримує роль власника.
- **Запрошення в групу**: у кожної групи є код (6 символів) і посилання `https://<домен>/?join=<код>`. У вікні групи модератор бачить код, посилання, кнопки «Копіювати посилання», «Надіслати» (share), «Показати QR» (QR-код на посилання) та «Оновити код» (старе посилання перестає діяти). Хто відкриває посилання або вводить код на сайті — одразу стає учасником групи з доступом до гри.
- **Гра в окремому вікні**: кнопка «Грати →» відкриває `/?play=<id>` у новій вкладці. Інтерфейс — одна картинка: ресурси й здоров'я згори, поле будівлі по центру, знизу рядок повідомлень, підказка що будувати і скільки коштує (або чого й скільки не вистачає) та згортаний сканер QR із кнопкою «Отримати ресурс!» (ручний ввід коду — запасний варіант).
- **Ролі**:
  - `owner` (власник) — бачить усіх користувачів, призначає/знімає модераторів, бачить усі групи та прогрес онлайн.
  - `moderator` — створює групи, додає/видаляє гравців, відкриває/закриває їм доступ, скидає прогрес, запускає новий раунд, налаштовує всі параметри гри своєї групи, бачить прогрес своїх гравців онлайн.
  - `player` — грає в групах, куди його додав модератор; може бути одночасно в кількох групах; бачить свої ресурси/прогрес і таблицю групи.
- **Налаштування гри — свої для кожної групи** (вкладка «Налаштування гри» в модераторському вікні):
  - кулдаун QR-коду (спільний на групу: після скану код N секунд не дає ресурс нікому з групи);
  - QR-мапа: код → ресурс → кількість (додавати/редагувати/видаляти будь-які коди, зокрема короткі `w`/`i`/`g`);
  - ціни на замок, кузню, магію, щит, магічний щит, меч, магічний меч, еліксир, Flash;
  - вимоги (які будівлі мусять бути для побудови/крафту);
  - усі бойові параметри: HP гравця й дракона, урон мечів/Flash, лікування еліксиром, шкода від ударів у щиті/без щита, ліміт ударів мечем до зносу.
- **Гра**: камера (`getUserMedia`) + `jsQR` для сканування QR; HUD з ресурсами, HP і драконом; будівництво, крафт, бій (BATTLE/ESCAPE); лог подій; таблиця групи.

## Стек і структура

- Django 6.1 + Django REST Framework, SQLite
- django-allauth (Google, Facebook, Telegram)
- Vue 3 + `vue3-sfc-loader` (SPA без збірки), Tabler CSS
- WhiteNoise для статики, gunicorn

```
parkproject/          налаштування, urls
game/
  models.py           Profile, GameGroup, Membership, PlayerState, ScanCooldown
  engine.py           правила гри + валідація налаштувань (sanitize_settings)
  views.py            API (роли, групи, налаштування, гра, QR)
  urls.py
  tests.py            7 тестів (рушій + повний API-флоу)
  templates/index.html
  management/commands/set_owner.py
static/
  components/*.vue    ParkGame, PlayerHome, ModeratorPanel, OwnerPanel
  js/app.js           корінний SPA
  css/app.css
  libs/, images/      vue, vue3-sfc-loader, jsQR, Tabler, картинки гри
```

## Локальний запуск

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env        # заповнити ключі (можна частково)
venv/bin/python manage.py migrate
venv/bin/python manage.py collectstatic --noinput
venv/bin/python manage.py runserver
```

Тести: `venv/bin/python manage.py test game`

## Вхід через соцмережі (ключі в `.env`)

Кнопки на сторінці входу активні лише для провайдерів, у яких заповнені ключі.

**Google** — https://console.cloud.google.com/apis/credentials → OAuth client ID (Web):
- Authorized redirect URI: `https://<домен>/accounts/google/login/callback/`
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`

**Facebook** — https://developers.facebook.com/apps/ → Facebook Login:
- Valid OAuth Redirect URIs: `https://<домен>/accounts/facebook/login/callback/`
- `FACEBOOK_CLIENT_ID`, `FACEBOOK_CLIENT_SECRET`

**Telegram** — бот від @BotFather:
- `TELEGRAM_BOT_ID` — числовий ID бота (наприклад `https://api.telegram.org/bot<token>/getMe` → `result.id`)
- `TELEGRAM_BOT_TOKEN` — токен бота
- у @BotFather: `/setdomain` → домен сайту (без `https://`)

Власник визначається по email зі змінної `OWNER_EMAILS` (через кому; за замовчуванням `moskalenko.t.o@gmail.com`). Додатково: `venv/bin/python manage.py set_owner <email|username>`.

## Деплой (як на сервері)

- systemd: `/etc/systemd/system/park-adventures.service` → gunicorn на `127.0.0.1:8129`
- Caddy: блок `park.116-203-217-173.sslip.io { reverse_proxy 127.0.0.1:8129 }`
- база: `/root/park-adventures/db.sqlite3` (у git не входить); `.env` — теж не входить

```bash
systemctl restart park-adventures
```
