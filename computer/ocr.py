import os
import shutil
from pathlib import Path

import pytesseract


class OcrError(RuntimeError):
    pass


def extract_text(image):
    executable = os.environ.get("ADVANCEDAI_TESSERACT_CMD", "").strip()
    if executable:
        pytesseract.pytesseract.tesseract_cmd = executable
    elif not shutil.which("tesseract"):
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            directory = os.environ.get(variable)
            if not directory:
                continue
            candidate = Path(directory) / "Tesseract-OCR" / "tesseract.exe"
            if candidate.is_file():
                pytesseract.pytesseract.tesseract_cmd = str(candidate)
                break

    language = os.environ.get("ADVANCEDAI_TESSERACT_LANG", "eng").strip() or "eng"
    try:
        return pytesseract.image_to_string(image, lang=language).strip()
    except pytesseract.TesseractNotFoundError as error:
        raise OcrError(
            "Tesseract executable was not found. Install Tesseract or set "
            "ADVANCEDAI_TESSERACT_CMD to its executable path."
        ) from error
    except pytesseract.TesseractError as error:
        raise OcrError(f"Tesseract OCR failed: {error}") from error
