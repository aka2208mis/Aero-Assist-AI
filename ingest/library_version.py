import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def update_library_version() -> str:
    sources: list[dict] = []
    json_sources = ROOT / "ingest" / "sources.json"
    if json_sources.is_file():
        sources.extend(json.loads(json_sources.read_text(encoding="utf-8")))
    csv_sources = ROOT / "ingest" / "sources.csv"
    if csv_sources.is_file():
        with csv_sources.open(encoding="utf-8-sig", newline="") as file:
            sources.extend(dict(row) for row in csv.DictReader(file) if row.get("path"))

    paths = {
        Path(source["path"]).resolve()
        if Path(source["path"]).is_absolute()
        else (ROOT / source["path"]).resolve()
        for source in sources
        if source.get("path")
    }
    policies = ROOT / "data" / "policies"
    if policies.is_dir():
        paths.update(path.resolve() for path in policies.glob("*.pdf"))

    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: str(item).casefold()):
        if not path.is_file():
            continue
        try:
            relative_path = str(path.relative_to(ROOT))
        except ValueError:
            relative_path = str(path)
        digest.update(relative_path.encode("utf-8"))
        digest.update(path.read_bytes())
    version = digest.hexdigest()
    version_path = ROOT / "data" / "library_version.txt"
    version_path.parent.mkdir(parents=True, exist_ok=True)
    version_path.write_text(version, encoding="utf-8")
    return version
