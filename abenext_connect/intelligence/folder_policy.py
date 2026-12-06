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



def clean_file_name(value, original):
    from pathlib import PurePath
    from abenext_connect.files.integrity import safe_name
    value = safe_name(value.strip() if isinstance(value, str) else value)
    if len(value) > 140:
        raise ValueError("Filename must not exceed 140 characters.")
    if PurePath(value).suffix.lower() != PurePath(original).suffix.lower():
        raise ValueError("Keep the original file extension.")
    return value


def archive_entry_name(index, filename):
    from abenext_connect.files.integrity import safe_name
    # Flat, unique and extraction-safe, even when names differ only in case.
    return f"{index:02d} - {safe_name(filename)}"


def copy_tree(root, rows, target, root_depth, max_folders=30, max_depth=8):
    """Plan a bounded subtree in parent-before-child order; no database access."""
    children = {}
    for row in rows:
        children.setdefault(row.parent_folder or "", []).append(row)
    tree = [root]
    seen = {root.name}
    depths = {root.name: root_depth}
    for row in tree:
        for child in children.get(row.name, []):
            if child.name in seen:
                raise ValueError("Folder tree is invalid.")
            seen.add(child.name)
            tree.append(child)
            depths[child.name] = depths[row.name] + 1
        if len(tree) > max_folders:
            raise ValueError("Copy up to 30 folders at a time.")
    if target in seen:
        raise ValueError("Cannot copy a folder into itself or its descendants.")
    if max(depths.values()) > max_depth:
        raise ValueError("Folder depth limit reached.")
    return tree, seen, depths
