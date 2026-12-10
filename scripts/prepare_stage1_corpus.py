"""Prépare les PDF et le manifeste du corpus documentaire V1."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from urllib.request import urlopen

import pymupdf
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
VORON = (
    "VoronDesign/Voron-Documentation", "065f360e667d981c509c36776678d82a9524d1a5",
    "GPL-3.0", "Imprimantes 3D FDM", [
        "maintenance.md", "build/mechanical/v2_gantry_squaring.md", "build/startup/startup.md",
        "build/slicer/first_print.md", "tuning/filament_tuning.md", "tuning/secondary_printer_tuning.md",
        "community/troubleshooting/badnoob/rail_misalignment_causing_twist.md",
        "community/troubleshooting/bryansj/twisted_x_extrusion_diagnostics.md",
        "community/troubleshooting/thor/trident-wonky-bedmesh.md",
        "community/troubleshooting/eddie/klipper_common_errors.md",
        "community/troubleshooting/shiftingtech/rotation_distance.md",
        "community/troubleshooting/120decibell/blob_of_death.md",
    ],
)
CNC = (
    "V1EngineeringInc/V1EngineeringInc-Docs", "01134b20a7d2dcae4490a38fa1526360d52e845c",
    "CC-BY-SA-4.0", "Fraiseuses CNC", [
        "docs/mpcnc/squaring.md", "docs/mpcnc/PBelts.md", "docs/mpcnc/PZPage.md",
        "docs/mpcnc/Pbase.md", "docs/mpcnc/Ptable.md", "docs/mpcnc/core.md",
        "docs/mpcnc/trucks.md", "docs/mpcnc/tops.md", "docs/mpcnc/burly/gantry.md",
        "docs/mpcnc/burly/z-axis.md", "docs/mpcnc/burly/final.md",
        "docs/lowrider/lowrider3.md", "docs/lowrider/lr3_strut/readme.md",
        "docs/learn/motion.md", "docs/learn/coordinates.md",
    ],
)
DEST = ROOT / "data/raw/guides-v1"


def download(url):
    with urlopen(url, timeout=25) as response:
        return response.read()


def page_rect(number, filled):
    page = pymupdf.paper_rect("a4")
    return page, page + (42, 38, -42, -38), None


def fetch(spec):
    repo, revision, _, _, path = spec
    return spec, download(f"https://raw.githubusercontent.com/{repo}/{revision}/{path}")


def convert(spec_and_raw):
    spec, raw = spec_and_raw
    repo, revision, license_name, family, path = spec
    source = f"https://github.com/{repo}/blob/{revision}/{path}"
    identifier = ("fdm-" if repo == VORON[0] else "cnc-") + re.sub(r"[^a-z0-9]+", "-", path[:-3].lower())
    text = re.sub(r"\A---\s*\n.*?\n---\s*\n", "", raw.decode("utf-8-sig"), count=1, flags=re.S)
    # Les illustrations distantes restent consultables dans le guide original.
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    title = next((line.lstrip("# ").strip() for line in text.splitlines() if line.startswith("# ")),
                 Path(path).stem.replace("_", " "))
    attribution = (f"<h1>{escape(title)}</h1><p>{escape(repo)} · {license_name} · {revision[:12]}<br>"
                   f'<a href="{source}">Guide original et illustrations</a> · Export du texte</p>')
    body = MarkdownIt().enable("table").disable("link").render(text)
    with pymupdf.Story(attribution + body, user_css="body { font-size: 10pt; } pre { white-space: pre-wrap; }").write_with_links(page_rect) as pdf:
        if not pdf.is_pdf or len(" ".join(p.get_text() for p in pdf).split()) < 80:
            raise ValueError(f"Guide sans contenu suffisant : {path}")
        for page in pdf:
            page.get_pixmap(matrix=pymupdf.Matrix(0.15, 0.15))
        content = pdf.tobytes(garbage=3, deflate=True, no_new_id=True)
    target = DEST / f"{identifier}.pdf"
    target.write_bytes(content)
    return {"id": identifier, "path": target.relative_to(ROOT).as_posix(), "title": title,
            "family": family, "version": revision, "source_url": source,
            "source_sha256": sha256(raw).hexdigest(), "sha256": sha256(content).hexdigest(),
            "license": license_name, "allowed_roles": ["technician"], "authorized": True}


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    specs = [(*group[:-1], path) for group in (VORON, CNC) for path in group[-1]]
    with ThreadPoolExecutor(max_workers=6) as pool:
        sources = list(pool.map(fetch, specs))
    guides = [convert(item) for item in sources]
    originals = json.loads((ROOT / "config/corpus.voron.json").read_text())["documents"]
    documents = originals + guides
    demo = ROOT / "data/raw/manuel_md100_demo.pdf"
    if demo.exists():
        documents.insert(0, {"id": "md100-demo", "path": "data/raw/manuel_md100_demo.pdf",
                             "title": "Banc MD-100 · Manuel de démonstration", "version": "1.0",
                             "family": "Banc pédagogique fictif", "equipment_ids": ["MD-100"],
                             "allowed_roles": ["technician"], "authorized": True})
    target = ROOT / "data/runtime/corpus.stage1.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps({"documents": documents}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(guides)} guides convertis et vérifiés · manifeste {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
