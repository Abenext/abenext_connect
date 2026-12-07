"""Bounded full-document OCR, never silently truncates a document.

Requires a screened original and isolated runner. No network, automatic
approval or provider posting. All extracted data remains suggestions.
"""
from pathlib import Path
import json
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


def extract_full(data,*,language,runner,spreadsheet_format=None):
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_INPUT or language not in ("eng","eng+urd"):
        raise ValueError("Unsupported full-document input")
    if spreadsheet_format is not None:
        return _extract_spreadsheet(data, spreadsheet_format, runner)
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
                run("tesseract",[str(image),str(prefix),"-l",language,"-c","preserve_interword_spaces=1"],directory)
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


# Executed only by the resource-limited, network-isolated system Python
# reader. Keeping it in this module avoids adding a new application file.
_SPREADSHEET_READER = r'''import csv
import datetime
import decimal
import json
import os
import re
import sys
import zipfile
from pathlib import Path

MAX_ROWS = 2000
MAX_COLUMNS = 40
MAX_SHEETS = 12
MAX_CELLS = 40000
MAX_TEXT = 120000

def cell_text(value, number_format=""):
    if value is None:
        return ""
    if isinstance(value, datetime.datetime):
        value = value.date().isoformat() if value.time() == datetime.time() else value.isoformat()
    elif isinstance(value, (datetime.date, datetime.time)):
        value = value.isoformat()
    elif isinstance(value, bool):
        value = "TRUE" if value else "FALSE"
    elif isinstance(value, (int, float)):
        n = decimal.Decimal(str(value))
        if not n.is_finite() or abs(n) >= decimal.Decimal("1e18"):
            raise ValueError("Unsupported numeric value")
        if re.fullmatch(r"0{2,18}", number_format or "") and n == n.to_integral_value() and n >= 0:
            value = str(int(n)).zfill(len(number_format))
        else:
            value = format(n, "f")
    else:
        value = str(value)
    if any(ord(c) < 32 and c not in "\t\r\n" for c in value):
        raise ValueError("Invalid cell text")
    # Avoid injecting new table rows or delimiters through a cell.
    value = re.sub(r"[\r\n\t]+", " ", value).strip()
    if len(value) > 256 or "|" in value:
        raise ValueError("Cell exceeds review bounds or contains a table delimiter")
    return value

def collect(name, rows, warnings):
    result = []
    for index, row in enumerate(rows, 1):
        if index > MAX_ROWS or len(row) > MAX_COLUMNS:
            raise ValueError("Worksheet exceeds row or column limit")
        values = list(row)
        while values and not values[-1]:
            values.pop()
        result.append(values)
    while result and not result[-1]:
        result.pop()
    return {"name":cell_text(name), "rows":result, "warnings":warnings}

def read_xlsx(path):
    # Reject archive bombs, encrypted members and active or linked content
    # before the spreadsheet library parses workbook XML.
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos)>2000 or len({i.filename for i in infos})!=len(infos) or sum(i.file_size for i in infos)>40*1024*1024:
            raise ValueError("Workbook archive limit")
        for item in infos:
            name = item.filename.lower()
            if item.flag_bits & 1 or item.file_size>16*1024*1024 or ".." in name.split("/") or name.startswith("/") or "\\" in name:
                raise ValueError("Unsafe workbook archive")
            if any(part in name for part in ("vbaproject", "/embeddings/", "/externallinks/", "/activex/", "connections.xml")):
                raise ValueError("Active or externally linked workbook not supported")
            if name.endswith((".xml",".rels")):
                raw = archive.read(item)
                if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                    raise ValueError("Unsafe XML")
    os.environ["OPENPYXL_LXML"] = "False"
    os.environ["OPENPYXL_DEFUSEDXML"] = "True"
    import defusedxml
    import openpyxl
    if not openpyxl.xml.DEFUSEDXML:
        raise ValueError("Safe XML parser unavailable")
    cached = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    source = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if not 1 <= len(source.worksheets) <= MAX_SHEETS or source.sheetnames != cached.sheetnames:
            raise ValueError("Workbook sheet limit")
        sheets = []
        for sheet, values in zip(source.worksheets, cached.worksheets):
            # Do not trust a truncated worksheet dimension declaration.
            sheet.reset_dimensions()
            values.reset_dimensions()
            counts = {"formulas":0,"missing":0}
            def rows():
                from itertools import zip_longest
                for original, stored in zip_longest(sheet.iter_rows(), values.iter_rows()):
                    if original is None or stored is None or len(original)!=len(stored):
                        raise ValueError("Workbook cell structure changed")
                    if len(original)>MAX_COLUMNS:
                        raise ValueError("Worksheet column limit")
                    output=[]
                    for a,b in zip(original,stored):
                        if a.data_type=="f":
                            counts["formulas"]+=1
                            if b.value is None or b.data_type=="e":
                                counts["missing"]+=1
                                output.append("")
                                continue
                        if b.data_type=="e":
                            raise ValueError("Spreadsheet contains an error cell")
                        output.append(cell_text(b.value, getattr(b,"number_format","")))
                    yield output
            item = collect(sheet.title, rows(), [])
            if counts["formulas"]:
                item["warnings"].append("Formula results are cached values only; formulas were not recalculated.")
            if counts["missing"]:
                item["warnings"].append(str(counts["missing"])+" formulas have no usable cached result; verify the original workbook.")
                item["incomplete"]=True
            if sheet.sheet_state!="visible":
                item["warnings"].append("Hidden worksheet; confirm whether it belongs in accounting review.")
                item["incomplete"]=True
            sheets.append(item)
        return sheets
    finally:
        cached.close()
        source.close()

def read_xls(path):
    import xlrd
    book = xlrd.open_workbook(str(path), on_demand=True, formatting_info=True)
    try:
        if not 1 <= book.nsheets <= MAX_SHEETS:
            raise ValueError("Workbook sheet limit")
        sheets=[]
        for i in range(book.nsheets):
            sheet=book.sheet_by_index(i)
            if sheet.nrows>MAX_ROWS or sheet.ncols>MAX_COLUMNS:
                raise ValueError("Worksheet exceeds row or column limit")
            def rows():
                for r in range(sheet.nrows):
                    result=[]
                    for c in range(sheet.ncols):
                        cell=sheet.cell(r,c)
                        if cell.ctype==xlrd.XL_CELL_ERROR:
                            raise ValueError("Spreadsheet contains an error cell")
                        value=cell.value
                        if cell.ctype==xlrd.XL_CELL_DATE:
                            value=xlrd.xldate_as_datetime(value,book.datemode)
                        elif cell.ctype==xlrd.XL_CELL_BOOLEAN:
                            value=bool(value)
                        elif cell.ctype in (xlrd.XL_CELL_EMPTY,xlrd.XL_CELL_BLANK):
                            value=None
                        fmt=""
                        if cell.ctype==xlrd.XL_CELL_NUMBER:
                            fmt=book.format_map[book.xf_list[cell.xf_index].format_key].format_str
                        result.append(cell_text(value,fmt))
                    yield result
            item=collect(sheet.name,rows(),["Legacy XLS values may be cached formula results. Verify them; formulas were not executed."])
            # Legacy BIFF formula provenance is not reliably exposed by xlrd.
            # Always require manual review before saving XLS suggestions.
            item["incomplete"]=True
            sheets.append(item)
            book.unload_sheet(i)
        return sheets
    finally:
        book.release_resources()

def read_csv(path):
    csv.field_size_limit(4096)
    with path.open("r",encoding="utf-8-sig",newline="") as stream:
        return [collect("CSV",([cell_text(c) for c in row] for row in csv.reader(stream,strict=True)),[])]

path=Path(sys.argv[1])
output=Path(sys.argv[2])
sheets={".xlsx":read_xlsx,".xls":read_xls,".csv":read_csv}[path.suffix](path)
if sum(len(row) for sheet in sheets for row in sheet["rows"])>MAX_CELLS:
    raise ValueError("Workbook cell limit")
if sum(len(c) for sheet in sheets for row in sheet["rows"] for c in row)>MAX_TEXT:
    raise ValueError("Workbook text limit")
encoded=json.dumps(sheets,ensure_ascii=False)
if len(encoded.encode())>2*1024*1024:
    raise ValueError("Workbook output limit")
output.write_text(encoded,encoding="utf-8")
'''


def _sheet_text(rows):
    """Convert typed cells to explicit table columns, preserving empty cells."""
    from .document_types import ALIASES, INVOICE_ALIASES, CATALOG, INVOICE_KINDS, PRINTED_FIELDS, INVOICE_PRINTED_FIELDS
    from .statement_rows import _header, SUPPORTED, ALIASES as ROW_ALIASES
    labels = {alias.casefold() for aliases in (*ALIASES.values(), *INVOICE_ALIASES.values()) for alias in aliases}
    labels.update(alias.casefold() for group in (*PRINTED_FIELDS.values(), INVOICE_PRINTED_FIELDS) for aliases in group.values() for alias in aliases)
    labels.update(("seller", "seller name", "invoice from", "vendor", "supplier", "bill to", "billed to", "customer name"))
    lines = []
    width = 0
    for cells in rows:
        if not isinstance(cells,list) or len(cells)>40 or any(not isinstance(c,str) or len(c)>256 or "|" in c or any(ord(ch)<32 for ch in c) for c in cells):
            raise ValueError("Invalid structured cell output")
        while cells and not cells[-1]:
            cells = cells[:-1]
        if not cells:
            lines.append("")
            continue
        # Ignore empty leading layout columns, but preserve interior blanks.
        first = next((i for i,c in enumerate(cells) if c), len(cells))
        cells = cells[first:]
        if not cells:
            continue
        recognized = False
        for kind, required in SUPPORTED.items():
            allowed = set(CATALOG[kind][1]) & set(ROW_ALIASES)
            header = _header(cells, allowed, kind)
            needed = {"Description","Amount"} if kind in INVOICE_KINDS else set(required)
            if header and needed <= set(header):
                recognized = True
                break
        if recognized:
            width = len(cells)
            lines.append(" | ".join(cells))
            continue
        filled = [c for c in cells if c]
        if len(filled)==2 and filled[0].rstrip(":").strip().casefold() in labels:
            width = 0
            lines.append(filled[0].rstrip(":")+": "+filled[1])
        elif width and len(cells)<=width:
            lines.append(" | ".join(cells+[""]*(width-len(cells))))
        else:
            width = 0
            lines.append("  ".join(cells))
    return "\n".join(lines)


def _worksheet_review(text, name):
    """Recognize explicit table formats even when an export omits a page title.

    Header-only guesses are restricted to explicit movement labels. A generic
    debit/credit ledger is not treated as a bank account without a bank title.
    """
    review=review_text(text,full_document=True)
    if review["suggested_type"]!="Other Documents":
        return review
    from .document_types import CATALOG
    from .statement_rows import _header, _split, ALIASES as ROW_ALIASES
    title=" ".join(name.casefold().split())
    kinds=set()
    for line in text.splitlines():
        if "|" not in line:
            continue
        cells=_split(line)
        printed={" ".join(c.casefold().split()) for c in cells}
        for kind, required in (("Bank Statement", {"Date","Description","Withdrawal","Deposit"}),
                               ("Credit Card Statement", {"Date","Description","Charge","Credit/Payment"}),
                               ("Invoice (direction unverified)", {"Description","Amount"})):
            allowed=set(CATALOG[kind][1]) & set(ROW_ALIASES)
            header=_header(cells,allowed,kind)
            if not header or not required<=set(header):
                continue
            if kind=="Bank Statement":
                explicit=bool(printed & {"withdrawal","withdrawals","withdrawal amount","money out","paid out"}) and bool(printed & {"deposit","deposits","deposit amount","money in","paid in"})
                if explicit or title in ("bank statement","bank transactions","checking account statement","savings account statement"):
                    kinds.add(kind)
            elif kind=="Credit Card Statement":
                kinds.add(kind)
            elif title in ("invoice","sales invoice","purchase invoice","vendor bill","supplier invoice"):
                kinds.add(kind)
    if len(kinds)==1:
        kind=kinds.pop()
        review=review_text(text,selected_kind=kind,full_document=True)
        review["type_selected_by_operator"]=False
        review["classification"]={"category":"Accounting & Bookkeeping","document_type":kind,
                                  "confidence":"Needs Review","reason":"Explicit worksheet columns; verify statement or invoice identity."}
    return review


def _extract_spreadsheet(data, ext, runner):
    if ext not in (".xlsx",".xls",".csv"):
        raise ValueError("Unsupported spreadsheet format")
    with tempfile.TemporaryDirectory(prefix="connect-ocr-") as directory:
        root=Path(directory)
        source=root/("source"+ext)
        source.write_bytes(data)
        runner("clamscan",["--database=/defs","--no-summary","--max-filesize=5M",
            "--max-scansize=50M","--alert-exceeds-max=yes",str(source)],directory)
        script=root/"spreadsheet_reader.py"
        script.write_text(_SPREADSHEET_READER,encoding="utf-8")
        target=root/"sheets.json"
        runner("python3",["-I",str(script),str(source),str(target)],directory)
        with target.open("rb") as stream:
            raw=stream.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:
            raise ValueError("Spreadsheet output exceeds review limit")
        sheets=json.loads(raw)
    if not isinstance(sheets,list) or not 1<=len(sheets)<=MAX_PAGES:
        raise ValueError("Invalid worksheet report")
    report, candidates = [], []
    total=0
    for index,sheet in enumerate(sheets,1):
        name=sheet["name"]
        rows=sheet["rows"]
        warnings=sheet["warnings"]
        if (not isinstance(name,str) or not name or len(name)>256 or not isinstance(rows,list) or len(rows)>2000
                or not isinstance(warnings,list) or any(not isinstance(x,str) or len(x)>256 for x in warnings)):
            raise ValueError("Invalid worksheet report")
        text=_sheet_text(rows)
        total+=len(text)
        if total>MAX_FULL_TEXT_CHARS:
            raise ValueError("Workbook exceeds review text limit")
        readable=bool(text.strip())
        report.append({"page":index,"method":"Spreadsheet cells","readable":readable,
                       "characters":len(text),"sheet":name,"rows":sum(bool(row) for row in rows)})
        if readable:
            review=_worksheet_review(text,name)
            review.pop("review_catalog",None)
            if warnings:
                review["field_review_notes"]["Spreadsheet review"]=warnings
            candidates.append({"sheet":name,"review":review,"incomplete":sheet.get("incomplete") is True})
    # A draft is one accounting document. Never mix totals or transactions
    # from unrelated worksheets; expose each separately for manual selection.
    if len(candidates)==1:
        review=candidates[0]["review"]
        complete=not candidates[0]["incomplete"] and all(r["readable"] for r in report)
    elif candidates:
        review=review_text("Multiple readable worksheets require separate accounting review. Select a worksheet and verify its values.",full_document=True)
        review.pop("review_catalog",None)
        review["field_review_notes"]["Spreadsheet review"]=["Multiple worksheets: one accounting draft per original. Select a sheet for review or upload each accounting sheet separately."]
        complete=False
    else:
        review=None
        complete=False
    return {"mode":"Screened spreadsheet extraction","preview_only":False,"pdf_page_limit":None,
            "page_count":len(report),"processed_pages":len(report),"pages":report,
            "screening":"No threat reported by local scanner","all_pages_readable":complete,
            "review":review,"sheet_reviews":candidates if len(candidates)>1 else []}
