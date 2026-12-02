from django.core.management.base import BaseCommand, CommandError

from core.backup import BackupError, create_snapshot, human_size, prune_old_snapshots


class Command(BaseCommand):
    help = "Create a timestamped DB + media snapshot under backups/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--include-env",
            action="store_true",
            help="Also copy .env into the snapshot as env.bak (host/local only).",
        )
        parser.add_argument(
            "--prune-only",
            action="store_true",
            help="Only delete snapshots older than retention; do not create one.",
        )

    def handle(self, *args, **options):
        if options["prune_only"]:
            removed = prune_old_snapshots()
            self.stdout.write(f"Pruned {len(removed)} snapshot(s).")
            return
        try:
            snap = create_snapshot(include_env=options["include_env"])
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Snapshot {snap.stamp} created ({human_size(snap.size_bytes)})."
            )
        )
