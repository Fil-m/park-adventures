from django.contrib import admin

from .models import GameGroup, Membership, PlayerState, Profile, ScanCooldown


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "user__first_name", "user__last_name")


@admin.register(GameGroup)
class GameGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "moderator", "created_at")
    search_fields = ("name", "moderator__username")
    raw_id_fields = ("moderator",)


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("group", "user", "can_play", "added_at")
    list_filter = ("can_play", "group")
    search_fields = ("user__username", "user__email", "group__name")


@admin.register(PlayerState)
class PlayerStateAdmin(admin.ModelAdmin):
    list_display = ("membership", "wood", "iron", "gold", "life", "dragon_life", "updated_at")


@admin.register(ScanCooldown)
class ScanCooldownAdmin(admin.ModelAdmin):
    list_display = ("group", "code", "last_at")
