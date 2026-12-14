from django.contrib import admin
from .models import DriverLeave


@admin.register(DriverLeave)
class DriverLeaveAdmin(admin.ModelAdmin):
    list_display = ('id', 'driver', 'leave_date', 'status', 'created_by', 'created_at', 'cancelled_by', 'cancelled_at')
    list_filter = ('status', 'leave_date')
    search_fields = ('driver__user__username', 'driver__user__first_name', 'driver__user__last_name', 'reason')
    readonly_fields = ('created_by', 'created_at', 'cancelled_by', 'cancelled_at')

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions
