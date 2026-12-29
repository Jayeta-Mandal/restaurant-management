from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    CategoryViewSet, MenuItemViewSet, TableViewSet, OrderViewSet, BillViewSet,
)


router = DefaultRouter()
router.register('categories', CategoryViewSet)
router.register('menu-items', MenuItemViewSet)
router.register('tables', TableViewSet)
router.register('orders', OrderViewSet)
router.register('bills', BillViewSet)
urlpatterns = [
    path('', include(router.urls)),
]
