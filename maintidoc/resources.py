"""Mesure instantanée du système et des processus de l'API."""
from pathlib import Path

import psutil


def snapshot():
    api = psutil.Process()
    workers = [api, *api.children(recursive=True)]
    for process in workers:
        try:
            process.cpu_percent()
        except psutil.Error:
            continue
    system_cpu = psutil.cpu_percent(interval=0.25)
    memory = psutil.virtual_memory()
    rss = 0
    cpu = 0.0
    for process in workers:
        try:
            usage = process.cpu_percent()
            rss += process.memory_info().rss
            cpu += usage
        except psutil.Error:
            # Un worker d'encodage peut se terminer pendant le prélèvement.
            continue
    return {
        "scope": "docker" if Path("/.dockerenv").exists() else "host",
        "cpu_percent": system_cpu,
        "ram_percent": memory.percent,
        "total_bytes": memory.total,
        "available_bytes": memory.available,
        "api_cores": round(cpu / 100, 2),
        "api_rss_bytes": rss,
    }
