from django.contrib import admin
from .models import Category, MenuItem, Table, Order, OrderItem

admin.site.register([Category, MenuItem, Table, Order, OrderItem])
