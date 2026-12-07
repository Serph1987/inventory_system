from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='asset_list', permanent=False), name='home'),
    # Автентифікація
    path('login/', views.UserLoginView.as_view(), name='login'),
    path('logout/', views.UserLogoutView.as_view(), name='logout'),
    path(
        'password-change/',
        views.UserPasswordChangeView.as_view(),
        name='password_change',
    ),
    # Реєстр, експорт, переміщення та картки матеріальних цінностей (Asset)
    path('assets/', views.AssetListView.as_view(), name='asset_list'),
    path('assets/export/', views.AssetExportView.as_view(), name='asset_export'),
    path('assets/create/', views.AssetCreateView.as_view(), name='asset_create'),
    path('assets/<int:pk>/', views.AssetDetailView.as_view(), name='asset_detail'),
    path('assets/<int:pk>/edit/', views.AssetUpdateView.as_view(), name='asset_update'),
    path(
        'assets/<int:pk>/transfer/',
        views.AssetTransferView.as_view(),
        name='asset_transfer',
    ),
    path(
        'assets/<int:pk>/write-off/',
        views.AssetWriteOffView.as_view(),
        name='asset_write_off',
    ),
    # Історія переміщень та інвентаризаційна відомість
    path('transfers/', views.TransferHistoryListView.as_view(), name='transfer_list'),
    path('reports/', views.InventoryReportView.as_view(), name='inventory_report'),
    path(
        'reports/export/',
        views.InventoryReportExportView.as_view(),
        name='inventory_report_export',
    ),
    # Довідник типів обладнання (AssetType — тільки admin)
    path('asset-types/', views.AssetTypeListView.as_view(), name='assettype_list'),
    path(
        'asset-types/create/',
        views.AssetTypeCreateView.as_view(),
        name='assettype_create',
    ),
    path(
        'asset-types/<int:pk>/edit/',
        views.AssetTypeUpdateView.as_view(),
        name='assettype_update',
    ),
    path(
        'asset-types/<int:pk>/delete/',
        views.AssetTypeDeleteView.as_view(),
        name='assettype_delete',
    ),
    # Довідник приміщень / кабінетів (Location — тільки admin)
    path('locations/', views.LocationListView.as_view(), name='location_list'),
    path('locations/create/', views.LocationCreateView.as_view(), name='location_create'),
    path(
        'locations/<int:pk>/edit/',
        views.LocationUpdateView.as_view(),
        name='location_update',
    ),
    path(
        'locations/<int:pk>/delete/',
        views.LocationDeleteView.as_view(),
        name='location_delete',
    ),
    # Керування користувачами (User — тільки admin)
    path('users/', views.UserListView.as_view(), name='user_list'),
    path('users/create/', views.UserCreateView.as_view(), name='user_create'),
    path('users/<int:pk>/edit/', views.UserUpdateView.as_view(), name='user_update'),
    path(
        'users/<int:pk>/toggle-active/',
        views.UserToggleActiveView.as_view(),
        name='user_toggle_active',
    ),
]
