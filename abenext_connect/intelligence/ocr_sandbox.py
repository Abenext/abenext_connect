"""Linux-only fail-closed OCR subprocess sandbox.

Requires operator-installed bubblewrap, prlimit, Poppler and Tesseract,
unprivileged user namespace support, and an isolated non-root worker.
Never falls back to unsandboxed execution. Read-only OS runtime mounts,
one temporary work directory, scrubbed environment, no network, bounded
CPU/address space/file size and timeout. Not a malware scanner.
"""
import os
from pathlib import Path
import shutil
import subprocess
import time

PROGRAMS = {"pdftotext", "pdftoppm", "tesseract", "pdfinfo", "clamscan", "python3"}


class ScreeningRejected(RuntimeError):
    """Scanner reported a threat or configured scan limit."""



def sandbox_runner(program, args, directory):
    if program not in PROGRAMS or os.geteuid() == 0:
        raise RuntimeError("Non-root isolated OCR runtime required")
    required = {name: shutil.which(name, path="/usr/bin:/bin")
                for name in (program, "bwrap", "prlimit")}
    if not all(required.values()):
        raise RuntimeError("Isolated OCR dependencies unavailable")
    root = Path(directory).resolve()
    if not root.is_dir() or not root.name.startswith("connect-ocr-"):
        raise RuntimeError("Invalid isolated OCR directory")
    # Only the fixed application-owned spreadsheet reader is admitted.
    # The worker writes this script to its fresh private temporary directory;
    # no uploaded bytes are ever executed as code.
    if program == "python3":
        if (len(args) != 4 or args[0] != "-I"
                or args[1] != str(root/"spreadsheet_reader.py")
                or args[2] not in [str(root/("source"+ext)) for ext in (".xlsx",".xls",".csv")]
                or args[3] != str(root/"sheets.json")):
            raise RuntimeError("Invalid isolated spreadsheet reader invocation")
        from .full_extract import _SPREADSHEET_READER
        script = root/"spreadsheet_reader.py"
        if script.is_symlink() or script.stat().st_size != len(_SPREADSHEET_READER.encode("utf-8")) or script.read_text(encoding="utf-8") != _SPREADSHEET_READER:
            raise RuntimeError("Unexpected isolated spreadsheet reader source")
    translated = []
    for arg in args:
        if arg.startswith(str(root) + "/"):
            path = Path(arg).resolve()
            if path.parent != root:
                raise RuntimeError("Invalid OCR path")
            translated.append("/work/" + path.name)
        elif arg.startswith("/") or ".." in arg:
            raise RuntimeError("Invalid OCR argument")
        else:
            translated.append(arg)
    cmd = [required["bwrap"], "--unshare-all", "--die-with-parent", "--new-session",
           "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
           "--setenv", "HOME", "/work", "--setenv", "LANG", "C.UTF-8",
           "--setenv", "OMP_THREAD_LIMIT", "1", "--setenv", "TMPDIR", "/work"]
    # Only system runtime files, no Frappe bench, database, home, /etc secrets
    # or host /tmp. Symlinked distro directories are resolved by bwrap mount.
    for path in ("/usr", "/lib", "/lib64", "/bin", "/etc/fonts"):
        if Path(path).exists():
            cmd += ["--ro-bind", path, path]
    if program == "clamscan":
        definitions=Path("/var/lib/clamav")
        daily=[p for p in (definitions/"daily.cvd",definitions/"daily.cld") if p.is_file() and not p.is_symlink()]
        if not definitions.is_dir() or definitions.is_symlink() or not daily or not any(0 <= time.time()-p.stat().st_mtime <= 72*3600 for p in daily):
            raise RuntimeError("Local scanner definitions unavailable or stale")
        cmd += ["--ro-bind",str(definitions),"/defs"]
        # ClamAV 1.5+ verifies signed CVD databases using packaged trust
        # certificates. Mount only the dedicated trust store, read-only,
        # never all of /etc/clamav (which can contain service credentials).
        # Older engines may not ship this directory; scanner errors still
        # fail closed and signature verification is never disabled.
        certs = Path("/etc/clamav/certs")
        if certs.exists() or certs.is_symlink():
            if not certs.is_dir() or certs.resolve() != certs:
                raise RuntimeError("Invalid local scanner certificate directory")
            cmd += ["--ro-bind", str(certs), str(certs)]
    cmd += ["--dev", "/dev", "--proc", "/proc",
            "--bind", str(root), "/work", "--chdir", "/work",
            required["prlimit"],
            # ClamAV loads the complete signed signature database before scanning.
            # Give only the scanner additional bounded address space; OCR/PDF
            # parsers retain the original 1 GiB limit.
            "--as=3221225472" if program == "clamscan" else "--as=1073741824",
            "--cpu=25",
            "--fsize=33554432", "--nofile=64", "--core=0", "--",
            required[program], *translated]
    try:
        if program=="pdfinfo":
            with (root/"pdfinfo.txt").open("xb") as output:
                result=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.DEVNULL,
                    timeout=30,check=False,env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
        else:
            result=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                timeout=30,check=False,env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
        if program=="clamscan" and result.returncode==1:
            raise ScreeningRejected("Local screening rejected document")
        if result.returncode!=0:
            raise RuntimeError("Isolated processing failed")
    except (subprocess.TimeoutExpired,OSError) as exc:
        raise RuntimeError("Isolated processing failed or sandbox unavailable") from exc
