"""Initialisation du volume de démo, avant le démarrage de l'unique écrivain Qdrant."""
from pathlib import Path
from shutil import copyfile
import subprocess
import sys


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def main():
    run("scripts/setup_demo.py")
    raw = Path("data/raw")
    raw.mkdir(exist_ok=True)
    copyfile("examples/manuel_md100_activite.pdf", raw / "manuel_md100_demo.pdf")
    if not Path(".models/bge-m3/pytorch_model.bin").is_file():
        run("scripts/download_bge.py")
    if not (Path(".models/smolvlm/model.safetensors").is_file()
            and Path("data/evaluation/vision_model.json").is_file()):
        run("scripts/download_vision.py")
    if not (Path("data/evaluation/clip_models.json").is_file()
            and all(Path(f".models/clip-{kind}/modules.json").exists() for kind in ("image", "text"))):
        run("scripts/download_clip.py")
    if not Path("data/index_v1.json").exists():
        run("-m", "maintidoc.ingest", "--manifest", "config/corpus.md100.json")
    if not Path("data/index_figures_v2.json").exists():
        run("-m", "maintidoc.figures")


if __name__ == "__main__":
    main()
