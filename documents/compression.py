"""
Upload compression for stored documents.

Design, in order of importance:

1. NEVER make a file worse, and never fail an upload because compression
   failed. Every function returns None ("leave it alone") on any error, on
   unsupported input, or when the result isn't meaningfully smaller.

2. Images (JPEG / PNG) are the real win -- a phone photo of a paper page is
   routinely 3-8 MB. They're downscaled to at most COMPRESS_IMAGE_MAX_DIM
   pixels on the long side (2600 px is roughly A4 at 200 dpi, comfortably
   legible and fine for OCR) and re-encoded in the SAME format, so file names
   and types never change. EXIF is stripped after applying its rotation (so
   the picture still looks the same) -- which also removes GPS coordinates
   from phone photos. That is a side effect worth knowing about, in both
   directions: good for privacy, but capture metadata is gone.

3. PDFs are OFF by default (COMPRESS_PDFS). Rewriting a PDF -- even
   losslessly -- invalidates a digital signature, and signed/certified
   documents are exactly what a records system holds. When enabled, signed,
   certified and encrypted PDFs are skipped, and the pass is lossless
   (content streams + duplicate objects only). It usually saves little;
   scanned PDFs are already full of compressed images and gain nothing.
   Real PDF shrinking means downsampling embedded images (Ghostscript/qpdf) --
   deliberately not bundled.

4. Office files (docx/xlsx/pptx) are already ZIP archives; re-compressing
   them gains almost nothing, so they're not touched.

Note for records integrity: Document.content_hash is the SHA-256 of the file
AS UPLOADED (it exists to block duplicate uploads), so for a compressed file
it will no longer match the bytes on disk.
"""

import io

MAX_INPUT_BYTES = 50 * 1024 * 1024      # don't pull anything bigger into memory
MAX_PIXELS = 120_000_000                # decompression-bomb guard (checked before decoding)
MIN_SAVING = 0.95                       # keep the result only if <= 95% of the original size


def compress_image_bytes(data, max_dim=2600, quality=85):
    """Return smaller bytes in the SAME format, or None."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            if fmt not in ("JPEG", "PNG"):
                return None
            if getattr(probe, "is_animated", False):
                return None
            w, h = probe.size
            if w * h > MAX_PIXELS:
                return None
            icc = probe.info.get("icc_profile")
            img = ImageOps.exif_transpose(probe)    # bake in rotation, since EXIF is dropped
            img.load()

        if max(img.size) > max_dim:
            img.thumbnail((max_dim, max_dim), Image.LANCZOS)

        out = io.BytesIO()
        if fmt == "JPEG":
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img.save(out, "JPEG", quality=quality, optimize=True, progressive=True, icc_profile=icc)
        else:
            img.save(out, "PNG", optimize=True, icc_profile=icc)
        new = out.getvalue()
    except Exception:
        return None
    return new if len(new) <= len(data) * MIN_SAVING else None


def compress_pdf_bytes(data):
    """Lossless structural pass. Returns smaller bytes, or None (including for
    signed / certified / encrypted PDFs, which must never be rewritten)."""
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return None
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return None
        root = reader.trailer["/Root"]
        if "/Perms" in root:                         # certified document
            return None
        acro = root.get("/AcroForm")
        if acro is not None:
            acro = acro.get_object()
            if acro.get("/SigFlags"):
                return None
            for field in acro.get("/Fields", []):
                if field.get_object().get("/FT") == "/Sig":   # a signature field
                    return None

        writer = PdfWriter(clone_from=reader)
        for page in writer.pages:
            page.compress_content_streams()
        if hasattr(writer, "compress_identical_objects"):
            writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)
        out = io.BytesIO()
        writer.write(out)
        new = out.getvalue()

        # Never hand back something that doesn't parse or has lost pages.
        if len(PdfReader(io.BytesIO(new)).pages) != len(reader.pages):
            return None
    except Exception:
        return None
    return new if len(new) <= len(data) * MIN_SAVING else None


def compress_upload(uploaded_file):
    """Django-facing wrapper used by the upload view.

    Returns (ContentFile or None, original_size). None means "store the
    original unchanged".
    """
    from django.conf import settings
    from django.core.files.base import ContentFile

    original_size = uploaded_file.size
    if not getattr(settings, "COMPRESS_UPLOADS", True) or original_size > MAX_INPUT_BYTES:
        return None, original_size

    name = uploaded_file.name.lower()
    is_image = name.endswith((".jpg", ".jpeg", ".png"))
    is_pdf = name.endswith(".pdf") and getattr(settings, "COMPRESS_PDFS", False)
    if not (is_image or is_pdf):
        return None, original_size

    uploaded_file.seek(0)
    data = uploaded_file.read()
    uploaded_file.seek(0)

    if is_image:
        new = compress_image_bytes(
            data,
            max_dim=getattr(settings, "COMPRESS_IMAGE_MAX_DIM", 2600),
            quality=getattr(settings, "COMPRESS_JPEG_QUALITY", 85),
        )
    else:
        new = compress_pdf_bytes(data)

    if new is None:
        return None, original_size
    return ContentFile(new, name=uploaded_file.name), original_size
