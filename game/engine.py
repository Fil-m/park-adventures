"""Ігровий рушій «Паркові пригоди».

Правила перенесені з порту EME (park_adventures/views.py), але всі числа беруться
з налаштувань групи (GameGroup.settings).
"""
from django.utils import timezone

from .models import (
    ITEMS, BUILDINGS, RESOURCES, PlayerState, ScanCooldown, default_settings,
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
    battle_raw = raw.get("battle", base["battle"])
    if not isinstance(battle_raw, dict):
        raise SettingsError("battle: потрібен об'єкт")
    battle = {}
    for k, dv in base["battle"].items():
        lo = 1 if k in ("player_hp", "dragon_hp", "sword_clicks_limit") else 0
        battle[k] = _int(battle_raw.get(k, dv), lo, 100000, f"battle.{k}")
    out["battle"] = battle
    return out


def qr_lookup(settings):
    return {row["code"]: (row["resource"], row["amount"]) for row in settings.get("qr", [])}


def new_state_defaults(settings):
    b = settings["battle"]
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
    _add_log(state, f"Куплено: {_an(action)}!")
    
    state.save()
    return state


def _battle(state, settings, action):
    b = settings["battle"]
    state.log = ""

    if action == "flash":
        if state.flash <= 0:
            _add_log(state, "Немає спалахів у запасі.")
        else:
            state.dragon_life = max(0, state.dragon_life - b["flash_damage"])
            state.life = max(0, state.life - b["flash_self_damage"])
            state.flash -= 1
            _add_log(state, "Спалах по дракону!")
    elif action == "elixir":
        if state.elixir <= 0:
            _add_log(state, "Немає еліксиру в запасі.")
        else:
            state.life = max(0, b["elixir_heal"] - b["elixir_self_damage"])
            state.elixir -= 1
            _add_log(state, "Випив еліксир.")
    elif action in ("sword", "magic_sword"):
        have = getattr(state, action)
        if have <= 0:
            _add_log(state, f"Немає в запасі: {_an(action)}.")
        else:
            dmg = b["magic_sword_damage"] if action == "magic_sword" else b["sword_damage"]
            state.dragon_life = max(0, state.dragon_life - dmg)
            if state.magic_shield > 0:
                state.life = max(0, state.life - b["magic_shield_damage"])
            elif state.shield > 0:
                state.life = max(0, state.life - b["shield_damage"])
            else:
                state.life = max(0, state.life - b["no_shield_damage"])
            state.sword_clicks += 1
            _add_log(state, f"Удар по дракону: {_an(action)} (−{dmg}).")
            if state.sword_clicks >= b["sword_clicks_limit"]:
                setattr(state, action, have - 1)
                state.sword_clicks = 0
                _add_log(state, f"Зламався предмет: {_an(action)}!")
                if state.magic_shield > 0:
                    state.magic_shield -= 1
                    _add_log(state, "Магічний щит зламався!")
                elif state.shield > 0:
                    state.shield -= 1
                    _add_log(state, "Щит зламався!")
    else:
        _add_log(state, "У бою можна використовувати лише предмети.")

    if state.dragon_life <= 0:
        reset_state(state, settings, "Перемога! Дракона переможено! 🎉")
    elif state.life <= 0:
        reset_state(state, settings, "Поразка… Спробуй ще!")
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
    _add_log(state, f"Знайдено: +{amount} {_rn(resource)}!")
    state.save()
    return state, 200
