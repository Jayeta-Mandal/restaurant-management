from django.core.exceptions import PermissionDenied
from django.db.models import Sum, Count
from django.utils import timezone
from django.contrib import messages
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from restaurant.models import Category, Table, MenuItem, Order, OrderItem, Bill
from decimal import Decimal
from restaurant.billing import create_bill, TAX_RATE

def menu_view(request):
    categories = Category.objects.all()
    return render(request, 'restaurant/menu.html', {'categories': categories})



def table_list_view(request):
    tables = list(Table.objects.order_by('number'))
    for table in tables:
        table.open_order = table.order_set.exclude(status='paid').first()
    return render(request, 'restaurant/tables.html', {'tables': tables})



def new_order_view(request, table_id):
    table = get_object_or_404(Table, id=table_id)

    if table.order_set.exclude(status='paid').exists():
        messages.error(request, f'Table {table.number} already has an open order.')
        return redirect('table_list')

    items = (MenuItem.objects.filter(is_available=True)
             .select_related('category')
             .order_by('category__name', 'name'))

    if request.method == 'POST':
        lines = []
        for item in items:
            try:
                qty = int(request.POST.get(f'qty_{item.id}', '0'))
            except ValueError:
                qty = 0
            qty = max(0, min(qty, 50))
            if qty > 0:
                lines.append((item, qty))

        if not lines:
            messages.error(request, 'Select at least one item.')
        else:
            with transaction.atomic():
                order = Order.objects.create(table=table)
                for item, qty in lines:
                    OrderItem.objects.create(
                        order=order, menu_item=item,
                        quantity=qty, price=item.price)
            messages.success(
                request, f'Order #{order.id} created for Table {table.number}.')
            return redirect('table_list')

    return render(request, 'restaurant/new_order.html',
                  {'table': table, 'items': items})


def order_detail_view(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related('table'), id=order_id)

    if request.method == 'POST':
        try:
            create_bill(
                order,
                request.POST.get('discount_percent') or 0,
                request.POST.get('payment_method', 'cash'))
        except ValueError as e:
            messages.error(request, str(e))
        else:
            messages.success(request, 'Bill generated.')
        return redirect('order_detail', order_id=order.id)

    lines = list(order.items.select_related('menu_item'))
    for line in lines:
        line.line_total = line.price * line.quantity
    subtotal = sum((line.line_total for line in lines), Decimal('0.00'))

    return render(request, 'restaurant/order_detail.html', {
        'order': order,
        'lines': lines,
        'subtotal': subtotal,
        'bill': getattr(order, 'bill', None),
        'payment_choices': Bill.PAYMENT_CHOICES,
    })


def bill_print_view(request, order_id):
    bill = get_object_or_404(
        Bill.objects.select_related('order__table'), order_id=order_id)

    lines = list(bill.order.items.select_related('menu_item'))
    for line in lines:
        line.line_total = line.price * line.quantity

    return render(request, 'restaurant/bill_print.html', {
        'bill': bill,
        'lines': lines,
        'tax_percent': TAX_RATE * 100,
    })


def dashboard_view(request):
    if not request.user.is_staff:
        raise PermissionDenied

    today = timezone.localdate()
    todays_bills = Bill.objects.filter(created_at__date=today)

    summary = todays_bills.aggregate(
        revenue=Sum('total'), bill_count=Count('id'))
    all_time = Bill.objects.aggregate(revenue=Sum('total'))

    labels = dict(Bill.PAYMENT_CHOICES)
    payment_rows = [
        {
            'label': labels.get(row['payment_method'], row['payment_method']),
            'revenue': row['revenue'],
            'bill_count': row['bill_count'],
        }
        for row in (todays_bills.values('payment_method')
                    .annotate(revenue=Sum('total'), bill_count=Count('id'))
                    .order_by('-revenue'))
    ]

    top_items = (OrderItem.objects.filter(order__status__in=['billed', 'paid'])
                 .values('menu_item__name')
                 .annotate(qty=Sum('quantity'))
                 .order_by('-qty', 'menu_item__name')[:5])

    return render(request, 'restaurant/dashboard.html', {
        'today': today,
        'orders_today': Order.objects.filter(created_at__date=today).count(),
        'sales_today': summary['revenue'] or Decimal('0.00'),
        'total_orders': Order.objects.count(),
        'total_revenue': all_time['revenue'] or Decimal('0.00'),
        'open_orders': Order.objects.exclude(status='paid').count(),
        'payment_rows': payment_rows,
        'top_items': top_items,
    })


def clear_order_view(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    if request.method == 'POST':
        if order.status == 'billed':
            order.status = 'paid'
            order.save()
            messages.success(request, f'{order.order_number} cleared. Table is free.')
        else:
            messages.error(request, 'Only a billed order can be cleared.')
    return redirect('order_detail', order_id=order.id)