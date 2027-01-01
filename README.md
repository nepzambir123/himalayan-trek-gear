# Himalayan Trek Gear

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

## Going online

Set the `DJANGO_` lines from `.env.example`, use HTTPS, run `python manage.py collectstatic`, and let the web server serve `staticfiles/` and `media/`. Set up real email first. Run `python manage.py check --deploy` before opening.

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
