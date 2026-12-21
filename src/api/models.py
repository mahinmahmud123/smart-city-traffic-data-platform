"""Pydantic response and error models for the SCTP REST API v1."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ApiErrorDetail(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ApiErrorResponse(BaseModel):
    api_version: str = "v1"
    error: ApiErrorDetail


class HealthData(BaseModel):
    service: str
    version: str
    api_version: str
    status: str
    read_only: bool
    project_root_present: bool
    official_products: int
    graph_available: bool
    discovery_manifest_present: bool
    discovery_open: bool


class HealthResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    data: HealthData


class ProductSummary(BaseModel):
    name: str
    version: str | None = None
    row_count: int | None = None
    hdfs_path: str | None = None
    contract: str | None = None
    official_t07_product: bool = True
    validation_passed: bool | None = None


class ProductsResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    count: int
    data: list[ProductSummary]


class CatalogResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    data: dict[str, Any]


class ProductDetailResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    data: dict[str, Any]


class ProductSampleResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    product_name: str
    limit: int
    returned_rows: int
    validation: dict[str, Any]
    columns: list[str]
    rows: list[dict[str, Any]]


class Pagination(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool
    has_previous: bool


class TrafficHourlyResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    product_name: str = "traffic_hourly_v1"
    filters: dict[str, Any]
    columns: list[str]
    rows: list[dict[str, Any]]
    pagination: Pagination


class StreamingWindowsResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    product_name: str = "traffic_window_metrics_v1"
    delivery_guarantee: str
    source_label: str
    filters: dict[str, Any]
    columns: list[str]
    rows: list[dict[str, Any]]
    pagination: Pagination


class QualitySummaryResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    data: dict[str, Any]


class BenchmarksResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    data: dict[str, Any]


class GraphZonesResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    product_name: str = "zone_mobility_graph_v1"
    filters: dict[str, Any]
    columns: list[str]
    rows: list[dict[str, Any]]
    pagination: Pagination


class GraphEdgesResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    product_name: str = "zone_mobility_graph_v1"
    filters: dict[str, Any]
    columns: list[str]
    rows: list[dict[str, Any]]
    pagination: Pagination


class GraphMetricsResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    product_name: str = "zone_mobility_graph_v1"
    data: dict[str, Any]


class DiscoverySearchResponse(BaseModel):
    api_version: str = "v1"
    generated_at_utc: str
    source: str
    query: str
    top_k: int
    filters: dict[str, Any]
    embedding_model: str
    count: int
    results: list[dict[str, Any]]
