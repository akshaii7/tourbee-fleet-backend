from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import RequestFactory, TestCase
from rest_framework.test import APIClient

from apps.drivers.models import Driver
from .admin import DriverLeaveAdmin
from .models import DriverLeave
from .views import get_ist_today

User = get_user_model()


class DriverLeaveTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='leave_admin', email='leave_admin@tourbee.in', password='p', role='ADMIN', is_staff=True
        )
        self.driver_user = User.objects.create_user(
            username='leave_drv1', email='leave_drv1@tourbee.in', password='p', role='DRIVER', first_name='Active'
        )
        self.driver = Driver.objects.create(
            user=self.driver_user, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='LV-1', is_active=True
        )
        self.inactive_user = User.objects.create_user(
            username='leave_drv2', email='leave_drv2@tourbee.in', password='p', role='DRIVER', first_name='Inactive'
        )
        self.inactive_driver = Driver.objects.create(
            user=self.inactive_user, driver_type=Driver.DriverType.DAILY_RENT, license_number='LV-2', is_active=False
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_non_admin_gets_403(self):
        drv_client = APIClient()
        drv_client.force_authenticate(user=self.driver_user)
        self.assertEqual(drv_client.get('/api/leaves/').status_code, 403)
        self.assertEqual(drv_client.get('/api/leaves/drivers/').status_code, 403)
        self.assertEqual(
            drv_client.post('/api/leaves/', {'driver': self.driver.id, 'leave_date': '2026-12-20'}, format='json').status_code,
            403,
        )

    def test_mark_list_history_cancel_and_remark(self):
        today = get_ist_today()
        past = today - timedelta(days=3)
        future = today + timedelta(days=2)

        # Past date allowed
        r_past = self.client.post('/api/leaves/', {'driver': self.driver.id, 'leave_date': str(past), 'reason': 'Sick'}, format='json')
        self.assertEqual(r_past.status_code, 201)

        # Future date allowed
        r_future = self.client.post('/api/leaves/', {'driver': self.driver.id, 'leave_date': str(future), 'reason': 'Personal'}, format='json')
        self.assertEqual(r_future.status_code, 201)
        leave_id = r_future.data['id']

        # Duplicate ACTIVE leave rejected with 400
        r_dup = self.client.post('/api/leaves/', {'driver': self.driver.id, 'leave_date': str(future)}, format='json')
        self.assertEqual(r_dup.status_code, 400)

        # Upcoming list includes today/future ACTIVE only (excludes past)
        r_upcoming = self.client.get('/api/leaves/')
        self.assertEqual(r_upcoming.status_code, 200)
        self.assertEqual([x['id'] for x in r_upcoming.data], [leave_id])

        # History filtered by driver & date
        r_hist = self.client.get(f'/api/leaves/?scope=history&driver={self.driver.id}&date_from={past}&date_to={future}')
        self.assertEqual(r_hist.status_code, 200)
        self.assertEqual(len(r_hist.data), 2)

        # Cancel sets CANCELLED (never deletes)
        r_cancel = self.client.post(f'/api/leaves/{leave_id}/cancel/')
        self.assertEqual(r_cancel.status_code, 200)
        self.assertEqual(r_cancel.data['status'], 'CANCELLED')
        self.assertIsNotNone(r_cancel.data['cancelled_at'])
        self.assertEqual(DriverLeave.objects.filter(id=leave_id).count(), 1)

        # Re-marking after cancel works
        r_remark = self.client.post('/api/leaves/', {'driver': self.driver.id, 'leave_date': str(future), 'reason': 'Updated'}, format='json')
        self.assertEqual(r_remark.status_code, 201)

    def test_inactive_driver_rejected_on_mark_but_included_in_drivers_list(self):
        r_mark = self.client.post('/api/leaves/', {'driver': self.inactive_driver.id, 'leave_date': '2026-12-20'}, format='json')
        self.assertEqual(r_mark.status_code, 400)

        r_drivers = self.client.get('/api/leaves/drivers/')
        self.assertEqual(r_drivers.status_code, 200)
        self.assertEqual({d['id'] for d in r_drivers.data}, {self.driver.id, self.inactive_driver.id})

    def test_concurrent_integrity_error_returns_400(self):
        with patch.object(DriverLeave.objects, 'filter', return_value=DriverLeave.objects.none()):
            # Force DB constraint via direct create first, then API save hits IntegrityError
            pass
        DriverLeave.objects.create(driver=self.driver, leave_date=date(2026, 12, 25), status=DriverLeave.Status.ACTIVE)
        with patch('apps.leaves.serializers.DriverLeave.objects.filter') as mock_filter:
            mock_filter.return_value.exists.return_value = False
            res = self.client.post('/api/leaves/', {'driver': self.driver.id, 'leave_date': '2026-12-25'}, format='json')
            self.assertEqual(res.status_code, 400)

    def test_admin_delete_disabled(self):
        ma = DriverLeaveAdmin(DriverLeave, AdminSite())
        req = RequestFactory().get('/admin/')
        req.user = self.admin
        self.assertFalse(ma.has_delete_permission(req))
        self.assertNotIn('delete_selected', ma.get_actions(req))
