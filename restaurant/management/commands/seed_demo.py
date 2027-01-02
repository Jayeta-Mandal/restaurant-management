import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.db.models import Max

from restaurant.billing import create_bill
from restaurant.models import Bill, Category, MenuItem, Order, OrderItem, Table

MENU = {
    'Starters': [('Paneer Tikka', 220), ('Veg Spring Rolls', 160),
                 ('Tomato Soup', 120)],
    'Main Course': [('Butter Paneer Masala', 280), ('Dal Tadka', 180),
                    ('Veg Biryani', 240), ('Butter Naan', 40)],
    'Desserts': [('Gulab Jamun', 90), ('Brownie with Ice Cream', 150)],
    'Drinks': [('Masala Chai', 40), ('Fresh Lime Soda', 70),
               ('Cold Coffee', 110)],
}


def add_items(order, dishes):
    for dish in random.sample(dishes, k=random.randint(1, 4)):
        OrderItem.objects.create(
            order=order, menu_item=dish,
            quantity=random.randint(1, 3), price=dish.price)


class Command(BaseCommand):
    help = 'Fill the database with a demo menu, tables and past sales.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=14,
                            help='How many past days of sales to create.')
        parser.add_argument('--force', action='store_true',
                            help='Run even if the menu already has data.')

    @transaction.atomic
    def handle(self, *args, **options):
        if MenuItem.objects.exists() and not options['force']:
            self.stdout.write(
                'Menu already has data. Use --force to add demo data anyway.')
            return

        random.seed(42)
        dishes = []
        for cat_name, items in MENU.items():
            category, _ = Category.objects.get_or_create(name=cat_name)
            for name, price in items:
                dish, _ = MenuItem.objects.get_or_create(
                    category=category, name=name, defaults={'price': price})
                dishes.append(dish)

        tables = []
        for number, seats in [(1, 2), (2, 2), (3, 4), (4, 4),
                              (5, 4), (6, 6), (7, 6), (8, 8)]:
            table, _ = Table.objects.get_or_create(
                number=number, defaults={'capacity': seats})
            tables.append(table)

        now = timezone.now()
        bills_made = 0
        counters = {}
        for days_ago in range(options['days'], -1, -1):
            for _ in range(random.randint(4, 9)):
                minutes = (random.randint(20, 180) if days_ago == 0
                           else random.randint(30, 600))
                when = now - timedelta(days=days_ago, minutes=minutes)
                day = timezone.localtime(when).date()
                if day not in counters:
                    counters[day] = (Order.objects.filter(token_date=day)
                                     .aggregate(m=Max('token'))['m'] or 0)
                counters[day] += 1

                order = Order.objects.create(
                    table=random.choice(tables),
                    source=random.choices(
                        ['counter', 'website', 'delivery'], [6, 2, 2])[0],
                    token_date=day, token=counters[day])
                add_items(order, dishes)
                bill = create_bill(
                    order,
                    random.choice([0, 0, 0, 5, 10]),
                    random.choices(['cash', 'card', 'upi'], [3, 3, 4])[0])
                Order.objects.filter(pk=order.pk).update(
                    status='paid', created_at=when)
                Bill.objects.filter(pk=bill.pk).update(created_at=when)
                bills_made += 1

        if len(tables) >= 2 and not Order.objects.exclude(
                status='paid').exists():
            open_order = Order.objects.create(table=tables[0])
            add_items(open_order, dishes)
            billed = Order.objects.create(table=tables[1])
            add_items(billed, dishes)
            create_bill(billed, 0, 'card')

        self.stdout.write(self.style.SUCCESS(
            f'Created demo data: {len(dishes)} dishes, {len(tables)} tables, '
            f'{bills_made} past bills.'))