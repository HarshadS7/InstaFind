# PyInstaller spec for the engine sidecar. Build with: scripts/build_engine.py
# One-folder build: starts faster than one-file (which unpacks to a temp dir on every launch).
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

# Nothing here needs a GUI, a test runner or the stdlib's networking extras.
EXCLUDES = [
    "tkinter", "unittest", "pytest", "doctest", "pydoc", "test", "lib2to3",
    "ftplib", "smtplib", "imaplib", "poplib", "telnetlib", "xmlrpc",
    "matplotlib", "scipy", "pandas", "IPython", "setuptools", "pip",
]

a = Analysis(
    ["engine_entry.py"],
    pathex=[".."],
    binaries=collect_dynamic_libs("onnxruntime") + collect_dynamic_libs("usearch"),
    hiddenimports=[
        "engine.api.real",
        "engine.models.onnx_text",
        "engine.models.onnx_rerank",
        *collect_submodules("rapidocr", filter=lambda name: ".inference_engine." not in name),
        *collect_submodules("rapidocr.inference_engine.onnxruntime"),
    ],
    datas=collect_data_files("rapidocr"),  # the OCR models and their settings
    excludes=EXCLUDES,
    noarchive=False,
)
# OpenCV brings a 30 MB video decoder; OCR only uses its image functions. NumPy's 20 MB maths
# library is collected twice; it loads the copy in numpy.libs.
a.binaries = [
    b
    for b in a.binaries
    if "videoio_ffmpeg" not in b[0] and not b[0].startswith("libscipy_openblas")
]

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
