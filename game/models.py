"""Моделі гри «Паркові пригоди»: профілі/ролі, групи модераторів, учасники, стан гравця, кулдауни."""
import secrets

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone
from django.db.models.signals import post_save
from django.dispatch import receiver

RESOURCES = ("wood", "iron", "gold")
BUILDINGS = ("castle", "forge", "magic")
ITEMS = ("shield", "magic_shield", "sword", "magic_sword", "elixir", "flash")
PAID_ACTIONS = BUILDINGS + ITEMS


def default_qr_map():
    """QR-мапа за замовчуванням: по 6 кодів на ресурс (wood_1..6, iron_1..6, gold_1..6), кожен дає +1.

    Ресурси не одноразові: після скану код на 60 с недоступний для всієї групи (ScanCooldown),
    тому діти бігають між кодами (3–7 м) і цикл руху = темп збору. Економіка в цінах розрахована
    на гру 30–45 хв (див. docs/balance-report.html).
    """
    items = []
    for res in ("wood", "iron", "gold"):
        for n in range(1, 7):
            items.append({"code": f"{res}_{n}", "resource": res, "amount": 1})
    return items


def default_settings():
    return {
        "cooldown_seconds": 60,
        "qr": default_qr_map(),
        "prices": {
            # будівлі — три етапи. Ціни розраховані з урахуванням ПОШУКУ кодів (діти не знають,
            # де вони лежать) і 3–6 кодів на ресурс: повний шлях одного гравця — ~30 сканів.
            # Деталі й симуляції: docs/balance-report.html
            "castle": {"wood": 4},
            "forge": {"wood": 4, "iron": 3},
            "magic": {"wood": 3, "iron": 3, "gold": 3},
            # бойові предмети
            "shield": {"wood": 2, "iron": 2},
            "magic_shield": {"wood": 1, "iron": 1, "gold": 1},
            "sword": {"wood": 3, "iron": 2},
            "magic_sword": {"wood": 1, "iron": 1, "gold": 1},
            "elixir": {"gold": 1},
            "flash": {"wood": 2, "iron": 2, "gold": 2},
        },
        "requirements": {
            "castle": [],
            "forge": ["castle"],
            "magic": ["forge"],
            "shield": ["forge"],
            "sword": ["forge"],
            "magic_shield": ["magic"],
            "magic_sword": ["magic"],
            "elixir": ["forge"],   # еліксир доступний уже після кузні — щоб було чим лікуватися й без магії
            "flash": ["magic"],
        },
        "battle": {
            "player_hp": 100,
            "dragon_hp": 205,
            # зброя: діапазон шкоди + шанс криту (у відсотках); крит множиться на crit_multiplier
            "sword_min": 8, "sword_max": 12, "crit_chance": 15,
            "magic_sword_min": 12, "magic_sword_max": 17, "magic_sword_crit_chance": 25,
            "flash_min": 30, "flash_max": 40, "flash_self_damage": 12,
            "elixir_heal": 45,
            # захист: скільки шкоди проходить, якщо щит не відбив удар
            "shield_min": 16, "shield_max": 23, "shield_block_chance": 15,
            "magic_shield_min": 14, "magic_shield_max": 19, "magic_shield_block_chance": 22,
            "no_shield_min": 20, "no_shield_max": 28,
            # ресурс щитів: скільки ударів дракона щит витримує, перш ніж зламається
            "shield_uses": 8, "magic_shield_uses": 10,
            # удача
            "crit_multiplier": 2,
            "dragon_crit_chance": 10,
            "dodge_chance": 8,
            # зношуваність мечів (після N ударів меч і щит ламаються)
            "sword_clicks_limit": 10,
        },
    }


class Profile(models.Model):
    ROLE_PLAYER = "player"
    ROLE_MODERATOR = "moderator"
    ROLE_OWNER = "owner"
    ROLE_CHOICES = [
        (ROLE_PLAYER, "Гравець"),
        (ROLE_MODERATOR, "Модератор"),
        (ROLE_OWNER, "Власник"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_PLAYER)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    @property
    def display_name(self):
        u = self.user
        full = (u.get_full_name() or "").strip()
        return full or u.first_name or u.username


JOIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_join_code(length=6):
    return "".join(secrets.choice(JOIN_ALPHABET) for _ in range(length))


class GameGroup(models.Model):
    """Група, яку зібрав модератор: свої налаштування гри, учасники, кулдауни."""

    name = models.CharField(max_length=120)
    moderator = models.ForeignKey(User, on_delete=models.CASCADE, related_name="moderated_groups")
    settings = models.JSONField(default=default_settings)
    join_code = models.CharField(max_length=16, unique=True, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    round_started_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.join_code:
            code = new_join_code()
            while GameGroup.objects.filter(join_code=code).exists():
                code = new_join_code()
            self.join_code = code
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.moderator.username})"


class Membership(models.Model):
    group = models.ForeignKey(GameGroup, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    can_play = models.BooleanField(default=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (("group", "user"),)
        ordering = ["added_at"]

    def __str__(self):
        return f"{self.user.username} @ {self.group.name}"


class PlayerState(models.Model):
    """Стан гравця в конкретній групі (у гравця може бути кілька груп)."""

    membership = models.OneToOneField(Membership, on_delete=models.CASCADE, related_name="state")
    wood = models.IntegerField(default=0)
    iron = models.IntegerField(default=0)
    gold = models.IntegerField(default=0)
    castle = models.IntegerField(default=0)
    forge = models.IntegerField(default=0)
    magic = models.IntegerField(default=0)
    life = models.IntegerField(default=100)
    dragon_life = models.IntegerField(default=100)
    score = models.IntegerField(default=0)
    shield = models.IntegerField(default=0)
    magic_shield = models.IntegerField(default=0)
    sword = models.IntegerField(default=0)
    magic_sword = models.IntegerField(default=0)
    elixir = models.IntegerField(default=0)
    flash = models.IntegerField(default=0)
    sword_clicks = models.IntegerField(default=0)
    shield_hits = models.IntegerField(default=0)
    log = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"State {self.membership}"


class ScanCooldown(models.Model):
    """Спільний для групи кулдаун: код не дає ресурс, поки не мине cooldown_seconds."""

    group = models.ForeignKey(GameGroup, on_delete=models.CASCADE, related_name="cooldowns")
    code = models.CharField(max_length=64)
    last_at = models.DateTimeField()

    class Meta:
        unique_together = (("group", "code"),)


@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    if created:
        owner_emails = {e.strip().lower() for e in getattr(settings, "OWNER_EMAILS", []) if e}
        role = Profile.ROLE_OWNER if (instance.email and instance.email.lower() in owner_emails) else Profile.ROLE_PLAYER
        Profile.objects.create(user=instance, role=role)


class GameEvent(models.Model):
    """Подія гри для статистики й нагород: скан коду, удар, крит, блок, перемога тощо."""

    KIND_SCAN = "scan"
    KIND_HIT = "hit"
    KIND_CRIT = "crit"
    KIND_DODGE = "dodge"
    KIND_BLOCK = "block"
    KIND_TAKEN = "taken"
    KIND_ELIXIR = "elixir"
    KIND_BUILD = "build"
    KIND_CRAFT = "craft"
    KIND_WIN = "win"
    KIND_LOSE = "lose"

    group = models.ForeignKey(GameGroup, on_delete=models.CASCADE, related_name="events")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="game_events")
    kind = models.CharField(max_length=16)
    detail = models.CharField(max_length=64, blank=True, default="")
    value = models.IntegerField(default=0)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]
        indexes = [models.Index(fields=["group", "at"])]
