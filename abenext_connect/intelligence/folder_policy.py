"""Pure logical-folder naming rules."""
import hashlib
import unicodedata


def clean_name(value):
    if not isinstance(value, str):
        raise ValueError("Enter a folder name.")
    value = unicodedata.normalize("NFC", value.strip())
    if not 1 <= len(value) <= 80 or value in (".", "..") or any(
        ch in '/\\:*?"<>|' or unicodedata.category(ch).startswith("C") for ch in value
    ):
        raise ValueError("Use a folder name of 1–80 characters without path separators or special characters.")
    return value


def folder_id(configuration, parent, label):
    return hashlib.sha256(
        "\0".join((configuration, parent, label.casefold())).encode("utf-8")
    ).hexdigest()


