"""Independent read-only REST API for SCTP products and extensions (X03).

Run locally with:
    .venv\\Scripts\\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
Swagger UI: http://127.0.0.1:8000/docs ; OpenAPI: http://127.0.0.1:8000/openapi.json
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

# Preload the native ONNX Runtime DLLs on the importing (main) thread and
# *before* pandas/pyarrow/numpy. On this Windows host, loading onnxruntime
# after pandas+pyarrow triggers an access violation, and importing it first
# inside a Starlette worker thread also crashes. Doing it here makes later
# discovery imports safe.
try:  # pragma: no cover - import side effect only
    import qdrant_client  # noqa: F401
    import fastembed  # noqa: F401
except Exception:  # optional extension dependencies
    pass

import numpy as np
import pandas as pd

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.visualisation.data.repository import (
    PRODUCT_NAMES,
    DashboardDataError,
    load_catalog,
    load_product_dataset,
    project_root,
    read_json_artifact,
)

from .models import (
    ApiErrorDetail,
    ApiErrorResponse,
    BenchmarksResponse,
    CatalogResponse,
    DiscoverySearchResponse,
    GraphEdgesResponse,
    GraphMetricsResponse,
    GraphZonesResponse,
    HealthData,
    HealthResponse,
    Pagination,
    ProductDetailResponse,
    ProductSampleResponse,
    ProductsResponse,
    ProductSummary,
    QualitySummaryResponse,
    StreamingWindowsResponse,
    TrafficHourlyResponse,
)

API_VERSION = "v1"
API_SERVICE_VERSION = "1.0.0"
logger = logging.getLogger("sctp.api")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

ROOT = project_root()
GRAPH_DIR = ROOT / "outputs" / "extensions" / "graph"
DISCOVERY_MANIFEST = ROOT / "outputs" / "extensions" / "discovery" / "index_manifest.json"
DASHBOARD_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "SCTP_DASHBOARD_ORIGINS",
        "http://127.0.0.1:8501,http://localhost:8501",
    ).split(",")
    if origin.strip()
]
PRODUCT_FILES = {name: f"evidence/AC07/readback_copies/{name}" for name in PRODUCT_NAMES}
GRAPH_FILES = ["nodes.parquet", "edges.parquet", "node_metrics.parquet", "graph_metadata.json", "graph_summary.json"]

app = FastAPI(
    title="SCTP Advanced REST API",
    description=(
        "Read-only REST API exposing the four verified SCTP data products, analytical results, "
        "X01 zone mobility graph outputs, and X02 semantic discovery search. All endpoints are GET-only."
    ),
    version=API_SERVICE_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=DASHBOARD_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _clean_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (pd.Timestamp, datetime)):
        if pd.isna(value):
            return None
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def frame_records(frame: pd.DataFrame, columns: list[str] | None = None) -> list[dict[str, Any]]:
    cols = columns or list(frame.columns)
    records = frame[cols].to_dict(orient="records")
    return [{k: _clean_value(v) for k, v in row.items()} for row in records]


def paginate(total: int, page: int, page_size: int) -> tuple[Pagination, int, int]:
    total_pages = math.ceil(total / page_size) if total else 0
    offset = (page - 1) * page_size
    meta = Pagination(
        page=page,
        page_size=page_size,
        total_items=total,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_previous=page > 1 and total_pages > 0,
    )
    return meta, offset, offset + page_size


@app.middleware("http")
async def logging_and_readonly_middleware(request: Request, call_next):
    started = time.perf_counter()
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        response = JSONResponse(
            status_code=405,
            content=jsonable_encoder(
                ApiErrorResponse(
                    error=ApiErrorDetail(
                        code="method_not_allowed",
                        message="This API is read-only; only GET, HEAD and OPTIONS are supported.",
                        details={"method": request.method, "path": request.url.path},
                    )
                ).model_dump()
            ),
        )
        logger.info("%s %s -> %s %.1fms", request.method, request.url.path, response.status_code, (time.perf_counter() - started) * 1000)
        return response
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error for %s %s", request.method, request.url.path)
        raise
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info("%s %s -> %s %.1fms", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    codes = {404: "not_found", 405: "method_not_allowed", 422: "validation_error", 503: "service_unavailable"}
    payload = ApiErrorResponse(
        error=ApiErrorDetail(
            code=codes.get(exc.status_code, "http_error"),
            message=str(exc.detail),
            details={"path": request.url.path, "status": exc.status_code},
        )
    )
    return JSONResponse(status_code=exc.status_code, content=jsonable_encoder(payload.model_dump()))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    payload = ApiErrorResponse(
        error=ApiErrorDetail(
            code="validation_error",
            message="Request validation failed.",
            details=jsonable_encoder(exc.errors()),
        )
    )
    return JSONResponse(status_code=422, content=jsonable_encoder(payload.model_dump()))


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s", request.url.path)
    payload = ApiErrorResponse(
        error=ApiErrorDetail(
            code="internal_error",
            message="An unexpected server error occurred.",
            details={"path": request.url.path, "type": type(exc).__name__},
        )
    )
    return JSONResponse(status_code=500, content=jsonable_encoder(payload.model_dump()))


@lru_cache(maxsize=8)
def _cached_dataset(name: str):
    return load_product_dataset(name, ROOT)


@lru_cache(maxsize=1)
def _cached_catalog() -> dict[str, Any]:
    return load_catalog(ROOT)


@lru_cache(maxsize=8)
def _cached_json(relative: str) -> dict[str, Any]:
    return read_json_artifact(relative, ROOT)


@lru_cache(maxsize=4)
def _cached_graph_table(filename: str) -> pd.DataFrame:
    import pyarrow.parquet as pq

    path = GRAPH_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Graph output missing: outputs/extensions/graph/{filename}")
    return pq.read_table(path).to_pandas()


_discovery_index = None
_discovery_error: str | None = None


def _get_discovery_index():
    global _discovery_index, _discovery_error
    if _discovery_index is not None:
        return _discovery_index
    try:
        from src.extensions.discovery.search import DiscoveryIndex

        _discovery_index = DiscoveryIndex(manifest_path=DISCOVERY_MANIFEST)
        _discovery_error = None
        return _discovery_index
    except Exception as exc:  # missing manifest, locked DB, missing package
        _discovery_error = str(exc)
        raise HTTPException(
            status_code=503,
            detail=f"Semantic discovery index is unavailable: {exc}",
        ) from exc


def _parse_date_filter(value: str | None, name: str) -> pd.Timestamp | None:
    if value is None:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid {name}; expected YYYY-MM-DD.") from exc
    return pd.Timestamp(value)


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    graph_ok = all((GRAPH_DIR / name).is_file() for name in GRAPH_FILES)
    return HealthResponse(
        generated_at_utc=utc_now(),
        data=HealthData(
            service="sctp-rest-api",
            version=API_SERVICE_VERSION,
            api_version=API_VERSION,
            status="ok",
            read_only=True,
            project_root_present=ROOT.is_dir(),
            official_products=len(PRODUCT_NAMES),
            graph_available=graph_ok,
            discovery_manifest_present=DISCOVERY_MANIFEST.is_file(),
            discovery_open=_discovery_index is not None,
        ),
    )


@app.get("/api/v1/catalog", response_model=CatalogResponse, tags=["catalogue"])
def get_catalog() -> CatalogResponse:
    catalog = _cached_catalog()
    return CatalogResponse(generated_at_utc=utc_now(), source="outputs/products/product_catalog.json", data=catalog)


@app.get("/api/v1/products", response_model=ProductsResponse, tags=["products"])
def list_products() -> ProductsResponse:
    catalog = _cached_catalog()
    products = catalog.get("products", {})
    validation_results = (catalog.get("validation") or {}).get("results", {})
    summaries: list[ProductSummary] = []
    for name in PRODUCT_NAMES:
        entry = products.get(name, {})
        validation = validation_results.get(name, {})
        summaries.append(
            ProductSummary(
                name=name,
                version=entry.get("product_version") or entry.get("version"),
                row_count=entry.get("record_count") if entry.get("record_count") is not None else entry.get("row_count"),
                hdfs_path=entry.get("hdfs_path") or (entry.get("consumer_read_instructions") or {}).get("hdfs_path"),
                contract=entry.get("contract"),
                official_t07_product=True,
                validation_passed=validation.get("passed"),
            )
        )
    return ProductsResponse(
        generated_at_utc=utc_now(),
        source="outputs/products/product_catalog.json",
        count=len(summaries),
        data=summaries,
    )


@app.get("/api/v1/products/{product_name}", response_model=ProductDetailResponse, tags=["products"])
def get_product(product_name: str) -> ProductDetailResponse:
    if product_name not in PRODUCT_NAMES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown product '{product_name}'. Valid products: {', '.join(PRODUCT_NAMES)}.",
        )
    catalog = _cached_catalog()
    contract_path = ROOT / "contracts" / f"{product_name}.schema.json"
    if not contract_path.is_file():
        raise HTTPException(status_code=503, detail=f"Contract schema missing for {product_name}")
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    entry = catalog.get("products", {}).get(product_name, {})
    validation = (catalog.get("validation") or {}).get("results", {}).get(product_name, {})
    data = {
        "product_name": product_name,
        "catalogue_entry": entry,
        "contract": {
            "path": f"contracts/{product_name}.schema.json",
            "title": contract.get("title"),
            "description": contract.get("description"),
            "required": contract.get("required", []),
            "properties": contract.get("properties", {}),
        },
        "validation": validation,
        "source_files": PRODUCT_FILES[product_name],
    }
    return ProductDetailResponse(
        generated_at_utc=utc_now(),
        source=f"outputs/products/product_catalog.json + contracts/{product_name}.schema.json",
        data=data,
    )


@app.get("/api/v1/products/{product_name}/sample", response_model=ProductSampleResponse, tags=["products"])
def get_product_sample(
    product_name: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> ProductSampleResponse:
    if product_name not in PRODUCT_NAMES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown product '{product_name}'. Valid products: {', '.join(PRODUCT_NAMES)}.",
        )
    try:
        dataset = _cached_dataset(product_name)
    except DashboardDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    frame = dataset.frame.head(limit)
    rows = frame_records(frame)
    return ProductSampleResponse(
        generated_at_utc=utc_now(),
        source=f"evidence/AC07/readback_copies/{product_name} (SHA-256 and contract validated)",
        product_name=product_name,
        limit=limit,
        returned_rows=len(rows),
        validation=dataset.validation,
        columns=list(frame.columns),
        rows=rows,
    )


@app.get("/api/v1/traffic/hourly", response_model=TrafficHourlyResponse, tags=["analytics"])
def get_traffic_hourly(
    start_date: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    end_date: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    road_id: str | None = None,
    direction: str | None = None,
    hour_from: Annotated[int | None, Query(ge=0, le=23)] = None,
    hour_to: Annotated[int | None, Query(ge=0, le=23)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> TrafficHourlyResponse:
    if hour_from is not None and hour_to is not None and hour_from > hour_to:
        raise HTTPException(status_code=422, detail="hour_from must be less than or equal to hour_to.")
    start_ts = _parse_date_filter(start_date, "start_date")
    end_ts = _parse_date_filter(end_date, "end_date")
    if start_ts is not None and end_ts is not None and start_ts > end_ts:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date.")
    try:
        dataset = _cached_dataset("traffic_hourly_v1")
    except DashboardDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    frame = dataset.frame.copy()
    window = pd.to_datetime(frame["window_start_utc"], utc=True, errors="coerce")
    mask = pd.Series(True, index=frame.index)
    if start_ts is not None:
        mask &= window >= pd.Timestamp(start_ts, tz="UTC")
    if end_ts is not None:
        mask &= window < pd.Timestamp(end_ts, tz="UTC") + pd.Timedelta(days=1)
    if road_id:
        mask &= frame["road_id"].astype(str) == road_id
    if direction:
        mask &= frame["direction"].astype(str).str.upper() == direction.upper()
    if hour_from is not None:
        mask &= window.dt.hour >= hour_from
    if hour_to is not None:
        mask &= window.dt.hour <= hour_to
    filtered = frame.loc[mask].sort_values(["window_start_utc", "road_id"]).reset_index(drop=True)
    total = int(len(filtered))
    pagination, offset, end = paginate(total, page, page_size)
    rows = frame_records(filtered.iloc[offset:end])
    filters = {
        "start_date": start_date,
        "end_date": end_date,
        "road_id": road_id,
        "direction": direction,
        "hour_from": hour_from,
        "hour_to": hour_to,
    }
    return TrafficHourlyResponse(
        generated_at_utc=utc_now(),
        source=f"evidence/AC07/readback_copies/traffic_hourly_v1 (observed rows: {dataset.row_count})",
        filters=filters,
        columns=list(filtered.columns),
        rows=rows,
        pagination=pagination,
    )


@app.get("/api/v1/streaming/windows", response_model=StreamingWindowsResponse, tags=["analytics"])
def get_streaming_windows(
    start_date: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    end_date: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    road_id: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> StreamingWindowsResponse:
    start_ts = _parse_date_filter(start_date, "start_date")
    end_ts = _parse_date_filter(end_date, "end_date")
    if start_ts is not None and end_ts is not None and start_ts > end_ts:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date.")
    try:
        dataset = _cached_dataset("traffic_window_metrics_v1")
    except DashboardDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    frame = dataset.frame.copy()
    window = pd.to_datetime(frame["window_start_utc"], utc=True, errors="coerce")
    mask = pd.Series(True, index=frame.index)
    if start_ts is not None:
        mask &= window >= pd.Timestamp(start_ts, tz="UTC")
    if end_ts is not None:
        mask &= window < pd.Timestamp(end_ts, tz="UTC") + pd.Timedelta(days=1)
    if road_id:
        mask &= frame["road_id"].astype(str) == road_id
    filtered = frame.loc[mask].sort_values(["window_start_utc", "road_id"]).reset_index(drop=True)
    total = int(len(filtered))
    pagination, offset, end = paginate(total, page, page_size)
    rows = frame_records(filtered.iloc[offset:end])
    labels = filtered["source_label"].dropna().unique().tolist() if "source_label" in filtered else []
    guarantees = filtered["delivery_guarantee"].dropna().unique().tolist() if "delivery_guarantee" in filtered else []
    filters = {"start_date": start_date, "end_date": end_date, "road_id": road_id}
    return StreamingWindowsResponse(
        generated_at_utc=utc_now(),
        source=f"evidence/AC07/readback_copies/traffic_window_metrics_v1 (observed rows: {dataset.row_count})",
        delivery_guarantee=", ".join(str(x) for x in guarantees) or "at_least_once_kafka_sink",
        source_label=", ".join(str(x) for x in labels) or "historical_source_replay",
        filters=filters,
        columns=list(filtered.columns),
        rows=rows,
        pagination=pagination,
    )


@app.get("/api/v1/quality/summary", response_model=QualitySummaryResponse, tags=["analytics"])
def get_quality_summary() -> QualitySummaryResponse:
    report = _cached_json("outputs/reports/quality_report.json")
    return QualitySummaryResponse(
        generated_at_utc=utc_now(),
        source="outputs/reports/quality_report.json",
        data=report,
    )


@app.get("/api/v1/benchmarks", response_model=BenchmarksResponse, tags=["analytics"])
def get_benchmarks() -> BenchmarksResponse:
    report = _cached_json("outputs/benchmarks/benchmark_report.json")
    return BenchmarksResponse(
        generated_at_utc=utc_now(),
        source="outputs/benchmarks/benchmark_report.json",
        data=report,
    )


@app.get("/api/v1/graph/zones", response_model=GraphZonesResponse, tags=["graph"])
def get_graph_zones(
    community_id: Annotated[int | None, Query(ge=0)] = None,
    min_weighted_degree: Annotated[int | None, Query(ge=0)] = None,
    sort: Annotated[str, Query(pattern=r"^(zone_id|weighted_degree|pagerank|betweenness|community_id)$")] = "weighted_degree",
    order: Annotated[str, Query(pattern=r"^(asc|desc)$")] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> GraphZonesResponse:
    try:
        metrics = _cached_graph_table("node_metrics.parquet")
        nodes = _cached_graph_table("nodes.parquet")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    frame = metrics.merge(
        nodes[["zone_id", "observed_as_pickup", "observed_as_dropoff"]],
        on="zone_id",
        how="left",
    )
    if community_id is not None:
        frame = frame[frame["community_id"] == community_id]
    if min_weighted_degree is not None:
        frame = frame[frame["weighted_degree"] >= min_weighted_degree]
    frame = frame.sort_values([sort, "zone_id"], ascending=[order == "asc", True]).reset_index(drop=True)
    total = int(len(frame))
    pagination, offset, end = paginate(total, page, page_size)
    rows = frame_records(frame.iloc[offset:end])
    filters = {
        "community_id": community_id,
        "min_weighted_degree": min_weighted_degree,
        "sort": sort,
        "order": order,
    }
    return GraphZonesResponse(
        generated_at_utc=utc_now(),
        source="outputs/extensions/graph/node_metrics.parquet + nodes.parquet",
        filters=filters,
        columns=list(frame.columns),
        rows=rows,
        pagination=pagination,
    )


@app.get("/api/v1/graph/edges", response_model=GraphEdgesResponse, tags=["graph"])
def get_graph_edges(
    source_zone: Annotated[int | None, Query(ge=1, le=265)] = None,
    target_zone: Annotated[int | None, Query(ge=1, le=265)] = None,
    min_trips: Annotated[int | None, Query(ge=0)] = None,
    sort: Annotated[str, Query(pattern=r"^(trip_count|avg_trip_distance_miles|avg_fare_amount_usd|source_zone_id)$")] = "trip_count",
    order: Annotated[str, Query(pattern=r"^(asc|desc)$")] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 50,
) -> GraphEdgesResponse:
    try:
        edges = _cached_graph_table("edges.parquet")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    frame = edges.copy()
    if source_zone is not None:
        frame = frame[frame["source_zone_id"] == source_zone]
    if target_zone is not None:
        frame = frame[frame["target_zone_id"] == target_zone]
    if min_trips is not None:
        frame = frame[frame["trip_count"] >= min_trips]
    frame = frame.sort_values([sort, "source_zone_id", "target_zone_id"], ascending=[order == "asc", True, True]).reset_index(drop=True)
    total = int(len(frame))
    pagination, offset, end = paginate(total, page, page_size)
    rows = frame_records(frame.iloc[offset:end])
    filters = {
        "source_zone": source_zone,
        "target_zone": target_zone,
        "min_trips": min_trips,
        "sort": sort,
        "order": order,
    }
    return GraphEdgesResponse(
        generated_at_utc=utc_now(),
        source="outputs/extensions/graph/edges.parquet",
        filters=filters,
        columns=list(frame.columns),
        rows=rows,
        pagination=pagination,
    )


@app.get("/api/v1/graph/metrics", response_model=GraphMetricsResponse, tags=["graph"])
def get_graph_metrics() -> GraphMetricsResponse:
    try:
        summary = _cached_json("outputs/extensions/graph/graph_summary.json")
        metadata = _cached_json("outputs/extensions/graph/graph_metadata.json")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Graph outputs unavailable: {exc}") from exc
    data = {
        "summary": summary,
        "metadata": {
            "product_name": metadata.get("product_name"),
            "version": metadata.get("version"),
            "created_at_utc": metadata.get("created_at_utc"),
            "source": metadata.get("source"),
            "preprocessing": metadata.get("preprocessing"),
            "graph": metadata.get("graph"),
            "algorithms": metadata.get("algorithms"),
            "schema": metadata.get("schema"),
            "limitations": metadata.get("limitations"),
            "reproduction": metadata.get("reproduction"),
        },
    }
    return GraphMetricsResponse(
        generated_at_utc=utc_now(),
        source="outputs/extensions/graph/graph_summary.json + graph_metadata.json",
        data=data,
    )


@app.get("/api/v1/discovery/search", response_model=DiscoverySearchResponse, tags=["discovery"])
def discovery_search(
    q: Annotated[str, Query(min_length=1, max_length=500)],
    top_k: Annotated[int, Query(ge=1, le=20)] = 5,
    category: str | None = None,
    product: str | None = None,
) -> DiscoverySearchResponse:
    if category is not None and not re.match(r"^[a-z0-9_\-]+$", category):
        raise HTTPException(status_code=422, detail="category contains invalid characters.")
    if product is not None and not re.match(r"^[a-z0-9_\-]+$", product):
        raise HTTPException(status_code=422, detail="product contains invalid characters.")
    index = _get_discovery_index()
    try:
        results = index.search(q, top_k=top_k, category=category, product=product)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Discovery search failed: {exc}") from exc
    return DiscoverySearchResponse(
        generated_at_utc=utc_now(),
        source=f"outputs/extensions/discovery/index_manifest.json ({index.manifest.get('index_name')})",
        query=q,
        top_k=top_k,
        filters={"category": category, "product": product},
        embedding_model=str(index.manifest.get("embedding_model")),
        count=len(results),
        results=results,
    )


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    serve()
