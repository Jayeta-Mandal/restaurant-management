import csv
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.contrib.auth.models import User
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.decorators import login_required
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import ProtectedError
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from .forms import CategoryForm, MenuItemForm, TableForm, StaffCreateForm, StaffEditForm, ReportFilterForm, StyledPasswordChangeForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Sum, Count, F, ExpressionWrapper, DecimalField
from django.utils import timezone
from django.contrib import messages
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from restaurant.models import Category, Table, MenuItem, Order, OrderItem, Bill
from decimal import Decimal
from restaurant.billing import create_bill, TAX_RATE
from django.contrib.auth.views import PasswordChangeView

LINE_TOTAL = ExpressionWrapper(
    F('price') * F('quantity'),
    output_field=DecimalField(max_digits=12, decimal_places=2))


def attach_amounts(orders):
    for order in orders:
        if hasattr(order, 'bill'):
            order.amount = order.bill.total
        else:
            order.amount = sum(
                (i.price * i.quantity for i in order.items.all()),
                Decimal('0.00'))
    return orders

def menu_view(request):
    categories = Category.objects.all()
    return render(request, 'restaurant/menu.html', {'categories': categories})


@login_required
def table_list_view(request):
    tables = list(Table.objects.order_by('number'))
    for table in tables:
        table.open_order = table.order_set.filter(
            status__in=Order.ACTIVE_STATUSES).first()
    return render(request, 'restaurant/tables.html', {'tables': tables})


@login_required
def new_order_view(request, table_id):
    table = get_object_or_404(Table, id=table_id)

    if table.order_set.filter(status__in=Order.ACTIVE_STATUSES).exists():
        messages.error(request, f'Table {table.number} already has an open order.')
        return redirect('table_list')

    items = (MenuItem.objects.filter(is_available=True)
             .select_related('category')
             .order_by('category__name', 'name'))

    if request.method == 'POST':
        lines = read_quantities(request.POST, items)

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

@login_required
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
        'can_cancel': order.status in cancellable_statuses(request.user),
    })

@login_required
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

@login_required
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

    sold = OrderItem.objects.filter(order__status__in=['billed', 'paid'])
    total_sold = sold.aggregate(q=Sum('quantity'))['q'] or 0
    top_items = list(
        sold.values('menu_item__name')
        .annotate(qty=Sum('quantity'), value=Sum(LINE_TOTAL))
        .order_by('-qty', 'menu_item__name')[:5])
    for row in top_items:
        row['share'] = round(row['qty'] * 100 / total_sold, 1) if total_sold else 0
        row['avg_price'] = (row['value'] / row['qty']).quantize(Decimal('0.01'))

    latest_orders = attach_amounts(list(
        Order.objects.select_related('table', 'bill')
        .prefetch_related('items')
        .order_by('-created_at')[:8]))

    return render(request, 'restaurant/dashboard.html', {
        'today': today,
        'orders_today': Order.objects.filter(
            created_at__date=today).exclude(status='cancelled').count(),
        'sales_today': summary['revenue'] or Decimal('0.00'),
        'total_orders': Order.objects.exclude(status='cancelled').count(),        'total_revenue': all_time['revenue'] or Decimal('0.00'),
        'payment_rows': payment_rows,
        'top_items': top_items,
        'latest_orders': latest_orders,
    })

@login_required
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

@login_required
def order_list_view(request):
    orders = (Order.objects.select_related('table', 'bill')
              .prefetch_related('items').order_by('-created_at'))

    status_filter = request.GET.get('status', '')
    source_filter = request.GET.get('source', '')
    if status_filter in dict(Order.STATUS_CHOICES):
        orders = orders.filter(status=status_filter)
    if source_filter in dict(Order.SOURCE_CHOICES):
        orders = orders.filter(source=source_filter)

    page_obj = Paginator(orders, 15).get_page(request.GET.get('page'))
    rows = attach_amounts(list(page_obj.object_list))

    params = request.GET.copy()
    params.pop('page', None)

    return render(request, 'restaurant/orders.html', {
        'orders': rows,
        'page_obj': page_obj,
        'status_filter': status_filter,
        'source_filter': source_filter,
        'status_choices': Order.STATUS_CHOICES,
        'source_choices': Order.SOURCE_CHOICES,
        'querystring': params.urlencode(),
    })


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff


class FormPageMixin(StaffRequiredMixin, SuccessMessageMixin):
    template_name = 'restaurant/form.html'
    title = ''
    success_message = 'Saved.'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = self.title
        context['back_url'] = self.success_url
        return context


class SafeDeleteView(StaffRequiredMixin, DeleteView):
    template_name = 'restaurant/confirm_delete.html'
    blocked_message = 'This is used by existing orders and cannot be deleted.'

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, self.blocked_message)
            return redirect(self.success_url)
        messages.success(self.request, 'Deleted.')
        return response


class MenuManageView(StaffRequiredMixin, ListView):
    template_name = 'restaurant/manage_menu.html'
    context_object_name = 'categories'

    def get_queryset(self):
        return Category.objects.prefetch_related('items').order_by('name')


class CategoryCreateView(FormPageMixin, CreateView):
    model = Category
    form_class = CategoryForm
    title = 'Add category'
    success_url = reverse_lazy('manage_menu')


class CategoryUpdateView(FormPageMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    title = 'Rename category'
    success_url = reverse_lazy('manage_menu')


class CategoryDeleteView(SafeDeleteView):
    model = Category
    success_url = reverse_lazy('manage_menu')
    extra_context = {'warning': 'All dishes in this category will be deleted too.'}
    blocked_message = ('This category has dishes used in past orders. '
                       'Mark those dishes unavailable instead.')


class MenuItemCreateView(FormPageMixin, CreateView):
    model = MenuItem
    form_class = MenuItemForm
    title = 'Add dish'
    success_url = reverse_lazy('manage_menu')


class MenuItemUpdateView(FormPageMixin, UpdateView):
    model = MenuItem
    form_class = MenuItemForm
    title = 'Edit dish'
    success_url = reverse_lazy('manage_menu')


class MenuItemDeleteView(SafeDeleteView):
    model = MenuItem
    success_url = reverse_lazy('manage_menu')
    blocked_message = ('This dish is used in past orders, so it cannot be '
                       'deleted. Edit it and untick "Is available" instead.')


class TableManageView(StaffRequiredMixin, ListView):
    template_name = 'restaurant/manage_tables.html'
    context_object_name = 'tables'

    def get_queryset(self):
        return Table.objects.order_by('number')


class TableCreateView(FormPageMixin, CreateView):
    model = Table
    form_class = TableForm
    title = 'Add table'
    success_url = reverse_lazy('manage_tables')


class TableUpdateView(FormPageMixin, UpdateView):
    model = Table
    form_class = TableForm
    title = 'Edit table'
    success_url = reverse_lazy('manage_tables')


class TableDeleteView(SafeDeleteView):
    model = Table
    success_url = reverse_lazy('manage_tables')
    blocked_message = 'This table has past orders, so it cannot be deleted.'



class SuperuserRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_superuser


class StaffFormMixin(SuperuserRequiredMixin, SuccessMessageMixin):
    template_name = 'restaurant/form.html'
    success_url = reverse_lazy('manage_staff')
    title = ''
    success_message = 'Saved.'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = self.title
        context['back_url'] = self.success_url
        return context


class StaffListView(SuperuserRequiredMixin, ListView):
    template_name = 'restaurant/manage_staff.html'
    context_object_name = 'members'

    def get_queryset(self):
        return User.objects.order_by('-is_superuser', '-is_staff', 'username')


class StaffCreateView(StaffFormMixin, CreateView):
    model = User
    form_class = StaffCreateForm
    title = 'Add team member'
    success_message = 'Account created.'


class StaffUpdateView(StaffFormMixin, UpdateView):
    form_class = StaffEditForm
    title = 'Edit team member'
    queryset = User.objects.filter(is_superuser=False)


@login_required
def staff_toggle_view(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    member = get_object_or_404(User.objects.filter(is_superuser=False), pk=pk)
    if request.method == 'POST':
        member.is_active = not member.is_active
        member.save(update_fields=['is_active'])
        state = 'activated' if member.is_active else 'deactivated'
        messages.success(request, f'{member.username} {state}.')
    return redirect('manage_staff')


def staff_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return login_required(wrapper)


def _report_range(request):
    today = timezone.localdate()
    default = {'start': today - timedelta(days=6), 'end': today}
    form = ReportFilterForm(request.GET or default)
    if form.is_valid():
        start, end = form.cleaned_data['start'], form.cleaned_data['end']
    else:
        start, end = default['start'], default['end']
    bills = Bill.objects.filter(
        created_at__date__gte=start, created_at__date__lte=end)
    return form, start, end, bills


@staff_required
def sales_report_view(request):
    form, start, end, bills = _report_range(request)
    today = timezone.localdate()
    zero = Decimal('0.00')

    raw = bills.aggregate(
        n=Count('id'), sub=Sum('subtotal'), disc=Sum('discount'),
        tax_sum=Sum('tax'), rev=Sum('total'))
    totals = {
        'count': raw['n'],
        'subtotal': raw['sub'] or zero,
        'discount': raw['disc'] or zero,
        'tax': raw['tax_sum'] or zero,
        'total': raw['rev'] or zero,
    }
    totals['average'] = (
        (totals['total'] / totals['count']).quantize(Decimal('0.01'))
        if totals['count'] else zero)

    daily = (bills.annotate(day=TruncDate('created_at')).values('day')
             .annotate(bill_count=Count('id'), revenue=Sum('total'))
             .order_by('day'))

    labels = dict(Bill.PAYMENT_CHOICES)
    payment_rows = [
        {
            'label': labels.get(row['payment_method'], row['payment_method']),
            'bill_count': row['bill_count'],
            'revenue': row['revenue'],
        }
        for row in (bills.values('payment_method')
                    .annotate(bill_count=Count('id'), revenue=Sum('total'))
                    .order_by('-revenue'))
    ]

    top_items = list(
        OrderItem.objects.filter(order__bill__in=bills)
        .values('menu_item__name')
        .annotate(qty=Sum('quantity'), value=Sum(LINE_TOTAL))
        .order_by('-qty', 'menu_item__name')[:10])

    presets = [
        ('Today', urlencode({'start': today, 'end': today})),
        ('Last 7 days', urlencode(
            {'start': today - timedelta(days=6), 'end': today})),
        ('Last 30 days', urlencode(
            {'start': today - timedelta(days=29), 'end': today})),
        ('This month', urlencode(
            {'start': today.replace(day=1), 'end': today})),
    ]

    return render(request, 'restaurant/sales_report.html', {
        'form': form, 'start': start, 'end': end,
        'totals': totals, 'daily': daily,
        'payment_rows': payment_rows, 'top_items': top_items,
        'presets': presets,
        'export_query': urlencode({'start': start, 'end': end}),
    })


@staff_required
def sales_report_csv_view(request):
    form, start, end, bills = _report_range(request)
    if not form.is_valid():
        messages.error(request, 'Please fix the date range first.')
        return redirect('sales_report')

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = (
        f'attachment; filename="sales_{start}_to_{end}.csv"')
    writer = csv.writer(response)
    writer.writerow(['Bill ID', 'Order', 'Table', 'Date', 'Payment method',
                     'Subtotal', 'Discount', 'Tax', 'Total'])
    for bill in bills.select_related('order__table').order_by('created_at'):
        writer.writerow([
            bill.id, bill.order.order_number, bill.order.table.number,
            timezone.localtime(bill.created_at).strftime('%Y-%m-%d %H:%M'),
            bill.get_payment_method_display(),
            bill.subtotal, bill.discount, bill.tax, bill.total])
    return response


def cancellable_statuses(user):
    return ['open', 'served'] if user.is_staff else ['open']


@login_required
def mark_served_view(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    if request.method == 'POST':
        changed = Order.objects.filter(
            id=order.id, status='open').update(status='served')
        if changed:
            messages.success(request, f'{order.order_number} marked as served.')
        else:
            messages.error(request, 'Only a new order can be marked as served.')
    return redirect('order_detail', order_id=order.id)


@login_required
def cancel_order_view(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    if request.method == 'POST':
        changed = Order.objects.filter(
            id=order.id, status__in=cancellable_statuses(request.user)
        ).update(status='cancelled')
        if changed:
            messages.success(
                request, f'{order.order_number} cancelled. The table is free.')
        else:
            messages.error(request, 'You cannot cancel this order.')
    return redirect('order_detail', order_id=order.id)


def read_quantities(post, items):
    lines = []
    for item in items:
        try:
            qty = int(post.get(f'qty_{item.id}', '0'))
        except ValueError:
            qty = 0
        qty = max(0, min(qty, 50))
        if qty > 0:
            lines.append((item, qty))
    return lines


@login_required
def add_items_view(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related('table'), id=order_id)
    if order.status not in ('open', 'served'):
        messages.error(
            request, 'Items can only be added before the bill is generated.')
        return redirect('order_detail', order_id=order.id)

    items = (MenuItem.objects.filter(is_available=True)
             .select_related('category')
             .order_by('category__name', 'name'))

    if request.method == 'POST':
        lines = read_quantities(request.POST, items)
        if not lines:
            messages.error(request, 'Select at least one item.')
        else:
            with transaction.atomic():
                locked = Order.objects.select_for_update().get(pk=order.pk)
                if locked.status not in ('open', 'served'):
                    messages.error(
                        request, 'This order was just billed or cancelled.')
                    return redirect('order_detail', order_id=order.id)
                for item, qty in lines:
                    existing = locked.items.filter(
                        menu_item=item, price=item.price).first()
                    if existing:
                        OrderItem.objects.filter(pk=existing.pk).update(
                            quantity=F('quantity') + qty)
                    else:
                        OrderItem.objects.create(
                            order=locked, menu_item=item,
                            quantity=qty, price=item.price)
            messages.success(request, f'Items added to {order.order_number}.')
            return redirect('order_detail', order_id=order.id)

    return render(request, 'restaurant/add_items.html',
                  {'order': order, 'items': items})


class ChangePasswordView(SuccessMessageMixin, PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = 'restaurant/change_password.html'
    success_url = reverse_lazy('table_list')
    success_message = 'Your password was changed.'


@login_required
def token_board_view(request):
    today = timezone.localdate()
    orders = list(Order.objects.filter(token_date=today)
                  .exclude(status='cancelled')
                  .select_related('table').order_by('token'))
    return render(request, 'restaurant/token_board.html', {
        'today': today,
        'preparing': [o for o in orders if o.status == 'open'],
        'served': [o for o in orders if o.status == 'served'],
        'finished': sum(1 for o in orders if o.status in ('billed', 'paid')),
    })


def home_view(request):
    today = timezone.localdate()
    context = {'today': today}

    if request.user.is_authenticated:
        context['open_orders'] = Order.objects.filter(
            status__in=Order.ACTIVE_STATUSES).count()
        context['free_tables'] = Table.objects.exclude(
            order__status__in=Order.ACTIVE_STATUSES).count()
        context['preparing'] = Order.objects.filter(
            token_date=today, status='open').count()
        if request.user.is_staff:
            context['sales_today'] = (
                Bill.objects.filter(created_at__date=today)
                .aggregate(s=Sum('total'))['s'] or Decimal('0.00'))
    else:
        categories = list(Category.objects
                          .filter(items__is_available=True)
                          .distinct().order_by('name'))
        featured = []
        for category in categories:
            featured.extend(
                category.items.filter(is_available=True).order_by('name')[:2])
        context['categories'] = categories
        context['featured'] = featured[:6]

    return render(request, 'restaurant/home.html', context)