"""Package X01-X05 extension acceptance evidence from recorded artifacts.

Reads only local verified outputs/evidence (no service is started, no dataset is
modified) and writes:
  evidence/extensions/extension_acceptance_matrix.json
  evidence/extensions/metrics_snapshot.json

Exits 0 only when every extension criterion is verified.
"""

from __future__ import annotations

import ctypes
import json
import platform
import shutil
import struct
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "extensions"
GRAPH = ROOT / "outputs" / "extensions" / "graph"
DISCOVERY = ROOT / "outputs" / "extensions" / "discovery"
X01 = EVIDENCE / "X01"
X02 = EVIDENCE / "X02"
X03 = EVIDENCE / "X03"
X04 = EVIDENCE / "X04"
TESTS = EVIDENCE / "tests"


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def sha256_file(path: Path) -> str | None:
    import hashlib

    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def png_dimensions(path: Path) -> tuple[int, int] | None:
    if not path.is_file():
        return None
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", header[16:24])
    return int(width), int(height)


def parse_junit(path: Path) -> dict:
    if not path.is_file():
        return {"present": False, "tests": 0, "failures": None, "errors": None, "skipped": None, "names": []}
    tree = ET.parse(path)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = sum(int(s.attrib.get("tests", 0)) for s in suites)
    failures = sum(int(s.attrib.get("failures", 0)) for s in suites)
    errors = sum(int(s.attrib.get("errors", 0)) for s in suites)
    skipped = sum(int(s.attrib.get("skipped", 0)) for s in suites)
    names: list[str] = []
    for case in root.iter("testcase"):
        classname = case.attrib.get("classname", "")
        name = case.attrib.get("name", "")
        failed = any(child.tag in ("failure", "error") for child in case)
        names.append({"classname": classname, "name": name, "passed": not failed})
    return {
        "present": True,
        "tests": tests,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "names": names,
    }


def host_memory_mib() -> dict:
    try:
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return {
            "total_mib": round(status.ullTotalPhys / 1024**2, 1),
            "available_mib": round(status.ullAvailPhys / 1024**2, 1),
        }
    except Exception as exc:  # non-Windows fallback
        return {"error": str(exc)}


def main() -> int:
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    criteria: list[dict] = []

    def add(cid: str, extension: str, criterion: str, ok: bool, evidence: list[str], measured: dict):
        criteria.append(
            {
                "id": cid,
                "extension": extension,
                "criterion": criterion,
                "status": "verified" if ok else "pending",
                "evidence": evidence,
                "measured": measured,
            }
        )

    # ---------------- X01 graph ----------------
    summary = read_json(GRAPH / "graph_summary.json", {}) or {}
    metadata = read_json(GRAPH / "graph_metadata.json", {}) or {}
    verification = read_json(X01 / "graph_verification.json", {}) or {}
    build_record = read_json(X01 / "build_record.json", {}) or {}
    preprocessing = metadata.get("preprocessing", {}) or {}
    algorithms = metadata.get("algorithms", {}) or {}
    limitations_text = " ".join(metadata.get("limitations", []) or []).lower()
    graph_file_ok = all(
        (GRAPH / name).is_file()
        for name in [
            "nodes.parquet",
            "edges.parquet",
            "node_metrics.parquet",
            "mobility_graph.graphml",
            "graph_metadata.json",
            "graph_summary.json",
        ]
    )
    reconciled = (
        summary.get("represented_trips", 0)
        + summary.get("excluded_self_loop_rows", 0)
        + summary.get("excluded_invalid_zone_rows", 0)
        + summary.get("excluded_null_zone_rows", 0)
        == summary.get("input_rows_scanned", -1)
    )
    add(
        "X01-SOURCE",
        "X01",
        "Genuine NYC TLC Silver source with provenance, include/exclude counts and valid zones 1-265",
        bool(
            graph_file_ok
            and summary.get("input_rows_scanned") == 2926120
            and summary.get("represented_trips") == 2773811
            and summary.get("excluded_self_loop_rows") == 152309
            and summary.get("excluded_invalid_zone_rows") == 0
            and summary.get("excluded_null_zone_rows") == 0
            and reconciled
            and preprocessing.get("valid_zone_rule")
            and build_record.get("original_build", {}).get("source")
        ),
        [
            "outputs/extensions/graph/graph_summary.json",
            "outputs/extensions/graph/graph_metadata.json",
            "evidence/extensions/X01/build_record.json",
        ],
        {
            "input_rows_scanned": summary.get("input_rows_scanned"),
            "represented_trips": summary.get("represented_trips"),
            "excluded_self_loop_rows": summary.get("excluded_self_loop_rows"),
            "excluded_invalid_zone_rows": summary.get("excluded_invalid_zone_rows"),
            "excluded_null_zone_rows": summary.get("excluded_null_zone_rows"),
            "reconciled": reconciled,
        },
    )
    verifier_checks = verification.get("checks", {}) or {}
    add(
        "X01-GRAPH",
        "X01",
        "Directed weighted pickup->dropoff graph with bounded batches and 10/10 output integrity checks",
        bool(
            summary.get("node_count") == 262
            and summary.get("edge_count") == 26029
            and summary.get("all_checks_passed") is True
            and verification.get("passed") is True
            and verifier_checks
            and all(verifier_checks.values())
            and preprocessing.get("batch_size") == 100000
        ),
        [
            "outputs/extensions/graph/graph_summary.json",
            "evidence/extensions/X01/graph_verification.json",
            "outputs/extensions/graph/mobility_graph.graphml",
        ],
        {
            "node_count": summary.get("node_count"),
            "edge_count": summary.get("edge_count"),
            "batch_size": preprocessing.get("batch_size"),
            "verifier_checks_passed": sum(1 for v in verifier_checks.values() if v),
            "verifier_checks_total": len(verifier_checks),
        },
    )
    betweenness = algorithms.get("betweenness", {}) or {}
    community = algorithms.get("community", {}) or {}
    add(
        "X01-ALGORITHMS",
        "X01",
        "Degree, PageRank, 1/log1p(weight) weighted betweenness and documented undirected Louvain communities",
        bool(
            "1 / log1p(trip_count)" in str(betweenness.get("distance_transform", ""))
            and algorithms.get("pagerank")
            and algorithms.get("degree")
            and community.get("projection")
            and community.get("community_count") == summary.get("community_count") == 4
            and abs(float(summary.get("modularity", 0)) - 0.20820184584066725) < 1e-12
            and abs(float(summary.get("pagerank_sum", 0)) - 1.0) < 1e-9
        ),
        ["outputs/extensions/graph/graph_metadata.json", "outputs/extensions/graph/node_metrics.parquet"],
        {
            "betweenness_distance_transform": betweenness.get("distance_transform"),
            "pagerank_sum": summary.get("pagerank_sum"),
            "max_betweenness": summary.get("max_betweenness"),
            "community_count": summary.get("community_count"),
            "modularity": summary.get("modularity"),
            "louvain_seed": community.get("seed"),
        },
    )
    add(
        "X01-SEMANTICS",
        "X01",
        "No invented zone names/coordinates and explicit non-road-network limitation",
        bool(
            "not a verified physical road network" in limitations_text
            and "no official zone lookup" in limitations_text
            and "without invented names or coordinates" in limitations_text
        ),
        ["outputs/extensions/graph/graph_metadata.json", "docs/GRAPH_ANALYTICS_REPORT.md"],
        {"limitations": metadata.get("limitations", [])[:2]},
    )
    unit_xml = parse_junit(TESTS / "unit_extensions.xml")
    graph_tests = [t for t in unit_xml["names"] if "test_extension_graph" in t["classname"]]
    add(
        "X01-REPEATABILITY",
        "X01",
        "Graph unit tests including deterministic rebuild on a genuine 2-file Silver fixture",
        bool(graph_tests and all(t["passed"] for t in graph_tests) and len(graph_tests) == 4),
        ["tests/unit/test_extension_graph.py", "evidence/extensions/tests/unit_extensions.xml"],
        {"graph_unit_tests_passed": sum(1 for t in graph_tests if t["passed"]), "graph_unit_tests_total": len(graph_tests)},
    )

    # ---------------- X02 discovery ----------------
    manifest = read_json(DISCOVERY / "index_manifest.json", {}) or {}
    evaluation = read_json(DISCOVERY / "evaluation_report.json", {}) or {}
    x02_manifest_copy = read_json(X02 / "index_manifest.json", {}) or {}
    model_record = read_json(X02 / "model_record.json", {}) or {}
    model_file = ROOT / "data" / "extensions" / "discovery" / "model_cache" / "bge-small-en-v1.5" / "model_optimized.onnx"
    qdrant_dir = ROOT / "data" / "extensions" / "discovery" / "qdrant_local"
    qdrant_mode = str(manifest.get("qdrant_mode", "")).lower()
    add(
        "X02-QDRANT",
        "X02",
        "Qdrant Python client in local persistent mode (no server/container) with stable points and payloads",
        bool(
            qdrant_mode.startswith("local persistent")
            and manifest.get("index_name") == "sctp_documents_v1"
            and manifest.get("points_count") == manifest.get("chunk_count")
            and int(manifest.get("points_count", 0)) > 0
            and (qdrant_dir / "meta.json").is_file()
            and qdrant_mode == str(x02_manifest_copy.get("qdrant_mode", "")).lower()
        ),
        [
            "outputs/extensions/discovery/index_manifest.json",
            "evidence/extensions/X02/index_manifest.json",
            "data/extensions/discovery/qdrant_local (gitignored)",
        ],
        {
            "qdrant_mode": manifest.get("qdrant_mode"),
            "collection": manifest.get("index_name"),
            "points_count": manifest.get("points_count"),
            "db_bytes": dir_size(qdrant_dir),
        },
    )
    model_sha = sha256_file(model_file)
    add(
        "X02-MODEL",
        "X02",
        "Local CPU embedding model BAAI/bge-small-en-v1.5 (FastEmbed ONNX), no PyTorch and no remote API",
        bool(
            manifest.get("embedding_model") == "BAAI/bge-small-en-v1.5"
            and manifest.get("embedding_model_dimension") == 384
            and "fastembed" in str(manifest.get("embedding_backend", "")).lower()
            and "no pytorch" in str(manifest.get("embedding_backend", "")).lower()
            and "no remote" in str(manifest.get("embedding_backend", "")).lower()
            and model_sha is not None
            and model_sha == model_record.get("model_sha256")
            and model_record.get("embedding_model_dimension") == 384
        ),
        [
            "outputs/extensions/discovery/index_manifest.json",
            "evidence/extensions/X02/model_record.json",
            "requirements-extensions.txt",
        ],
        {
            "embedding_model": manifest.get("embedding_model"),
            "dimension": manifest.get("embedding_model_dimension"),
            "backend": manifest.get("embedding_backend"),
            "model_bytes": model_file.stat().st_size if model_file.is_file() else None,
            "model_sha256": model_sha,
        },
    )
    sources = manifest.get("sources", []) or []
    hashes = manifest.get("source_hashes", {}) or {}
    add(
        "X02-MANIFEST",
        "X02",
        "Manifest records sources, SHA-256 hashes, counts, model/version and stable chunk metadata; caches gitignored",
        bool(
            manifest.get("document_count") == len(sources)
            and manifest.get("chunk_count", 0) >= manifest.get("document_count", 0)
            and len(sources) > 0
            and all(len(str(s.get("sha256", ""))) == 64 for s in sources)
            and set(hashes.keys()) == {s.get("source_path") for s in sources}
            and manifest.get("index_version")
            and (manifest.get("embedding_cache") or {}).get("embedded_chunks") is not None
            and "data/extensions/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
        ),
        [
            "outputs/extensions/discovery/index_manifest.json",
            ".gitignore",
            "evidence/extensions/X02/index_resources.json",
        ],
        {
            "document_count": manifest.get("document_count"),
            "chunk_count": manifest.get("chunk_count"),
            "points_count": manifest.get("points_count"),
            "embedding_cache": manifest.get("embedding_cache"),
            "index_version": manifest.get("index_version"),
        },
    )
    semantic = evaluation.get("semantic", {}) or {}
    baseline = evaluation.get("keyword_baseline", {}) or {}
    filter_check = evaluation.get("metadata_filter_check", {}) or {}
    add(
        "X02-EVALUATION",
        "X02",
        ">=25 manually defined queries evaluated with Recall@5, MRR@5, success@5, latency and a BM25 baseline plus metadata filter check",
        bool(
            evaluation.get("query_count", 0) >= 25
            and len(evaluation.get("per_query", []) or []) == evaluation.get("query_count")
            and all(k in semantic for k in ("recall_at_5", "mrr_at_5", "retrieval_success_at_5", "latency_ms_mean"))
            and all(k in baseline for k in ("recall_at_5", "mrr_at_5", "retrieval_success_at_5", "latency_ms_mean"))
            and filter_check.get("all_results_match_filter") is True
            and int(filter_check.get("result_count", 0)) > 0
            and evaluation.get("index_document_count") == manifest.get("document_count")
            and evaluation.get("index_chunk_count") == manifest.get("chunk_count")
        ),
        [
            "outputs/extensions/discovery/evaluation_report.json",
            "evidence/extensions/X02/evaluation.log",
            "src/extensions/discovery/evaluation.py",
        ],
        {
            "query_count": evaluation.get("query_count"),
            "top_k": evaluation.get("top_k"),
            "semantic": semantic,
            "keyword_baseline": baseline,
            "metadata_filter_check": {
                "filter": filter_check.get("filter"),
                "result_count": filter_check.get("result_count"),
                "all_results_match_filter": filter_check.get("all_results_match_filter"),
            },
        },
    )
    discovery_tests = [t for t in unit_xml["names"] if "test_extension_discovery" in t["classname"]]
    add(
        "X02-UNIT-TESTS",
        "X02",
        "Discovery unit tests (extraction, chunking, persistent build/search/filter/incremental rebuild, ranking, manifest consistency)",
        bool(discovery_tests and all(t["passed"] for t in discovery_tests) and len(discovery_tests) >= 6),
        ["tests/unit/test_extension_discovery.py", "evidence/extensions/tests/unit_extensions.xml"],
        {"discovery_unit_tests_passed": sum(1 for t in discovery_tests if t["passed"]), "discovery_unit_tests_total": len(discovery_tests)},
    )

    # ---------------- X03 API ----------------
    smoke = read_json(X03 / "endpoints_smoke.json", {}) or {}
    endpoints = smoke.get("endpoints", []) or []
    endpoint_by_path = {e.get("path"): e for e in endpoints}
    required_paths = [
        "/health",
        "/api/v1/catalog",
        "/api/v1/products",
        "/api/v1/products/traffic_hourly_v1",
        "/api/v1/products/traffic_hourly_v1/sample",
        "/api/v1/traffic/hourly",
        "/api/v1/streaming/windows",
        "/api/v1/quality/summary",
        "/api/v1/benchmarks",
        "/api/v1/graph/zones",
        "/api/v1/graph/edges",
        "/api/v1/graph/metrics",
        "/api/v1/discovery/search",
        "/openapi.json",
        "/docs",
    ]
    add(
        "X03-ENDPOINTS",
        "X03",
        "13 documented GET endpoints (plus /docs,/openapi.json) served by the independent FastAPI service on 127.0.0.1:8000",
        bool(
            smoke.get("all_ok") is True
            and smoke.get("service") == "sctp-rest-api"
            and all(endpoint_by_path.get(p, {}).get("status") == 200 for p in required_paths)
            and (ROOT / "src" / "api" / "main.py").is_file()
            and (ROOT / "src" / "api" / "models.py").is_file()
        ),
        ["evidence/extensions/X03/endpoints_smoke.json", "src/api/main.py", "docs/REST_API_REFERENCE.md"],
        {
            "service": smoke.get("service"),
            "version": smoke.get("version"),
            "api_version": smoke.get("api_version"),
            "base_url": smoke.get("base_url"),
            "checked_paths_200": sum(1 for e in endpoints if e.get("status") == 200),
            "checked_paths_total": len(endpoints),
        },
    )
    readonly = smoke.get("read_only_checks", {}) or {}
    cors = smoke.get("cors_checks", {}) or {}
    add(
        "X03-BOUNDARIES",
        "X03",
        "Read-only guard (405 on writes), structured errors and CORS restricted to local dashboard origins",
        bool(
            len(readonly) >= 4
            and all(v.get("status") == 405 and v.get("error_code") == "method_not_allowed" for v in readonly.values())
            and cors.get("http://127.0.0.1:8501") == "http://127.0.0.1:8501"
            and cors.get("http://localhost:8501") == "http://localhost:8501"
            and cors.get("http://evil.example") is None
        ),
        ["evidence/extensions/X03/endpoints_smoke.json", "tests/integration/test_extension_api.py"],
        {"read_only_checks": readonly, "cors_checks": cors},
    )
    integration_xml = parse_junit(TESTS / "integration_extensions.xml")
    api_tests = [t for t in integration_xml["names"] if "test_extension_api" in t["classname"]]
    api_log = (X03 / "api_tests.log").read_text(encoding="utf-8", errors="replace") if (X03 / "api_tests.log").is_file() else ""
    add(
        "X03-TESTS",
        "X03",
        "API integration tests exercise every endpoint against real verified data",
        bool(api_tests and all(t["passed"] for t in api_tests) and len(api_tests) == 9 and "9 pass" in api_log),
        ["tests/integration/test_extension_api.py", "evidence/extensions/X03/api_tests.log", "evidence/extensions/tests/integration_extensions.xml"],
        {"api_integration_tests_passed": sum(1 for t in api_tests if t["passed"]), "api_integration_tests_total": len(api_tests)},
    )

    # ---------------- X04 dashboard ----------------
    dashboard_text = (ROOT / "src" / "visualisation" / "dashboard.py").read_text(encoding="utf-8")
    import re as _re

    pages_match = _re.search(r"^PAGES\s*=\s*\[(.*?)\]", dashboard_text, _re.M | _re.S)
    pages = _re.findall(r'"([^"]+)"', pages_match.group(1)) if pages_match else []
    expected_first_five = ["Overview", "Traffic Analytics", "Streaming Analytics", "Data Products", "Quality & Performance"]
    core_xml = parse_junit(ROOT / "evidence" / "_tests" / "integration_tests.xml")
    core_dashboard_ui_passed = bool(
        core_xml.get("present")
        and core_xml.get("failures") == 0
        and any("test_dashboard_ui" in t["classname"] and t["passed"] for t in core_xml["names"])
    )
    add(
        "X04-PAGES",
        "X04",
        "Original five dashboard pages preserved in order plus Mobility Graph Analytics, Semantic Data Discovery and API Explorer",
        bool(
            len(pages) == 8
            and pages[:5] == expected_first_five
            and pages[5:] == ["Mobility Graph Analytics", "Semantic Data Discovery", "API Explorer"]
            and core_dashboard_ui_passed
        ),
        ["src/visualisation/dashboard.py", "tests/integration/test_dashboard_ui.py", "evidence/_tests/integration_tests.xml"],
        {"pages": pages, "core_dashboard_ui_tests_passed": core_dashboard_ui_passed},
    )
    dashboard_tests = [t for t in integration_xml["names"] if "test_extensions_dashboard" in t["classname"]]
    capture_log = read_json(X04 / "capture_log.json", {}) or {}
    captures = capture_log.get("captures", []) if isinstance(capture_log, dict) else []
    required_shots = {
        "page_mobility_graph_analytics.png",
        "page_semantic_discovery.png",
        "page_api_explorer.png",
        "page_api_explorer_offline.png",
    }
    shots_ok = []
    for shot in captures:
        path = X04 / str(shot.get("file", ""))
        dims = png_dimensions(path)
        shots_ok.append(
            bool(
                path.is_file()
                and dims == (int(shot.get("width", 0)), int(shot.get("height", 0)))
                and sha256_file(path) == shot.get("sha256")
                and shot.get("bytes") == path.stat().st_size
            )
        )
    captured_files = {str(c.get("file")) for c in captures}
    add(
        "X04-RENDERING",
        "X04",
        "Extension pages render real data, show explicit REST API offline state and are captured as real screenshots",
        bool(
            dashboard_tests
            and all(t["passed"] for t in dashboard_tests)
            and len(dashboard_tests) == 3
            and required_shots.issubset(captured_files)
            and len(shots_ok) == len(captures)
            and all(shots_ok)
        ),
        [
            "tests/integration/test_extensions_dashboard.py",
            "evidence/extensions/X04/capture_log.json",
            "evidence/extensions/X04/README.md",
        ],
        {
            "extension_dashboard_tests_passed": sum(1 for t in dashboard_tests if t["passed"]),
            "extension_dashboard_tests_total": len(dashboard_tests),
            "screenshots": [c.get("file") for c in captures],
        },
    )

    # ---------------- X05 tests/evidence/docs ----------------
    required_scripts = [
        "scripts/101_build_mobility_graph.ps1",
        "scripts/102_build_discovery_index.ps1",
        "scripts/103_test_extensions.ps1",
        "scripts/104_start_api.ps1",
    ]
    required_docs = [
        "docs/EXTENSIONS_OVERVIEW.md",
        "docs/EXTENSIONS_ARCHITECTURE.md",
        "docs/GRAPH_ANALYTICS_REPORT.md",
        "docs/SEMANTIC_DISCOVERY_REPORT.md",
        "docs/REST_API_REFERENCE.md",
        "docs/EXTENSION_EVALUATION_REPORT.md",
    ]
    required_evidence = [
        "evidence/extensions/X01/graph_verification.json",
        "evidence/extensions/X01/build_record.json",
        "evidence/extensions/X02/index_manifest.json",
        "evidence/extensions/X02/evaluation_report.json",
        "evidence/extensions/X02/model_record.json",
        "evidence/extensions/X03/endpoints_smoke.json",
        "evidence/extensions/X03/api_tests.log",
        "evidence/extensions/X04/capture_log.json",
        "evidence/extensions/tests/unit_extensions.xml",
        "evidence/extensions/tests/integration_extensions.xml",
    ]
    add(
        "X05-SCRIPTS-DOCS",
        "X05",
        "Required scripts 101-104, six extension documents, updated core docs and evidence artifacts are present",
        bool(
            all((ROOT / p).is_file() for p in required_scripts + required_docs + required_evidence)
            and all(
                (ROOT / p).is_file()
                for p in [
                    "README.md",
                    "docs/DASHBOARD_GUIDE.md",
                    "docs/ARCHITECTURE.md",
                    "docs/VISUALISATION_SOURCE_TRACE.md",
                    "requirements-extensions.txt",
                ]
            )
            and "## 20. Advanced Extensions" in (ROOT / "README.md").read_text(encoding="utf-8")
            and "Mobility Graph Analytics" in (ROOT / "docs" / "VISUALISATION_SOURCE_TRACE.md").read_text(encoding="utf-8")
            and "no llm" in (ROOT / "docs" / "SEMANTIC_DISCOVERY_REPORT.md").read_text(encoding="utf-8").lower()
        ),
        ["scripts/101_build_mobility_graph.ps1", "scripts/102_build_discovery_index.ps1", "scripts/103_test_extensions.ps1", "scripts/104_start_api.ps1"]
        + required_docs,
        {"scripts": required_scripts, "docs": required_docs, "evidence_files": required_evidence},
    )
    core_matrix = read_json(ROOT / "docs" / "acceptance_matrix.json", {}) or {}
    core_summary = core_matrix.get("summary", {}) or {}
    core_acceptance = bool(core_summary.get("verified") == 9 and core_summary.get("total") == 9 and core_summary.get("partial") == 0 and core_summary.get("pending") == 0)
    core_acceptance_log = EVIDENCE / "core_acceptance.log"
    add(
        "X05-CORE-PRESERVED",
        "X05",
        "Core AC01-AC09 acceptance remains verified 9/9 after extension work (no core artifacts rewritten)",
        bool(core_acceptance and core_acceptance_log.is_file() and "exit=0" in core_acceptance_log.read_text(encoding="utf-8", errors="replace")),
        ["docs/acceptance_matrix.json", "evidence/acceptance_matrix.json", "evidence/extensions/core_acceptance.log"],
        {"core_matrix_summary": core_summary, "core_acceptance_log_present": core_acceptance_log.is_file()},
    )
    unit_all_ok = bool(
        unit_xml["present"]
        and unit_xml["tests"] == 10
        and unit_xml["failures"] == 0
        and unit_xml["errors"] == 0
        and unit_xml["skipped"] == 0
    )
    integration_all_ok = bool(
        integration_xml["present"]
        and integration_xml["tests"] == 12
        and integration_xml["failures"] == 0
        and integration_xml["errors"] == 0
        and integration_xml["skipped"] == 0
    )
    add(
        "X05-TESTS",
        "X05",
        "Extension test suites pass: 10 unit tests and 12 integration tests (0 failed/skipped) recorded as JUnit XML",
        bool(unit_all_ok and integration_all_ok),
        ["evidence/extensions/tests/unit_extensions.xml", "evidence/extensions/tests/integration_extensions.xml", "scripts/103_test_extensions.ps1"],
        {
            "unit_tests": {k: unit_xml[k] for k in ("tests", "failures", "errors", "skipped")},
            "integration_tests": {k: integration_xml[k] for k in ("tests", "failures", "errors", "skipped")},
        },
    )
    compile_log = EVIDENCE / "compileall.log"
    core_unit_xml = parse_junit(ROOT / "evidence" / "_tests" / "unit_tests.xml")
    add(
        "X05-COMPILE-AND-CORE-TESTS",
        "X05",
        "compileall passes and the complete project test suite still passes (85 unit + 52 integration)",
        bool(
            compile_log.is_file()
            and "exit=0" in compile_log.read_text(encoding="utf-8", errors="replace")
            and core_unit_xml.get("present")
            and core_unit_xml.get("tests") == 85
            and core_unit_xml.get("failures") == 0
            and core_unit_xml.get("errors") == 0
            and core_xml.get("present")
            and core_xml.get("tests") == 52
            and core_xml.get("failures") == 0
            and core_xml.get("errors") == 0
        ),
        ["evidence/extensions/compileall.log", "evidence/_tests/unit_tests.xml", "evidence/_tests/integration_tests.xml"],
        {
            "compileall_log_present": compile_log.is_file(),
            "core_unit": {k: core_unit_xml.get(k) for k in ("tests", "failures", "errors", "skipped")},
            "core_integration": {k: core_xml.get(k) for k in ("tests", "failures", "errors", "skipped")},
        },
    )

    verified = sum(1 for c in criteria if c["status"] == "verified")
    matrix = {
        "matrix_name": "SCTP advanced extension acceptance matrix (X01-X05)",
        "student_id_status": "231091015 - 04-projects/231091015",
        "generated_at_utc": now,
        "core_baseline": {
            "acceptance_summary": core_summary,
            "acceptance_preserved": core_acceptance,
            "note": "Extensions are additive; the four official T07 products, contracts, checksums, HDFS paths and AC01-AC09 evidence are unchanged.",
        },
        "summary": {
            "total": len(criteria),
            "verified": verified,
            "partial": 0,
            "pending": len(criteria) - verified,
        },
        "criteria": criteria,
    }
    write_json(EVIDENCE / "extension_acceptance_matrix.json", matrix)

    snapshot = {
        "measured_at_utc": now,
        "platform": platform.platform(),
        "python": sys.version,
        "host_memory": host_memory_mib(),
        "disk_free_gib": round(shutil.disk_usage(ROOT).free / 1024**3, 2),
        "graph": {
            "node_count": summary.get("node_count"),
            "edge_count": summary.get("edge_count"),
            "represented_trips": summary.get("represented_trips"),
            "input_rows_scanned": summary.get("input_rows_scanned"),
            "excluded_self_loop_rows": summary.get("excluded_self_loop_rows"),
            "community_count": summary.get("community_count"),
            "modularity": summary.get("modularity"),
            "all_checks_passed": summary.get("all_checks_passed"),
            "output_bytes": dir_size(GRAPH),
        },
        "discovery": {
            "document_count": manifest.get("document_count"),
            "chunk_count": manifest.get("chunk_count"),
            "points_count": manifest.get("points_count"),
            "embedding_model": manifest.get("embedding_model"),
            "embedding_model_dimension": manifest.get("embedding_model_dimension"),
            "embedding_cache": manifest.get("embedding_cache"),
            "qdrant_db_bytes": dir_size(qdrant_dir),
            "embedding_cache_bytes": (qdrant_dir.parent / "embedding_cache.json").stat().st_size
            if (qdrant_dir.parent / "embedding_cache.json").is_file()
            else 0,
            "model_bytes": model_file.stat().st_size if model_file.is_file() else None,
            "evaluation": {
                "query_count": evaluation.get("query_count"),
                "semantic": semantic,
                "keyword_baseline": baseline,
                "metadata_filter_check": {
                    k: v for k, v in filter_check.items() if k != "source_paths"
                },
            },
        },
        "x04_captures": [
            {k: c.get(k) for k in ("file", "url", "wait_text", "width", "height", "bytes", "sha256", "captured_at_utc")}
            for c in captures
        ],
        "extension_output_bytes": dir_size(ROOT / "outputs" / "extensions"),
        "extension_evidence_bytes": dir_size(EVIDENCE),
    }
    write_json(EVIDENCE / "metrics_snapshot.json", snapshot)

    print(json.dumps({"summary": matrix["summary"], "pending": [c["id"] for c in criteria if c["status"] != "verified"]}, indent=2))
    return 0 if verified == len(criteria) else 1


if __name__ == "__main__":
    raise SystemExit(main())
