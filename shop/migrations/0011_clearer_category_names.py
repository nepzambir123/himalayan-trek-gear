from django.db import migrations

NAMES = [('Hiking Backpacks', 'Backpacks'), ('Tents', 'Camping Tents'), ('Trekking Jackets', 'Jackets')]


def rename(apps, pairs):
    Category = apps.get_model('shop', 'Category')
    for old, new in pairs:
        if not Category.objects.filter(name=new).exists():  # names are unique
            Category.objects.filter(name=old).update(name=new)


class Migration(migrations.Migration):
    dependencies = [('shop', '0010_shopinfo_facebook_shopinfo_instagram_shopinfo_tiktok_and_more')]
    operations = [migrations.RunPython(lambda apps, _: rename(apps, NAMES), lambda apps, _: rename(apps, [(b, a) for a, b in NAMES]))]
