"""Snapshot backup helpers — Postgres dump + media archive under backups/."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tarfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(_\d+)?$")


class BackupError(Exception):
    pass


@dataclass
class SnapshotInfo:
    stamp: str
    path: Path
    created_at: datetime | None
    size_bytes: int
    has_database: bool
    has_media: bool
    has_env: bool


def backup_root() -> Path:
    root = Path(getattr(settings, "BACKUP_ROOT", None) or (Path(settings.BASE_DIR) / "backups"))
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(root, 0o777)
    except OSError:
        pass
    return root


def retention_days() -> int:
    try:
        return max(1, int(os.environ.get("BACKUP_RETENTION_DAYS", "30")))
    except ValueError:
        return 30


def _db_env() -> dict:
    db = settings.DATABASES["default"]
    env = os.environ.copy()
    env["PGPASSWORD"] = str(db.get("PASSWORD") or "")
    return env


def _pg_base_args() -> list[str]:
    db = settings.DATABASES["default"]
    return [
        "-h",
        str(db.get("HOST") or "localhost"),
        "-p",
        str(db.get("PORT") or "5432"),
        "-U",
        str(db.get("USER") or "hrapp"),
    ]


def _dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                pass
    return total


def list_snapshots() -> list[SnapshotInfo]:
    root = backup_root()
    items: list[SnapshotInfo] = []
    for child in sorted(root.iterdir(), reverse=True):
        if not child.is_dir() or not STAMP_RE.match(child.name):
            continue
        created = None
        try:
            created = datetime.fromtimestamp(
                child.stat().st_mtime, tz=timezone.get_current_timezone()
            )
        except OSError:
            pass
        items.append(
            SnapshotInfo(
                stamp=child.name,
                path=child,
                created_at=created,
                size_bytes=_dir_size(child),
                has_database=(child / "database.dump").is_file(),
                has_media=(child / "media.tar.gz").is_file(),
                has_env=(child / "env.bak").is_file(),
            )
        )
    return items


def get_snapshot(stamp: str) -> SnapshotInfo:
    if not STAMP_RE.match(stamp or ""):
        raise BackupError("Invalid snapshot id.")
    path = backup_root() / stamp
    if not path.is_dir():
        raise BackupError("Snapshot not found.")
    for info in list_snapshots():
        if info.stamp == stamp:
            return info
    raise BackupError("Snapshot not found.")


def prune_old_snapshots(days: int | None = None) -> list[str]:
    keep_days = days if days is not None else retention_days()
    cutoff = timezone.now() - timedelta(days=keep_days)
    removed = []
    for info in list_snapshots():
        if info.created_at and info.created_at < cutoff:
            shutil.rmtree(info.path, ignore_errors=True)
            removed.append(info.stamp)
    return removed


def create_snapshot(*, include_env: bool = False) -> SnapshotInfo:
    """Create a new timestamped snapshot (DB + media)."""
    stamp = timezone.localtime().strftime("%Y-%m-%d_%H-%M-%S")
    dest = backup_root() / stamp
    # Avoid collisions if two runners start in the same second
    if dest.exists():
        for n in range(2, 100):
            candidate = backup_root() / f"{stamp}_{n}"
            if not candidate.exists():
                stamp = candidate.name
                dest = candidate
                break
        else:
            raise BackupError("Could not allocate a unique snapshot folder.")
    dest.mkdir(parents=True, exist_ok=False)
    try:
        os.chmod(dest, 0o777)
    except OSError:
        pass

    try:
        dump_path = dest / "database.dump"
        db = settings.DATABASES["default"]
        cmd = [
            "pg_dump",
            *_pg_base_args(),
            "-Fc",
            "-f",
            str(dump_path),
            str(db.get("NAME") or "hrapp"),
        ]
        result = subprocess.run(
            cmd, env=_db_env(), capture_output=True, text=True, check=False
        )
        if result.returncode != 0 or not dump_path.is_file() or dump_path.stat().st_size == 0:
            raise BackupError(
                (result.stderr or result.stdout or "pg_dump failed").strip()
            )

        media_root = Path(settings.MEDIA_ROOT)
        media_archive = dest / "media.tar.gz"
        with tarfile.open(media_archive, "w:gz") as tar:
            if media_root.is_dir():
                for entry in sorted(media_root.rglob("*")):
                    if entry.is_file():
                        tar.add(entry, arcname=str(entry.relative_to(media_root)))

        if include_env:
            env_file = Path(settings.BASE_DIR) / ".env"
            if env_file.is_file():
                target = dest / "env.bak"
                shutil.copy2(env_file, target)
                os.chmod(target, 0o600)

        (dest / "manifest.txt").write_text(
            "\n".join(
                [
                    "HRapp backup",
                    f"Created: {timezone.localtime().isoformat()}",
                    f"Stamp: {stamp}",
                    "Files:",
                    "  database.dump  — PostgreSQL custom-format dump",
                    "  media.tar.gz   — MEDIA_ROOT archive",
                    "  env.bak        — present only if include_env=True",
                    "",
                ]
            ),
            encoding="utf-8",
        )
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise

    prune_old_snapshots()
    return get_snapshot(stamp)


def build_download_zip(stamp: str) -> Path:
    """Zip database + media for admin download (never includes env.bak)."""
    info = get_snapshot(stamp)
    zip_path = backup_root() / f"{stamp}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in ("database.dump", "media.tar.gz", "manifest.txt"):
            src = info.path / name
            if src.is_file():
                zf.write(src, arcname=f"{stamp}/{name}")
    return zip_path


def restore_snapshot(
    stamp: str,
    *,
    restore_database: bool = True,
    restore_media: bool = True,
) -> None:
    """
    Restore DB and/or media from an on-disk snapshot.

    Destructive. Prefer scripts/restore.sh when containers need stopping;
    this path is for Settings UI on a running stack.
    """
    info = get_snapshot(stamp)
    if not restore_database and not restore_media:
        raise BackupError("Nothing to restore.")

    if restore_database:
        dump = info.path / "database.dump"
        if not dump.is_file():
            raise BackupError("Snapshot has no database.dump.")
        db = settings.DATABASES["default"]
        # Drop leftover sessions from other app containers where possible
        terminate = subprocess.run(
            [
                "psql",
                *_pg_base_args(),
                "-d",
                str(db.get("NAME") or "hrapp"),
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid <> pg_backend_pid();",
            ],
            env=_db_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        # Ignore terminate failures — restore may still succeed
        _ = terminate
        result = subprocess.run(
            [
                "pg_restore",
                *_pg_base_args(),
                "-d",
                str(db.get("NAME") or "hrapp"),
                "--clean",
                "--if-exists",
                "--no-owner",
                "--no-acl",
                str(dump),
            ],
            env=_db_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        # pg_restore often returns 1 on warnings; treat missing dump as hard fail
        if result.returncode > 1:
            raise BackupError(
                (result.stderr or result.stdout or "pg_restore failed").strip()
            )

    if restore_media:
        archive = info.path / "media.tar.gz"
        if not archive.is_file():
            raise BackupError("Snapshot has no media.tar.gz.")
        media_root = Path(settings.MEDIA_ROOT)
        media_root.mkdir(parents=True, exist_ok=True)
        for child in media_root.iterdir():
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(path=media_root)


def human_size(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{num} B"
