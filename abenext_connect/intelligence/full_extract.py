"""Bounded full-document OCR, never silently truncates a document.

Requires a screened original and isolated runner. No network, automatic
approval or provider posting. All extracted data remains suggestions.
"""
from pathlib import Path
import re
import tempfile
import time
from .classifier import MAX_TEXT_CHARS, MAX_FULL_TEXT_CHARS
from .review import review_text

MAX_PAGES=12
MAX_INPUT=5*1024*1024
MAX_SECONDS=600


def _read(path,limit=MAX_TEXT_CHARS):
    with path.open("rb") as stream:
        raw=stream.read(limit*4+1)
    if len(raw)>limit*4:
        raise ValueError("Text exceeds review limits; split document for manual review")
    result=raw.decode("utf-8",errors="strict")
    if len(result)>limit or "\x00" in result:
        raise ValueError("Text exceeds review limits or contains invalid data")
    return result


def pages_from_info(text):
    counts=re.findall(r"(?m)^Pages:\s*([0-9]+)\s*$",text)
    if len(counts)!=1 or len(counts[0])>5:
        raise ValueError("Cannot determine complete PDF page count")
    count=int(counts[0])
    if not 1<=count<=MAX_PAGES:
        raise ValueError("PDF exceeds full-document page limit; split for manual review")
    encrypted=re.findall(r"(?mi)^Encrypted:\s*(\S+)",text)
    if encrypted!=["no"]:
        raise ValueError("Encrypted or unverified PDF not supported")
    return count


def scan_original(data,*,runner):
    """Scan the exact bounded bytes, no parsing or unsandboxed fallback."""
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_INPUT:
        raise ValueError("Invalid screening input")
    with tempfile.TemporaryDirectory(prefix="connect-ocr-") as directory:
        source=Path(directory)/"source.bin";source.write_bytes(data)
        runner("clamscan",["--database=/defs","--no-summary","--max-filesize=5M",
            "--max-scansize=50M","--alert-exceeds-max=yes",str(source)],directory)


def extract_full(data,*,language,runner):
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_INPUT or language not in ("eng","eng+urd"):
        raise ValueError("Unsupported full-document input")
    if data.startswith(b"%PDF-"):ext=".pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):ext=".png"
    elif data.startswith(b"\xff\xd8\xff"):ext=".jpg"
    else:raise ValueError("Unsupported document")
    deadline=time.monotonic()+MAX_SECONDS
    def run(program,args,directory):
        if time.monotonic()>=deadline:
            raise ValueError("Full-document processing deadline exceeded")
        runner(program,args,directory)
        if time.monotonic()>=deadline:
            raise ValueError("Full-document processing deadline exceeded")
    with tempfile.TemporaryDirectory(prefix="connect-ocr-") as directory:
        root=Path(directory)
        source=root/("source"+ext);source.write_bytes(data)
        # A nonzero scanner exit stops before any PDF/image parser runs.
        run("clamscan",["--database=/defs","--no-summary","--max-filesize=5M",
            "--max-scansize=50M","--alert-exceeds-max=yes",str(source)],directory)
        if ext==".pdf":
            run("pdfinfo",[str(source)],directory)
            count=pages_from_info(_read(root/"pdfinfo.txt",8192))
        else:count=1
        texts=[];report=[];total=0
        for index in range(1,count+1):
            target=root/("text-"+str(index)+".txt")
            if ext==".pdf":
                run("pdftotext",["-f",str(index),"-l",str(index),"-layout",str(source),str(target)],directory)
                text=_read(target);method="Embedded text"
            else:text="";method="OCR"
            if len("".join(text.split()))<30:
                prefix=root/("ocr-"+str(index))
                if ext==".pdf":
                    run("pdftoppm",["-f",str(index),"-l",str(index),"-scale-to","2000","-singlefile","-png",str(source),str(prefix)],directory)
                    image=Path(str(prefix)+".png")
                else:image=source
                run("tesseract",[str(image),str(prefix),"-l",language],directory)
                text=_read(prefix.with_suffix(".txt"));method="OCR"
            total+=len(text)+(3 if texts else 0)
            if total>MAX_FULL_TEXT_CHARS:
                raise ValueError("Full text exceeds review limit; split document")
            texts.append(text)
            report.append({"page":index,"method":method,"readable":len("".join(text.split()))>=30,
                "characters":len(text)})
        text="\n\f\n".join(texts)
        review=review_text(text, full_document=True) if text.strip() else None
        return {"mode":"Screened full-document OCR","preview_only":False,"pdf_page_limit":MAX_PAGES if ext==".pdf" else None,
            "page_count":count,"processed_pages":len(report),"pages":report,
            "screening":"No threat reported by local scanner","all_pages_readable":all(r["readable"] for r in report),
            "review":review}
