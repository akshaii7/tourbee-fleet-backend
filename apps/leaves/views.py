from datetime import datetime
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdminUserRole
from apps.drivers.models import Driver
from .models import DriverLeave
from .serializers import DriverLeaveSerializer, LeaveDriverOptionSerializer

IST_TZ = ZoneInfo('Asia/Kolkata')


def get_ist_today():
    return datetime.now(IST_TZ).date()


class LeaveDriverListView(generics.ListAPIView):
    """Admin-only read-only list of drivers (includes inactive drivers for history filtering)."""
    permission_classes = [IsAdminUserRole]
    serializer_class = LeaveDriverOptionSerializer
    pagination_class = None

    def get_queryset(self):
        return Driver.objects.all().select_related('user').order_by('user__first_name', 'user__username')


class DriverLeaveListCreateView(APIView):
    """Admin-only list (today & upcoming ACTIVE leaves, or history) and mark leave."""
    permission_classes = [IsAdminUserRole]

    def get(self, request):
        qs = DriverLeave.objects.select_related('driver__user', 'created_by', 'cancelled_by')
        scope = request.query_params.get('scope', 'upcoming')

        if scope == 'history':
            driver_id = request.query_params.get('driver')
            if driver_id:
                qs = qs.filter(driver_id=driver_id)
            date_from = request.query_params.get('date_from')
            if date_from:
                qs = qs.filter(leave_date__gte=date_from)
            date_to = request.query_params.get('date_to')
            if date_to:
                qs = qs.filter(leave_date__lte=date_to)
            leave_date = request.query_params.get('leave_date')
            if leave_date:
                qs = qs.filter(leave_date=leave_date)
            status_param = request.query_params.get('status')
            if status_param:
                qs = qs.filter(status=status_param.upper())
            qs = qs.order_by('-leave_date', '-created_at')
        else:
            today_ist = get_ist_today()
            qs = qs.filter(
                status=DriverLeave.Status.ACTIVE,
                leave_date__gte=today_ist,
            ).order_by('leave_date', 'driver__user__first_name', 'driver__user__username')

        serializer = DriverLeaveSerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = DriverLeaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                from fleet.models import DailyCalculation, DriverProfile, PaymentModeChoices
                driver_obj = serializer.validated_data['driver']
                leave_date = serializer.validated_data['leave_date']
                DriverProfile.objects.select_for_update().filter(user_id=driver_obj.user_id).first()
                if DailyCalculation.objects.filter(
                    driver__user_id=driver_obj.user_id,
                    date=leave_date,
                    payment_mode=PaymentModeChoices.REVENUE_SHARING,
                ).exists():
                    return Response(
                        {'non_field_errors': ['A 50% daily submission already exists for this driver on this date.']},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                leave = serializer.save(created_by=request.user, status=DriverLeave.Status.ACTIVE)
        except IntegrityError:
            return Response(
                {'non_field_errors': ['An active leave already exists for this driver on this date.']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(DriverLeaveSerializer(leave).data, status=status.HTTP_201_CREATED)


class DriverLeaveCancelView(APIView):
    """Admin-only soft cancel of an ACTIVE leave."""
    permission_classes = [IsAdminUserRole]

    def post(self, request, pk):
        with transaction.atomic():
            leave = DriverLeave.objects.select_related('driver__user', 'created_by', 'cancelled_by').filter(pk=pk).first()
            if not leave:
                return Response({'detail': 'Leave record not found.'}, status=status.HTTP_404_NOT_FOUND)
            if leave.status == DriverLeave.Status.CANCELLED:
                return Response({'detail': 'Leave is already cancelled.'}, status=status.HTTP_400_BAD_REQUEST)
            leave.status = DriverLeave.Status.CANCELLED
            leave.cancelled_by = request.user
            leave.cancelled_at = timezone.now()
            leave.save(update_fields=['status', 'cancelled_by', 'cancelled_at'])
        return Response(DriverLeaveSerializer(leave).data, status=status.HTTP_200_OK)
