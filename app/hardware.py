import os
import shutil
import json
import platform
import subprocess
from functools import lru_cache
from pathlib import Path

import psutil
CATALOG_PATH = Path(__file__).resolve().parent/ "data" / "catalog.json"
BYTES_PER_GB = 1024 ** 3

def _find_nvidia_smi() -> str | None:
    found = shutil.which("nvidia-smi")
    if found:
        return found
    candidates = [
        r"C:\Windows\System32\nvidia-smi.exe",
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
    ]
    return next((p for p in candidates if os.path.exists(p)), None)

def _detect_nvidia() -> dict | None:
    exe = _find_nvidia_smi()
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not out:
        return None
    first_gpu = out.splitlines()[0]
    name, vram_mb = [part.strip() for part in first_gpu.rsplit(",", 1)]
    return {"name": name, "vram_gb": round(int(vram_mb) / 1024, 1)}

@lru_cache(maxsize=1)
def detect() -> dict:
    return {
        "os" :platform.system(),
        "ram_gb": round(psutil.virtual_memory().total / BYTES_PER_GB, 1),
        "apple_silicon": platform.system() == "Darwin" and platform.machine() == "arm64",
        "gpu": _detect_nvidia(),
    }

def assess(model: dict, hw: dict) -> str:
    """Return "good", "slow", "too_large" or cloud for this model on this machine"""

    if not model["local"]:
        return "cloud"
    gpu = hw["gpu"]
    vram = gpu["vram_gb"] if gpu else 0
    if vram and vram >= model["size_gb"] + 1.5:
        return "good"  # fits entirely in the gpu
    if hw["apple_silicon"] and hw["ram_gb"] * 0.7 >= model["min_ram_gb"]:
        return "good"  # unified memory, MacOS utilizes ~30%
    if hw["ram_gb"] + vram >= model["min_ram_gb"] + 2:
        return "slow"  # CPU, or partial GPU offload
    return "too_large"

def load_catalog() -> list[dict]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

def catalog_with_fit() -> list[dict]:
    hw = detect()
    return [{**model, "fit": assess(model, hw)} for model in load_catalog()]