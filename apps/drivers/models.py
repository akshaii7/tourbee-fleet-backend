from contextvars import ContextVar
from django.db import models
from django.conf import settings
from django.utils import timezone

_driver_profile_syncing = ContextVar('_driver_profile_syncing', default=False)

class Driver(models.Model):
    class DriverType(models.TextChoices):
        PROFIT_SHARING = 'PROFIT_SHARING', '50% Profit-Sharing Mode'
        DAILY_RENT = 'DAILY_RENT', 'Fixed Daily Rent Mode'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='driver_profile'
    )
    driver_type = models.CharField(
        max_length=20,
        choices=DriverType.choices,
        default=DriverType.PROFIT_SHARING
    )
    license_number = models.CharField(max_length=50, unique=True)
    license_expiry = models.DateField(blank=True, null=True)
    daily_rent_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=800.00,
        help_text="Configurable daily rent for rent-based drivers"
    )
    assigned_vehicle = models.OneToOneField(
        'vehicles.Vehicle',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_driver'
    )
    is_active = models.BooleanField(default=True)
    emergency_contact_name = models.CharField(max_length=100, blank=True, null=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True, null=True)
    
    
    joining_date = models.DateField(default=timezone.localdate)
    notes = models.TextField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['user__first_name', 'user__username']
        indexes = [
            models.Index(fields=['is_active']),
            models.Index(fields=['driver_type']),
            models.Index(fields=['is_active', 'driver_type']),
            models.Index(fields=['joining_date']),
        ]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if _driver_profile_syncing.get():
            return
        token = _driver_profile_syncing.set(True)
        try:
            from fleet.models import DriverProfile as FleetProfile, Vehicle as FleetVehicle, PaymentModeChoices
            mode = PaymentModeChoices.REVENUE_SHARING if self.driver_type == self.DriverType.PROFIT_SHARING else PaymentModeChoices.FIXED_RENT
            fleet_veh = None
            if self.assigned_vehicle:
                fleet_veh = FleetVehicle.objects.filter(registration_number=self.assigned_vehicle.registration_number).first()
                if not fleet_veh:
                    fleet_veh = FleetVehicle.objects.create(
                        registration_number=self.assigned_vehicle.registration_number,
                        make=self.assigned_vehicle.make or 'Maruti Suzuki',
                        model=self.assigned_vehicle.model or 'WagonR CNG',
                        year=self.assigned_vehicle.year or 2023,
                        is_active=True,
                    )
            lic = self.license_number or f"LIC-{self.user_id}"
            if FleetProfile.objects.filter(license_number=lic).exclude(user=self.user).exists():
                lic = f"{lic}-{self.user_id}"
            FleetProfile.objects.update_or_create(
                user=self.user,
                defaults={
                    'payment_mode': mode,
                    'phone': self.user.phone_number or '',
                    'license_number': lic,
                    'assigned_vehicle': fleet_veh,
                    'is_active': self.is_active,
                }
            )
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "DriverProfile sync failed for driver_id=%s", self.id
            )
        finally:
            _driver_profile_syncing.reset(token)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} [{self.get_driver_type_display()}]"

    @property
    def full_name(self):
        return self.user.get_full_name() or self.user.username

    @property
    def phone_number(self):
        return self.user.phone_number

    @property
    def email(self):
        return self.user.email
