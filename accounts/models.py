from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        OWNER = 'OWNER', 'Shop Owner'
        SUPERMARKET_HEAD = 'SUPERMARKET_HEAD', 'Supermarket House Head'
        WHOLESALE_HEAD = 'WHOLESALE_HEAD', 'Wholesale House Head'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.OWNER)
    assigned_house = models.ForeignKey(
        'store.House', null=True, blank=True, on_delete=models.PROTECT, related_name='staff'
    )
    phone_number = models.CharField(max_length=20, blank=True)

    def is_owner(self):
        return self.role == self.Role.OWNER

    def can_access_house(self, house):
        return self.is_owner() or self.assigned_house_id == house.id


class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='audit_logs')
    house = models.ForeignKey('store.House', null=True, blank=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=100)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
