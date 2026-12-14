from django.conf import settings
from django.db import models
from django.db.models import Q


class DriverLeave(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        CANCELLED = 'CANCELLED', 'Cancelled'

    driver = models.ForeignKey(
        'drivers.Driver',
        on_delete=models.PROTECT,
        related_name='leaves',
    )
    leave_date = models.DateField(db_index=True)
    reason = models.TextField(blank=True, default='')
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_driver_leaves',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cancelled_driver_leaves',
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-leave_date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['driver', 'leave_date'],
                condition=Q(status='ACTIVE'),
                name='uniq_active_driver_leave_date',
            ),
        ]

    def __str__(self):
        return f"Leave({self.driver_id}, {self.leave_date}, {self.status})"


def has_active_leave_for_user(user_id, target_date):
    if not user_id or not target_date:
        return False
    return DriverLeave.objects.filter(
        driver__user_id=user_id,
        leave_date=target_date,
        status=DriverLeave.Status.ACTIVE,
    ).exists()
