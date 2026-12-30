"""manage.py set_owner <email або username> — зробити користувача власником."""
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from game.models import Profile


class Command(BaseCommand):
    help = "Призначити користувача власником (role=owner)"

    def add_arguments(self, parser):
        parser.add_argument("who", help="email або username")

    def handle(self, *args, **opts):
        who = opts["who"].strip()
        user = (User.objects.filter(email__iexact=who).first()
                or User.objects.filter(username__iexact=who).first())
        if not user:
            raise CommandError(f"Користувача {who!r} не знайдено")
        prof, _ = Profile.objects.get_or_create(user=user)
        prof.role = Profile.ROLE_OWNER
        prof.save(update_fields=["role"])
        self.stdout.write(self.style.SUCCESS(f"{user.username} ({user.email}) тепер власник"))
