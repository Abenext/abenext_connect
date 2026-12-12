"""Fresh-install adapter for a separately provisioned, disposable Bench only.

The operator must establish DB/Redis/network isolation and restore rehearsal.
This adapter checks local layout, not infrastructure isolation. Never use on
a customer bench. Source must already be checked out and registered.
"""
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path
from .install import verify

APP = "abenext_connect"

def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

class BenchAdapter:
    def __init__(self, bench, site, commit, *, isolation_confirmation):
        self.bench = Path(bench).resolve(strict=True)
        self.site = site
        self.commit = commit
        self.confirmation = isolation_confirmation
        self.source = self.bench / "apps" / APP
        self.python = self.bench / "env/bin/python"
        self.backups = self.bench / "sites" / site / "private/backups"
        self.bench_cli = shutil.which("bench")

    def command(self, *args):
        return subprocess.check_output([str(x) for x in args], cwd=self.bench,
                                       text=True, timeout=900)

    def site_command(self, *args):
        return self.command(self.bench_cli, "--site", self.site, *args)

    def assert_isolated(self):
        if (not self.bench_cli or self.confirmation != "DISPOSABLE_BENCH_RESTORE_REHEARSED"
                or not re.fullmatch(r"connect-test-[a-z0-9-]+\.local", self.site)
                or self.bench.name == "frappe-bench"
                or not self.python.is_file()):
            return False
        sites = self.bench / "sites"
        actual = sorted(p.name for p in sites.iterdir()
                        if (p / "site_config.json").is_file())
        return actual == [self.site] and not (sites / self.site).is_symlink()

    def check_source(self):
        if not re.fullmatch(r"[a-f0-9]{40}", self.commit) or not self.assert_isolated():
            raise PermissionError("Dedicated staging layout required")
        if self.command("git", "-C", self.source, "rev-parse", "HEAD").strip() != self.commit:
            raise ValueError("Source revision differs")
        if self.command("git", "-C", self.source, "status", "--porcelain").strip():
            raise ValueError("Source is not clean")
        apps = (self.bench / "sites/apps.txt").read_text().splitlines()
        if APP not in apps:
            raise ValueError("Register the staged source in Bench first")

    def installed(self):
        # Read site state without parsing human-readable bench list-apps output.
        script = ("import frappe,json,sys; "
                  "frappe.init(site=sys.argv[1],sites_path=sys.argv[2]); "
                  "frappe.connect(); print(json.dumps(frappe.get_installed_apps())); "
                  "frappe.destroy()")
        return json.loads(self.command(self.python, "-c", script, self.site,
                                       self.bench / "sites").strip().splitlines()[-1])

    def backup(self):
        self.check_source()
        if APP in self.installed():
            raise ValueError("Fresh installation only; upgrade requires a separate review")
        self.backups.mkdir(parents=True, exist_ok=True)
        before = set(self.backups.iterdir())
        self.site_command("backup", "--with-files")
        new = sorted(set(self.backups.iterdir()) - before)
        return {str(p): file_digest(p) for p in new if p.is_file() and not p.is_symlink()}

    def verify_backup(self, backup):
        kinds = set()
        for name, digest in backup.items():
            p = Path(name)
            if p.parent != self.backups or p.is_symlink() or not p.is_file() or not p.stat().st_size:
                return False
            if file_digest(p) != digest:
                return False
            if p.name.endswith("-database.sql.gz"):
                with gzip.open(p, "rb") as stream:
                    while stream.read(1024 * 1024):
                        pass
                kinds.add("database")
            elif p.name.endswith("-site_config_backup.json"):
                if not isinstance(json.loads(p.read_text()), dict):
                    return False
                kinds.add("config")
            elif p.name.endswith(("-private-files.tar", "-private-files.tar.gz",
                                  "-files.tar", "-files.tar.gz")):
                with tarfile.open(p, "r:*") as archive:
                    for member in archive:
                        if member.isfile():
                            with archive.extractfile(member) as stream:
                                while stream.read(1024 * 1024):
                                    pass
                kinds.add("private" if "-private-files.tar" in p.name else "public")
        return kinds == {"database", "config", "private", "public"}

    def install(self, package, commit, expected_sha):
        self.check_source()
        if commit != self.commit or APP in self.installed():
            raise ValueError("Fresh install identity differs")
        verify(package, expected_sha, commit)
        with zipfile.ZipFile(package) as archive:
            manifest = json.loads(archive.read("RELEASE-MANIFEST.json"))
            for name, digest in manifest["files"].items():
                p = self.source / name
                if p.is_symlink() or not p.is_file() or file_digest(p) != digest:
                    raise ValueError("Staged source differs from package: " + name)
        self.site_command("install-app", APP)
        self.command(self.bench_cli, "build", "--app", APP)
        self.site_command("clear-cache")
        self.site_command("clear-website-cache")

    def smoke_check(self, commit):
        self.check_source()
        if commit != self.commit or APP not in self.installed():
            return False
        output = self.site_command("execute", "abenext_connect.install_preflight.report")
        row = json.loads(output.strip().splitlines()[-1])
        metadata_ok = (row.get("installed") is True and row.get("doc_types", 0) > 0
                and row.get("missing_doc_types") == [] and row.get("missing_metadata_fields") == []
                and row.get("verification_flags_set") == [] and row.get("central_default_denies") is True)
        if not metadata_ok:return False
        output = self.site_command("execute", "abenext_connect.licensing_v2.staging.report")
        licence = json.loads(output.strip().splitlines()[-1])
        return (licence.get("passed") is True and licence.get("production_ready") is False
                and licence.get("activation_attempted") is False
                and licence.get("external_operations_attempted") is False)

def main():
    import argparse
    from .staging_workflow import run
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", required=True, type=Path)
    parser.add_argument("--site", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--zip", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--isolation-confirmation", required=True)
    parser.add_argument("--confirmation", required=True)
    args = parser.parse_args()
    adapter = BenchAdapter(args.bench, args.site, args.commit,
                           isolation_confirmation=args.isolation_confirmation)
    if not adapter.assert_isolated():
        parser.error("Separate disposable Bench required")
    workdir = args.workdir.resolve(strict=True)
    if workdir == adapter.bench or adapter.bench in workdir.parents:
        parser.error("Recovery directory must be outside the staging Bench")
    print(json.dumps(run(args.zip, args.sha256, args.commit, workdir, adapter,
                         confirmation=args.confirmation), indent=2))

if __name__ == "__main__":
    main()
