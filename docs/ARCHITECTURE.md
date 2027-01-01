# How the shop fits together

Django, Bootstrap and a Supabase (Postgres) database, or SQLite when `.env.local` has no Supabase address. Django handles login and admin.

- `config/` settings and web addresses
- `shop/` products, pages and tests
- `treks/` destinations, trekking packages, price calculator, weather, bookings, guides and tests
- `website/` banners, About Us, team, gallery, FAQs, testimonials, blog, contact messages, search and newsletter
- `shop/customer.py` and `templates/account/` the customer's account. Every page goes through `page()`, and every list starts from the logged-in user
- `portal/` the admin menu, dashboard, reports, exports, backup, customers and staff. It builds on Django's admin.
- `templates/` HTML
- `static/` styles

## Data

- Now - Category, Product, ProductImage, DeliveryArea, Order, OrderItem, TrekPackage, ItineraryDay, Facility, Closure, Booking, Payment, Coupon, Offer, Guide, GuideLeave, Destination, Review, WishlistItem, CustomerDetails, ProfilePhoto, Notification, TrekkingLocation, ItineraryImage, GalleryPhoto, TeamMember and ContactMessage. Uploaded photos go in `media/`. Prices are whole rupees.

## Rules

- The server works out every total from saved prices and checks stock.
- Orders and bookings keep the price at purchase.
- Customers see only their own orders. Only staff use admin.
- Charge `Product.price_now`, never `price_npr`, so discounts count.
- Trek totals come only from `total_for` in `treks/models.py`: price x people, or one fixed group price. `TrekPackage.problems` checks group size, closed dates and places left, with the package locked.
- Booking emails are in `treks/emails.py`. A mail problem never stops a booking.
- `due` in `shop/customer.py` is the only place that works out what a customer still has to pay.
- Customer notifications are written by `shop/notices.py`. Many status changes use `.update()`, which skips signals, so call `notices.tell` wherever a status changes.
- Profile photos are small copies in the database, shown only to their owner. Never put them in the public `photos` bucket.
- Every payment and refund is a Payment row. Rows are verified or rejected, never edited or deleted. `shop/payments.py` keeps the order's payment status in step.
- Revenue is verified payments minus refunds. Sales are orders that were not cancelled.
- Khalti runs in test mode only, in `shop/khalti.py`. Its key goes in `.env.local`.
- eSewa runs in test mode only, in `shop/esewa.py`. TODO - its documentation could not be opened, so compare with it and try a sandbox payment before real use.
- Mark online payments paid only after the server checks with the provider.
- With Supabase keys, `shop/accounts.py` handles customer login and password reset, and `shop/storage.py` keeps photos in the public `photos` bucket. Customers are matched by Supabase ID, never by email. Staff use Django accounts.
- Every `migrate` locks all tables with row level security (`shop/apps.py`), so the public Supabase API cannot read customer data. Do not add policies or turn it off.
- Keep secrets in environment variables, never in Git.
- The cart lives in the session. Cancelling an order in Admin returns its stock.
- TODO - custom SMTP in Supabase before going online
- A Destination is a region that holds TrekPackages.
- Route maps: TrekPackage (the trek) has ItineraryDays and TrekkingLocations, and a location has ItineraryImages. A day points at its location, so two days can share one marker. `treks/route.py` prepares the page and `static/js/route-map.js` draws it.
- Map pictures come from OpenStreetMap, whose public server is for light use. Keep its credit on the map. Starter trail lines and positions are OpenStreetMap data too.
- `Review.allowed` decides who may review. An edited review goes back to pending.
- Weather comes from Open-Meteo in `treks/weather.py`, is kept for an hour and sends only coordinates.
- Login and contact form limits are in `shop/limits.py`.
- The site runs on Vercel, see README.
