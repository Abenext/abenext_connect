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
_SPREADSHEET_READER = "import csv\nimport datetime\nimport decimal\nimport json\nimport os\nimport re\nimport sys\nimport zipfile\nfrom pathlib import Path\n\nMAX_ROWS = 2000\nMAX_COLUMNS = 40\nMAX_SHEETS = 12\nMAX_CELLS = 40000\nMAX_TEXT = 120000\n\ndef cell_text(value, number_format=\"\"):\n    if value is None:\n        return \"\"\n    if isinstance(value, datetime.datetime):\n        value = value.date().isoformat() if value.time() == datetime.time() else value.isoformat()\n    elif isinstance(value, (datetime.date, datetime.time)):\n        value = value.isoformat()\n    elif isinstance(value, bool):\n        value = \"TRUE\" if value else \"FALSE\"\n    elif isinstance(value, (int, float)):\n        n = decimal.Decimal(str(value))\n        if not n.is_finite() or abs(n) >= decimal.Decimal(\"1e18\"):\n            raise ValueError(\"Unsupported numeric value\")\n        if re.fullmatch(r\"0{2,18}\", number_format or \"\") and n == n.to_integral_value() and n >= 0:\n            value = str(int(n)).zfill(len(number_format))\n        else:\n            value = format(n, \"f\")\n    else:\n        value = str(value)\n    if any(ord(c) < 32 and c not in \"\\t\\r\\n\" for c in value):\n        raise ValueError(\"Invalid cell text\")\n    # Avoid injecting new table rows or delimiters through a cell.\n    value = re.sub(r\"[\\r\\n\\t]+\", \" \", value).strip()\n    if len(value) > 256 or \"|\" in value:\n        raise ValueError(\"Cell exceeds review bounds or contains a table delimiter\")\n    return value\n\ndef collect(name, rows, warnings):\n    result = []\n    for index, row in enumerate(rows, 1):\n        if index > MAX_ROWS or len(row) > MAX_COLUMNS:\n            raise ValueError(\"Worksheet exceeds row or column limit\")\n        values = list(row)\n        while values and not values[-1]:\n            values.pop()\n        result.append(values)\n    while result and not result[-1]:\n        result.pop()\n    return {\"name\":cell_text(name), \"rows\":result, \"warnings\":warnings}\n\ndef read_xlsx(path):\n    # Reject archive bombs, encrypted members and active or linked content\n    # before the spreadsheet library parses workbook XML.\n    with zipfile.ZipFile(path) as archive:\n        infos = archive.infolist()\n        if len(infos)>2000 or len({i.filename for i in infos})!=len(infos) or sum(i.file_size for i in infos)>40*1024*1024:\n            raise ValueError(\"Workbook archive limit\")\n        for item in infos:\n            name = item.filename.lower()\n            if item.flag_bits & 1 or item.file_size>16*1024*1024 or \"..\" in name.split(\"/\") or name.startswith(\"/\") or \"\\\\\" in name:\n                raise ValueError(\"Unsafe workbook archive\")\n            if any(part in name for part in (\"vbaproject\", \"/embeddings/\", \"/externallinks/\", \"/activex/\", \"connections.xml\")):\n                raise ValueError(\"Active or externally linked workbook not supported\")\n            if name.endswith((\".xml\",\".rels\")):\n                raw = archive.read(item)\n                if b\"<!DOCTYPE\" in raw.upper() or b\"<!ENTITY\" in raw.upper():\n                    raise ValueError(\"Unsafe XML\")\n    os.environ[\"OPENPYXL_LXML\"] = \"False\"\n    os.environ[\"OPENPYXL_DEFUSEDXML\"] = \"True\"\n    import defusedxml\n    import openpyxl\n    if not openpyxl.xml.DEFUSEDXML:\n        raise ValueError(\"Safe XML parser unavailable\")\n    cached = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)\n    source = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)\n    try:\n        if not 1 <= len(source.worksheets) <= MAX_SHEETS or source.sheetnames != cached.sheetnames:\n            raise ValueError(\"Workbook sheet limit\")\n        sheets = []\n        for sheet, values in zip(source.worksheets, cached.worksheets):\n            # Do not trust a truncated worksheet dimension declaration.\n            sheet.reset_dimensions()\n            values.reset_dimensions()\n            counts = {\"formulas\":0,\"missing\":0}\n            def rows():\n                from itertools import zip_longest\n                for original, stored in zip_longest(sheet.iter_rows(), values.iter_rows()):\n                    if original is None or stored is None or len(original)!=len(stored):\n                        raise ValueError(\"Workbook cell structure changed\")\n                    if len(original)>MAX_COLUMNS:\n                        raise ValueError(\"Worksheet column limit\")\n                    output=[]\n                    for a,b in zip(original,stored):\n                        if a.data_type==\"f\":\n                            counts[\"formulas\"]+=1\n                            if b.value is None or b.data_type==\"e\":\n                                counts[\"missing\"]+=1\n                                output.append(\"\")\n                                continue\n                        if b.data_type==\"e\":\n                            raise ValueError(\"Spreadsheet contains an error cell\")\n                        output.append(cell_text(b.value, getattr(b,\"number_format\",\"\")))\n                    yield output\n            item = collect(sheet.title, rows(), [])\n            if counts[\"formulas\"]:\n                item[\"warnings\"].append(\"Formula results are cached values only; formulas were not recalculated.\")\n            if counts[\"missing\"]:\n                item[\"warnings\"].append(str(counts[\"missing\"])+\" formulas have no usable cached result; verify the original workbook.\")\n                item[\"incomplete\"]=True\n            if sheet.sheet_state!=\"visible\":\n                item[\"warnings\"].append(\"Hidden worksheet; confirm whether it belongs in accounting review.\")\n                item[\"incomplete\"]=True\n            sheets.append(item)\n        return sheets\n    finally:\n        cached.close()\n        source.close()\n\ndef read_xls(path):\n    import xlrd\n    book = xlrd.open_workbook(str(path), on_demand=True, formatting_info=True)\n    try:\n        if not 1 <= book.nsheets <= MAX_SHEETS:\n            raise ValueError(\"Workbook sheet limit\")\n        sheets=[]\n        for i in range(book.nsheets):\n            sheet=book.sheet_by_index(i)\n            if sheet.nrows>MAX_ROWS or sheet.ncols>MAX_COLUMNS:\n                raise ValueError(\"Worksheet exceeds row or column limit\")\n            def rows():\n                for r in range(sheet.nrows):\n                    result=[]\n                    for c in range(sheet.ncols):\n                        cell=sheet.cell(r,c)\n                        if cell.ctype==xlrd.XL_CELL_ERROR:\n                            raise ValueError(\"Spreadsheet contains an error cell\")\n                        value=cell.value\n                        if cell.ctype==xlrd.XL_CELL_DATE:\n                            value=xlrd.xldate_as_datetime(value,book.datemode)\n                        elif cell.ctype==xlrd.XL_CELL_BOOLEAN:\n                            value=bool(value)\n                        elif cell.ctype in (xlrd.XL_CELL_EMPTY,xlrd.XL_CELL_BLANK):\n                            value=None\n                        fmt=\"\"\n                        if cell.ctype==xlrd.XL_CELL_NUMBER:\n                            fmt=book.format_map[book.xf_list[cell.xf_index].format_key].format_str\n                        result.append(cell_text(value,fmt))\n                    yield result\n            item=collect(sheet.name,rows(),[\"Legacy XLS values may be cached formula results. Verify them; formulas were not executed.\"])\n            # Legacy BIFF formula provenance is not reliably exposed by xlrd.\n            # Always require manual review before saving XLS suggestions.\n            item[\"incomplete\"]=True\n            sheets.append(item)\n            book.unload_sheet(i)\n        return sheets\n    finally:\n        book.release_resources()\n\ndef read_csv(path):\n    csv.field_size_limit(4096)\n    with path.open(\"r\",encoding=\"utf-8-sig\",newline=\"\") as stream:\n        return [collect(\"CSV\",([cell_text(c) for c in row] for row in csv.reader(stream,strict=True)),[])]\n\npath=Path(sys.argv[1])\noutput=Path(sys.argv[2])\nsheets={\".xlsx\":read_xlsx,\".xls\":read_xls,\".csv\":read_csv}[path.suffix](path)\nif sum(len(row) for sheet in sheets for row in sheet[\"rows\"])>MAX_CELLS:\n    raise ValueError(\"Workbook cell limit\")\nif sum(len(c) for sheet in sheets for row in sheet[\"rows\"] for c in row)>MAX_TEXT:\n    raise ValueError(\"Workbook text limit\")\nencoded=json.dumps(sheets,ensure_ascii=False)\nif len(encoded.encode())>2*1024*1024:\n    raise ValueError(\"Workbook output limit\")\noutput.write_text(encoded,encoding=\"utf-8\")\n"


def _sheet_text(rows):
    """Convert typed cells to explicit table columns, preserving empty cells."""
    from .document_types import ALIASES, INVOICE_ALIASES, CATALOG, INVOICE_KINDS
    from .statement_rows import _header, SUPPORTED, ALIASES as ROW_ALIASES
    labels = {alias.casefold() for aliases in (*ALIASES.values(), *INVOICE_ALIASES.values()) for alias in aliases}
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
            review=review_text(text,full_document=True)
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
