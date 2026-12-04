"""Decode one student-selected page to the shared OCR/display coordinate space."""

import io
import math
from threading import Lock

import pillow_heif
import pypdfium2 as pdfium
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()
MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 65_000_000
SIDE = 2400
FORMATS = {"JPEG", "PNG", "WEBP", "HEIF", "AVIF", "TIFF", "BMP", "GIF", "JPEG2000"}
# PDFium is process-global and requires serialized calls in threaded applications.
pdf_lock = Lock()


def as_jpeg(image):
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("Choose an image under 65 megapixels.")
    image = ImageOps.exif_transpose(image)
    image.thumbnail((SIDE, SIDE), Image.Resampling.LANCZOS)
    rgba = image.convert("RGBA")
    paper = Image.new("RGB", rgba.size, "white")
    paper.paste(rgba, mask=rgba.getchannel("A"))
    result = io.BytesIO()
    paper.save(result, "JPEG", quality=94)
    return result.getvalue()


def canonical(data, page=1):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Choose a nonempty file up to 32 MB.")
    if page < 1:
        raise ValueError("Page numbers start at 1.")
    if data.startswith(b"%PDF-"):
        with pdf_lock:
            try:
                with pdfium.PdfDocument(data) as doc:
                    if page > len(doc):
                        raise ValueError(f"This PDF contains {len(doc)} pages.")
                    pdf_page = doc[page - 1]
                    try:
                        w, h = pdf_page.get_size()
                        if not all(math.isfinite(n) and n > 0 for n in (w, h)):
                            raise ValueError("This PDF page has invalid dimensions.")
                        bitmap = pdf_page.render(scale=min(3.5, SIDE / max(w, h)))
                        try:
                            return as_jpeg(bitmap.to_pil())
                        finally:
                            bitmap.close()
                    finally:
                        pdf_page.close()
            except pdfium.PdfiumError as exc:
                raise ValueError(
                    "This PDF could not be opened. Use an unlocked copy."
                ) from exc
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in FORMATS:
                raise ValueError(
                    "Unsupported file format. Export the page as JPEG, PNG or PDF."
                )
            if page > 1:
                try:
                    image.seek(page - 1)
                except EOFError as exc:
                    raise ValueError(
                        "That page or frame is outside this file."
                    ) from exc
            return as_jpeg(image)
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(
            "This image could not be read. Try exporting a fresh copy."
        ) from exc
