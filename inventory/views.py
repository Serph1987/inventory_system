from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from .forms import (
    AssetForm,
    AssetTypeForm,
    LocationForm,
    UserCreateForm,
    UserLoginForm,
    UserPasswordChangeForm,
    UserUpdateForm,
)
from .mixins import (
    AdminRequiredMixin,
    AnyRoleRequiredMixin,
    StaffWriteRequiredMixin,
)
from .models import Asset, AssetType, Location, User


# ============================================================================
# Автентифікація
# ============================================================================


class UserLoginView(LoginView):
    template_name = 'inventory/login.html'
    authentication_form = UserLoginForm
    redirect_authenticated_user = True


class UserLogoutView(LogoutView):
    next_page = reverse_lazy('login')


class UserPasswordChangeView(AnyRoleRequiredMixin, PasswordChangeView):
    template_name = 'inventory/password_change.html'
    form_class = UserPasswordChangeForm
    success_url = reverse_lazy('asset_list')

    def form_valid(self, form):
        messages.success(self.request, 'Ваш пароль успішно змінено.')
        return super().form_valid(form)


# ============================================================================
# Керування користувачами (тільки Адміністратор)
# ============================================================================


class UserListView(AdminRequiredMixin, ListView):
    model = User
    template_name = 'inventory/user_list.html'
    context_object_name = 'users'

    def get_queryset(self):
        return User.objects.annotate(assets_count=Count('assets')).order_by(
            'username'
        )


class UserCreateView(AdminRequiredMixin, CreateView):
    model = User
    form_class = UserCreateForm
    template_name = 'inventory/user_form.html'
    success_url = reverse_lazy('user_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Обліковий запис «{self.object.username}» успішно створено.',
        )
        return response


class UserUpdateView(AdminRequiredMixin, UpdateView):
    model = User
    form_class = UserUpdateForm
    template_name = 'inventory/user_form.html'
    success_url = reverse_lazy('user_list')

    def form_valid(self, form):
        target_user = form.instance
        if target_user.pk == self.request.user.pk:
            if not target_user.is_active:
                form.add_error(
                    'is_active',
                    'Ви не можете деактивувати власний обліковий запис.',
                )
                return self.form_invalid(form)
            if target_user.role != User.Role.ADMIN and not target_user.is_superuser:
                form.add_error(
                    'role',
                    'Ви не можете зняти роль Адміністратора з власного облікового запису.',
                )
                return self.form_invalid(form)

        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Дані користувача «{self.object.username}» успішно оновлено.',
        )
        return response


class UserToggleActiveView(AdminRequiredMixin, View):
    """Швидке блокування або розблокування облікового запису адміністратором."""

    def post(self, request, pk):
        target_user = get_object_or_404(User, pk=pk)
        if target_user.pk == request.user.pk:
            messages.error(
                request, 'Ви не можете заблокувати власний обліковий запис.'
            )
            return redirect('user_list')

        target_user.is_active = not target_user.is_active
        target_user.save(update_fields=['is_active'])
        state_label = 'розблоковано' if target_user.is_active else 'заблоковано'
        messages.success(
            request,
            f'Обліковий запис «{target_user.username}» {state_label}.',
        )
        return redirect('user_list')


# ============================================================================
# CRUD довідника типів обладнання AssetType (тільки Адміністратор)
# ============================================================================


class AssetTypeListView(AdminRequiredMixin, ListView):
    model = AssetType
    template_name = 'inventory/assettype_list.html'
    context_object_name = 'asset_types'

    def get_queryset(self):
        return AssetType.objects.annotate(assets_count=Count('assets')).order_by(
            'name'
        )


class AssetTypeCreateView(AdminRequiredMixin, CreateView):
    model = AssetType
    form_class = AssetTypeForm
    template_name = 'inventory/assettype_form.html'
    success_url = reverse_lazy('assettype_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Тип обладнання «{self.object.name}» успішно додано.',
        )
        return response


class AssetTypeUpdateView(AdminRequiredMixin, UpdateView):
    model = AssetType
    form_class = AssetTypeForm
    template_name = 'inventory/assettype_form.html'
    success_url = reverse_lazy('assettype_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Тип обладнання «{self.object.name}» успішно оновлено.',
        )
        return response


class AssetTypeDeleteView(AdminRequiredMixin, DeleteView):
    model = AssetType
    template_name = 'inventory/confirm_delete.html'
    success_url = reverse_lazy('assettype_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['entity_label'] = 'тип обладнання'
        context['cancel_url'] = reverse_lazy('assettype_list')
        context['linked_count'] = self.object.assets.count()
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        name = str(self.object)
        try:
            self.object.delete()
            messages.success(request, f'Тип обладнання «{name}» видалено.')
        except ProtectedError:
            messages.error(
                request,
                f'Неможливо видалити тип обладнання «{name}», оскільки за ним закріплені матеріальні цінності. '
                'Спочатку перепризначте тип для цих об’єктів.',
            )
        return redirect(self.success_url)


# ============================================================================
# CRUD довідника приміщень Location (тільки Адміністратор)
# ============================================================================


class LocationListView(AdminRequiredMixin, ListView):
    model = Location
    template_name = 'inventory/location_list.html'
    context_object_name = 'locations'

    def get_queryset(self):
        return Location.objects.annotate(assets_count=Count('assets')).order_by(
            'department', 'room'
        )


class LocationCreateView(AdminRequiredMixin, CreateView):
    model = Location
    form_class = LocationForm
    template_name = 'inventory/location_form.html'
    success_url = reverse_lazy('location_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Приміщення «{self.object}» успішно додано.',
        )
        return response


class LocationUpdateView(AdminRequiredMixin, UpdateView):
    model = Location
    form_class = LocationForm
    template_name = 'inventory/location_form.html'
    success_url = reverse_lazy('location_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Приміщення «{self.object}» успішно оновлено.',
        )
        return response


class LocationDeleteView(AdminRequiredMixin, DeleteView):
    model = Location
    template_name = 'inventory/confirm_delete.html'
    success_url = reverse_lazy('location_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['entity_label'] = 'приміщення'
        context['cancel_url'] = reverse_lazy('location_list')
        context['linked_count'] = (
            self.object.assets.count()
            + self.object.transfers_out.count()
            + self.object.transfers_in.count()
        )
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        name = str(self.object)
        try:
            self.object.delete()
            messages.success(request, f'Приміщення «{name}» видалено.')
        except ProtectedError:
            messages.error(
                request,
                f'Неможливо видалити приміщення «{name}», оскільки за ним закріплені матеріальні цінності '
                'або записи історії переміщень.',
            )
        return redirect(self.success_url)


# ============================================================================
# Реєстр та CRUD карток матеріальних цінностей Asset
# ============================================================================


class AssetListView(AnyRoleRequiredMixin, ListView):
    model = Asset
    template_name = 'inventory/asset_list.html'
    context_object_name = 'assets'
    paginate_by = 50

    def get_queryset(self):
        return Asset.objects.select_related(
            'asset_type', 'location', 'owner'
        ).order_by('inv_no')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_assets = Asset.objects.all()
        context['stats'] = {
            'total': all_assets.count(),
            'in_use': all_assets.filter(status=Asset.Status.IN_USE).count(),
            'in_repair': all_assets.filter(status=Asset.Status.IN_REPAIR).count(),
            'written_off': all_assets.filter(
                status=Asset.Status.WRITTEN_OFF
            ).count(),
        }
        return context


class AssetDetailView(AnyRoleRequiredMixin, DetailView):
    model = Asset
    template_name = 'inventory/asset_detail.html'
    context_object_name = 'asset'

    def get_queryset(self):
        return Asset.objects.select_related('asset_type', 'location', 'owner')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['transfers'] = self.object.transfers.select_related(
            'from_location', 'to_location', 'moved_by'
        ).order_by('-moved_at', '-id')
        return context


class AssetCreateView(StaffWriteRequiredMixin, CreateView):
    model = Asset
    form_class = AssetForm
    template_name = 'inventory/asset_form.html'
    success_url = reverse_lazy('asset_list')

    def get_initial(self):
        initial = super().get_initial()
        if self.request.user.is_authenticated:
            initial['owner'] = self.request.user.pk
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Матеріальну цінність «{self.object}» успішно додано до реєстру.',
        )
        return response


class AssetUpdateView(StaffWriteRequiredMixin, UpdateView):
    model = Asset
    form_class = AssetForm
    template_name = 'inventory/asset_form.html'

    def get_success_url(self):
        return reverse_lazy('asset_detail', kwargs={'pk': self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f'Картку «{self.object}» успішно оновлено.',
        )
        return response


class AssetWriteOffView(StaffWriteRequiredMixin, View):
    """Списання (архівування) матеріальної цінності без видалення з БД (TC-10)."""

    template_name = 'inventory/asset_write_off.html'

    def get(self, request, pk):
        asset = get_object_or_404(
            Asset.objects.select_related('asset_type', 'location', 'owner'),
            pk=pk,
        )
        return render(request, self.template_name, {'asset': asset})

    def post(self, request, pk):
        asset = get_object_or_404(Asset, pk=pk)
        if asset.status == Asset.Status.WRITTEN_OFF:
            messages.warning(
                request,
                f'Об’єкт «{asset}» вже має статус «Списано».',
            )
            return redirect('asset_detail', pk=asset.pk)

        reason = request.POST.get('reason', '').strip()
        asset.status = Asset.Status.WRITTEN_OFF
        if reason:
            stamp = timezone.localdate().strftime('%d.%m.%Y')
            note_entry = f'[Списано {stamp}]: {reason}'
            asset.note = f'{asset.note}\n{note_entry}'.strip()
        asset.save(update_fields=['status', 'note'])

        messages.success(
            request,
            f'Матеріальну цінність «{asset}» переведено у статус «Списано». Запис та історію збережено.',
        )
        return redirect('asset_detail', pk=asset.pk)
