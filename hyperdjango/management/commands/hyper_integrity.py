"""Generate private SRI metadata after static collection and postprocessing."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from hyperdjango.assets.integrity import build_integrity_manifest


class Command(BaseCommand):
    """Hash final local static files without contacting an asset server."""

    help = "Build SHA-384 integrity metadata from a completed static collection."
    requires_system_checks: list[str] = []

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--output", type=Path, required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            build_integrity_manifest(options["root"], options["output"])
        except (OSError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS("Built private asset integrity metadata."))
