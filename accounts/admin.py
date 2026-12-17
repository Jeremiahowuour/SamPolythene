from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, User


@admin.register(User)
class SamPolytheneUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Sam Polythene role', {'fields': ('role', 'assigned_house', 'phone_number')}),
    )
    list_display = ('username', 'role', 'assigned_house', 'is_active')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'house', 'action', 'created_at')
