from django.contrib.auth.models import User
from django.test import TestCase

from . import awards, engine
from .models import GameEvent, GameGroup, Membership, Profile, ScanCooldown, default_settings


def make_user(username, email=None, role=Profile.ROLE_PLAYER):
    u = User.objects.create_user(username=username, email=email or f"{username}@test.local", password="x")
    prof = u.profile
    prof.role = role
    prof.save()
    return u


class EngineTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner1", role=Profile.ROLE_OWNER)
        self.mod = make_user("mod1", role=Profile.ROLE_MODERATOR)
        self.player = make_user("player1")
        self.group = GameGroup.objects.create(name="Тест", moderator=self.mod)
        self.mem = Membership.objects.create(group=self.group, user=self.player)
        self.state = engine.get_state(self.mem)

    def test_qr_and_group_cooldown(self):
        st, code = engine.process_qr(self.group, self.mem, "wood_1")
        self.assertEqual(code, 200)
        self.assertEqual(st.wood, 1)
        # інший гравець тієї ж групи одразу сканує той самий код — кулдаун спільний
        p2 = make_user("player2")
        m2 = Membership.objects.create(group=self.group, user=p2)
        st2, code2 = engine.process_qr(self.group, m2, "wood_1")
        self.assertEqual(code2, 429)
        self.assertEqual(st2.wood, 0)

    def test_custom_short_code(self):
        # модератор може додати свій короткий код; його кількість працює як задано
        st, code = engine.process_qr(self.group, self.mem, "wood_1")
        self.assertEqual(code, 200)
        self.assertEqual(st.wood, 1)
        s = default_settings()
        s["qr"] = s["qr"] + [{"code": "w", "resource": "wood", "amount": 7}]
        self.group.settings = engine.sanitize_settings(s)
        self.group.save()
        st, code = engine.process_qr(self.group, self.mem, "w")
        self.assertEqual(code, 200)
        self.assertEqual(st.wood, 8)

    def test_build_and_costs(self):
        self.state.wood = 4
        self.state.save()
        engine.process_action(self.state, self.group.settings, "castle")
        self.assertEqual(self.state.castle, 1)
        self.assertEqual(self.state.wood, 0)
        # forge потребує castle + 2 дерева + 2 заліза
        engine.process_action(self.state, self.group.settings, "forge")
        self.assertEqual(self.state.forge, 0)

    def test_battle_win_resets(self):
        self.state.sword = 1
        self.state.life = 100
        self.state.dragon_life = 5
        self.state.save()
        engine.process_action(self.state, self.group.settings, "sword", battle_mode=True)
        self.assertEqual(self.state.dragon_life, 205)  # раунд виграно і скинуто (HP дракона з налаштувань)
        self.assertIn("Перемога", self.state.log)

    def test_custom_battle_settings(self):
        s = default_settings()
        b = s["battle"]
        b.update({"sword_min": 50, "sword_max": 50, "crit_chance": 0, "dragon_crit_chance": 0,
                  "dodge_chance": 0, "shield_block_chance": 0, "magic_shield_block_chance": 0,
                  "no_shield_min": 0, "no_shield_max": 0})
        self.group.settings = engine.sanitize_settings(s)
        self.group.save()
        self.state.sword = 1
        self.state.life = 100
        self.state.dragon_life = 100
        self.state.save()
        engine.process_action(self.state, self.group.settings, "sword", battle_mode=True)
        self.assertEqual(self.state.dragon_life, 50)

    def test_sanitize_rejects_bad(self):
        s = default_settings()
        s["cooldown_seconds"] = -5
        with self.assertRaises(engine.SettingsError):
            engine.sanitize_settings(s)
        s = default_settings()
        s["qr"].append({"code": "wood_1", "resource": "wood", "amount": 1})
        with self.assertRaises(engine.SettingsError):
            engine.sanitize_settings(s)


class ApiFlowTests(TestCase):
    def setUp(self):
        self.owner = make_user("boss", role=Profile.ROLE_OWNER)
        self.moder = make_user("moder", role=Profile.ROLE_PLAYER)  # власник підвищить
        self.player = make_user("player", email="player@test.local")

    def test_full_flow(self):
        c = self.client
        # власник бачить користувачів і робить модера
        c.force_login(self.owner)
        r = c.get("/api/owner/users/")
        self.assertEqual(r.status_code, 200)
        r = c.post(f"/api/owner/users/{self.moder.id}/role/", {"role": "moderator"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["role"], "moderator")

        # модератор створює групу, додає гравця
        c.force_login(self.moder)
        r = c.post("/api/moderator/groups/", {"name": "Субота"}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        gid = r.json()["id"]
        r = c.post(f"/api/moderator/groups/{gid}/members/", {"email": "player@test.local"}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(r.json()["members"]), 1)

        # гравець сканує, будує, бачить дошку
        c.force_login(self.player)
        r = c.get(f"/api/groups/{gid}/status/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["wood"], 0)
        r = c.post(f"/api/groups/{gid}/qr/", {"resource_input": "wood_1"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["wood"], 1)

        # налаштування: ціна замку 1 дерево + кулдаун 1 сек
        c.force_login(self.moder)
        r = c.get(f"/api/moderator/groups/{gid}/")
        settings = r.json()["settings"]
        settings["prices"]["castle"] = {"wood": 1}
        settings["cooldown_seconds"] = 1
        r = c.put(f"/api/moderator/groups/{gid}/settings/", {"settings": settings}, content_type="application/json")
        self.assertEqual(r.status_code, 200)

        c.force_login(self.player)
        r = c.post(f"/api/groups/{gid}/qr/", {"resource_input": "wood_1"}, content_type="application/json")
        self.assertEqual(r.status_code, 429)  # кулдаун ще діє
        r = c.post(f"/api/groups/{gid}/action/", {"action": "castle", "battle_mode": False}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["castle"], 1)
        self.assertEqual(r.json()["wood"], 0)

        # доступ закрито — гравець не може грати
        c.force_login(self.moder)
        r = c.patch(f"/api/moderator/groups/{gid}/members/{self.player.id}/", {"can_play": False}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        c.force_login(self.player)
        self.assertEqual(c.get(f"/api/groups/{gid}/status/").status_code, 403)

        # чужий модератор не має доступу до групи
        other = make_user("othermod", role=Profile.ROLE_MODERATOR)
        c.force_login(other)
        self.assertEqual(c.get(f"/api/moderator/groups/{gid}/").status_code, 403)

        # власник бачить огляд усіх груп
        c.force_login(self.owner)
        r = c.get("/api/owner/overview/")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["groups"]), 1)


class EmailAuthTests(TestCase):
    def test_register_me_login(self):
        c = self.client
        r = c.post("/api/auth/register/", {"email": "new@test.local", "password": "StrongPass123"},
                   content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["role"], "player")
        r = c.get("/api/me/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["email"], "new@test.local")
        # дубль email
        c2 = self.client.__class__()
        r = c2.post("/api/auth/register/", {"email": "new@test.local", "password": "StrongPass123"},
                    content_type="application/json")
        self.assertEqual(r.status_code, 400)
        # вихід і повторний вхід
        c2.post("/api/auth/logout/") if False else None
        c2 = self.client.__class__()
        r = c2.post("/api/auth/login/", {"email": "new@test.local", "password": "wrong"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        r = c2.post("/api/auth/login/", {"email": "new@test.local", "password": "StrongPass123"}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c2.get("/api/me/").json()["email"], "new@test.local")

    def test_owner_email_gets_owner_role(self):
        r = self.client.post("/api/auth/register/", {"email": "moskalenko.t.o@gmail.com", "password": "StrongPass123"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["role"], "owner")


class InviteTests(TestCase):
    def setUp(self):
        self.mod = make_user("mod_inv", role=Profile.ROLE_MODERATOR)
        self.g = GameGroup.objects.create(name="Запрошення", moderator=self.mod)

    def test_group_has_code_and_link_data(self):
        self.assertTrue(self.g.join_code)
        self.client.force_login(self.mod)
        r = self.client.get(f"/api/moderator/groups/{self.g.id}/")
        self.assertEqual(r.json()["join_code"], self.g.join_code)

    def test_join_by_code_lowercase(self):
        u = make_user("stranger")
        self.client.force_login(u)
        r = self.client.post("/api/groups/join/", {"code": self.g.join_code.lower()}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["joined"])
        m = Membership.objects.get(group=self.g, user=u)
        self.assertTrue(m.can_play)

    def test_join_invalid_code(self):
        u = make_user("stranger2")
        self.client.force_login(u)
        r = self.client.post("/api/groups/join/", {"code": "NOPE99"}, content_type="application/json")
        self.assertEqual(r.status_code, 404)

    def test_rotate_invalidates_old(self):
        old_code = self.g.join_code
        self.client.force_login(self.mod)
        r = self.client.post(f"/api/moderator/groups/{self.g.id}/invite/rotate/")
        self.assertEqual(r.status_code, 200)
        new_code = r.json()["join_code"]
        self.assertNotEqual(old_code, new_code)
        u = make_user("stranger3")
        self.client.force_login(u)
        self.assertEqual(self.client.post("/api/groups/join/", {"code": old_code}, content_type="application/json").status_code, 404)
        self.assertEqual(self.client.post("/api/groups/join/", {"code": new_code}, content_type="application/json").status_code, 200)


class SelfPlayerTests(TestCase):
    def setUp(self):
        self.mod = make_user("mod_self", role=Profile.ROLE_MODERATOR)
        self.g = GameGroup.objects.create(name="Сам граю", moderator=self.mod)

    def test_moderator_can_add_self_as_player(self):
        self.client.force_login(self.mod)
        r = self.client.post(f"/api/moderator/groups/{self.g.id}/members/",
                             {"user_id": self.mod.id}, content_type="application/json")
        self.assertIn(r.status_code, (200, 201))
        m = Membership.objects.get(group=self.g, user=self.mod)
        self.assertTrue(m.can_play)
        self.assertEqual(self.client.get(f"/api/groups/{self.g.id}/status/").status_code, 200)
        self.assertTrue(any(g["id"] == self.g.id for g in self.client.get("/api/me/").json()["groups"]))

    def test_moderator_can_join_own_group_by_code(self):
        self.client.force_login(self.mod)
        r = self.client.post("/api/groups/join/", {"code": self.g.join_code}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["joined"])
        self.assertTrue(Membership.objects.filter(group=self.g, user=self.mod, can_play=True).exists())


class ResourceAdminTests(TestCase):
    """Модератор може додавати й забирати ресурси гравцям у своїй групі."""

    def setUp(self):
        self.mod = make_user("mod_res", role=Profile.ROLE_MODERATOR)
        self.other_mod = make_user("mod_res_other", role=Profile.ROLE_MODERATOR)
        self.owner = make_user("owner_res", role=Profile.ROLE_OWNER)
        self.player = make_user("pl_res")
        self.g = GameGroup.objects.create(name="Ресурси", moderator=self.mod)
        self.mem = Membership.objects.create(group=self.g, user=self.player)
        self.url = f"/api/moderator/groups/{self.g.id}/members/{self.player.id}/resources/"

    def test_gives_and_takes(self):
        self.client.force_login(self.mod)
        r = self.client.post(self.url, {"resource": "wood", "delta": 100}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        st = self.mem.state
        st.refresh_from_db()
        self.assertEqual(st.wood, 100)
        r = self.client.post(self.url, {"resource": "wood", "delta": -40}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        st.refresh_from_db()
        self.assertEqual(st.wood, 60)
        self.assertIn("Модератор забрав 40 дерево", st.log)

    def test_all_resources_supported(self):
        self.client.force_login(self.mod)
        for res, delta in (("iron", 5), ("gold", 3)):
            r = self.client.post(self.url, {"resource": res, "delta": delta}, content_type="application/json")
            self.assertEqual(r.status_code, 200)
        st = self.mem.state
        st.refresh_from_db()
        self.assertEqual((st.iron, st.gold), (5, 3))

    def test_take_clamped_to_zero_and_error_when_empty(self):
        self.client.force_login(self.mod)
        st = engine.get_state(self.mem)
        st.wood = 3
        st.save()
        r = self.client.post(self.url, {"resource": "wood", "delta": -10}, content_type="application/json")
        self.assertEqual(r.status_code, 200)
        st.refresh_from_db()
        self.assertEqual(st.wood, 0)
        r = self.client.post(self.url, {"resource": "wood", "delta": -1}, content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_bad_resource_and_zero_delta(self):
        self.client.force_login(self.mod)
        self.assertEqual(self.client.post(self.url, {"resource": "food", "delta": 1}, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(self.url, {"resource": "wood", "delta": 0}, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(self.url, {"resource": "wood", "delta": "abc"}, content_type="application/json").status_code, 400)

    def test_only_group_moderator_or_owner(self):
        self.client.force_login(self.player)
        self.assertEqual(self.client.post(self.url, {"resource": "wood", "delta": 1}, content_type="application/json").status_code, 403)
        self.client.force_login(self.other_mod)
        self.assertEqual(self.client.post(self.url, {"resource": "wood", "delta": 1}, content_type="application/json").status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.url, {"resource": "wood", "delta": 1}, content_type="application/json").status_code, 200)


class BattleLuckTests(TestCase):
    """Крити, ухилення, блок щита, діапазони шкоди, еліксир, спалах."""

    def setUp(self):
        self.mod = make_user("mod_luck", role=Profile.ROLE_MODERATOR)
        self.player = make_user("pl_luck")
        self.g = GameGroup.objects.create(name="Удача", moderator=self.mod)
        self.mem = Membership.objects.create(group=self.g, user=self.player)
        self.st = engine.get_state(self.mem)

    def tune(self, **kw):
        s = default_settings()
        s["battle"].update({"dodge_chance": 0, "shield_block_chance": 0, "magic_shield_block_chance": 0,
                            "dragon_crit_chance": 0, "crit_chance": 0, "magic_sword_crit_chance": 0,
                            "no_shield_min": 0, "no_shield_max": 0})
        s["battle"].update(kw)
        self.g.settings = engine.sanitize_settings(s)
        self.g.save()
        self.st.refresh_from_db()
        return self.g.settings

    def test_sword_crit_doubles_damage(self):
        self.tune(sword_min=8, sword_max=8, crit_chance=100, crit_multiplier=2)
        self.st.sword = 1
        self.st.dragon_life = 100
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.assertEqual(self.st.dragon_life, 84)
        self.assertIn("КРИТ", self.st.log)

    def test_sword_damage_within_range(self):
        self.tune(sword_min=8, sword_max=12)
        self.st.sword = 1
        self.st.save()
        for _ in range(40):
            self.st.dragon_life = 100
            self.st.sword = 1
            self.st.sword_clicks = 0
            self.st.log = ""
            self.st.save()
            engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
            dmg = 100 - self.st.dragon_life if self.st.dragon_life > 0 else None
            if dmg is not None:
                self.assertTrue(8 <= dmg <= 12, dmg)

    def test_dodge_avoids_damage(self):
        self.tune(sword_min=5, sword_max=5, dodge_chance=100, no_shield_min=15, no_shield_max=15)
        self.st.sword = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.assertEqual(self.st.life, 100)
        self.assertIn("ухилився", self.st.log)

    def test_shield_block_and_damage(self):
        self.tune(sword_min=5, sword_max=5, shield_min=11, shield_max=11, shield_block_chance=100)
        self.st.sword = 1
        self.st.shield = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.assertEqual(self.st.life, 100)
        self.assertIn("щит витримав", self.st.log)

        self.tune(sword_min=5, sword_max=5, shield_min=11, shield_max=11, shield_block_chance=0)
        self.st.life = 100
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.assertEqual(self.st.life, 89)

    def test_dragon_crit_doubles_damage(self):
        self.tune(sword_min=5, sword_max=5, no_shield_min=10, no_shield_max=10, dragon_crit_chance=100,
                  crit_multiplier=2)
        self.st.sword = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.assertEqual(self.st.life, 80)
        self.assertIn("КРИТ", self.st.log)

    def test_elixir_heals_and_caps(self):
        self.tune(sword_min=5, sword_max=5)
        self.st.life = 70
        self.st.elixir = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "elixir", battle_mode=True)
        self.assertEqual(self.st.life, 100)   # 70 + 45 → 100 (стеля)
        self.assertEqual(self.st.elixir, 0)

        self.tune(sword_min=5, sword_max=5)
        self.st.life = 30
        self.st.elixir = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "elixir", battle_mode=True)
        self.assertEqual(self.st.life, 75)    # +45
        self.assertEqual(self.st.elixir, 0)

    def test_elixir_not_consumed_at_full_hp(self):
        self.tune(sword_min=5, sword_max=5)
        self.st.life = 100
        self.st.elixir = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "elixir", battle_mode=True)
        self.assertEqual(self.st.life, 100)
        self.assertEqual(self.st.elixir, 1)
        self.assertIn("вже повне", self.st.log)

    def test_flash_has_no_crit_but_recoil(self):
        self.tune(flash_min=35, flash_max=35, flash_self_damage=12, crit_chance=100, crit_multiplier=3)
        self.st.flash = 1
        self.st.dragon_life = 100
        self.st.save()
        engine.process_action(self.st, self.g.settings, "flash", battle_mode=True)
        self.assertEqual(self.st.dragon_life, 65)
        self.assertEqual(self.st.life, 88)
        self.assertNotIn("КРИТ", self.st.log)

    def test_magic_sword_crit(self):
        self.tune(magic_sword_min=12, magic_sword_max=12, magic_sword_crit_chance=100, crit_multiplier=2)
        self.st.magic = 1
        self.st.magic_sword = 1
        self.st.dragon_life = 100
        self.st.save()
        engine.process_action(self.st, self.g.settings, "magic_sword", battle_mode=True)
        self.assertEqual(self.st.dragon_life, 76)

    def test_default_economy_totals(self):
        s = default_settings()
        totals = {"wood": 0, "iron": 0, "gold": 0}
        for row in s["qr"]:
            totals[row["resource"]] += row["amount"]
        self.assertEqual(totals, {"wood": 6, "iron": 6, "gold": 6})
        self.assertEqual(len(s["qr"]), 18)          # по 6 кодів на ресурс, без бонусних
        prices = s["prices"]
        self.assertEqual(prices["castle"], {"wood": 4})
        self.assertEqual(prices["forge"], {"wood": 4, "iron": 3})
        self.assertEqual(prices["magic"], {"wood": 3, "iron": 3, "gold": 3})
        self.assertEqual(prices["flash"], {"wood": 2, "iron": 2, "gold": 2})

    def test_battle_conf_handles_old_settings(self):
        old = {"battle": {"player_hp": 100, "dragon_hp": 100, "sword_damage": 5, "elixir_heal": 100}}
        b = engine.battle_conf(old)
        self.assertEqual(b["sword_min"], 8)
        self.assertEqual(b["dodge_chance"], 8)


class AwardsTests(TestCase):
    def setUp(self):
        self.mod = make_user("mod_aw", role=Profile.ROLE_MODERATOR)
        self.p1 = make_user("aw_p1")
        self.p2 = make_user("aw_p2")
        self.p3 = make_user("aw_p3")
        self.g = GameGroup.objects.create(name="Нагороди", moderator=self.mod)
        self.m1 = Membership.objects.create(group=self.g, user=self.p1)
        self.m2 = Membership.objects.create(group=self.g, user=self.p2)
        self.m3 = Membership.objects.create(group=self.g, user=self.p3)
        self.s1 = engine.get_state(self.m1)
        self.s2 = engine.get_state(self.m2)
        self.s3 = engine.get_state(self.m3)

    def test_scan_creates_event_and_stats(self):
        engine.process_qr(self.g, self.m1, "wood_1")
        engine.process_qr(self.g, self.m1, "gold_2")
        engine.process_qr(self.g, self.m2, "gold_3")
        data = awards.compute_awards(self.g)
        p1 = next(p for p in data["players"] if p["user"]["id"] == self.p1.id)
        self.assertEqual(p1["stats"]["scans"], 2)
        self.assertEqual(p1["stats"]["gold"], 1)
        self.assertEqual(p1["stats"]["codes"], 2)
        self.assertEqual(data["group"]["codes_found"], 3)
        self.assertTrue(p1["award"] and p1["award"]["title"])

    def test_first_winner_and_rare_finder(self):
        # p1 перемагає дракона
        self.s1.sword = 1
        self.s1.dragon_life = 3
        self.s1.life = 100
        self.s1.save()
        engine.process_action(self.s1, self.g.settings, "sword", battle_mode=True)
        # p2 знаходить код пізніше (штучно відсуваємо час старту)
        engine.process_qr(self.g, self.m2, "gold_1")
        GameEvent.objects.create(group=self.g, user=self.p2, kind="scan", detail="gold_6", value=1)
        ev = GameEvent.objects.filter(group=self.g, detail="gold_6").first()
        GameEvent.objects.filter(pk=ev.pk).update(at=self.g.round_started_at + __import__("datetime").timedelta(minutes=12))
        data = awards.compute_awards(self.g)
        p1 = next(p for p in data["players"] if p["user"]["id"] == self.p1.id)
        p2 = next(p for p in data["players"] if p["user"]["id"] == self.p2.id)
        self.assertEqual(p1["award"]["title"], "Перший переможець")
        self.assertEqual(p2["award"]["title"], "Слідопит")
        self.assertIn("gold_6", p2["award"]["desc"])
        self.assertEqual(data["first_winner_id"], self.p1.id)

    def test_everyone_gets_unique_award(self):
        engine.process_qr(self.g, self.m1, "wood_1")
        engine.process_qr(self.g, self.m2, "iron_1")
        # p3 не робив нічого
        data = awards.compute_awards(self.g)
        titles = [p["award"]["title"] for p in data["players"]]
        self.assertEqual(len(titles), 3)
        self.assertTrue(all(titles))
        self.assertEqual(len(set(titles)), 3)  # нагороди унікальні

    def test_builder_award(self):
        s = self.s2
        s.wood = 100; s.iron = 100; s.gold = 100
        s.save()
        for b in ("castle", "forge", "magic"):
            engine.process_action(s, self.g.settings, b)
        data = awards.compute_awards(self.g)
        p2 = next(p for p in data["players"] if p["user"]["id"] == self.p2.id)
        self.assertEqual(p2["award"]["title"], "Будівельник")

    def test_awards_api_access(self):
        self.client.force_login(self.p1)
        r = self.client.get(f"/api/groups/{self.g.id}/awards/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("me", r.json())
        r2 = self.client.get(f"/api/moderator/groups/{self.g.id}/awards/")
        self.assertEqual(r2.status_code, 403)
        self.client.force_login(self.mod)
        r3 = self.client.get(f"/api/moderator/groups/{self.g.id}/awards/")
        self.assertEqual(r3.status_code, 200)

    def test_new_round_resets_awards_window(self):
        engine.process_qr(self.g, self.m1, "wood_1")
        self.client.force_login(self.mod)
        r = self.client.post(f"/api/moderator/groups/{self.g.id}/new-round/")
        self.assertEqual(r.status_code, 200)
        self.g.refresh_from_db()
        data = awards.compute_awards(self.g)
        self.assertEqual(data["group"]["codes_found"], 0)


class BossFightTests(TestCase):
    """Нові правила боса: поразка не скидає прогрес, еліксир — вільна дія, щит має свій ресурс."""

    def setUp(self):
        self.mod = make_user("mod_boss", role=Profile.ROLE_MODERATOR)
        self.player = make_user("pl_boss")
        self.g = GameGroup.objects.create(name="Бос", moderator=self.mod)
        self.mem = Membership.objects.create(group=self.g, user=self.player)
        self.st = engine.get_state(self.mem)

    def tune(self, **kw):
        s = default_settings()
        s["battle"].update({"dodge_chance": 0, "shield_block_chance": 0, "magic_shield_block_chance": 0,
                            "dragon_crit_chance": 0, "crit_chance": 0, "magic_sword_crit_chance": 0})
        s["battle"].update(kw)
        self.g.settings = engine.sanitize_settings(s)
        self.g.save()
        self.st.refresh_from_db()
        return self.g.settings

    def test_defaults_for_boss(self):
        b = default_settings()["battle"]
        self.assertEqual(b["dragon_hp"], 205)
        self.assertEqual(b["shield_uses"], 8)
        self.assertEqual(b["magic_shield_uses"], 10)
        self.assertEqual(b["elixir_heal"], 45)
        self.assertEqual((b["magic_shield_min"], b["magic_shield_max"]), (14, 19))
        self.assertEqual((b["no_shield_min"], b["no_shield_max"]), (20, 28))

    def test_defeat_keeps_progress_and_dragon_hp(self):
        self.tune(sword_min=5, sword_max=5, no_shield_min=50, no_shield_max=50)
        self.st.castle = 1; self.st.forge = 1; self.st.magic = 1
        self.st.wood = 7; self.st.sword = 1; self.st.life = 1; self.st.dragon_life = 150
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.st.refresh_from_db()
        self.assertEqual(self.st.life, 0)
        self.assertEqual(self.st.dragon_life, 145)      # дракон лишився пораненим
        self.assertEqual(self.st.castle, 1)              # будівлі не скинуто
        self.assertEqual(self.st.wood, 7)
        self.assertIn("Поразка", self.st.log)
        self.assertIn("ще живий", self.st.log)

    def test_zero_hp_needs_elixir(self):
        self.tune(sword_min=5, sword_max=5, no_shield_min=50, no_shield_max=50)
        self.st.life = 0; self.st.elixir = 1; self.st.sword = 1; self.st.dragon_life = 30
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.assertEqual(self.st.dragon_life, 30)        # не може атакувати без свідомості
        self.assertIn("без свідомості", self.st.log)
        engine.process_action(self.st, self.g.settings, "elixir", battle_mode=True)
        self.assertEqual(self.st.life, 45)
        self.assertEqual(self.st.elixir, 0)

    def test_elixir_is_free_action(self):
        self.tune(no_shield_min=50, no_shield_max=50)
        self.st.life = 50; self.st.elixir = 1
        self.st.save()
        engine.process_action(self.st, self.g.settings, "elixir", battle_mode=True)
        self.assertEqual(self.st.life, 95)               # +45 і дракон НЕ б'є у відповідь
        self.assertEqual(self.st.elixir, 0)

    def test_shield_has_own_durability(self):
        self.tune(sword_min=5, sword_max=5, shield_uses=3, shield_min=1, shield_max=1)
        self.st.sword = 1; self.st.shield = 1; self.st.dragon_life = 100; self.st.life = 100
        self.st.save()
        for _ in range(3):
            engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.st.refresh_from_db()
        self.assertEqual(self.st.shield, 0)
        self.assertIn("Щит зламався", self.st.log)
        self.assertEqual(self.st.sword, 1)               # меч ще цілий (3 удари з 10)

    def test_sword_break_does_not_break_shield(self):
        self.tune(sword_min=5, sword_max=5, sword_clicks_limit=1, shield_uses=8, shield_min=1, shield_max=1)
        self.st.sword = 1; self.st.shield = 1; self.st.dragon_life = 100; self.st.life = 100
        self.st.save()
        engine.process_action(self.st, self.g.settings, "sword", battle_mode=True)
        self.st.refresh_from_db()
        self.assertEqual(self.st.sword, 0)
        self.assertEqual(self.st.shield, 1)
        self.assertIn("Зламався предмет", self.st.log)


class OfflineBundleTests(TestCase):
    def test_player_cannot_download_offline_bundle(self):
        player = make_user("pl_off")
        self.client.force_login(player)
        r = self.client.get("/api/owner/offline-bundle/")
        self.assertEqual(r.status_code, 403)

    def test_build_offline_bundle_contains_app_vendor_launcher(self):
        import os
        import tarfile
        import tempfile
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "bundle.tar.gz")
            call_command("build_offline_bundle", out=out, stdout=open(os.devnull, "w"))
            names = tarfile.open(out).getnames()
        self.assertIn("park-offline/park_offline.py", names)
        self.assertIn("park-offline/README.txt", names)
        self.assertIn("park-offline/app/manage.py", names)
        self.assertTrue(any(n.startswith("park-offline/app/game/") for n in names))
        self.assertTrue(any(n.startswith("park-offline/vendor/django/") for n in names))
        self.assertTrue(any(n.startswith("park-offline/vendor/allauth/") for n in names))
        self.assertTrue(any("dist-info/METADATA" in n for n in names))
