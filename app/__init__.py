import os, sys, pathlib
# Make backend/app available as the top-level 'app' package for test imports.
_backend_path = pathlib.Path(__file__).resolve().parent.parent / 'backend' / 'app'
# Ensure package __path__ includes the backend app directory.
__path__ = [str(_backend_path)]
# Expose submodules for convenient imports.
__all__ = [
    'clean', 'http', 'cookies', 'validate', 'media', 'config', 'settings_store',
    'models', 'admin', 'updater'
]

