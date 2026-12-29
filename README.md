# Restaurant Management System

A full-stack restaurant management and billing system built with Django,
Django REST Framework and PostgreSQL.

## Features
- Menu management by category (staff only for edits)
- Table view showing free and occupied tables
- Create orders from the website; prices are copied from the menu at order time
- Bill generation with discount, 5% tax and payment method, in one atomic transaction
- Printable receipt page
- Manager dashboard: daily sales, payment split, best-selling dishes
- Role-based access: waiter, manager (staff) and admin (superuser)
- REST API with token authentication

## Tech stack
Python, Django, Django REST Framework, PostgreSQL, Bootstrap 5

## Setup
1. Clone the repository and open the folder
2. Create and activate a virtual environment
3. `pip install -r requirements.txt`
4. Create a PostgreSQL database named `restaurant_db`
5. Create a `.env` file with SECRET_KEY, DEBUG, DB_NAME, DB_USER, DB_PASSWORD
6. `python manage.py migrate`
7. `python manage.py createsuperuser`
8. `python manage.py runserver`

## Main endpoints
- `POST /api/login/` get an auth token
- `GET/POST /api/menu-items/`
- `GET/POST /api/orders/`
- `POST /api/orders/<id>/generate-bill/`
- `GET /api/bills/`

## Tests
`python manage.py test`

## Design decisions
- Money uses `DecimalField`, never floats
- Order lines store the price at the time of ordering, so old bills never change
- Bill creation is wrapped in `transaction.atomic()`
- Billing logic lives in one function shared by the API and the website