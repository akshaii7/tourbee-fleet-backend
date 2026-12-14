from rest_framework import serializers
from apps.drivers.models import Driver
from .models import DriverLeave


class DriverLeaveSerializer(serializers.ModelSerializer):
    driver_name = serializers.SerializerMethodField()
    driver_username = serializers.CharField(source='driver.user.username', read_only=True)
    driver_is_active = serializers.BooleanField(source='driver.is_active', read_only=True)
    created_by_username = serializers.CharField(source='created_by.username', read_only=True, default=None)
    cancelled_by_username = serializers.CharField(source='cancelled_by.username', read_only=True, default=None)

    class Meta:
        model = DriverLeave
        fields = [
            'id',
            'driver',
            'driver_name',
            'driver_username',
            'driver_is_active',
            'leave_date',
            'reason',
            'status',
            'created_by',
            'created_by_username',
            'created_at',
            'cancelled_by',
            'cancelled_by_username',
            'cancelled_at',
        ]
        read_only_fields = [
            'id', 'status', 'created_by', 'created_at', 'cancelled_by', 'cancelled_at',
        ]

    def get_driver_name(self, obj):
        return obj.driver.full_name

    def validate_driver(self, driver):
        if not driver.is_active:
            raise serializers.ValidationError('Cannot mark leave for an inactive driver.')
        return driver

    def validate(self, attrs):
        driver = attrs.get('driver')
        leave_date = attrs.get('leave_date')
        if driver and leave_date:
            if DriverLeave.objects.filter(
                driver=driver,
                leave_date=leave_date,
                status=DriverLeave.Status.ACTIVE,
            ).exists():
                raise serializers.ValidationError(
                    {'non_field_errors': ['An active leave already exists for this driver on this date.']}
                )
        return attrs


class LeaveDriverOptionSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = Driver
        fields = ['id', 'username', 'full_name', 'driver_type', 'is_active']
