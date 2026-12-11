from django.core.management.base import BaseCommand, CommandError

from fuhrpark.ldap import AdFehler, ad_abgleich


class Command(BaseCommand):
    help = "Gleicht die Mitarbeiter mit der AD-Gruppe 'Fuhrpark Mitarbeiter' ab."

    def handle(self, *args, **options):
        try:
            statistik = ad_abgleich()
        except AdFehler as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"AD-Abgleich: {statistik}"))
