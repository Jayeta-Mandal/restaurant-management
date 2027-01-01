# Restaurant Management & Billing System

A full-stack restaurant management system built with **Django**, **Django REST Framework** and **PostgreSQL**. Staff take orders by table, generate bills with discount and tax, and print receipts. Managers get a sales dashboard and reports with CSV export.

**Live demo:** https://spice-garden-hrek.onrender.com
*(Hosted on a free plan: the first load after a quiet period can take up to a minute.)*

| Role | Username | Password |
|---|---|---|
| Manager | `demo_manager` | demo@12345 |
| Staff | `demo_staff` | demo@09876 |

## Screenshots

### Manager view
| Dashboard | Sales report |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Sales report](docs/screenshots/sales-report.png) |

| Manage menu | Tables |
|---|---|
| ![Manage menu](docs/screenshots/manage-menu.png) | ![Tables](docs/screenshots/tables.png) |

### Taking orders and billing
| New order | Order and bill |
|---|---|
| ![New order](docs/screenshots/new-order.png) | ![Order detail](docs/screenshots/order-detail.png) |

### Customer menu and receipt
| Public menu | Printable receipt |
|---|---|
| ![Menu](docs/screenshots/menu.png) | ![Receipt](docs/screenshots/receipt.png) |

## Features
- Table view showing free, occupied and billed tables
- Take orders from the website; dish prices are copied from the menu at order time
- Order status flow: New, Billed, Billed & Cleared
- Bill generation with discount, 5% tax and payment method (cash, card, UPI) in one atomic transaction
- Printable receipt page
- Manager dashboard: today's and total orders and revenue, latest orders, top-selling dishes
- Sales report with date range, daily totals, payment split and CSV download
- Menu and table management pages; team management with Staff and Manager roles
- Role-based access: Staff, Manager (Django `is_staff`), Admin (superuser)
- REST API with token authentication
- Automated tests: **122 tests**

## Tech stack
Python, Django, Django REST Framework, PostgreSQL, Bootstrap 5, WhiteNoise, gunicorn. Deployed on Render with a Neon PostgreSQL database.

## Design decisions
- Money uses `DecimalField`, never floats, to avoid rounding errors.
- Each order line stores the price at the time of ordering, so old bills never change when the menu changes.
- Bill creation and the order status update run inside `transaction.atomic()`, so they succeed or fail together.
- The billing logic lives in one function used by both the REST API and the website.
- Deleting a dish or table used in past orders is blocked (`on_delete=PROTECT`) and shown as a friendly message.
- Secrets live in environment variables, never in the repository.
- Dashboard numbers are calculated in the database with aggregation (`Sum`, `Count`, `GROUP BY`), not in Python loops.

## Run locally
1. Clone the repository and open the folder
2. Create and activate a virtual environment
3. `pip install -r requirements.txt`
4. Create a PostgreSQL database named `restaurant_db`
5. Create a `.env` file with `SECRET_KEY`, `DEBUG`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
6. `python manage.py migrate`
7. `python manage.py createsuperuser`
8. `python manage.py seed_demo` (optional: demo menu, tables and sales)
9. `python manage.py runserver`

## Tests
`python manage.py test`

## API (token authentication)
- `POST /api/login/` returns a token
- `GET/POST /api/menu-items/`
- `GET/POST /api/orders/`
- `POST /api/orders/<id>/generate-bill/`
- `GET /api/bills/`