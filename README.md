# Himalayan Trek Gear

An online store for trekking gear and guided treks in Nepal. Customers can buy equipment, book a trek, follow its route on a map and read advice, in English or Nepali.

**Live site:** https://himalayan-trek-gear.vercel.app

- [Planning](#planning)
- [Design](#design)
- [Implementation](#implementation)
- [Run it on your computer](#run-it-on-your-computer)
- [Going online](#going-online)
- [What is left to do](#what-is-left-to-do)

More detail is in `docs/`: [CONTEXT.md](docs/CONTEXT.md) for the business, [ARCHITECTURE.md](docs/ARCHITECTURE.md) for the code and [STYLE.md](docs/STYLE.md) for the look.

## Planning

**Goal.** One website for a Kathmandu shop that sells trekking, hiking, camping and climbing gear and also takes trek bookings.

**Who it is for**

- Trekkers in Nepal, who pay in rupees
- Visiting tourists, who can see prices in US dollars
- Shop staff, who manage everything in Admin

**What it needs to do**

- Shop: categories, search, wishlist, cart, coupons, checkout, invoices and reviews
- Treks: destinations, daily plans, route maps, weather, a price calculator and bookings
- Customer account: dashboard, profile, bookings, orders, payments, invoices, wishlist, reviews, notifications and support
- Information: about, gallery, blog, questions and contact
- Staff: dashboard, reports, payments, backups and a role for each job

**Decisions**

- Prices are saved and paid in whole Nepali rupees. US dollars are only for display.
- Cash on Delivery came first. Khalti and eSewa are in test mode.
- Only customers with a delivered order or finished trek can review, and staff approve each review.
- Sample products, photos and trek details stay marked as samples until real ones replace them.
- Sending the newsletter is out of scope for now. The site only collects addresses.

## Design

**Look.** Forest green, white and charcoal, with marigold for the main button and highlights. Contour lines sit behind the pages and prayer flags hang above the footer. Headings use Barlow Condensed and body text uses Barlow.

**Layout.** Pages are designed for phones first, with one column and a menu button. They grow to two columns at 768px and three at 1024px, and the full menu shows at 1280px.

**Easy to use.** Buttons are at least 44px tall, keyboard focus is visible, text contrast is at least 4.5 to 1, and colour is never the only signal.

**Admin.** Staff get a separate white and green design with an optional dark theme.

**How the parts fit together**

```mermaid
flowchart LR
    V[Visitor or staff] --> D[Django site on Vercel]
    D --> DB[(Supabase database)]
    D --> A[Supabase Auth: customer login]
    V --> S[Supabase Storage: photos]
    D --> P[Khalti and eSewa, test mode]
    D --> W[Open-Meteo weather]
    V --> M[OpenStreetMap map pictures]
```

**Main data**

- Shop: a Category has Products, and an Order has OrderItems.
- Treks: a Destination has TrekPackages. Each package has ItineraryDays, TrekkingLocations and Bookings.
- Money: every payment or refund is a Payment row, for an order or a booking.

## Implementation

**Built with** Python 3.13, Django 6.1, Bootstrap, Leaflet, and Supabase or SQLite.

| Folder | What it holds |
|---|---|
| `config/` | Settings and web addresses |
| `shop/` | Products, cart, orders, payments and customer login |
| `treks/` | Destinations, packages, route maps, weather and bookings |
| `website/` | Banners, gallery, blog, questions and contact |
| `portal/` | Admin menu, dashboard, reports, staff and backups |
| `templates/`, `static/` | Pages, styles, scripts and fonts |
| `locale/` | Nepali text |

**Steps so far**

1. **First version (31 December 2026).** Shop, cart, accounts, Cash on Delivery, trek bookings and Khalti test payments.
2. **Photo credits (31 December 2026).** Credits and source links, and labels for example photos.
3. **Full store (1 January 2027).** New design, destinations, calculator, weather, gallery, blog, reviews, invoices, Admin portal, Nepali and US dollars.
4. **Route maps (1 January 2027).** A map for each trek with daily markers, trails and photos.
5. **Content check (1 January 2027).** Corrected walking times and added questions about permits.
6. **Online (1 January 2027).** Moved the data, photos and customer login to Supabase and put the site on Vercel.
7. **Customer account (1 January 2027).** A dashboard with a side menu, PDF invoices, private profile photos, notifications, and a wishlist for treks and destinations.

**Keeping it safe**

- The server works out every total and checks stock. It never trusts a price from the browser.
- Trek packages are locked while a booking is saved, so two people cannot take the last place.
- Online payments count only after the server checks with the provider.
- Database tables are closed to Supabase's public API.
- Secrets stay in environment variables, never in Git.

**Testing.** `python manage.py test` runs 184 tests. They always use SQLite, never the live shop.

## Run it on your computer

    python -m pip install -r requirements.txt
    python manage.py migrate
    python manage.py seed_demo
    python manage.py seed_treks
    python manage.py seed_content
    python manage.py seed_routes
    python manage.py createsuperuser
    python manage.py runserver

To test Khalti, copy `.env.example` to `.env.local` and add your sandbox secret key. Restart the server after changing it.

`seed_content` adds starter destinations, gallery photos, questions, blog posts and About text. It only fills what is empty, so it never overwrites your changes.

## Updating an existing copy

    python manage.py backup
    python manage.py migrate
    python manage.py setup_roles --update

## Nepali

Edit `locale/ne/LC_MESSAGES/django.po`, run `python manage.py compile_nepali` and restart the server. Text typed in Admin is shown as written, in one language. The admin stays in English.

## Route maps

Each trek page has a map with a numbered marker for every day. Change it in Admin under Trek packages.

1. Under Places on the map, add each place and save. Press Change on a place to set its position on a map, write about it and add photos.
2. Under Daily itinerary, choose the place for each day. On day 1 also choose where the day starts.
3. To change the order, change the day numbers and save.

A day is drawn as a straight line until you upload a GPX file of the trail. If you move a place away from its trail, the line goes straight again. `seed_routes` maps the eight starter treks and never changes a trek that already has places. Their photos are in `media/itinerary/`, which Git does not keep.

## Admin portal

Open /admin/. Run `python manage.py setup_roles` once to add the staff roles: Shop manager, Trek coordinator, Accountant and Content editor. An owner (superuser) adds staff under Staff members and gives them a role.

- `python manage.py backup` saves the database in `backups/`. Copy the `media` folder too, because photos are not inside it.
- To restore, stop the server and replace `db.sqlite3` with the backup. A Supabase backup is a `.json` file for `loaddata`.
- Trek packages have a per-person price and an optional fixed group price. Closed dates, places per date and facilities are on the same admin page.
- Booking emails need `MAIL_HOST`, `MAIL_USER` and `MAIL_PASSWORD` in `.env.local`. Without them, emails are only printed where the site runs.
- `python manage.py setup_roles --update` gives existing roles any new permissions.
- eSewa works in test mode once `ESEWA_SECRET_KEY` is in `.env.local`. It has not been tried with eSewa's real sandbox yet.

## Supabase

Without these steps the site uses `db.sqlite3`.

1. Create a project at supabase.com and keep the database password.
2. Click Connect, choose Session pooler and copy the address.
3. Put the address and password in `.env.local`. `.env.example` shows how.
4. Run these, then restart the server:

       python manage.py migrate
       python manage.py copy_to_supabase

`copy_to_supabase` copies `db.sqlite3` once, into an empty database.

For customer login, add `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. In Supabase open Authentication, URL Configuration and add `http://127.0.0.1:8000/account/confirm/` to Redirect URLs. Add the real address too when the site goes online. Supabase's own email service is only for testing, so set up custom SMTP before opening.

For photos, add `SUPABASE_URL` and `SUPABASE_SECRET_KEY`, then run `python manage.py copy_photos`. It makes the public `photos` bucket.

Staff log in at /admin/ with an account from `createsuperuser`, not through Supabase.

Open http://127.0.0.1:8000/ for the shop and /admin/ to edit products. Run `python manage.py test` for the tests.

## Going online

The site runs on Vercel, in Dublin, close to its Supabase database in Ireland.

Set these in Vercel under Settings, Environment Variables, for Production. `.env.example` explains each one.

- `DJANGO_DEBUG=off`, `DJANGO_SECRET_KEY`, `DJANGO_HOSTS` and `DJANGO_BEHIND_PROXY=1`
- `SUPABASE_DB_URL` and `SUPABASE_DB_PASSWORD`. Use the Transaction pooler address here.
- `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_SECRET_KEY`, needed to add photos in Admin
- `MAIL_`, `KHALTI_` and `ESEWA_` settings when you are ready for them

Vercel runs `collectstatic` but not `migrate`. When a change adds a migration, run `python manage.py migrate` against Supabase with the Session pooler address before you deploy. Redeploy after changing a setting.

The live site and your computer use separate databases unless `.env.local` has the Supabase address and password.

On another host, also use HTTPS, run `python manage.py collectstatic` and let the web server serve `staticfiles/`. Set `DJANGO_BEHIND_PROXY` only if its proxy always sets `X-Forwarded-Proto`. Run `python manage.py check --deploy` before opening.

## What is left to do

- [ ] In Supabase, set the Site URL and add `https://himalayan-trek-gear.vercel.app/account/confirm/` to Redirect URLs
- [ ] Set up custom SMTP in Supabase for login emails, and the `MAIL_` settings for booking emails
- [ ] Add `SUPABASE_SECRET_KEY` in Vercel
- [ ] Test a real sign-up, and payments in the Khalti and eSewa sandboxes
- [ ] Replace sample products, photos and trek details with real ones
- [ ] Move to Vercel Pro or another host before taking real orders, because the Hobby plan is for non-commercial use
- [ ] Make `copy_photos` include gallery and other website photos. It copies only product, trek and route photos now.
