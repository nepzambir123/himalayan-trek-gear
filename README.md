# Himalayan Trek Gear

    python -m pip install -r requirements.txt
    python manage.py migrate
    python manage.py seed_demo
    python manage.py seed_treks
    python manage.py createsuperuser
    python manage.py runserver

To test Khalti, copy `.env.example` to `.env.local` and add your sandbox secret key. Restart the server after changing it.

Open http://127.0.0.1:8000/ for the shop and /admin/ to edit products. Run `python manage.py test` for the tests.
