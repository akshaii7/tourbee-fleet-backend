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


class LeaveBlocksSubmissionTests(TestCase):
    def setUp(self):
        from fleet.models import DriverProfile, Vehicle as FleetVehicle
        self.admin = User.objects.create_user(username='lb_admin', email='lb_admin@tourbee.in', password='p', role='ADMIN', is_staff=True)
        self.u1 = User.objects.create_user(username='lb_drv1', email='lb_drv1@tourbee.in', password='p', role='DRIVER')
        self.d1 = Driver.objects.create(user=self.u1, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='LB-1', is_active=True)
        self.fp1 = DriverProfile.objects.get(user=self.u1)
        self.veh = FleetVehicle.objects.create(registration_number='KL07LB01', make='Maruti', model='WagonR', year=2024)
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.drv_client = APIClient()
        self.drv_client.force_authenticate(user=self.u1)

    def test_50_submission_blocked_on_active_leave_for_driver_and_admin(self):
        DriverLeave.objects.create(driver=self.d1, leave_date=date(2026, 12, 18), reason='Secret medical reason', status=DriverLeave.Status.ACTIVE)
        payload = {'vehicle': self.veh.id, 'date': '2026-12-18', 'A': '1000.00', 'B': '200.00', 'D': '100.00', 'E': '100.00', 'F': '0.00'}

        r_drv = self.drv_client.post('/api/fleet/calculations/', payload, format='json')
        self.assertEqual(r_drv.status_code, 400)
        self.assertIn('Driver is on leave on this date. Cancel the leave to submit.', str(r_drv.data))
        self.assertNotIn('Secret medical reason', str(r_drv.data))

        r_adm = self.admin_client.post('/api/fleet/calculations/', {**payload, 'driver': self.fp1.id}, format='json')
        self.assertEqual(r_adm.status_code, 400)

        # Fixed Daily Rent is NOT blocked
        r_rent = self.admin_client.post('/api/fleet/calculations/', {
            'driver': self.fp1.id, 'vehicle': self.veh.id, 'date': '2026-12-18',
            'payment_mode': 'FIXED_RENT', 'working_day_type': 'FULL_DAY',
        }, format='json')
        self.assertEqual(r_rent.status_code, 201)

    def test_cancelled_leave_allows_submission_and_normal_submission_works(self):
        lv = DriverLeave.objects.create(driver=self.d1, leave_date=date(2026, 12, 19), status=DriverLeave.Status.CANCELLED)
        r = self.drv_client.post('/api/fleet/calculations/', {
            'vehicle': self.veh.id, 'date': '2026-12-19', 'A': '1000.00', 'B': '200.00', 'D': '100.00', 'E': '100.00', 'F': '0.00',
        }, format='json')
        self.assertEqual(r.status_code, 201)

    def test_update_date_onto_leave_blocked_but_amount_edit_on_leave_date_allowed(self):
        from fleet.models import DailyCalculation, PaymentModeChoices
        DriverLeave.objects.create(driver=self.d1, leave_date=date(2026, 12, 20), status=DriverLeave.Status.ACTIVE)
        calc = DailyCalculation.objects.create(
            driver=self.fp1, vehicle=self.veh, date=date(2026, 12, 21),
            payment_mode=PaymentModeChoices.REVENUE_SHARING, A=1000, B=200, D=100, E=100, F=0,
        )
        # Moving date onto leave date -> 400
        r_move = self.admin_client.patch(f'/api/fleet/calculations/{calc.id}/', {'date': '2026-12-20'}, format='json')
        self.assertEqual(r_move.status_code, 400)

        # Existing submission already on leave date -> editing A still works (200)
        calc_on_leave = DailyCalculation.objects.create(
            driver=self.fp1, vehicle=self.veh, date=date(2026, 12, 20),
            payment_mode=PaymentModeChoices.REVENUE_SHARING, A=1000, B=200, D=100, E=100, F=0,
        )
        r_edit = self.admin_client.patch(f'/api/fleet/calculations/{calc_on_leave.id}/', {'A': '1500.00'}, format='json')
        self.assertEqual(r_edit.status_code, 200)

    def test_marking_leave_on_existing_50_submission_returns_400(self):
        from fleet.models import DailyCalculation, PaymentModeChoices
        DailyCalculation.objects.create(
            driver=self.fp1, vehicle=self.veh, date=date(2026, 12, 22),
            payment_mode=PaymentModeChoices.REVENUE_SHARING, A=1000, B=200, D=100, E=100, F=0,
        )
        r = self.admin_client.post('/api/leaves/', {'driver': self.d1.id, 'leave_date': '2026-12-22'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_django_admin_form_validation(self):
        from fleet.admin import DailyCalculationAdminForm
        DriverLeave.objects.create(driver=self.d1, leave_date=date(2026, 12, 23), status=DriverLeave.Status.ACTIVE)
        form = DailyCalculationAdminForm(data={
            'driver': self.fp1.id, 'vehicle': self.veh.id, 'date': '2026-12-23',
            'payment_mode': 'REVENUE_SHARING', 'working_day_type': 'FULL_DAY',
            'A': '1000.00', 'B': '200.00', 'D': '100.00', 'E': '100.00', 'F': '0.00', 'status': 'PENDING',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('Driver is on leave on this date. Cancel the leave to submit.', str(form.errors))
