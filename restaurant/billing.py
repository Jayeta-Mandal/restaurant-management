from decimal import Decimal, InvalidOperation
from django.db import transaction
from .models import Bill

TAX_RATE = Decimal('0.05')


def create_bill(order, discount_percent=0, payment_method='cash'):
    if hasattr(order, 'bill'):
        raise ValueError('Bill already generated')
    if order.status not in ('open', 'served'):
        raise ValueError('Only a new or served order can be billed')
    if not order.items.exists():
        raise ValueError('Order has no items')

    try:
        discount_percent = Decimal(str(discount_percent))
        valid = 0 <= discount_percent <= 100
    except InvalidOperation:
        raise ValueError('Invalid discount')
    if not valid:
        raise ValueError('Discount must be between 0 and 100')

    if payment_method not in dict(Bill.PAYMENT_CHOICES):
        raise ValueError('Invalid payment method')

    subtotal = sum(
        (i.price * i.quantity for i in order.items.all()), Decimal('0.00'))
    discount = (subtotal * discount_percent / 100).quantize(Decimal('0.01'))
    tax = ((subtotal - discount) * TAX_RATE).quantize(Decimal('0.01'))
    total = subtotal - discount + tax

    with transaction.atomic():
        bill = Bill.objects.create(
            order=order, subtotal=subtotal, discount=discount,
            tax=tax, total=total, payment_method=payment_method)
        order.status = 'billed'
        order.save()
    return bill