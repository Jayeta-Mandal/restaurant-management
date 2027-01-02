from django.utils import timezone
from .billing import create_bill
from django.test import TestCase
from decimal import Decimal
from django.contrib.auth.models import User
from rest_framework.test import APITestCase
from rest_framework import status
from .models import Category, MenuItem, Table, Order, OrderItem, Bill
from django.core.management import call_command
from datetime import timedelta
from django.db import IntegrityError, transaction

class RestaurantAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('waiter', password='pass123')
        self.client.force_authenticate(user=self.user)

        category = Category.objects.create(name='Starters')
        self.item = MenuItem.objects.create(
            category=category, name='Soup', price=Decimal('100.00'))
        self.table = Table.objects.create(number=1)
        self.order = Order.objects.create(table=self.table)
        OrderItem.objects.create(
            order=self.order, menu_item=self.item,
            quantity=2, price=self.item.price)

    def test_bill_is_calculated_correctly(self):
        url = f'/api/orders/{self.order.id}/generate-bill/'
        response = self.client.post(
            url, {'discount_percent': 10, 'payment_method': 'cash'})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['subtotal'], '200.00')
        self.assertEqual(response.data['discount'], '20.00')
        self.assertEqual(response.data['tax'], '9.00')
        self.assertEqual(response.data['total'], '189.00')
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'billed')

    def test_cannot_bill_twice(self):
        url = f'/api/orders/{self.order.id}/generate-bill/'
        self.client.post(url, {'discount_percent': 0})
        response = self.client.post(url, {'discount_percent': 0})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_order_price_comes_from_menu_not_client(self):
        response = self.client.post('/api/orders/', {
            'table': self.table.id,
            'items': [{'menu_item': self.item.id, 'quantity': 1,
                       'price': '1.00'}],
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['items'][0]['price'], '100.00')

    def test_waiter_cannot_create_menu_item(self):
        response = self.client.post('/api/menu-items/', {
            'category': self.item.category_id,
            'name': 'Pizza', 'price': '300.00'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_user_is_rejected(self):
        self.client.force_authenticate(user=None)
        response = self.client.get('/api/orders/')
        self.assertIn(response.status_code, (401, 403))

    def test_billed_order_can_be_cleared(self):
        self.client.post(
            f'/api/orders/{self.order.id}/generate-bill/',
            {'discount_percent': 0})
        self.client.login(username='waiter', password='pass123')
        response = self.client.post(f'/orders/{self.order.id}/clear/')
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')


class PageAccessTests(TestCase):
    def setUp(self):
        self.waiter = User.objects.create_user('waiter2', password='pass123')
        self.manager = User.objects.create_user(
            'manager', password='pass123', is_staff=True)

    def test_dashboard_blocked_for_waiter(self):
        self.client.login(username='waiter2', password='pass123')
        self.assertEqual(self.client.get('/dashboard/').status_code, 403)

    def test_dashboard_loads_for_manager(self):
        self.client.login(username='manager', password='pass123')
        self.assertEqual(self.client.get('/dashboard/').status_code, 200)

    def test_orders_page_requires_login(self):
        response = self.client.get('/orders/')
        self.assertEqual(response.status_code, 302)


class ManageTests(TestCase):
    def setUp(self):
        self.waiter = User.objects.create_user('waiter3', password='pass123')
        self.manager = User.objects.create_user(
            'manager2', password='pass123', is_staff=True)
        self.category = Category.objects.create(name='Mains')

    def test_waiter_cannot_open_menu_management(self):
        self.client.login(username='waiter3', password='pass123')
        self.assertEqual(self.client.get('/manage/menu/').status_code, 403)

    def test_manager_can_add_dish(self):
        self.client.login(username='manager2', password='pass123')
        response = self.client.post('/manage/menu/items/add/', {
            'category': self.category.id, 'name': 'Pizza',
            'price': '300.00', 'is_available': 'on'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(MenuItem.objects.filter(name='Pizza').exists())

    def test_negative_price_is_rejected(self):
        self.client.login(username='manager2', password='pass123')
        response = self.client.post('/manage/menu/items/add/', {
            'category': self.category.id, 'name': 'Bad',
            'price': '-5', 'is_available': 'on'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(MenuItem.objects.filter(name='Bad').exists())

    def test_dish_used_in_orders_cannot_be_deleted(self):
        dish = MenuItem.objects.create(
            category=self.category, name='Soup', price=Decimal('100.00'))
        table = Table.objects.create(number=5)
        order = Order.objects.create(table=table)
        OrderItem.objects.create(
            order=order, menu_item=dish, quantity=1, price=dish.price)
        self.client.login(username='manager2', password='pass123')
        response = self.client.post(f'/manage/menu/items/{dish.id}/delete/')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(MenuItem.objects.filter(id=dish.id).exists())


class StaffManageTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('boss', password='pass12345')
        self.manager = User.objects.create_user(
            'mgr', password='pass12345', is_staff=True)
        self.waiter = User.objects.create_user('wtr', password='pass12345')

    def test_manager_cannot_open_staff_page(self):
        self.client.login(username='mgr', password='pass12345')
        self.assertEqual(self.client.get('/manage/staff/').status_code, 403)

    def test_admin_can_add_waiter(self):
        self.client.login(username='boss', password='pass12345')
        response = self.client.post('/manage/staff/add/', {
            'username': 'newwaiter', 'first_name': 'Ravi',
            'password': 'Str0ngPass!42', 'role': 'waiter'})
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='newwaiter')
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password('Str0ngPass!42'))

    def test_weak_password_is_rejected(self):
        self.client.login(username='boss', password='pass12345')
        response = self.client.post('/manage/staff/add/', {
            'username': 'weak', 'password': '123', 'role': 'waiter'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='weak').exists())

    def test_deactivated_user_cannot_log_in(self):
        self.client.login(username='boss', password='pass12345')
        self.client.post(f'/manage/staff/{self.waiter.id}/toggle/')
        self.client.logout()
        self.assertFalse(
            self.client.login(username='wtr', password='pass12345'))

    def test_admin_account_cannot_be_toggled(self):
        self.client.login(username='boss', password='pass12345')
        response = self.client.post(f'/manage/staff/{self.admin.id}/toggle/')
        self.assertEqual(response.status_code, 404)


class SalesReportTests(TestCase):
    def setUp(self):
        self.waiter = User.objects.create_user('rep_waiter', password='pass12345')
        self.manager = User.objects.create_user(
            'rep_mgr', password='pass12345', is_staff=True)
        category = Category.objects.create(name='Soups')
        dish = MenuItem.objects.create(
            category=category, name='Tomato soup', price=Decimal('100.00'))
        table = Table.objects.create(number=9)
        order = Order.objects.create(table=table)
        OrderItem.objects.create(
            order=order, menu_item=dish, quantity=2, price=dish.price)
        self.bill = create_bill(order, 10, 'cash')
        today = timezone.localdate()
        self.query = f'?start={today}&end={today}'

    def test_waiter_cannot_open_report(self):
        self.client.login(username='rep_waiter', password='pass12345')
        self.assertEqual(self.client.get('/reports/sales/').status_code, 403)

    def test_report_totals_are_correct(self):
        self.client.login(username='rep_mgr', password='pass12345')
        response = self.client.get('/reports/sales/' + self.query)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['totals']['count'], 1)
        self.assertEqual(response.context['totals']['total'], Decimal('189.00'))

    def test_csv_export_contains_the_bill(self):
        self.client.login(username='rep_mgr', password='pass12345')
        response = self.client.get('/reports/sales/export/' + self.query)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        text = response.content.decode()
        self.assertIn(self.bill.order.order_number, text)
        self.assertIn('189.00', text)

    def test_end_before_start_shows_error(self):
        self.client.login(username='rep_mgr', password='pass12345')
        response = self.client.get('/reports/sales/?start=2026-12-10&end=2026-12-01')
        self.assertContains(response, 'must not be before')

    def test_csv_with_bad_range_redirects(self):
        self.client.login(username='rep_mgr', password='pass12345')
        response = self.client.get(
            '/reports/sales/export/?start=2026-12-10&end=2026-12-01')
        self.assertEqual(response.status_code, 302)


class SeedDemoTests(TestCase):
    def test_seed_creates_data(self):
        call_command('seed_demo', days=3)
        self.assertTrue(MenuItem.objects.exists())
        self.assertTrue(Bill.objects.exists())

    def test_seed_does_not_run_twice(self):
        call_command('seed_demo', days=2)
        count = Bill.objects.count()
        call_command('seed_demo', days=2)
        self.assertEqual(Bill.objects.count(), count)



class OrderStatusTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('st1', password='pass12345')
        self.manager = User.objects.create_user(
            'mg1', password='pass12345', is_staff=True)
        category = Category.objects.create(name='Mains')
        dish = MenuItem.objects.create(
            category=category, name='Dal', price=Decimal('100.00'))
        self.table = Table.objects.create(number=21)
        self.order = Order.objects.create(table=self.table)
        OrderItem.objects.create(
            order=self.order, menu_item=dish, quantity=1, price=dish.price)

    def status(self):
        self.order.refresh_from_db()
        return self.order.status

    def test_mark_served(self):
        self.client.login(username='st1', password='pass12345')
        self.client.post(f'/orders/{self.order.id}/serve/')
        self.assertEqual(self.status(), 'served')

    def test_staff_can_cancel_new_order(self):
        self.client.login(username='st1', password='pass12345')
        self.client.post(f'/orders/{self.order.id}/cancel/')
        self.assertEqual(self.status(), 'cancelled')

    def test_staff_cannot_cancel_served_order(self):
        Order.objects.filter(id=self.order.id).update(status='served')
        self.client.login(username='st1', password='pass12345')
        self.client.post(f'/orders/{self.order.id}/cancel/')
        self.assertEqual(self.status(), 'served')

    def test_manager_can_cancel_served_order(self):
        Order.objects.filter(id=self.order.id).update(status='served')
        self.client.login(username='mg1', password='pass12345')
        self.client.post(f'/orders/{self.order.id}/cancel/')
        self.assertEqual(self.status(), 'cancelled')

    def test_cancelled_order_frees_the_table(self):
        self.client.login(username='st1', password='pass12345')
        self.client.post(f'/orders/{self.order.id}/cancel/')
        response = self.client.get('/tables/')
        self.assertIsNone(response.context['tables'][0].open_order)

    def test_cancelled_order_cannot_be_billed(self):
        Order.objects.filter(id=self.order.id).update(status='cancelled')
        self.order.refresh_from_db()
        with self.assertRaises(ValueError):
            create_bill(self.order)


class AddItemsTests(TestCase):
    def setUp(self):
        User.objects.create_user('ai1', password='pass12345')
        category = Category.objects.create(name='Snacks')
        self.dish = MenuItem.objects.create(
            category=category, name='Samosa', price=Decimal('30.00'))
        self.other = MenuItem.objects.create(
            category=category, name='Chai', price=Decimal('20.00'))
        table = Table.objects.create(number=31)
        self.order = Order.objects.create(table=table)
        OrderItem.objects.create(
            order=self.order, menu_item=self.dish, quantity=2,
            price=self.dish.price)
        self.url = f'/orders/{self.order.id}/add-items/'
        self.client.login(username='ai1', password='pass12345')

    def test_same_dish_increases_quantity(self):
        self.client.post(self.url, {f'qty_{self.dish.id}': '3'})
        self.assertEqual(self.order.items.count(), 1)
        self.assertEqual(self.order.items.get().quantity, 5)

    def test_new_dish_creates_a_line(self):
        self.client.post(self.url, {f'qty_{self.other.id}': '1'})
        self.assertEqual(self.order.items.count(), 2)

    def test_price_change_creates_separate_line(self):
        MenuItem.objects.filter(id=self.dish.id).update(price=Decimal('35.00'))
        self.client.post(self.url, {f'qty_{self.dish.id}': '1'})
        prices = sorted(self.order.items.values_list('price', flat=True))
        self.assertEqual(prices, [Decimal('30.00'), Decimal('35.00')])

    def test_cannot_add_after_billing(self):
        create_bill(self.order)
        self.client.post(self.url, {f'qty_{self.other.id}': '1'})
        self.assertEqual(self.order.items.count(), 1)

    def test_empty_submit_adds_nothing(self):
        self.client.post(self.url, {})
        self.assertEqual(self.order.items.get().quantity, 2)


class ChangePasswordTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('cp1', password='OldPass#2026')
        self.client.login(username='cp1', password='OldPass#2026')
        self.url = '/account/password/'

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_change_works_and_keeps_session(self):
        response = self.client.post(self.url, {
            'old_password': 'OldPass#2026',
            'new_password1': 'Brand#New-Pass-77',
            'new_password2': 'Brand#New-Pass-77'})
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Brand#New-Pass-77'))
        self.assertEqual(self.client.get('/tables/').status_code, 200)

    def test_wrong_old_password_is_rejected(self):
        response = self.client.post(self.url, {
            'old_password': 'not-my-password',
            'new_password1': 'Brand#New-Pass-77',
            'new_password2': 'Brand#New-Pass-77'})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('OldPass#2026'))

    def test_weak_new_password_is_rejected(self):
        response = self.client.post(self.url, {
            'old_password': 'OldPass#2026',
            'new_password1': '12345678',
            'new_password2': '12345678'})
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('OldPass#2026'))



class TokenTests(TestCase):
    def setUp(self):
        self.table = Table.objects.create(number=41)

    def test_tokens_count_up_within_a_day(self):
        a = Order.objects.create(table=self.table)
        b = Order.objects.create(table=self.table)
        self.assertEqual((a.token, b.token), (1, 2))

    def test_token_label_format(self):
        order = Order.objects.create(table=self.table)
        self.assertEqual(order.token_label, 'T-001')

    def test_tokens_restart_on_a_new_day(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        Order.objects.create(table=self.table, token_date=yesterday, token=7)
        fresh = Order.objects.create(table=self.table)
        self.assertEqual(fresh.token, 1)

    def test_same_token_twice_on_a_day_is_rejected(self):
        first = Order.objects.create(table=self.table)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Order.objects.create(
                    table=self.table, token_date=first.token_date,
                    token=first.token)

    def test_token_board_requires_login(self):
        self.assertEqual(self.client.get('/tokens/').status_code, 302)

    def test_token_board_lists_todays_orders(self):
        User.objects.create_user('tb1', password='pass12345')
        self.client.login(username='tb1', password='pass12345')
        order = Order.objects.create(table=self.table)
        response = self.client.get('/tokens/')
        self.assertContains(response, order.token_label)



class HomePageTests(TestCase):
    def setUp(self):
        self.waiter = User.objects.create_user('hp_w', password='pass12345')
        self.manager = User.objects.create_user(
            'hp_m', password='pass12345', is_staff=True)

    def test_home_is_public(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Staff login')

    def test_home_shows_menu_highlights(self):
        category = Category.objects.create(name='Chef specials')
        MenuItem.objects.create(
            category=category, name='Dum Aloo', price=Decimal('180.00'))
        response = self.client.get('/')
        self.assertContains(response, 'Dum Aloo')

    def test_staff_hub_hides_manager_links(self):
        self.client.login(username='hp_w', password='pass12345')
        response = self.client.get('/')
        self.assertContains(response, 'Take an order')
        self.assertNotContains(response, 'Sales report')

    def test_manager_hub_shows_manager_links(self):
        self.client.login(username='hp_m', password='pass12345')
        response = self.client.get('/')
        self.assertContains(response, 'Sales report')

    def test_login_lands_on_home(self):
        response = self.client.post(
            '/login/', {'username': 'hp_w', 'password': 'pass12345'})
        self.assertRedirects(response, '/')
        