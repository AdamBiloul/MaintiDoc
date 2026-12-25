"""Lance l'API et Streamlit en arrière-plan sur la boucle locale uniquement."""
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

root = Path(__file__).resolve().parents[1]
runtime = root / "data/runtime"
runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
if os.name == "posix":
    runtime.chmod(0o700)
if not (root / "data/index_v1.json").exists() or not (root / "config/users.local.json").exists():
    raise SystemExit("Exécutez d'abord scripts/setup_demo.py puis python -m maintidoc.ingest.")
ui_port = int(os.getenv("MAINTIDOC_UI_PORT", "8501"))
for name, url, command in [
    ("api", "http://127.0.0.1:8000/health", [sys.executable, "-m", "uvicorn", "maintidoc.api:app", "--host", "127.0.0.1", "--port", "8000", "--workers", "1", "--no-proxy-headers"]),
    ("ui", f"http://127.0.0.1:{ui_port}/_stcore/health", [sys.executable, "-m", "streamlit", "run", "ui/streamlit_app.py", "--server.address", "127.0.0.1", "--server.port", str(ui_port), "--server.headless", "true", "--browser.gatherUsageStats", "false"]),
]:
    try:
        with urllib.request.urlopen(url, timeout=2):
            print(f"{name} répond déjà ; processus conservé.")
    except OSError:
        with (runtime / f"{name}.out.log").open("a") as out, (runtime / f"{name}.err.log").open("a") as err:
            environment = os.environ.copy()
            if name == "ui":
                environment["MAINTIDOC_LOCAL_DEMO"] = "1"
            process = subprocess.Popen(command, cwd=root, stdout=out, stderr=err, env=environment,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        (runtime / f"{name}.pid").write_text(str(process.pid), encoding="ascii")
        print(f"{name} lancé (PID {process.pid}).")
print(f"Interface : http://127.0.0.1:{ui_port} — API : http://127.0.0.1:8000/docs")
