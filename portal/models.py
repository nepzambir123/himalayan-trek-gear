"""Customers and staff are both Django users. These give each its own page and permissions without new tables."""
from django.contrib.auth.models import User, UserManager


class CustomerManager(UserManager):
    def get_queryset(self):
        return super().get_queryset().filter(is_staff=False, is_superuser=False)


class StaffManager(UserManager):
    def get_queryset(self):
        return super().get_queryset().filter(is_staff=True)


class Customer(User):
    objects = CustomerManager()

    class Meta:
        proxy = True
        ordering = ['-date_joined']

    def __str__(self):
        return self.get_full_name() or self.email or self.username


class StaffMember(User):
    objects = StaffManager()

    class Meta:
        proxy = True
        ordering = ['username']
        verbose_name = 'staff member'
