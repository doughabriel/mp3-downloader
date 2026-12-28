#!/usr/bin/env python3
"""Script to sync modified backend files to src-tauri/backend/app/."""
from pathlib import Path
import shutil

# Files to sync (relative paths, from repo root)
files_to_sync = [
    "backend/app/config.py",
    "backend/app/main.py",
    "backend/app/media.py",
    "backend/app/settings_store.py",
]

# Paths
root = Path(__file__).resolve().parent
src_tauri_backend = root / "src-tauri" / "backend" / "app"

print(f"Root: {root}")
print(f"Target: {src_tauri_backend}")

# Ensure target dir exists
src_tauri_backend.mkdir(parents=True, exist_ok=True)

# Sync each file
for rel_path in files_to_sync:
    src = root / rel_path
    dst = src_tauri_backend / (rel_path.split("/")[-1])

    if not src.exists():
        print(f"[SKIP] Source missing: {src}")
        continue

    shutil.copy2(src, dst)
    print(f"[COPY] {src} -> {dst}")

print("\nOK Sync complete.")