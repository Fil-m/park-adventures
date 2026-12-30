"""Статистика й нагороди гравців за раунд групи.

Нагороди рахуються з подій (GameEvent): скани QR, удари/крити/блоки/ухилення,
побудови, перемоги. Кожен гравець отримує рівно одну нагороду; якщо за метриками
не вистачає — дається втішна унікальна нагорода.
"""
from collections import defaultdict

from .models import (BUILDINGS, GameEvent)

# втішні нагороди для тих, кому не дісталося метричної (видаються по одній, різні)
FALLBACK_AWARDS = [
    ("🌟", "Зірочка гри", "Активний учасник — грала вся команда"),
    ("🎯", "Влучний", "Впевнено брався за кожне завдання"),
    ("🤝", "Командний гравець", "Разом із командою пройшов гру"),
    ("😄", "Веселун", "Створював настрій у грі"),
    ("🚀", "Смілива", "Не боявся пробувати"),
    ("🧩", "Головоломка", "Кмітливо вирішував завдання"),
    ("🌈", "Яскрава зірочка", "Прикрасив гру своїм настроєм"),
    ("🎈", "Завзятий", "Не здавався до кінця"),
]


def fmt_secs(seconds):
    seconds = int(seconds or 0)
    m, s = divmod(seconds, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h} год {m} хв"
    if m:
        return f"{m} хв {s} с" if s else f"{m} хв"
    return f"{s} с"


def _award(icon, title, desc):
    return {"icon": icon, "title": title, "desc": desc}


def compute_awards(group):
    """Повертає dict: round_started_at, players (з award і stats), group-статистика."""
    start = group.round_started_at or group.created_at
    events = list(GameEvent.objects.filter(group=group, at__gte=start).order_by("at", "id"))
    qr = {row["code"]: row for row in (group.settings.get("qr") or [])}
    members = list(group.memberships.select_related("user", "user__profile").all())
    users = {m.user_id: m.user for m in members}

    stats = {}
    for uid in users:
        stats[uid] = {
            "events": 0, "scans": 0, "units": 0, "gold": 0, "wood": 0, "iron": 0,
            "codes": set(), "crits": 0, "max_hit": 0, "dodges": 0, "blocks": 0,
            "taken": 0, "healed": 0, "crafts": 0, "wins": 0, "losses": 0,
            "first_win": None, "builds": set(), "build_seq": [],
        }

    code_first = {}   # code -> (at, user_id)

    for e in events:
        st = stats.get(e.user_id)
        if st is None:
            continue
        st["events"] += 1
        k = e.kind
        if k == "scan":
            st["scans"] += 1
            st["units"] += e.value
            st["codes"].add(e.detail)
            res = (qr.get(e.detail) or {}).get("resource") or e.detail.split("_")[0]
            if res in ("gold", "wood", "iron"):
                st[res] += e.value
            if e.detail not in code_first:
                code_first[e.detail] = (e.at, e.user_id)
        elif k == "crit":
            st["crits"] += 1
        elif k == "hit":
            st["max_hit"] = max(st["max_hit"], e.value)
        elif k == "dodge":
            st["dodges"] += 1
        elif k == "block":
            st["blocks"] += 1
        elif k == "taken":
            st["taken"] += e.value
        elif k == "elixir":
            st["healed"] += e.value
        elif k == "build":
            if e.detail not in st["builds"]:
                st["builds"].add(e.detail)
                st["build_seq"].append(e.at)
        elif k == "craft":
            st["crafts"] += 1
        elif k == "win":
            st["wins"] += 1
            if st["first_win"] is None:
                st["first_win"] = e.at
        elif k == "lose":
            st["losses"] += 1

    def win_secs(uid):
        fw = stats[uid]["first_win"]
        return (fw - start).total_seconds() if fw else None

    # --- групові факти
    first_winner = None
    winners = [(win_secs(uid), uid) for uid in stats if stats[uid]["first_win"]]
    if winners:
        winners.sort()
        first_winner = winners[0][1]

    rarest = None   # (code, at, user_id) — код, який знайшли найпізніше
    if code_first:
        code, (at, uid) = max(code_first.items(), key=lambda kv: kv[1][0])
        rarest = {"code": code, "user_id": uid, "seconds": int((at - start).total_seconds()), "at": at}

    builder = None
    builders = []
    for uid, st in stats.items():
        if BUILDINGS and set(st["builds"]) >= set(BUILDINGS) and st["build_seq"]:
            builders.append((st["build_seq"][-1], uid))
    if builders:
        builders.sort()
        builder = builders[0][1]

    # --- призначення нагород (одна на гравця)
    awarded = {}
    used_fallback = 0

    def give(uid, icon, title, desc):
        if uid is None or uid in awarded:
            return False
        awarded[uid] = _award(icon, title, desc)
        return True

    def best(key, need_positive=True):
        cands = [(key(uid), uid) for uid in stats if uid not in awarded]
        if not cands:
            return None
        cands.sort(reverse=True)
        val, uid = cands[0]
        if need_positive and val <= 0:
            return None
        return uid

    if first_winner is not None:
        secs = win_secs(first_winner)
        give(first_winner, "🏆", "Перший переможець", f"Здолав дракона першим — за {fmt_secs(secs)}")

    if rarest and rarest["user_id"] not in awarded:
        give(rarest["user_id"], "🧭", "Слідопит",
             f"Знайшов код {rarest['code']} — його шукали аж {fmt_secs(rarest['seconds'])}")

    uid = best(lambda u: stats[u]["gold"])
    if uid is not None:
        give(uid, "🪙", "Золотошукач", f"Зібрав найбільше золота — {stats[uid]['gold']} 🪙")

    uid = best(lambda u: stats[u]["units"])
    if uid is not None:
        give(uid, "⛏️", "Збирач", f"Зібрав найбільше ресурсів — {stats[uid]['units']}")

    uid = best(lambda u: stats[u]["crits"])
    if uid is not None:
        give(uid, "⚔️", "Критик", f"Найбільше критичних ударів — {stats[uid]['crits']}")

    uid = best(lambda u: stats[u]["blocks"] + stats[u]["dodges"])
    if uid is not None:
        give(uid, "🛡️", "Оборонець", f"Відбив і ухилився {stats[uid]['blocks'] + stats[uid]['dodges']} разів")

    if builder is not None:
        give(builder, "🏰", "Будівельник", "Першим звів усі три будівлі")

    uid = best(lambda u: stats[u]["max_hit"])
    if uid is not None:
        give(uid, "💥", "Руйнівник", f"Найсильніший удар — {stats[uid]['max_hit']} шкоди")

    uid = best(lambda u: stats[u]["scans"])
    if uid is not None:
        give(uid, "🔎", "Невтомний шукач", f"Найбільше сканів — {stats[uid]['scans']}")

    uid = best(lambda u: stats[u]["crafts"], need_positive=True)
    if uid is not None:
        give(uid, "🛠️", "Майстер-крафтер", f"Скрафтив {stats[uid]['crafts']} предметів")

    # інші переможці
    for uid in stats:
        if uid not in awarded and stats[uid]["wins"] > 0:
            give(uid, "🥇", "Переможець", "Здолав дракона")

    # ті, хто знайшов хоч один код
    for uid in sorted([u for u in stats if u not in awarded], key=lambda u: -stats[u]["scans"]):
        if uid not in awarded and stats[uid]["codes"]:
            give(uid, "🗺️", "Дослідник", f"Знайшов {len(stats[uid]['codes'])} різних кодів")

    # втішні — кожному, хто лишився, по унікальній
    for uid in sorted([u for u in stats if u not in awarded], key=lambda u: (-stats[u]["events"], u)):
        if uid in awarded:
            continue
        icon, title, desc = FALLBACK_AWARDS[used_fallback % len(FALLBACK_AWARDS)]
        used_fallback += 1
        give(uid, icon, title, desc)

    players = []
    for uid, u in users.items():
        st = stats[uid]
        full = (u.get_full_name() or "").strip()
        name = full or u.first_name or u.username
        players.append({
            "user": {"id": u.id, "name": name, "username": u.username},
            "award": awarded.get(uid),
            "stats": {
                "scans": st["scans"], "units": st["units"], "gold": st["gold"],
                "codes": len(st["codes"]), "crits": st["crits"], "max_hit": st["max_hit"],
                "blocks": st["blocks"], "dodges": st["dodges"], "taken": st["taken"],
                "crafts": st["crafts"], "wins": st["wins"], "events": st["events"],
                "win_seconds": int(win_secs(uid)) if win_secs(uid) is not None else None,
                "builds": sorted(st["builds"]),
            },
        })
    players.sort(key=lambda p: (p["stats"]["win_seconds"] is None, p["stats"]["win_seconds"] or 0, -p["stats"]["units"]))

    total_codes = len(qr) if qr else None
    return {
        "round_started_at": start.isoformat(),
        "players": players,
        "group": {
            "codes_found": len(code_first),
            "codes_total": total_codes,
            "rarest": ({"code": rarest["code"], "seconds": rarest["seconds"], "user_id": rarest["user_id"]}
                       if rarest else None),
        },
        "first_winner_id": first_winner,
    }
