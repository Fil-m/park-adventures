from django.contrib.auth.models import User
from django.test import TestCase

from . import engine
from .models import GameGroup, Membership, Profile, ScanCooldown, default_settings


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

    def test_short_code_amount_configurable(self):
        # за замовчуванням w = +100; змінюємо на 7 — і працює 7
        st, code = engine.process_qr(self.group, self.mem, "w")
        self.assertEqual(code, 200)
        self.assertEqual(st.wood, 100)
        s = default_settings()
        s["qr"] = [r for r in s["qr"] if r["code"] != "w"] + [{"code": "w", "resource": "wood", "amount": 7}]
        self.group.settings = engine.sanitize_settings(s)
        self.group.save()
        ScanCooldown.objects.all().delete()
        st, code = engine.process_qr(self.group, self.mem, "w")
        self.assertEqual(code, 200)
        self.assertEqual(st.wood, 107)

    def test_build_and_costs(self):
        self.state.wood = 2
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
        self.assertEqual(self.state.dragon_life, 100)  # раунд виграно і скинуто
        self.assertIn("Перемога", self.state.log)

    def test_custom_battle_settings(self):
        s = default_settings()
        s["battle"]["sword_damage"] = 50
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
