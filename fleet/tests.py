from decimal import Decimal
from django.test import TestCase
from .calculations import compute_daily_breakdown, compute_fixed_rent

class FormulaCalculationTests(TestCase):
    def test_basic_formula_positive_gpay(self):
        """
        Scenario 1: Driver collects high passenger cash, owes TourBee money via GPay
        A = 5000 (Earnings)
        B = 4000 (Passenger Cash collected)
        E = 1000 (CNG)
        D = 500 (Other Expenses)
        F = 100 (Refund)

        1. Wallet Difference: C = A - B = 5000 - 4000 = 1000.00
        2. Net Profit: G = A - E - D = 5000 - 1000 - 500 = 3500.00
        3. Driver Salary (50%): 3500 / 2 = 1750.00
        4. TourBee Share (50%): 3500 / 2 = 1750.00
        5. Settlement Base: H = TourBee Share = 1750.00
        6. Amount After Wallet: I = 1750 - 1000 = 750.00
        7. Final GPay Amount: J = 750 - 100 = 650.00 (Positive -> Driver pays TourBee)
        """
        res = compute_daily_breakdown(
            total_uber_earnings='5000.00',
            passenger_cash_collected='4000.00',
            expenses='500.00',
            cng_expense='1000.00',
            refund='100.00'
        )
        self.assertEqual(res['wallet_difference'], Decimal('1000.00'))
        self.assertEqual(res['profit_amount'], Decimal('3500.00'))
        self.assertEqual(res['driver_salary'], Decimal('1750.00'))
        self.assertEqual(res['tourbee_share'], Decimal('1750.00'))
        self.assertEqual(res['amount_after_wallet'], Decimal('750.00'))
        self.assertEqual(res['final_gpay_amount'], Decimal('650.00'))

        # Also verify legacy field aliases
        self.assertEqual(res['C'], Decimal('1000.00'))
        self.assertEqual(res['G'], Decimal('3500.00'))
        self.assertEqual(res['driver_share'], Decimal('1750.00'))
        self.assertEqual(res['company_share'], Decimal('1750.00'))
        self.assertEqual(res['H'], Decimal('1750.00'))
        self.assertEqual(res['I'], Decimal('750.00'))
        self.assertEqual(res['J'], Decimal('650.00'))

    def test_negative_gpay_when_company_owes_driver(self):
        """
        Scenario 2: Driver collected low cash, Uber will deposit money to TourBee,
        TourBee owes driver the difference.
        A = 5000 (Earnings)
        B = 2000 (Cash collected)
        E = 1000 (CNG)
        D = 500 (Expenses)
        F = 100 (Refund)

        1. Wallet Difference: C = 5000 - 2000 = 3000.00
        2. Net Profit: G = 5000 - 1000 - 500 = 3500.00
        3. Driver Salary: 1750.00
        4. TourBee Share: 1750.00
        5. Settlement Base: H = 1750.00
        6. Amount After Wallet: I = 1750 - 3000 = -1250.00
        7. Final GPay Amount: J = -1250 - 100 = -1350.00 (Negative -> Company owes driver)
        """
        res = compute_daily_breakdown(
            total_uber_earnings='5000.00',
            passenger_cash_collected='2000.00',
            expenses='500.00',
            cng_expense='1000.00',
            refund='100.00'
        )
        self.assertEqual(res['wallet_difference'], Decimal('3000.00'))
        self.assertEqual(res['profit_amount'], Decimal('3500.00'))
        self.assertEqual(res['driver_salary'], Decimal('1750.00'))
        self.assertEqual(res['tourbee_share'], Decimal('1750.00'))
        self.assertEqual(res['amount_after_wallet'], Decimal('-1250.00'))
        self.assertEqual(res['final_gpay_amount'], Decimal('-1350.00'))
        self.assertEqual(res['J'], Decimal('-1350.00'))

    def test_negative_wallet_difference(self):
        """
        Scenario 3: Driver collected more cash than total Uber earnings (due to tips/adjustments)
        A = 4000
        B = 5000
        C = 4000 - 5000 = -1000 (Negative wallet difference)
        E = 800 (CNG)
        D = 400 (Expenses)
        F = 50 (Refund)

        Net Profit: G = 4000 - 800 - 400 = 2800.00
        TourBee Share: 1400.00
        Amount After Wallet: 1400 - (-1000) = 2400.00
        Final GPay Amount: 2400 - 50 = 2350.00
        """
        res = compute_daily_breakdown(
            total_uber_earnings='4000.00',
            passenger_cash_collected='5000.00',
            expenses='400.00',
            cng_expense='800.00',
            refund='50.00'
        )
        self.assertEqual(res['wallet_difference'], Decimal('-1000.00'))
        self.assertEqual(res['profit_amount'], Decimal('2800.00'))
        self.assertEqual(res['driver_salary'], Decimal('1400.00'))
        self.assertEqual(res['tourbee_share'], Decimal('1400.00'))
        self.assertEqual(res['amount_after_wallet'], Decimal('2400.00'))
        self.assertEqual(res['final_gpay_amount'], Decimal('2350.00'))

    def test_zero_wallet_difference(self):
        """
        Scenario 4: Passenger Cash exactly equals Total Uber Earnings
        A = 3000, B = 3000 => C = 0
        E = 600, D = 300, F = 0
        Net Profit: 3000 - 600 - 300 = 2100.00
        TourBee Share: 1050.00
        Amount After Wallet: 1050 - 0 = 1050.00
        Final GPay Amount: 1050 - 0 = 1050.00
        """
        res = compute_daily_breakdown(
            total_uber_earnings='3000.00',
            passenger_cash_collected='3000.00',
            expenses='300.00',
            cng_expense='600.00',
            refund='0.00'
        )
        self.assertEqual(res['wallet_difference'], Decimal('0.00'))
        self.assertEqual(res['profit_amount'], Decimal('2100.00'))
        self.assertEqual(res['driver_salary'], Decimal('1050.00'))
        self.assertEqual(res['tourbee_share'], Decimal('1050.00'))
        self.assertEqual(res['final_gpay_amount'], Decimal('1050.00'))

    def test_fixed_rent_half_day(self):
        rent = compute_fixed_rent('HALF_DAY')
        self.assertEqual(rent, Decimal('650.00'))

    def test_fixed_rent_full_day(self):
        rent = compute_fixed_rent('FULL_DAY')
        self.assertEqual(rent, Decimal('1200.00'))


class SerializerIdTranslationTests(TestCase):
    """
    Verify that DailyCalculationSerializer.to_internal_value translates
    an apps.drivers.Driver pk / apps.vehicles.Vehicle pk to the
    corresponding fleet.DriverProfile pk / fleet.Vehicle pk, and raises
    a clear 400 when no matching fleet record exists.
    No records are modified; get_or_create is NOT used.
    """

    def setUp(self):
        from django.contrib.auth import get_user_model
        from apps.drivers.models import Driver as AppDriver
        from apps.vehicles.models import Vehicle as AppVehicle
        from fleet.models import DriverProfile, Vehicle as FleetVehicle

        User = get_user_model()

        # Create user + AppDriver. Driver.save() automatically creates a
        # fleet.DriverProfile via its save() hook, so we just fetch it.
        self.user = User.objects.create_user(
            username='test_driver_xlat',
            password='testpass',
            role='DRIVER',
        )
        self.app_driver = AppDriver.objects.create(
            user=self.user,
            driver_type='PROFIT_SHARING',
            license_number='TMP-TEST-XLAT01',
        )
        # Fetch the profile that was auto-created by Driver.save()
        self.fleet_profile = DriverProfile.objects.filter(user=self.user).first()
        if self.fleet_profile is None:
            # Fallback: create manually if the hook is not active in test mode
            self.fleet_profile = DriverProfile.objects.create(
                user=self.user,
                license_number='TMP-TEST-XLAT01',
                payment_mode='REVENUE_SHARING',
            )

        # Create AppVehicle. Vehicle.save() auto-creates the fleet.Vehicle
        # via its save() hook; just fetch it afterwards.
        self.app_vehicle = AppVehicle.objects.create(
            registration_number='KL-99-ZZ-0001',
            make='Test',
            model='Car',
            year=2023,
        )
        self.fleet_vehicle = FleetVehicle.objects.filter(
            registration_number='KL-99-ZZ-0001'
        ).first()
        if self.fleet_vehicle is None:
            self.fleet_vehicle = FleetVehicle.objects.create(
                registration_number='KL-99-ZZ-0001',
                make='Test',
                model='Car',
                year=2023,
                is_active=True,
            )

    def _serializer(self):
        from fleet.serializers import DailyCalculationSerializer
        return DailyCalculationSerializer()

    def test_driver_id_translates_to_fleet_profile(self):
        """
        Sending apps.drivers.Driver.pk should be silently remapped to
        the fleet.DriverProfile.pk for the same user; no 400 should be
        raised for the driver field.
        """
        s = self._serializer()
        data = {'driver': self.app_driver.id}
        try:
            s.to_internal_value(data)
        except Exception as exc:
            from rest_framework.exceptions import ValidationError
            if not isinstance(exc, ValidationError):
                raise
            # Only vehicle/date/etc may be missing — driver must NOT be in errors.
            self.assertNotIn('driver', exc.detail,
                             f"driver field raised unexpected error: {exc.detail.get('driver')}")

    def test_vehicle_id_translates_to_fleet_vehicle(self):
        """
        Sending apps.vehicles.Vehicle.pk should be silently remapped to
        the fleet.Vehicle.pk that shares the same registration_number;
        no 400 should be raised for the vehicle field.
        """
        s = self._serializer()
        data = {'vehicle': self.app_vehicle.id}
        try:
            s.to_internal_value(data)
        except Exception as exc:
            from rest_framework.exceptions import ValidationError
            if not isinstance(exc, ValidationError):
                raise
            # Only other required fields may be missing — vehicle must NOT be in errors.
            self.assertNotIn('vehicle', exc.detail,
                             f"vehicle field raised unexpected error: {exc.detail.get('vehicle')}")

    def test_driver_with_no_fleet_profile_returns_400(self):
        """A driver id that has no matching DriverProfile returns a clear 400."""
        from rest_framework.exceptions import ValidationError as DRFValidationError
        s = self._serializer()
        with self.assertRaises(DRFValidationError) as ctx:
            s.to_internal_value({'driver': 999999})
        self.assertIn('driver', ctx.exception.detail)

    def test_vehicle_with_no_fleet_record_returns_400(self):
        """A vehicle id that has no matching fleet.Vehicle returns a clear 400."""
        from rest_framework.exceptions import ValidationError as DRFValidationError
        s = self._serializer()
        with self.assertRaises(DRFValidationError) as ctx:
            s.to_internal_value({'vehicle': 999999})
        self.assertIn('vehicle', ctx.exception.detail)


class DashboardDriverCountTests(TestCase):
    def test_dashboard_counts_all_3_active_drivers_and_excludes_inactive(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIRequestFactory, force_authenticate
        from apps.drivers.models import Driver
        from fleet.models import DriverProfile
        from fleet.views import fleet_dashboard

        User = get_user_model()
        admin = User.objects.create_user(username='adm_cnt', email='adm_cnt@tourbee.in', password='p', role='ADMIN')
        u1 = User.objects.create_user(username='d1', email='d1@tourbee.in', password='p', role='DRIVER')
        u2 = User.objects.create_user(username='d2', email='d2@tourbee.in', password='p', role='DRIVER')
        u3 = User.objects.create_user(username='d3', email='d3@tourbee.in', password='p', role='DRIVER')
        u4 = User.objects.create_user(username='d4', email='d4@tourbee.in', password='p', role='DRIVER')

        Driver.objects.create(user=u1, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='L1', is_active=True)
        Driver.objects.create(user=u2, driver_type=Driver.DriverType.DAILY_RENT, license_number='L2', is_active=True)
        d3 = Driver.objects.create(user=u3, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='L3', is_active=True)
        Driver.objects.create(user=u4, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='L4', is_active=False)

        # Simulate out-of-sync DriverProfile (missing 3rd driver)
        DriverProfile.objects.filter(user=d3.user).delete()

        req = APIRequestFactory().get('/api/fleet/dashboard/')
        force_authenticate(req, user=admin)
        resp = fleet_dashboard(req)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['active_drivers_count'], 3)
        self.assertEqual(resp.data['drivers_50_mode_count'], 2)
        self.assertEqual(resp.data['drivers_rent_mode_count'], 1)

    def test_driver_save_syncs_driver_profile_on_create_and_update_without_recursion(self):
        from django.contrib.auth import get_user_model
        from apps.drivers.models import Driver
        from fleet.models import DriverProfile, PaymentModeChoices

        User = get_user_model()
        u = User.objects.create_user(username='sync_drv', email='sync_drv@tourbee.in', password='p', role='DRIVER')
        d = Driver.objects.create(user=u, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='SYNC-1', is_active=True)
        fp = DriverProfile.objects.get(user=u)
        self.assertEqual(fp.payment_mode, PaymentModeChoices.REVENUE_SHARING)
        self.assertTrue(fp.is_active)

        d.driver_type = Driver.DriverType.DAILY_RENT
        d.is_active = False
        d.save()
        fp.refresh_from_db()
        self.assertEqual(fp.payment_mode, PaymentModeChoices.FIXED_RENT)
        self.assertFalse(fp.is_active)

    def test_create_driver_api_creates_both_records_updates_dashboard_and_allows_login(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        from apps.drivers.models import Driver
        from fleet.models import DriverProfile

        User = get_user_model()
        admin = User.objects.create_user(username='adm_e2e', email='adm_e2e@tourbee.in', password='p', role='ADMIN')
        client = APIClient()
        client.force_authenticate(user=admin)

        before_dash = client.get('/api/fleet/dashboard/').data['active_drivers_count']
        res = client.post('/api/drivers/', {
            'username': 'aks_test',
            'password': 'DriverPass@2026',
            'first_name': 'Aks',
            'driver_type': 'PROFIT_SHARING',
        }, format='json')
        self.assertEqual(res.status_code, 201)

        u = User.objects.get(username='aks_test')
        self.assertTrue(Driver.objects.filter(user=u).exists())
        self.assertTrue(DriverProfile.objects.filter(user=u).exists())

        after_dash = client.get('/api/fleet/dashboard/').data['active_drivers_count']
        self.assertEqual(after_dash, before_dash + 1)

        anon = APIClient()
        login_res = anon.post('/api/auth/login/', {'username': 'aks_test', 'password': 'DriverPass@2026'}, format='json')
        self.assertEqual(login_res.status_code, 200)
        self.assertIn('access', login_res.data)

        from fleet.models import Vehicle as FleetVehicle
        veh = FleetVehicle.objects.create(registration_number='KL07TB0001', make='Maruti', model='WagonR', year=2024)
        drv_client = APIClient()
        drv_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")
        sub_res = drv_client.post('/api/fleet/calculations/', {
            'vehicle': veh.id,
            'date': '2026-12-11',
            'A': '2000.00',
            'B': '500.00',
            'D': '200.00',
            'E': '300.00',
            'F': '0.00',
        }, format='json')
        self.assertEqual(sub_res.status_code, 201)

    def test_delete_driver_deactivates_and_preserves_financials(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        from apps.drivers.models import Driver
        from fleet.models import DriverProfile, DailyCalculation, Vehicle as FleetVehicle

        User = get_user_model()
        admin = User.objects.create_user(username='adm_del', email='adm_del@tourbee.in', password='p', role='ADMIN')
        u = User.objects.create_user(username='drv_del', email='drv_del@tourbee.in', password='DriverPass@2026', role='DRIVER')
        d = Driver.objects.create(user=u, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='DEL-1', is_active=True)
        fp = DriverProfile.objects.get(user=u)
        veh = FleetVehicle.objects.create(registration_number='KL07DEL01', make='Maruti', model='WagonR', year=2024)
        DailyCalculation.objects.create(driver=fp, vehicle=veh, date='2026-12-10', A=1000, B=200, D=100, E=100, F=0)

        client = APIClient()
        client.force_authenticate(user=admin)
        del_res = client.delete(f'/api/drivers/{d.id}/')
        self.assertEqual(del_res.status_code, 204)

        d.refresh_from_db()
        fp.refresh_from_db()
        u.refresh_from_db()
        self.assertFalse(d.is_active)
        self.assertFalse(fp.is_active)
        self.assertFalse(u.is_active)

        dash = client.get('/api/fleet/dashboard/').data
        self.assertEqual(dash['active_drivers_count'], 0)
        from decimal import Decimal
        self.assertEqual(Decimal(dash['total_daily_uber_earnings']), Decimal('1000.00'))

        login_res = APIClient().post('/api/auth/login/', {'username': 'drv_del', 'password': 'DriverPass@2026'}, format='json')
        self.assertEqual(login_res.status_code, 401)

    def test_reactivate_driver_restores_profile_and_login(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        from apps.drivers.models import Driver
        from fleet.models import DriverProfile

        User = get_user_model()
        admin = User.objects.create_user(username='adm_re', email='adm_re@tourbee.in', password='p', role='ADMIN')
        u = User.objects.create_user(username='drv_re', email='drv_re@tourbee.in', password='DriverPass@2026', role='DRIVER')
        d = Driver.objects.create(user=u, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='RE-1', is_active=True)

        client = APIClient()
        client.force_authenticate(user=admin)
        self.assertEqual(client.delete(f'/api/drivers/{d.id}/').status_code, 204)

        patch_res = client.patch(f'/api/drivers/{d.id}/', {'is_active': True}, format='json')
        self.assertEqual(patch_res.status_code, 200)

        d.refresh_from_db()
        fp = DriverProfile.objects.get(user=u)
        u.refresh_from_db()
        self.assertTrue(d.is_active)
        self.assertTrue(fp.is_active)
        self.assertTrue(u.is_active)

        login_res = APIClient().post('/api/auth/login/', {'username': 'drv_re', 'password': 'DriverPass@2026'}, format='json')
        self.assertEqual(login_res.status_code, 200)


class OptimizationVerificationTests(TestCase):
    def test_paid_company_map_matches_fallback_json_and_constant_queries(self):
        from datetime import date, timedelta
        from decimal import Decimal
        from django.contrib.auth import get_user_model
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from rest_framework.test import APIClient, APIRequestFactory
        from apps.drivers.models import Driver
        from fleet.models import (
            CompanyPayment, DailyCalculation, DriverProfile,
            PaymentModeChoices, PaymentStatusChoices, Vehicle as FleetVehicle,
        )
        from fleet.serializers import DailyCalculationSerializer
        from fleet.views import _build_daily_calc_context

        User = get_user_model()
        admin = User.objects.create_user(username='adm_opt', email='adm_opt@tourbee.in', password='p', role='ADMIN')
        u = User.objects.create_user(username='drv_opt', email='drv_opt@tourbee.in', password='p', role='DRIVER')
        Driver.objects.create(user=u, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='OPT-1', is_active=True)
        fp = DriverProfile.objects.get(user=u)
        veh = FleetVehicle.objects.create(registration_number='KL07OPT01', make='Maruti', model='WagonR', year=2024)

        # Create 4 scenarios: PAID, PENDING unpaid, PENDING with multiple partial payments, and J=0
        c_paid = DailyCalculation.objects.create(
            driver=fp, vehicle=veh, date=date(2026, 12, 1), A=1000, B=200, D=100, E=100, F=0,
            status=PaymentStatusChoices.PAID,
        )
        c_unpaid = DailyCalculation.objects.create(
            driver=fp, vehicle=veh, date=date(2026, 12, 2), A=1000, B=200, D=100, E=100, F=0,
            status=PaymentStatusChoices.PENDING,
        )
        c_partial = DailyCalculation.objects.create(
            driver=fp, vehicle=veh, date=date(2026, 12, 3), A=1000, B=200, D=100, E=100, F=0,
            status=PaymentStatusChoices.PENDING,
        )
        CompanyPayment.objects.create(
            driver=fp, vehicle=veh, daily_calculation=c_partial,
            amount=Decimal('50.00'), date=date(2026, 12, 3), status=PaymentStatusChoices.PAID,
        )
        CompanyPayment.objects.create(
            driver=fp, vehicle=veh, daily_calculation=c_partial,
            amount=Decimal('25.00'), date=date(2026, 12, 3), status=PaymentStatusChoices.PAID,
        )
        c_zero = DailyCalculation.objects.create(
            driver=fp, vehicle=veh, date=date(2026, 12, 4), A=0, B=0, D=0, E=0, F=0,
            status=PaymentStatusChoices.PENDING,
        )

        # Verify exact JSON parity between batched context and fallback (no context)
        items = [c_paid, c_unpaid, c_partial, c_zero]
        req = APIRequestFactory().get('/api/fleet/calculations/')
        batch_ctx = _build_daily_calc_context(items)
        batch_ctx['request'] = req
        batched_json = DailyCalculationSerializer(items, many=True, context=batch_ctx).data
        fallback_json = DailyCalculationSerializer(items, many=True, context={'request': req}).data
        self.assertEqual(batched_json, fallback_json)
        self.assertEqual(batched_json[0]['remaining_payment'], '0.00')
        self.assertEqual(batched_json[2]['remaining_payment'], f"{max(Decimal('0.00'), c_partial.J - Decimal('75.00')):.2f}")
        self.assertEqual(batched_json[3]['remaining_payment'], '0.00')

        # Add 21 more rows (25 total) and verify query counts stay constant
        for i in range(5, 26):
            DailyCalculation.objects.create(
                driver=fp, vehicle=veh, date=date(2026, 11, 1) + timedelta(days=i),
                A=1000, B=500, D=100, E=100, F=0, status=PaymentStatusChoices.PENDING,
            )

        client = APIClient()
        # Verify GZipMiddleware does not break 401 auth
        unauth = client.get('/api/fleet/dashboard/', HTTP_ACCEPT_ENCODING='gzip')
        self.assertEqual(unauth.status_code, 401)

        client.force_authenticate(user=admin)
        with CaptureQueriesContext(connection) as ctx_dash:
            r_dash = client.get('/api/fleet/dashboard/', HTTP_ACCEPT_ENCODING='gzip')
        self.assertEqual(r_dash.status_code, 200)
        self.assertEqual(len(ctx_dash), 7)

        with CaptureQueriesContext(connection) as ctx_calc:
            r_calc = client.get('/api/fleet/calculations/', HTTP_ACCEPT_ENCODING='gzip')
        self.assertEqual(r_calc.status_code, 200)
        self.assertEqual(len(ctx_calc), 5)


class DashboardSubmissionsFilterTests(TestCase):
    def test_recent_submissions_driver_and_date_filters(self):
        from datetime import date
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        from apps.drivers.models import Driver
        from fleet.models import DailyCalculation, DriverProfile, Vehicle as FleetVehicle

        User = get_user_model()
        admin = User.objects.create_user(username='adm_flt', email='adm_flt@tourbee.in', password='p', role='ADMIN')
        u_extra = User.objects.create_user(username='drv_extra', email='drv_extra@tourbee.in', password='p', role='DRIVER')
        # Create an orphan DriverProfile first so Driver.id != DriverProfile.id
        DriverProfile.objects.create(user=u_extra, license_number='ORPH-FLT')

        u1 = User.objects.create_user(username='drv_flt1', email='drv_flt1@tourbee.in', password='p', role='DRIVER')
        u2 = User.objects.create_user(username='drv_flt2', email='drv_flt2@tourbee.in', password='p', role='DRIVER')
        u3 = User.objects.create_user(username='drv_flt3', email='drv_flt3@tourbee.in', password='p', role='DRIVER')
        d1 = Driver.objects.create(user=u1, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='FLT-1', is_active=True)
        d2 = Driver.objects.create(user=u2, driver_type=Driver.DriverType.DAILY_RENT, license_number='FLT-2', is_active=True)
        d3 = Driver.objects.create(user=u3, driver_type=Driver.DriverType.PROFIT_SHARING, license_number='FLT-3', is_active=True)
        fp1 = DriverProfile.objects.get(user=u1)
        fp2 = DriverProfile.objects.get(user=u2)
        fp3 = DriverProfile.objects.get(user=u3)
        self.assertNotEqual(d1.id, fp1.id)

        veh = FleetVehicle.objects.create(registration_number='KL07FLT01', make='Maruti', model='WagonR', year=2024)
        DailyCalculation.objects.create(driver=fp1, vehicle=veh, date=date(2026, 11, 1), A=1000, B=500, D=100, E=100, F=0)
        DailyCalculation.objects.create(driver=fp1, vehicle=veh, date=date(2026, 12, 1), A=1200, B=600, D=100, E=100, F=0)
        DailyCalculation.objects.create(driver=fp2, vehicle=veh, date=date(2026, 12, 1), A=800, B=400, D=100, E=100, F=0)
        DailyCalculation.objects.create(driver=fp3, vehicle=veh, date=date(2026, 10, 15), A=900, B=300, D=100, E=100, F=0)

        client = APIClient()
        client.force_authenticate(user=admin)

        # 1. All Drivers + All Dates
        r_all = client.get('/api/fleet/dashboard/')
        self.assertEqual(len(r_all.data['recent_submissions']), 4)

        # 2. Each of 3 individual drivers (passing Driver.id) + All Dates
        r_d1_all = client.get(f'/api/fleet/dashboard/?driver={d1.id}')
        self.assertEqual(len(r_d1_all.data['recent_submissions']), 2)
        self.assertTrue(all(s['driver'] == fp1.id for s in r_d1_all.data['recent_submissions']))

        r_d2_all = client.get(f'/api/fleet/dashboard/?driver={d2.id}')
        self.assertEqual(len(r_d2_all.data['recent_submissions']), 1)
        self.assertEqual(r_d2_all.data['recent_submissions'][0]['driver'], fp2.id)

        r_d3_all = client.get(f'/api/fleet/dashboard/?driver={d3.id}')
        self.assertEqual(len(r_d3_all.data['recent_submissions']), 1)
        self.assertEqual(r_d3_all.data['recent_submissions'][0]['driver'], fp3.id)

        # 3. One Driver + One Date
        r_d1_date = client.get(f'/api/fleet/dashboard/?driver={d1.id}&date=2026-12-01')
        self.assertEqual(len(r_d1_date.data['recent_submissions']), 1)

        # 4. All Drivers + One Date
        r_all_date = client.get('/api/fleet/dashboard/?date=2026-12-01')
        self.assertEqual(len(r_all_date.data['recent_submissions']), 2)

        # 5. Reset Filters
        r_reset = client.get('/api/fleet/dashboard/')
        self.assertEqual(len(r_reset.data['recent_submissions']), 4)
