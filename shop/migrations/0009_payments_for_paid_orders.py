from django.db import migrations


def add_payments(apps, schema_editor):
    """Orders paid with Khalti before the payments list existed get their row, so revenue is complete."""
    Order, Payment = apps.get_model('shop', 'Order'), apps.get_model('shop', 'Payment')
    for order in Order.objects.filter(payment_status='paid', payments=None):
        row = Payment.objects.create(order=order, amount_npr=order.total_npr, method='khalti', reference=order.transaction_id or '',
                                     status='verified', verified_at=order.created_at)
        Payment.objects.filter(pk=row.pk).update(created_at=order.created_at)


class Migration(migrations.Migration):
    dependencies = [('shop', '0008_coupon_alter_shopinfo_options_order_discount_npr_and_more')]
    operations = [migrations.RunPython(add_payments, migrations.RunPython.noop)]
