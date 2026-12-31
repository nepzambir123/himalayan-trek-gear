# How the shop fits together

Django, Bootstrap and SQLite. Django handles login and admin.

- `config/` settings and web addresses
- `shop/` products, pages and tests
- `treks/` trekking packages, bookings and tests
- `templates/` HTML
- `static/` styles

## Data

- Now - Category, Product, ProductImage, DeliveryArea, Order, OrderItem, TrekPackage, ItineraryDay and Booking. Uploaded photos go in `media/`. Prices are whole rupees.

## Rules

- The server works out every total from saved prices and checks stock.
- Orders and bookings keep the price at purchase.
- Customers see only their own orders. Only staff use admin.
- Khalti runs in test mode only, in `shop/khalti.py`. Its key goes in `.env.local`.
- TODO - eSewa, once its developer documentation can be read
- Mark online payments paid only after the server checks with the provider.
- Keep secrets in environment variables, never in Git.
- The cart lives in the session. Cancelling an order in Admin returns its stock.
- TODO - password reset by email and login attempt limits before going online
- TODO - hosting, plus DEBUG off and a real secret key before going online
