"""Portable document-management adapter. File resolution stays inside the package."""
import json
import re
from ..extraction import LIMIT


def envelopes(manifest):
    root = manifest.resolve().parent
    records = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not 1 <= len(records) <= 100:
        raise ValueError("Expected 1–100 envelopes")
    for item in records:
        if (not isinstance(item, dict) or set(item) != {"source","version","released","files","country"}
                or not isinstance(item["country"], str)
                or not re.fullmatch("[A-Z]{2}", item["country"])
                or not isinstance(item["source"], str)
                or not re.fullmatch("[A-Z0-9-]{1,32}", item["source"])
                or type(item["version"]) is not int or not 1 <= item["version"] <= 99999
                or type(item["released"]) is not bool
                or not isinstance(item["files"], list) or len(item["files"]) > 4):
            raise ValueError("Invalid envelope")
        ref = f'{item["source"]}-v{item["version"]}'
        files = []
        for name in item["files"]:
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+[.]xml", name):
                raise ValueError("Invalid attachment name")
            path = (root/name).resolve()
            if path.parent != root:
                raise ValueError("Attachment outside package")
            with path.open("rb") as stream:
                raw = stream.read(LIMIT+1)
            if len(raw) > LIMIT:
                raise ValueError("Attachment exceeds limit")
            files.append(raw)
        yield ref, files, item["released"], item["country"]
