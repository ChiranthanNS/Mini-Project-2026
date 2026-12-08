"""
PDF Processing Module v3 using PyMuPDF (fitz).

Key upgrade in v3:
- SPATIAL image-to-text binding: each image is attached to the text block
  whose bottom edge is closest ABOVE the image on the same page. This
  ensures that the photo for event A stays with event A's text, not event B's.
- Each page block now carries its own `images` list containing only the
  images that spatially belong to that specific text segment.
- Font-size aware heading detection retained.
- OCR fallback for scanned pages retained.
- MD5 de-duplication retained.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import io
import hashlib
import pymupdf as fitz
from PIL import Image
from modules.image_processor import ImageProcessor
from modules.ocr_processor import OCRProcessor


# Minimum font size to be treated as a heading (points)
HEADING_FONT_SIZE_THRESHOLD = 13.0

# Minimum image dimensions to include (px)
MIN_IMG_WIDTH = 100
MIN_IMG_HEIGHT = 100


def _find_owning_block_index(img_top_y: float, text_blocks: List[Dict]) -> int:
    """
    Given the top-y coordinate of an image on a page, return the index of the
    text block whose bottom edge is the closest one ABOVE the image.
    Falls back to the last block if no block appears above, or 0 if no blocks.
    """
    if not text_blocks:
        return 0

    best_idx = 0
    best_gap = float("inf")

    for i, block in enumerate(text_blocks):
        bbox = block.get("bbox", [])
        if not bbox or len(bbox) < 4:
            continue
        block_bottom_y = bbox[3]
        # Only consider blocks whose bottom is above the image top
        if block_bottom_y <= img_top_y:
            gap = img_top_y - block_bottom_y
            if gap < best_gap:
                best_gap = gap
                best_idx = i

    return best_idx


class PDFProcessor:
    """Extracts text (with heading detection) and spatially-bound images from PDF documents."""

    def __init__(self, temp_dir: Path):
        self.temp_dir = temp_dir
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def process_pdf(self, pdf_path: Path) -> Dict:
        """
        Process a PDF file.
        Returns:
            - success: bool
            - pages: List[Dict] with page_number, text, blocks (each with its own images), images, is_scanned, ocr_used
            - all_images: List[str]
            - full_text: str
            - warnings: List[str]
            - error: Optional[str]
        """
        result = {
            "success": False,
            "filename": pdf_path.name,
            "pages": [],
            "all_images": [],
            "full_text": "",
            "warnings": [],
            "error": None,
        }

        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            result["error"] = f"Unable to open PDF: {str(e)}"
            return result

        try:
            full_text_parts = []
            extracted_image_hashes: set = set()

            for page_idx in range(len(doc)):
                page = doc[page_idx]
                page_num = page_idx + 1

                # ── 1. Extract text blocks with font-size and bbox ──────────────
                page_text_blocks: List[Dict] = []
                raw_dict = page.get_text("dict")
                plain_text_lines: List[str] = []

                for block in raw_dict.get("blocks", []):
                    if block.get("type") != 0:  # only text blocks
                        continue
                    block_lines_text = []
                    max_font_size = 0.0

                    for line in block.get("lines", []):
                        line_text = ""
                        line_max_size = 0.0
                        for span in line.get("spans", []):
                            span_text = span.get("text", "")
                            font_size = span.get("size", 0.0)
                            line_text += span_text
                            if font_size > line_max_size:
                                line_max_size = font_size
                        if line_text.strip():
                            block_lines_text.append(line_text.strip())
                            if line_max_size > max_font_size:
                                max_font_size = line_max_size

                    if block_lines_text:
                        combined = "\n".join(block_lines_text)
                        is_heading = (
                            max_font_size >= HEADING_FONT_SIZE_THRESHOLD
                            and len(combined) < 150
                            and "\n" not in combined
                        )
                        page_text_blocks.append({
                            "text": combined,
                            "type": "heading" if is_heading else "paragraph",
                            "font_size": max_font_size,
                            "bbox": block.get("bbox", []),
                            "images": [],  # will be populated in step 3
                        })
                        plain_text_lines.append(combined)

                plain_text = "\n".join(plain_text_lines).strip()

                # ── 2. OCR fallback for scanned pages ───────────────────────────
                is_scanned = False
                ocr_used = False

                if len(plain_text) < 40:
                    is_scanned = True
                    try:
                        pix = page.get_pixmap(dpi=200)
                        img_bytes = pix.tobytes("png")
                        ocr_text, ocr_success, ocr_msg = OCRProcessor.extract_text(img_bytes)
                        if ocr_success and ocr_text.strip():
                            plain_text = ocr_text.strip()
                            ocr_used = True
                            page_text_blocks.append({
                                "text": plain_text,
                                "type": "paragraph",
                                "font_size": 11.0,
                                "bbox": [],
                                "images": [],
                            })
                        else:
                            result["warnings"].append(
                                f"Page {page_num} in '{pdf_path.name}' appears scanned; "
                                f"OCR did not extract usable text. {ocr_msg}"
                            )
                    except Exception as ocr_err:
                        result["warnings"].append(f"Page {page_num} OCR failed: {str(ocr_err)}")

                # ── 3. Extract images and spatially bind to text blocks ──────────
                page_images_all: List[str] = []  # all images on this page (for page record)

                try:
                    # Use get_image_info to get bbox (position on page) of each image
                    img_infos = page.get_image_info(hashes=False, xrefs=True)
                    image_list = page.get_images(full=True)

                    # Build xref → image_bytes map
                    xref_to_bytes: Dict[int, Tuple[bytes, str, int, int]] = {}
                    for img_info_item in image_list:
                        xref = img_info_item[0]
                        try:
                            base_image = doc.extract_image(xref)
                            img_bytes = base_image.get("image", b"")
                            img_ext = base_image.get("ext", "png")
                            w = base_image.get("width", 0)
                            h = base_image.get("height", 0)
                            xref_to_bytes[xref] = (img_bytes, img_ext, w, h)
                        except Exception:
                            pass

                    for img_info in img_infos:
                        xref = img_info.get("xref", 0)
                        bbox = img_info.get("bbox", None)  # (x0, y0, x1, y1) in page coords

                        if xref not in xref_to_bytes:
                            continue

                        img_bytes, img_ext, w, h = xref_to_bytes[xref]

                        if w < MIN_IMG_WIDTH or h < MIN_IMG_HEIGHT or not img_bytes:
                            continue

                        img_hash = hashlib.md5(img_bytes).hexdigest()
                        if img_hash in extracted_image_hashes:
                            continue
                        extracted_image_hashes.add(img_hash)

                        saved_path = ImageProcessor.save_image_bytes(
                            image_bytes=img_bytes,
                            destination_dir=self.temp_dir / "images",
                            prefix=f"pdf_p{page_num}",
                            extension=f".{img_ext}",
                        )
                        saved_path_str = str(saved_path)
                        page_images_all.append(saved_path_str)
                        result["all_images"].append(saved_path_str)

                        # ── Spatial binding ──────────────────────────────────────
                        # Attach this image to the text block whose bottom is
                        # closest above the image's top y-coordinate.
                        if bbox and page_text_blocks:
                            img_top_y = bbox[1]
                            owner_idx = _find_owning_block_index(img_top_y, page_text_blocks)
                            page_text_blocks[owner_idx]["images"].append(saved_path_str)
                        elif page_text_blocks:
                            # No position info — append to last text block as fallback
                            page_text_blocks[-1]["images"].append(saved_path_str)

                except Exception as img_err:
                    result["warnings"].append(
                        f"Image extraction on page {page_num}: {str(img_err)}"
                    )

                # ── 4. Scanned page with no embedded images → render page as image ─
                if is_scanned and not page_images_all:
                    try:
                        pix = page.get_pixmap(dpi=150)
                        saved_path = ImageProcessor.save_image_bytes(
                            image_bytes=pix.tobytes("png"),
                            destination_dir=self.temp_dir / "images",
                            prefix=f"scanned_p{page_num}",
                            extension=".png",
                        )
                        saved_path_str = str(saved_path)
                        page_images_all.append(saved_path_str)
                        result["all_images"].append(saved_path_str)
                        if page_text_blocks:
                            page_text_blocks[-1]["images"].append(saved_path_str)
                    except Exception:
                        pass

                page_record = {
                    "page_number": page_num,
                    "text": plain_text,
                    "blocks": page_text_blocks,   # each block now has its own images list
                    "images": page_images_all,     # flat list for backward compat
                    "is_scanned": is_scanned,
                    "ocr_used": ocr_used,
                }
                result["pages"].append(page_record)

                if plain_text:
                    full_text_parts.append(plain_text)
                else:
                    fallback_text = page.get_text("text").strip()
                    if fallback_text:
                        full_text_parts.append(fallback_text)
                        page_record["text"] = fallback_text

            doc.close()
            result["full_text"] = "\n\n".join(full_text_parts)
            result["success"] = True

        except Exception as e:
            result["error"] = f"Error processing PDF '{pdf_path.name}': {str(e)}"
            return result

        return result
