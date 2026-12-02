"""Local operator utility; not a production worker or HTTP endpoint."""
import argparse
import json
from pathlib import Path
from abenext_connect.intelligence.local_extract import MAX_INPUT, extract_preview


def main():
    parser = argparse.ArgumentParser(description="Preview trusted scanned documents in an isolated local worker.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--language", choices=("eng", "eng+urd"), default="eng")
    args = parser.parse_args()
    with args.file.open("rb") as handle:
        data = handle.read(MAX_INPUT + 1)
    print(json.dumps(extract_preview(data, language=args.language), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
