"""Local OCR utility for trusted, pre-scanned files in an isolated worker.

Not a web endpoint. Run without network and with OS resource limits. Poppler
and Tesseract must be installed by the deployment operator. Never pass
untrusted paths, shell commands, options or provider tokens to subprocess.
The default preview is intentionally limited to three PDF pages.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile

from .classifier import MAX_TEXT_CHARS
from .review import review_text

MAX_INPUT = 25 * 1024 * 1024
PAGES = 3
TIMEOUT = 30


def _run(program, args, directory):
    executable = shutil.which(program)
    if executable is None:
        raise RuntimeError(f"Local extraction dependency unavailable: {program}")
    try:
        subprocess.run([executable, *args], cwd=directory,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=True)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Local extraction failed: {program}") from exc


def _read_text(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_TEXT_CHARS * 4 + 1)
    return raw.decode("utf-8", errors="replace")[:MAX_TEXT_CHARS]


def extract_preview(data, *, language="eng", runner=None):
    run = runner or _run
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_INPUT:
        raise ValueError("Expected bounded document bytes")
    if language not in ("eng", "eng+urd"):
        raise ValueError("Unsupported configured OCR language")
    pdf = data.startswith(b"%PDF-")
    png = data.startswith(b"\x89PNG\r\n\x1a\n")
    jpg = data.startswith(b"\xff\xd8\xff")
    if not (pdf or png or jpg):
        raise ValueError("Only PDF, PNG and JPEG previews supported")
    with tempfile.TemporaryDirectory(prefix="connect-ocr-") as directory:
        root = Path(directory)
        source = root / ("source.pdf" if pdf else "source.png" if png else "source.jpg")
        source.write_bytes(data)
        if pdf:
            # Extract page by page, so mixed text/scanned PDFs get OCR only
            # on the pages with insufficient embedded text.
            run("pdftotext", ["-f", "1", "-l", str(PAGES), "-layout", str(source), str(root/"embedded.txt")], directory)
            pages = _read_text(root/"embedded.txt").split("\f")
            pages = pages[:-1] if pages and not pages[-1].strip() else pages
            if not pages:
                pages = [""]
            text_pages, ocr_used = [], False
            for index, text in enumerate(pages[:PAGES], 1):
                if len("".join(text.split())) >= 30:
                    text_pages.append(text)
                    continue
                prefix = root / f"page-{index}"
                run("pdftoppm", ["-f", str(index), "-l", str(index), "-scale-to", "1600", "-singlefile", "-png", str(source), str(prefix)], directory)
                run("tesseract", [str(prefix)+".png", str(prefix), "-l", language, "-c", "preserve_interword_spaces=1"], directory)
                text_pages.append(_read_text(prefix.with_suffix(".txt")))
                ocr_used = True
            text = "\n".join(text_pages)[:MAX_TEXT_CHARS]
            mode = "PDF text + local OCR" if ocr_used else "PDF text"
        else:
            out = root/"recognized"
            run("tesseract", [str(source), str(out), "-l", language, "-c", "preserve_interword_spaces=1"], directory)
            text = _read_text(out.with_suffix(".txt"))
            mode = "Local OCR"
        return {"mode": mode, "preview_only": True, "pdf_page_limit": PAGES if pdf else None,
                "text": text, "review": review_text(text) if text.strip() else None}
