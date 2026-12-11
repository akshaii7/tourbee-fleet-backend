from django.core.management.base import BaseCommand
from django.db import transaction

from apps.drivers.models import Driver
from fleet.models import DriverProfile


class Command(BaseCommand):
    help = 'List or repair Driver records that are missing a corresponding fleet.DriverProfile.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Only list drivers missing a DriverProfile without modifying the database.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        existing_user_ids = set(DriverProfile.objects.values_list('user_id', flat=True))
        missing_drivers = list(
            Driver.objects.exclude(user_id__in=existing_user_ids).select_related('user', 'assigned_vehicle')
        )

        if not missing_drivers:
            self.stdout.write(self.style.SUCCESS('No drivers are missing a DriverProfile.'))
            return

        for d in missing_drivers:
            self.stdout.write(f'Missing DriverProfile: driver_id={d.id}, user_id={d.user_id}, is_active={d.is_active}')

        if dry_run:
            self.stdout.write(self.style.WARNING(f'Dry run complete: {len(missing_drivers)} driver(s) would be repaired.'))
            return

        with transaction.atomic():
            for d in missing_drivers:
                d.save()

        self.stdout.write(self.style.SUCCESS(f'Repaired {len(missing_drivers)} driver(s).'))
