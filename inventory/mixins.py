from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import User


class RoleRequiredMixin(LoginRequiredMixin):
    """
    Перевіряє автентифікацію та роль користувача.
    Неавторизованих перенаправляє на сторінку входу,
    а авторизованим користувачам без потрібної ролі повертає 403 Forbidden.
    """

    allowed_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        is_allowed = request.user.role in self.allowed_roles or (
            User.Role.ADMIN in self.allowed_roles and request.user.is_superuser
        )
        if not is_allowed:
            raise PermissionDenied('У вас немає прав доступу до цього розділу.')

        return super().dispatch(request, *args, **kwargs)


class AdminRequiredMixin(RoleRequiredMixin):
    """Доступ дозволено виключно Адміністратору (admin)."""

    allowed_roles = (User.Role.ADMIN,)


class StaffWriteRequiredMixin(RoleRequiredMixin):
    """Доступ на створення/редагування майна: Адміністратор та МВО (admin, mvo)."""

    allowed_roles = (User.Role.ADMIN, User.Role.MVO)


class AnyRoleRequiredMixin(RoleRequiredMixin):
    """Доступ на перегляд дозволено всім трьом ролям (admin, mvo, auditor)."""

    allowed_roles = (User.Role.ADMIN, User.Role.MVO, User.Role.AUDITOR)
