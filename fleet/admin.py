from django import forms
from django.contrib import admin
from .models import DailyCalculation, PaymentModeChoices


class DailyCalculationAdminForm(forms.ModelForm):
    class Meta:
        model = DailyCalculation
        fields = '__all__'

    def clean(self):
        cleaned = super().clean()
        driver = cleaned.get('driver')
        calc_date = cleaned.get('date')
        payment_mode = cleaned.get('payment_mode')
        changed_key = (not self.instance.pk) or any(
            f in self.changed_data for f in ('driver', 'date', 'payment_mode')
        )
        if changed_key and payment_mode == PaymentModeChoices.REVENUE_SHARING and driver and calc_date:
            from apps.leaves.models import has_active_leave_for_user
            if has_active_leave_for_user(driver.user_id, calc_date):
                raise forms.ValidationError('Driver is on leave on this date. Cancel the leave to submit.')
        return cleaned


@admin.register(DailyCalculation)
class DailyCalculationAdmin(admin.ModelAdmin):
    form = DailyCalculationAdminForm
    list_display = ('id', 'date', 'driver', 'vehicle', 'A', 'B', 'C', 'G', 'driver_share', 'company_share', 'J', 'status')
    list_filter = ('status', 'payment_mode', 'date')
    search_fields = ('driver__user__username', 'driver__user__first_name', 'driver__user__last_name', 'vehicle__registration_number')

