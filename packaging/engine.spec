# PyInstaller spec for the engine sidecar. Build with: scripts/build_engine.sh
# One-folder build: starts faster than one-file (which unpacks to a temp dir on every launch).
from PyInstaller.utils.hooks import collect_dynamic_libs

# Nothing here needs a GUI, a test runner or the stdlib's networking extras.
EXCLUDES = [
    "tkinter", "unittest", "pytest", "doctest", "pydoc", "test", "lib2to3",
    "ftplib", "smtplib", "imaplib", "poplib", "telnetlib", "xmlrpc",
    "matplotlib", "scipy", "pandas", "PIL", "IPython", "setuptools", "pip",
]

a = Analysis(
    ["engine_entry.py"],
    pathex=[".."],
    binaries=collect_dynamic_libs("onnxruntime") + collect_dynamic_libs("usearch"),
    hiddenimports=[
        "engine.api.real",
        "engine.models.onnx_text",
        "engine.models.onnx_rerank",
    ],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="instafind-engine",
    console=True,  # a sidecar: the app starts it hidden and reads its output
    strip=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="instafind-engine")
