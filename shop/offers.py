"""Prices after discounts. A product's own discount and a special offer do not add up: the bigger one counts."""
from django.db.models import Avg, Count, ExpressionWrapper, F, FloatField, IntegerField, OuterRef, QuerySet, Subquery, Sum
from django.db.models.functions import Coalesce, Greatest


class ProductQuerySet(QuerySet):
    def with_offers(self):
        """Load the best running offer in one query, and make `sale_npr` available for filters and sorting."""
        from .models import Offer
        best = Offer.live().filter(products=OuterRef('pk')).order_by('-discount_percent').values('discount_percent')[:1]
        return self.annotate(
            offer_percent=Coalesce(Subquery(best), 0, output_field=IntegerField()),
        ).annotate(sale_npr=ExpressionWrapper(
            F('price_npr') * (100 - Greatest(F('discount_percent'), F('offer_percent'), output_field=IntegerField())) / 100,
            output_field=IntegerField()))

    def with_popularity(self):
        """Load how many were sold and the approved ratings. Subqueries, so one does not multiply the other."""
        from .models import Order, OrderItem
        sold = (OrderItem.objects.filter(product=OuterRef('pk')).exclude(order__status=Order.Status.CANCELLED)
                .order_by().values('product').annotate(n=Sum('quantity')).values('n'))
        return with_ratings(self.annotate(sold=Coalesce(Subquery(sold), 0, output_field=IntegerField())), 'product')


def with_ratings(rows, field):
    from .models import Review
    found = Review.objects.filter(**{field: OuterRef('pk')}, status=Review.Status.APPROVED).order_by().values(field)
    return rows.annotate(
        rating=Subquery(found.annotate(x=Avg('rating')).values('x'), output_field=FloatField()),
        rating_count=Coalesce(Subquery(found.annotate(x=Count('pk')).values('x')), 0, output_field=IntegerField()))
