"""Pluggable OCR pipeline with Tesseract (eng+urd) and UTF-8 text fallback."""

import shutil
import subprocess
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path


class OCRProvider(ABC):
    """Abstract OCR provider interface."""

    @abstractmethod
    def extract_text(self, content: bytes, *, filename: str) -> tuple[str, float]:
        """Return (extracted_text, overall_confidence)."""


class TesseractOCRProvider(OCRProvider):
    """Tesseract OCR (eng+urd) with safe UTF-8 text fallback for text documents."""

    def __init__(self, lang: str = "eng+urd") -> None:
        self.lang = lang

    def extract_text(self, content: bytes, *, filename: str) -> tuple[str, float]:
        lower = filename.lower()
        if lower.endswith((".txt", ".md", ".csv", ".json")):
            return content.decode("utf-8", errors="replace"), 0.95

        tesseract_bin = shutil.which("tesseract")
        if tesseract_bin and lower.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")):
            with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix, delete=True) as tmp:
                tmp.write(content)
                tmp.flush()
                proc = subprocess.run(
                    [tesseract_bin, tmp.name, "stdout", "-l", self.lang],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout, 0.80

        # Fallback: decode embedded text (e.g. text-based PDFs or test fixtures)
        decoded = content.decode("utf-8", errors="ignore")
        if decoded.strip():
            return decoded, 0.65
        return "", 0.15
