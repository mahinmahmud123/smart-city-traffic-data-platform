"""X02 semantic data discovery over SCTP documentation and metadata."""

# On this Windows host, importing ONNX Runtime (through qdrant_client/fastembed)
# *after* pandas/pyarrow in the same process can crash with a native access
# violation. Import it here, before any discovery module pulls in data libraries,
# on the main importing thread. Guarded so environments without the optional
# extension dependencies can still import the package.
try:  # pragma: no cover - import side effect only
    import onnxruntime as _onnxruntime  # noqa: F401
except Exception:  # pragma: no cover - optional dependency
    _onnxruntime = None
