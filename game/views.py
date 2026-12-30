"""API гри «Паркові пригоди»: роли/групи/налаштування/гра/QR."""
import secrets as _secrets

from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db.models import Q
from django.middleware.csrf import get_token
from django.views.generic import TemplateView
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import awards, engine
from .models import (
    GameGroup, Membership, Profile, RESOURCES, new_join_code,
)


# ------------------------------------------------------------------ helpers

def get_profile(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


def role_of(user):
    if not user.is_authenticated:
        return None
    return get_profile(user).role


def is_owner(user):
    return role_of(user) == Profile.ROLE_OWNER


def is_moderator(user):
    return role_of(user) in (Profile.ROLE_MODERATOR, Profile.ROLE_OWNER)


def display_name(user):
    full = (user.get_full_name() or "").strip()
    return full or user.first_name or user.username


def user_brief(user):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "name": display_name(user),
        "role": role_of(user),
    }


def state_dict(state, group):
    b = group.settings.get("battle", {})
    return {
        "id": state.id,
        "wood": state.wood, "iron": state.iron, "gold": state.gold,
        "castle": state.castle, "forge": state.forge, "magic": state.magic,
        "life": state.life, "dragon_life": state.dragon_life,
        "life_max": b.get("player_hp", 100),
        "dragon_max": b.get("dragon_hp", 100),
        "score": state.score,
        "shield": state.shield, "magic_shield": state.magic_shield,
        "sword": state.sword, "magic_sword": state.magic_sword,
        "elixir": state.elixir, "flash": state.flash,
        "sword_clicks": state.sword_clicks,
        "log": state.log,
        "prices": group.settings.get("prices", {}),
        "requirements": group.settings.get("requirements", {}),
        "updated_at": state.updated_at.isoformat() if state.updated_at else None,
    }


def group_detail(group):
    members = []
    for m in group.memberships.select_related("user", "user__profile", "state").all():
        st = engine.get_state(m)
        members.append({
            "user": user_brief(m.user),
            "can_play": m.can_play,
            "state": state_dict(st, group),
        })
    return {
        "id": group.id,
        "name": group.name,
        "moderator": user_brief(group.moderator),
        "created_at": group.created_at.isoformat(),
        "settings": group.settings,
        "join_code": group.join_code,
        "members": members,
    }


def server_error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def forbid(message="Немає доступу"):
    from rest_framework.exceptions import PermissionDenied
    raise PermissionDenied(message)


# ------------------------------------------------------------------ auth / me

class ProvidersView(APIView):
    """Які соцлоги налаштовані (є ключі) — щоб фронт знав, які кнопки активні."""

    permission_classes = [AllowAny]

    def get(self, request):
        from django.conf import settings
        providers = settings.SOCIALACCOUNT_PROVIDERS or {}
        out = {}
        for key, url in (("google", "/accounts/google/login/?process=login"),
                         ("facebook", "/accounts/facebook/login/?process=login"),
                         ("telegram", "/accounts/telegram/login/?process=login")):
            app = (providers.get(key) or {}).get("APP") or {}
            out[key] = {"configured": bool(app.get("client_id") and app.get("secret")), "url": url}
        return Response(out)


class EmailRegisterView(APIView):
    """Звичайна реєстрація: email + пароль."""

    permission_classes = [AllowAny]

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""
        if not email or not password:
            return server_error("Вкажи email і пароль")
        try:
            validate_email(email)
        except DjangoValidationError:
            return server_error("Некоректний email")
        if User.objects.filter(email__iexact=email).exists():
            return server_error("Цей email вже зареєстрований — спробуй увійти")
        base = email[:140]
        username = base
        while User.objects.filter(username=username).exists():
            username = base[:120] + "_" + _secrets.token_hex(3)
        user = User(username=username, email=email)
        try:
            validate_password(password, user=user)
        except DjangoValidationError as e:
            return server_error(" ".join(e.messages))
        user.set_password(password)
        user.save()
        auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return Response(user_brief(user), status=status.HTTP_201_CREATED)


class EmailLoginView(APIView):
    """Вхід по email + паролю."""

    permission_classes = [AllowAny]

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""
        user = (User.objects.filter(email__iexact=email).first()
                or User.objects.filter(username__iexact=email).first())
        if not user:
            return server_error("Невірний email або пароль")
        u = authenticate(request, username=user.username, password=password)
        if u is None:
            return server_error("Невірний email або пароль")
        auth_login(request, u)
        return Response(user_brief(u))


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        u = request.user
        groups = []
        for m in Membership.objects.filter(user=u).select_related("group", "group__moderator"):
            st = engine.get_state(m)
            groups.append({
                "id": m.group.id,
                "name": m.group.name,
                "moderator": display_name(m.group.moderator),
                "can_play": m.can_play,
                "state": state_dict(st, m.group),
            })
        from django.conf import settings as _settings
        return Response({**user_brief(u), "groups": groups, "offline": bool(getattr(_settings, "OFFLINE_MODE", False))})


class UsersSearchView(APIView):
    """Пошук користувачів для додавання в групи (модератор/власник)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_moderator(request.user):
            return server_error("Немає доступу", status.HTTP_403_FORBIDDEN)
        q = (request.GET.get("q") or "").strip()
        qs = User.objects.select_related("profile").order_by("username")
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) |
                           Q(first_name__icontains=q) | Q(last_name__icontains=q))
        return Response([user_brief(u) for u in qs[:30]])


# ------------------------------------------------------------------ owner

class OwnerAccess(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not is_owner(request.user):
            forbid("Тільки власник")


class OwnerOfflineBundleView(OwnerAccess):
    """Завантажити офлайн-комплект для телефона (tar.gz з застосунком, vendor і лаунчером).

    Комплект: гра + усі Python-пакети (чистий Python) + скрипт, який піднімає https-сервер
    на телефоні в Termux. Перевірка: якщо вихідні файли новіші за архів — перезбираємо.
    """

    def get(self, request):
        import io
        from pathlib import Path as _Path

        from django.conf import settings as _settings
        from django.core.management import call_command
        from django.http import FileResponse

        if getattr(_settings, "OFFLINE_MODE", False):
            return Response({"error": "Офлайн-режим: комплект уже на цьому телефоні"}, status=404)

        base = _Path(_settings.BASE_DIR)
        out = base / "dist" / "park-offline.tar.gz"
        sources = [base / "manage.py", base / "offline" / "park_offline.py",
                   base / "parkproject" / "settings.py"]
        for pat in ("game/*.py", "static/components/*.vue", "static/js/*.js", "static/css/*.css"):
            sources += list(base.glob(pat))
        newest = max((p.stat().st_mtime for p in sources if p.exists()), default=0)
        if (not out.exists()) or out.stat().st_mtime < newest:
            call_command("build_offline_bundle", stdout=io.StringIO())
        resp = FileResponse(open(out, "rb"), content_type="application/gzip", as_attachment=True,
                            filename="park-offline.tar.gz")
        resp["Content-Length"] = str(out.stat().st_size)
        return resp


class OwnerUsersView(OwnerAccess):
    def get(self, request):
        q = (request.GET.get("q") or "").strip()
        qs = User.objects.select_related("profile").order_by("-date_joined")
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) |
                           Q(first_name__icontains=q) | Q(last_name__icontains=q))
        out = []
        for u in qs[:100]:
            brief = user_brief(u)
            brief["groups"] = list(
                Membership.objects.filter(user=u).values_list("group__name", flat=True))
            brief["date_joined"] = u.date_joined.isoformat() if u.date_joined else None
            out.append(brief)
        return Response(out)


class OwnerSetRoleView(OwnerAccess):
    def post(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        role = request.data.get("role")
        if role not in (Profile.ROLE_MODERATOR, Profile.ROLE_PLAYER):
            return server_error("Роль має бути moderator або player")
        prof = get_profile(user)
        if prof.role == Profile.ROLE_OWNER:
            return server_error("Не можна змінити роль власника")
        prof.role = role
        prof.save(update_fields=["role"])
        return Response(user_brief(user))


class OwnerOverviewView(OwnerAccess):
    def get(self, request):
        groups = [group_detail(g) for g in
                  GameGroup.objects.select_related("moderator", "moderator__profile").all()]
        return Response({"groups": groups, "users_count": User.objects.count()})


# ------------------------------------------------------------------ moderator

class ModeratorAccess(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not is_moderator(request.user):
            forbid("Потрібна роль модератора")


def moderator_group_or_404(user, group_id):
    g = get_object_or_404(GameGroup.objects.select_related("moderator"), pk=group_id)
    if g.moderator_id != user.id and not is_owner(user):
        forbid("Це не ваша група")
    return g


class ModeratorGroupsView(ModeratorAccess):
    def get(self, request):
        qs = GameGroup.objects.filter(moderator=request.user).order_by("-created_at")
        return Response([{
            "id": g.id,
            "name": g.name,
            "members_count": g.memberships.count(),
            "created_at": g.created_at.isoformat(),
            "is_mine": True,
        } for g in qs])

    def post(self, request):
        name = (request.data.get("name") or "").strip()
        if not name:
            return server_error("Вкажи назву групи")
        g = GameGroup.objects.create(name=name[:120], moderator=request.user)
        return Response(group_detail(g), status=status.HTTP_201_CREATED)


class ModeratorGroupView(ModeratorAccess):
    def get(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        return Response(group_detail(g))

    def delete(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        if g.moderator_id != request.user.id:
            return server_error("Тільки модератор групи може її видалити", status.HTTP_403_FORBIDDEN)
        g.delete()
        return Response({"ok": True})


class ModeratorGroupSettingsView(ModeratorAccess):
    def put(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        try:
            g.settings = engine.sanitize_settings(request.data.get("settings", request.data))
        except engine.SettingsError as e:
            return server_error(str(e))
        g.save(update_fields=["settings"])
        return Response(group_detail(g))


class ModeratorGroupMembersView(ModeratorAccess):
    def post(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        user_id = request.data.get("user_id")
        email = (request.data.get("email") or "").strip()
        user = None
        if user_id:
            user = User.objects.filter(pk=user_id).first()
        elif email:
            user = (User.objects.filter(email__iexact=email).first() or
                    User.objects.filter(username__iexact=email).first())
        if not user:
            return server_error("Користувача не знайдено. Нехай він спершу зареєструється на сайті.",
                                status.HTTP_404_NOT_FOUND)
        m, created = Membership.objects.get_or_create(group=g, user=user, defaults={"can_play": True})
        if created:
            engine.get_state(m)
        if not created and not m.can_play:
            m.can_play = True
            m.save(update_fields=["can_play"])
        return Response(group_detail(g),
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ModeratorMemberView(ModeratorAccess):
    def patch(self, request, group_id, user_id):
        g = moderator_group_or_404(request.user, group_id)
        m = get_object_or_404(Membership, group=g, user_id=user_id)
        if "can_play" in request.data:
            m.can_play = bool(request.data.get("can_play"))
            m.save(update_fields=["can_play"])
        return Response(group_detail(g))

    def delete(self, request, group_id, user_id):
        g = moderator_group_or_404(request.user, group_id)
        Membership.objects.filter(group=g, user_id=user_id).delete()
        return Response({"ok": True})


class ModeratorMemberResourcesView(ModeratorAccess):
    """Модератор додає або забирає ресурси гравцю: resource + delta (може бути від'ємною)."""

    def post(self, request, group_id, user_id):
        g = moderator_group_or_404(request.user, group_id)
        m = get_object_or_404(Membership, group=g, user_id=user_id)
        st = engine.get_state(m)
        res = request.data.get("resource")
        if res not in RESOURCES:
            return server_error("Ресурс має бути wood / iron / gold")
        try:
            delta = int(request.data.get("delta", 0))
        except (TypeError, ValueError):
            return server_error("delta: потрібне ціле число")
        if delta == 0:
            return server_error("Вкажи, скільки додати або забрати")
        if abs(delta) > 1000000:
            return server_error("Забагато за один раз (макс. 1 000 000)")
        cur = getattr(st, res)
        new = max(0, min(999999, cur + delta))
        actual = new - cur
        if actual == 0:
            return server_error("У гравця вже 0 — немає що забирати")
        setattr(st, res, new)
        name = engine.RESOURCE_NAMES.get(res, res)
        if actual > 0:
            text = f"Модератор додав +{actual} {name}."
        else:
            text = f"Модератор забрав {abs(actual)} {name}."
        st.log = (st.log + " " + text).strip() if st.log else text
        st.save(update_fields=[res, "log", "updated_at"])
        return Response(group_detail(g))


class ModeratorGroupResetView(ModeratorAccess):
    def post(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        user_id = request.data.get("user_id")
        ms = g.memberships.select_related("state")
        if user_id:
            ms = ms.filter(user_id=user_id)
        for m in ms:
            st = engine.get_state(m)
            engine.reset_state(st, g.settings, "Нова гра!")
            st.save()
        if not user_id:
            g.cooldowns.all().delete()
            g.round_started_at = timezone.now()
            g.save(update_fields=["round_started_at"])
        return Response(group_detail(g))


class ModeratorNewRoundView(ModeratorAccess):
    """Новий раунд: скинути всі стани й кулдауни, HP з поточних налаштувань."""

    def post(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        for m in g.memberships.select_related("state"):
            st = engine.get_state(m)
            engine.reset_state(st, g.settings, "Нова гра!")
            st.save()
        g.cooldowns.all().delete()
        g.round_started_at = timezone.now()
        g.save(update_fields=["round_started_at"])
        return Response(group_detail(g))


class ModeratorAwardsView(ModeratorAccess):
    """Нагороди й статистика всіх гравців групи за поточний раунд."""

    def get(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        return Response(awards.compute_awards(g))


# ------------------------------------------------------------------ player

class GroupJoinView(APIView):
    """Приєднання до групи за кодом запрошення (з посилання або показаного коду)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        code = (request.data.get("code") or "").strip().upper()
        if not code:
            return server_error("Вкажи код запрошення")
        g = GameGroup.objects.filter(join_code__iexact=code).first()
        if not g:
            return server_error("Код не знайдено або він застарів", status.HTTP_404_NOT_FOUND)
        m, created = Membership.objects.get_or_create(group=g, user=request.user, defaults={"can_play": True})
        if created:
            engine.get_state(m)
        elif not m.can_play:
            m.can_play = True
            m.save(update_fields=["can_play"])
        return Response({
            "joined": True, "created": created,
            "group_id": g.id, "group_name": g.name,
            "moderator": display_name(g.moderator),
        })


class ModeratorGroupInviteRotateView(ModeratorAccess):
    """Оновити код запрошення (старе посилання перестане діяти)."""

    def post(self, request, group_id):
        g = moderator_group_or_404(request.user, group_id)
        code = new_join_code()
        while GameGroup.objects.filter(join_code=code).exists():
            code = new_join_code()
        g.join_code = code
        g.save(update_fields=["join_code"])
        return Response(group_detail(g))


class PlayerGroupAccess(APIView):
    permission_classes = [IsAuthenticated]

    def get_membership(self, request, group_id):
        m = Membership.objects.select_related("group", "group__moderator").filter(
            group_id=group_id, user=request.user).first()
        if not m:
            return None, server_error("Тебе немає в цій групі", status.HTTP_403_FORBIDDEN)
        if not m.can_play:
            return None, server_error("Модератор ще не дав доступ до гри", status.HTTP_403_FORBIDDEN)
        return m, None


class GroupStatusView(PlayerGroupAccess):
    def get(self, request, group_id):
        m, err = self.get_membership(request, group_id)
        if err:
            return err
        st = engine.get_state(m)
        out = state_dict(st, m.group)
        out.update({"group_id": m.group.id, "group_name": m.group.name,
                    "cooldown_seconds": m.group.settings.get("cooldown_seconds", 60)})
        return Response(out)


class GroupAwardsView(PlayerGroupAccess):
    """Нагороди й статистика за поточний раунд; поле me — для поточного гравця."""

    def get(self, request, group_id):
        m, err = self.get_membership(request, group_id)
        if err:
            return err
        data = awards.compute_awards(m.group)
        data["me"] = next((p for p in data["players"] if p["user"]["id"] == request.user.id), None)
        return Response(data)


class GroupActionView(PlayerGroupAccess):
    def post(self, request, group_id):
        m, err = self.get_membership(request, group_id)
        if err:
            return err
        st = engine.get_state(m)
        action = request.data.get("action")
        st = engine.process_action(st, m.group.settings, action, bool(request.data.get("battle_mode")))
        return Response(state_dict(st, m.group))


class GroupQrView(PlayerGroupAccess):
    def post(self, request, group_id):
        m, err = self.get_membership(request, group_id)
        if err:
            return err
        code = request.data.get("resource_input") or request.data.get("code")
        st, http_status = engine.process_qr(m.group, m, code)
        return Response(state_dict(st, m.group), status=http_status)


class GroupBoardView(PlayerGroupAccess):
    def get(self, request, group_id):
        m, err = self.get_membership(request, group_id)
        if err:
            return err
        rows = []
        for mm in m.group.memberships.select_related("user", "state").all():
            st = engine.get_state(mm)
            rows.append({
                "user_id": mm.user_id,
                "name": display_name(mm.user),
                "can_play": mm.can_play,
                "is_me": mm.user_id == request.user.id,
                "wood": st.wood, "iron": st.iron, "gold": st.gold,
                "castle": st.castle, "forge": st.forge, "magic": st.magic,
                "life": st.life, "dragon_life": st.dragon_life,
                "sword": st.sword, "magic_sword": st.magic_sword,
                "shield": st.shield, "magic_shield": st.magic_shield,
                "elixir": st.elixir, "flash": st.flash,
            })
        rows.sort(key=lambda r: (r["dragon_life"], -r["wood"]))
        return Response({"group_name": m.group.name, "players": rows})


class IndexView(TemplateView):
    """Головна SPA: видає csrftoken cookie для подальших POST-запитів."""

    template_name = "index.html"

    def get(self, request, *args, **kwargs):
        get_token(request)
        return super().get(request, *args, **kwargs)
