"""Застосувати нові збалансовані налаштування (економіка + бій) до всіх груп.

Використання:  python manage.py apply_balance [--dry-run]

Зберігає кулдаун групи, якщо він був змінений; решту налаштувань (ціни, QR-коди,
бойові параметри) виставляє за новими значеннями за замовчуванням.
"""
from django.core.management.base import BaseCommand

from game import engine
from game.models import GameGroup, default_settings


class Command(BaseCommand):
    help = "Застосувати збалансовані значення за замовчуванням (економіка і бій) до всіх груп"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Показати, що зміниться, без запису")

    def handle(self, *args, **options):
        for g in GameGroup.objects.all():
            old = g.settings or {}
            new = default_settings()
            if "cooldown_seconds" in old:
                new["cooldown_seconds"] = old["cooldown_seconds"]
            cleaned = engine.sanitize_settings(new)
            changed = cleaned != old
            if changed and not options["dry_run"]:
                g.settings = cleaned
                g.save(update_fields=["settings"])
            self.stdout.write(f"group {g.id} «{g.name}»: {'updated' if changed else 'no changes'}")
