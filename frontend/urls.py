from django.urls import path
from django.contrib.auth import views as auth_views
from .views import (
    menu_view, table_list_view, new_order_view,
    order_detail_view, bill_print_view, dashboard_view, clear_order_view, order_list_view,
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
]