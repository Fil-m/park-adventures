from django.urls import path
from . import views

urlpatterns = [
    path("", views.IndexView.as_view(), name="index"),
    path("api/auth/providers/", views.ProvidersView.as_view()),
    path("api/auth/register/", views.EmailRegisterView.as_view()),
    path("api/auth/login/", views.EmailLoginView.as_view()),
    path("api/me/", views.MeView.as_view()),
    path("api/users/", views.UsersSearchView.as_view()),

    path("api/owner/users/", views.OwnerUsersView.as_view()),
    path("api/owner/users/<int:user_id>/role/", views.OwnerSetRoleView.as_view()),
    path("api/owner/overview/", views.OwnerOverviewView.as_view()),
    path("api/owner/offline-bundle/", views.OwnerOfflineBundleView.as_view()),

    path("api/moderator/groups/", views.ModeratorGroupsView.as_view()),
    path("api/moderator/groups/<int:group_id>/", views.ModeratorGroupView.as_view()),
    path("api/moderator/groups/<int:group_id>/settings/", views.ModeratorGroupSettingsView.as_view()),
    path("api/moderator/groups/<int:group_id>/members/", views.ModeratorGroupMembersView.as_view()),
    path("api/moderator/groups/<int:group_id>/members/<int:user_id>/", views.ModeratorMemberView.as_view()),
    path("api/moderator/groups/<int:group_id>/members/<int:user_id>/resources/", views.ModeratorMemberResourcesView.as_view()),
    path("api/moderator/groups/<int:group_id>/reset/", views.ModeratorGroupResetView.as_view()),
    path("api/moderator/groups/<int:group_id>/new-round/", views.ModeratorNewRoundView.as_view()),
    path("api/moderator/groups/<int:group_id>/awards/", views.ModeratorAwardsView.as_view()),
    path("api/moderator/groups/<int:group_id>/invite/rotate/", views.ModeratorGroupInviteRotateView.as_view()),

    path("api/groups/join/", views.GroupJoinView.as_view()),

    path("api/groups/<int:group_id>/status/", views.GroupStatusView.as_view()),
    path("api/groups/<int:group_id>/action/", views.GroupActionView.as_view()),
    path("api/groups/<int:group_id>/qr/", views.GroupQrView.as_view()),
    path("api/groups/<int:group_id>/board/", views.GroupBoardView.as_view()),
    path("api/groups/<int:group_id>/awards/", views.GroupAwardsView.as_view()),
]
