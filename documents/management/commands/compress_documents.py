from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError

from documents.compression import MAX_INPUT_BYTES, compress_image_bytes, compress_pdf_bytes
from documents.models import Document

IMAGE_EXTS = (".jpg", ".jpeg", ".png")


def _mb(n):
    return f"{n / 1024 / 1024:.2f} MB"


class Command(BaseCommand):
    help = (
        "Compress ALREADY-uploaded document images (and, with --include-pdfs, unsigned PDFs) "
        "to save storage. New uploads are compressed automatically; this is for the backlog. "
        "Image compression is lossy and the original is deleted afterwards -- run with "
        "--dry-run first, back up the media folder, then re-run with --yes."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report the savings; change nothing.")
        parser.add_argument("--yes", action="store_true", help="Required to actually modify stored files.")
        parser.add_argument("--include-pdfs", action="store_true",
                            help="Also run the lossless PDF pass (signed/certified/encrypted PDFs are always skipped).")
        parser.add_argument("--database", default="default",
                            choices=[alias for alias, _ in settings.DATABASE_CHOICES],
                            help="Which database to process (default: default).")

    def handle(self, *args, **opts):
        from core.db_router import set_current_db_alias
        set_current_db_alias(opts["database"])

        dry = opts["dry_run"]
        if not dry and not opts["yes"]:
            raise CommandError(
                "This permanently replaces stored files with recompressed versions. "
                "Run with --dry-run to preview, back up the media folder, then pass --yes."
            )

        max_dim = getattr(settings, "COMPRESS_IMAGE_MAX_DIM", 2600)
        quality = getattr(settings, "COMPRESS_JPEG_QUALITY", 85)
        changed = skipped = failed = before = after = 0

        for doc in Document.objects.exclude(file="").iterator():
            name = doc.file.name
            lower = name.lower()
            is_image = lower.endswith(IMAGE_EXTS)
            is_pdf = lower.endswith(".pdf") and opts["include_pdfs"]
            if not (is_image or is_pdf):
                continue

            try:
                with doc.file.open("rb") as fh:
                    data = fh.read()
            except (OSError, ValueError) as exc:
                failed += 1
                self.stderr.write(f"! {name}: cannot read ({exc})")
                continue
            if len(data) > MAX_INPUT_BYTES:
                skipped += 1
                continue

            new = compress_image_bytes(data, max_dim, quality) if is_image else compress_pdf_bytes(data)
            if new is None:
                skipped += 1
                continue

            changed += 1
            before += len(data)
            after += len(new)
            self.stdout.write(f"  {name}: {_mb(len(data))} -> {_mb(len(new))}")
            if dry:
                continue

            # Safe order: write the new file, point the record at it, THEN delete
            # the old one -- a failure at any step never leaves a record without a file.
            storage = doc.file.storage
            new_name = storage.save(name, ContentFile(new))
            try:
                doc.file.name = new_name
                if doc.original_size is None:
                    doc.original_size = len(data)
                doc.save(update_fields=["file", "original_size"])
            except Exception:
                storage.delete(new_name)
                raise
            storage.delete(name)

        verb = "would save" if dry else "saved"
        self.stdout.write(self.style.SUCCESS(
            f"\n{changed} file(s) {'compressible' if dry else 'compressed'}, {skipped} skipped "
            f"(already small / unsupported / signed), {failed} unreadable. "
            f"{verb} {_mb(before - after)} ({_mb(before)} -> {_mb(after)})."
        ))
