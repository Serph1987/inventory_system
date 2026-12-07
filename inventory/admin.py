from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Asset, AssetType, Location, TransferHistory, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('username', 'full_name', 'email', 'role', 'is_active', 'is_staff')
    list_filter = ('role', 'is_active', 'is_staff')
    search_fields = ('username', 'full_name', 'email')
    ordering = ('username',)

    fieldsets = BaseUserAdmin.fieldsets + (
        ('Додаткова інформація та роль', {'fields': ('full_name', 'role')}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Додаткова інформація та роль', {'fields': ('full_name', 'email', 'role')}),
    )


@admin.register(AssetType)
class AssetTypeAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('room', 'department', 'floor')
    list_filter = ('department', 'floor')
    search_fields = ('room', 'department')


class TransferHistoryInline(admin.TabularInline):
    model = TransferHistory
    extra = 0
    can_delete = False
    readonly_fields = ('from_location', 'to_location', 'moved_by', 'moved_at', 'note')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = (
        'inv_no',
        'name',
        'asset_type',
        'location',
        'owner',
        'status',
        'price',
        'commissioned_at',
    )
    list_filter = ('status', 'asset_type', 'location')
    search_fields = ('inv_no', 'serial_no', 'name')
    list_select_related = ('asset_type', 'location', 'owner')
    inlines = [TransferHistoryInline]


@admin.register(TransferHistory)
class TransferHistoryAdmin(admin.ModelAdmin):
    list_display = ('asset', 'from_location', 'to_location', 'moved_by', 'moved_at')
    list_filter = ('from_location', 'to_location', 'moved_at')
    search_fields = ('asset__inv_no', 'asset__name', 'note')
    list_select_related = ('asset', 'from_location', 'to_location', 'moved_by')
    readonly_fields = ('moved_at',)
