"""Check packaged code, local links and participant assets without opening row exports."""

import ast
import json
from pathlib import Path
import re

from build_fabric_project import ROOT, build


def validate():
    build(check=True)
    checked = 0
    for folder in ("tools", "fabric"):
        for path in (ROOT / folder).rglob("*.py"):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            checked += 1
    broken = []
    documents = [ROOT / "README.md", *(ROOT / "docs").rglob("*.md"),
                 *(ROOT / "workshop").rglob("*.md")]
    for path in documents:
        text = path.read_text(encoding="utf-8")
        for target in re.findall(r"(?<!!)\[[^\]]*\]\(([^)]+)\)", text):
            if target.startswith(("https://", "http://", "mailto:", "#")):
                continue
            target = target.split("#")[0]
            if target and not (path.parent / target).exists():
                broken.append(str(path.relative_to(ROOT)) + ": " + target)
    if broken:
        raise ValueError("Broken local documentation links: " + "; ".join(broken))
    return {"status": "PASS", "python_files": checked, "documents": len(documents),
            "limitation": "Static project checks only; live release acceptance remains separate."}


if __name__ == "__main__":
    print(json.dumps(validate()))
