from django.db import models
from decimal import Decimal
from django.core.validators import MinValueValidator


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    category = models.ForeignKey(
        Category, on_delete=models.CASCADE, related_name='items')
    name = models.CharField(max_length=150)
    price = models.DecimalField(
        max_digits=8, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))])
    is_available = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Table(models.Model):
    number = models.PositiveIntegerField(unique=True)
    capacity = models.PositiveIntegerField(default=4)

    def __str__(self):
        return f"Table {self.number}"


class Order(models.Model):
    STATUS_CHOICES = [
        ('open', 'New'),
        ('served', 'Served'),
        ('billed', 'Billed'),
        ('paid', 'Billed & Cleared'),
        ('cancelled', 'Cancelled'),
    ]
    ACTIVE_STATUSES = ('open', 'served', 'billed')
    SOURCE_CHOICES = [
        ('counter', 'Counter'),
        ('website', 'Website'),
        ('delivery', 'Delivery'),
    ]
    table = models.ForeignKey(Table, on_delete=models.PROTECT)
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default='open')
    source = models.CharField(
        max_length=10, choices=SOURCE_CHOICES, default='counter')
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def order_number(self):
        return f"ORD-{self.id:05d}"

    def __str__(self):
        return f"{self.order_number} - {self.table}"

class OrderItem(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name='items')
    menu_item = models.ForeignKey(MenuItem, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=8, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.menu_item.name}"

class Bill(models.Model):
    PAYMENT_CHOICES = [
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('upi', 'UPI'),
    ]
    order = models.OneToOneField(
        Order, on_delete=models.PROTECT, related_name='bill')
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(
        max_length=10, choices=PAYMENT_CHOICES, default='cash')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Bill for Order {self.order_id} - {self.total}"