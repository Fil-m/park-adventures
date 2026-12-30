"""Ігровий рушій «Паркові пригоди».

Правила перенесені з порту EME (park_adventures/views.py), але всі числа беруться
з налаштувань групи (GameGroup.settings).
"""
import random

from django.utils import timezone

from .models import (
    ITEMS, BUILDINGS, RESOURCES, GameEvent, PlayerState, ScanCooldown, default_settings,
)


class SettingsError(ValueError):
    pass


ACTION_NAMES = {
    "castle": "замок", "forge": "кузня", "magic": "магія",
    "shield": "щит", "sword": "меч", "magic_shield": "магічний щит",
    "magic_sword": "магічний меч", "elixir": "еліксир", "flash": "спалах",
}
RESOURCE_NAMES = {"wood": "дерево", "iron": "залізо", "gold": "золото"}


def _an(name):
    return ACTION_NAMES.get(name, name)


def _rn(name):
    return RESOURCE_NAMES.get(name, name)


def _int(value, lo, hi, name):
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise SettingsError(f"{name}: потрібне ціле число")
    if v < lo or v > hi:
        raise SettingsError(f"{name}: допустимо {lo}..{hi}")
    return v


def sanitize_settings(raw):
    """Валідує й нормалізує налаштування гри. Повертає чистий dict."""
    base = default_settings()
    if not isinstance(raw, dict):
        raise SettingsError("settings має бути об'єктом")
    out = {"cooldown_seconds": _int(raw.get("cooldown_seconds", base["cooldown_seconds"]), 0, 86400, "cooldown_seconds")}

    # --- QR-мапа
    qr_raw = raw.get("qr", base["qr"])
    if not isinstance(qr_raw, list):
        raise SettingsError("qr: потрібен список кодів")
    qr, seen = [], set()
    for i, row in enumerate(qr_raw):
        if not isinstance(row, dict):
            raise SettingsError(f"qr[{i}]: потрібен об'єкт")
        code = str(row.get("code", "")).strip()
        if not code or len(code) > 64:
            raise SettingsError(f"qr[{i}]: порожній код або довший за 64 символи")
        if code in seen:
            raise SettingsError(f"qr[{i}]: код «{code}» повторюється")
        seen.add(code)
        res = row.get("resource")
        if res not in RESOURCES:
            raise SettingsError(f"qr[{i}]: ресурс має бути wood / iron / gold")
        amt = _int(row.get("amount", 1), 1, 1000000, f"qr[{i}].amount")
        qr.append({"code": code, "resource": res, "amount": amt})
    out["qr"] = qr

    # --- ціни
    prices_raw = raw.get("prices", base["prices"])
    if not isinstance(prices_raw, dict):
        raise SettingsError("prices: потрібен об'єкт")
    prices = {}
    for action in base["prices"]:
        cost = prices_raw.get(action, base["prices"][action])
        if not isinstance(cost, dict):
            raise SettingsError(f"prices.{action}: потрібен об'єкт")
        clean = {}
        for res in RESOURCES:
            if res in cost and cost[res] not in (None, ""):
                clean[res] = _int(cost[res], 0, 1000000, f"prices.{action}.{res}")
        prices[action] = clean
    out["prices"] = prices

    # --- вимоги (які будівлі мусять бути)
    req_raw = raw.get("requirements", base["requirements"])
    if not isinstance(req_raw, dict):
        raise SettingsError("requirements: потрібен об'єкт")
    req = {}
    for action in base["requirements"]:
        need = req_raw.get(action, base["requirements"][action])
        if not isinstance(need, list):
            raise SettingsError(f"requirements.{action}: потрібен список")
        cleaned = []
        for b in need:
            if b in BUILDINGS and b != action and b not in cleaned:
                cleaned.append(b)
        req[action] = cleaned
    out["requirements"] = req

    # --- бойові параметри
    battle_raw = raw.get("battle") or base["battle"]
    if not isinstance(battle_raw, dict):
        raise SettingsError("battle: потрібен об'єкт")
    battle = {}
    for k, dv in base["battle"].items():
        if k.endswith("_chance"):
            lo, hi = 0, 100
        elif k == "crit_multiplier":
            lo, hi = 1, 10
        elif k in ("player_hp", "dragon_hp"):
            lo, hi = 1, 100000
        elif k == "sword_clicks_limit":
            lo, hi = 1, 1000
        else:
            lo, hi = 0, 100000
        battle[k] = _int(battle_raw.get(k, dv), lo, hi, f"battle.{k}")
    # діапазони: якщо мінімум більший за максимум — міняємо місцями
    for lo_k, hi_k in (("sword_min", "sword_max"), ("magic_sword_min", "magic_sword_max"),
                       ("flash_min", "flash_max"), ("shield_min", "shield_max"),
                       ("magic_shield_min", "magic_shield_max"), ("no_shield_min", "no_shield_max")):
        if battle[lo_k] > battle[hi_k]:
            battle[lo_k], battle[hi_k] = battle[hi_k], battle[lo_k]
    out["battle"] = battle
    return out


def battle_conf(settings):
    """Бойові налаштування з підстановкою нових значень за замовчуванням (для старих груп).

    Це робить рушій стійким до груп, які ще не перемігровано на нову схему.
    """
    base = default_settings()["battle"]
    raw = settings.get("battle") or {}
    out = {}
    for k, dv in base.items():
        v = raw.get(k, dv)
        try:
            out[k] = int(v)
        except (TypeError, ValueError):
            out[k] = dv
    return out


def qr_lookup(settings):
    return {row["code"]: (row["resource"], row["amount"]) for row in settings.get("qr", [])}


def new_state_defaults(settings):
    b = battle_conf(settings)
    return {"life": b["player_hp"], "dragon_life": b["dragon_hp"]}


def get_state(membership):
    """Стан гравця для групи (створює за потреби з HP із налаштувань групи)."""
    st = getattr(membership, "state", None)
    if st is None:
        st = PlayerState.objects.create(membership=membership, **new_state_defaults(membership.group.settings))
    return st


def reset_state(state, settings, log=""):
    state.wood = state.iron = state.gold = 0
    state.castle = state.forge = state.magic = 0
    state.shield = state.magic_shield = state.sword = state.magic_sword = 0
    state.elixir = state.flash = 0
    state.sword_clicks = 0
    state.shield_hits = 0
    state.score = 0
    d = new_state_defaults(settings)
    state.life = d["life"]
    state.dragon_life = d["dragon_life"]
    state.log = log


def _add_log(state, text):
    state.log = (state.log + " " + text).strip() if state.log else text


def process_action(state, settings, action, battle_mode=False):
    """Виконує дію гравця. Повертає state (збережений)."""
    prices = settings["prices"]
    reqs = settings["requirements"]
    b = settings["battle"]
    state.log = ""

    if action not in list(BUILDINGS) + list(ITEMS):
        _add_log(state, "Невідома дія.")
        state.save()
        return state

    if battle_mode and action in ITEMS:
        return _battle(state, settings, action)

    # ---- не бойові дії: будівлі та крафт предметів
    if getattr(state, action) > 0 and action in BUILDINGS:
        _add_log(state, f"Можна мати лише один: {_an(action)}.")
        state.save()
        return state
    for need in reqs.get(action, []):
        if getattr(state, need) <= 0:
            _add_log(state, f"Спершу збудуй: {_an(need)} (щоб отримати {_an(action)}).")
            state.save()
            return state
    cost = prices.get(action, {})
    for res, amount in cost.items():
        if getattr(state, res) < amount:
            _add_log(state, f"Не вистачає: {_rn(res)} (треба на {_an(action)}).")
            state.save()
            return state
    for res, amount in cost.items():
        setattr(state, res, getattr(state, res) - amount)
    setattr(state, action, getattr(state, action) + 1)
    _ev(state, "build" if action in BUILDINGS else "craft", action, 1)
    _add_log(state, f"Куплено: {_an(action)}!")
    
    state.save()
    return state


def _roll(b, lo_key, hi_key):
    lo, hi = b[lo_key], b[hi_key]
    if hi < lo:
        lo, hi = hi, lo
    return random.randint(lo, hi) if hi > lo else lo


def _chance(percent):
    return percent > 0 and random.random() * 100 < percent


def _dragon_turn(state, b):
    """Дракон відповідає ударом. Спочатку щит (шанс відбити), потім ухилення, потім шкода з шансом криту.

    Щит має власний ресурс: кожен удар дракона, який він приймає (неважливо, відбив чи ні),
    зменшує його ресурс; коли ресурс вичерпано — щит ламається.
    """
    has_magic_shield = state.magic_shield > 0
    has_shield = state.shield > 0 and not has_magic_shield
    if has_magic_shield:
        block_p, lo_key, hi_key = b["magic_shield_block_chance"], "magic_shield_min", "magic_shield_max"
        shield_name, uses_key = "магічний щит", "magic_shield_uses"
    elif has_shield:
        block_p, lo_key, hi_key = b["shield_block_chance"], "shield_min", "shield_max"
        shield_name, uses_key = "щит", "shield_uses"
    else:
        block_p, lo_key, hi_key = 0, "no_shield_min", "no_shield_max"
        shield_name, uses_key = "", ""

    if _chance(block_p):
        _ev(state, "block", "magic_shield" if has_magic_shield else "shield", 0)
        _add_log(state, f"Дракон б'є — {shield_name} витримав удар!")
    elif _chance(b["dodge_chance"]):
        _ev(state, "dodge", "", 0)
        _add_log(state, "Дракон б'є — ти ухилився!")
    else:
        dmg = _roll(b, lo_key, hi_key)
        crit = _chance(b["dragon_crit_chance"])
        if crit:
            dmg *= b["crit_multiplier"]
        state.life = max(0, state.life - dmg)
        _ev(state, "taken", "dragon", dmg)
        _add_log(state, f"Дракон б'є: −{dmg}" + (" (КРИТ!)" if crit else "") + ".")

    if not shield_name:
        return
    # ресурс щита: навіть якщо удар відбито чи ухилився — щит приймає удар на себе
    state.shield_hits = (state.shield_hits or 0) + 1
    if state.shield_hits >= b[uses_key]:
        state.shield_hits = 0
        if has_magic_shield:
            state.magic_shield -= 1
            _add_log(state, f"Магічний щит зламався (витримав {b[uses_key]} ударів)!")
        else:
            state.shield -= 1
            _add_log(state, f"Щит зламався (витримав {b[uses_key]} ударів)!")


def _ev(state, kind, detail="", value=0):
    """Записати подію для статистики/нагород (не валить дію, якщо запис не вдався)."""
    try:
        GameEvent.objects.create(group_id=state.membership.group_id, user_id=state.membership.user_id,
                                 kind=kind, detail=str(detail)[:64], value=int(value or 0))
    except Exception:
        pass


def _battle(state, settings, action):
    b = battle_conf(settings)
    state.log = ""

    if state.life <= 0 and action != "elixir":
        _add_log(state, "Ти без свідомості — випий еліксир, щоб повернутися в бій!")
        state.save()
        return state

    if action == "flash":
        if state.flash <= 0:
            _add_log(state, "Немає спалахів у запасі.")
            state.save()
            return state
        dmg = _roll(b, "flash_min", "flash_max")
        state.dragon_life = max(0, state.dragon_life - dmg)
        recoil = b["flash_self_damage"]
        state.life = max(0, state.life - recoil)
        state.flash -= 1
        _ev(state, "hit", "flash", dmg)
        _add_log(state, f"Спалах: −{dmg} дракону, віддача −{recoil} тобі.")
    elif action == "elixir":
        if state.elixir <= 0:
            _add_log(state, "Немає еліксиру в запасі.")
            state.save()
            return state
        if state.life >= b["player_hp"]:
            _add_log(state, "Життя вже повне — еліксир не потрібен.")
            state.save()
            return state
        healed = min(b["elixir_heal"], b["player_hp"] - state.life)
        state.life += healed
        state.elixir -= 1
        _ev(state, "elixir", "elixir", healed)
        _add_log(state, f"Випив еліксир: +{healed} життя.")
        state.save()
        return state   # еліксир — вільна дія: дракон не б'є у відповідь
    elif action in ("sword", "magic_sword"):
        have = getattr(state, action)
        if have <= 0:
            _add_log(state, f"Немає в запасі: {_an(action)}.")
            state.save()
            return state
        if action == "magic_sword":
            dmg = _roll(b, "magic_sword_min", "magic_sword_max")
            crit_chance = b["magic_sword_crit_chance"]
        else:
            dmg = _roll(b, "sword_min", "sword_max")
            crit_chance = b["crit_chance"]
        crit = _chance(crit_chance)
        if crit:
            dmg *= b["crit_multiplier"]
        state.dragon_life = max(0, state.dragon_life - dmg)
        state.sword_clicks += 1
        _ev(state, "hit", action, dmg)
        if crit:
            _ev(state, "crit", action, dmg)
        _add_log(state, f"Удар: {_an(action)} — −{dmg}" + (" КРИТ!" if crit else "") + ".")
        if state.sword_clicks >= b["sword_clicks_limit"]:
            setattr(state, action, have - 1)
            state.sword_clicks = 0
            _add_log(state, f"Зламався предмет: {_an(action)}!")
    else:
        _add_log(state, "У бою можна використовувати лише предмети.")
        state.save()
        return state

    if state.dragon_life <= 0:
        _ev(state, "win", "", 0)
        reset_state(state, settings, "Перемога! Дракона переможено! 🎉")
        state.save()
        return state

    # дракон відповідає, якщо ще живий
    if state.life > 0:
        _dragon_turn(state, b)

    if state.life <= 0:
        _ev(state, "lose", "", 0)
        _add_log(state, f"Поразка… Дракон ще живий (HP: {state.dragon_life}). "
                        "Зроби еліксир (+45 HP) — і повертайся в бій!")
    state.save()
    return state


def process_qr(group, membership, code):
    """Обробка QR-коду: кулдаун спільний для групи. Повертає (state, http_status)."""
    code = (code or "").strip()
    settings = group.settings
    lookup = qr_lookup(settings)
    state = get_state(membership)
    state.log = ""
    if code not in lookup:
        _add_log(state, "Невідомий QR-код.")
        state.save()
        return state, 400
    resource, amount = lookup[code]
    now = timezone.now()
    cd = settings["cooldown_seconds"]
    row = ScanCooldown.objects.filter(group=group, code=code).first()
    if row and cd > 0:
        elapsed = (now - row.last_at).total_seconds()
        if elapsed < cd:
            remaining = cd - elapsed
            _add_log(state, f"Ще не можна збирати: {_rn(resource)}. Спробуй через {remaining:.0f} с.")
            state.save()
            return state, 429
    if row:
        row.last_at = now
        row.save(update_fields=["last_at"])
    else:
        ScanCooldown.objects.create(group=group, code=code, last_at=now)
    setattr(state, resource, getattr(state, resource) + amount)
    GameEvent.objects.create(group=group, user=membership.user, kind="scan", detail=code, value=amount)
    _add_log(state, f"Знайдено: +{amount} {_rn(resource)}!")
    state.save()
    return state, 200
