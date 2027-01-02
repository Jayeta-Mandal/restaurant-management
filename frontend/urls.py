from django.urls import path
from django.contrib.auth import views as auth_views
from .views import (
    menu_view, table_list_view, new_order_view,
    order_detail_view, bill_print_view, dashboard_view, clear_order_view, order_list_view, 
    MenuManageView, CategoryCreateView, CategoryUpdateView, CategoryDeleteView, MenuItemCreateView, 
    MenuItemUpdateView, MenuItemDeleteView, TableManageView, TableCreateView, TableUpdateView, TableDeleteView, 
    StaffListView, StaffCreateView, StaffUpdateView, staff_toggle_view, sales_report_view, sales_report_csv_view,
    mark_served_view, cancel_order_view, add_items_view, ChangePasswordView
)

urlpatterns = [
    path('menu/', menu_view, name='menu'),
    path('tables/', table_list_view, name='table_list'),
    path('tables/<int:table_id>/new-order/', new_order_view, name='new_order'),
    path('orders/<int:order_id>/', order_detail_view, name='order_detail'),
    path('orders/<int:order_id>/bill/', bill_print_view, name='bill_print'),
    path('orders/<int:order_id>/clear/', clear_order_view, name='clear_order'),
    path('orders/', order_list_view, name='order_list'),
    path('dashboard/', dashboard_view, name='dashboard'),
    path('login/', auth_views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('manage/menu/', MenuManageView.as_view(), name='manage_menu'),
    path('manage/menu/categories/add/', CategoryCreateView.as_view(), name='category_add'),
    path('manage/menu/categories/<int:pk>/edit/', CategoryUpdateView.as_view(), name='category_edit'),
    path('manage/menu/categories/<int:pk>/delete/', CategoryDeleteView.as_view(), name='category_delete'),
    path('manage/menu/items/add/', MenuItemCreateView.as_view(), name='item_add'),
    path('manage/menu/items/<int:pk>/edit/', MenuItemUpdateView.as_view(), name='item_edit'),
    path('manage/menu/items/<int:pk>/delete/', MenuItemDeleteView.as_view(), name='item_delete'),
    path('manage/tables/', TableManageView.as_view(), name='manage_tables'),
    path('manage/tables/add/', TableCreateView.as_view(), name='table_add'),
    path('manage/tables/<int:pk>/edit/', TableUpdateView.as_view(), name='table_edit'),
    path('manage/tables/<int:pk>/delete/', TableDeleteView.as_view(), name='table_delete'),
    path('manage/staff/', StaffListView.as_view(), name='manage_staff'),
    path('manage/staff/add/', StaffCreateView.as_view(), name='staff_add'),
    path('manage/staff/<int:pk>/edit/', StaffUpdateView.as_view(), name='staff_edit'),
    path('manage/staff/<int:pk>/toggle/', staff_toggle_view, name='staff_toggle'),
    path('reports/sales/', sales_report_view, name='sales_report'),
    path('reports/sales/export/', sales_report_csv_view, name='sales_report_csv'),
    path('orders/<int:order_id>/serve/', mark_served_view, name='mark_served'),
    path('orders/<int:order_id>/cancel/', cancel_order_view, name='cancel_order'),
    path('orders/<int:order_id>/add-items/', add_items_view, name='add_items'),
    path('account/password/', ChangePasswordView.as_view(), name='change_password'),
]