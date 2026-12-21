"""Page: Data Products — official T07 catalogue, KITTI disclosure and extensions."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from src.visualisation.components.cards import (
    info_card_html,
    mini_stats_html,
    render_kpi_grid,
    render_product_grid,
)
from src.visualisation.components.layout import (
    callout,
    error_panel,
    render_brand_header,
    render_source_caption,
    section_header,
)
from src.visualisation.components.tables import (
    RawHTML,
    badge,
    esc,
    raw,
    render_panel,
    render_table_panel,
    table_html,
)
from src.visualisation.data import DashboardDataError, PRODUCT_NAMES, ProductDataset
from src.visualisation.data import read_json_artifact

from .common import get_catalog, get_json, get_product, short

_PAGE = "Data Products"

_PRODUCT_LOOK: dict[str, dict[str, str]] = {
    "traffic_hourly_v1": {
        "accent": "cyan",
        "icon": "road",
        "provenance": "uci_metro_traffic → uci_traffic_clean → hourly aggregation",
    },
    "traffic_features_v1": {
        "accent": "teal",
        "icon": "layers",
        "provenance": "traffic_hourly_v1 → time features, prior-hour lag, 80/20 split",
    },
    "road_image_manifest_v1": {
        "accent": "amber",
        "icon": "file",
        "provenance": "KITTI object-detection label metadata only (no image pixels)",
    },
    "traffic_window_metrics_v1": {
        "accent": "violet",
        "icon": "stream",
        "provenance": "uci_traffic_clean → Kafka historical replay → PyFlink 5-min windows",
    },
}


def _cell_value(value: Any) -> Any:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    try:
        if pd.isna(value):
            return "—"
    except (TypeError, ValueError):
        pass
    if isinstance(value, float):
        return f"{value:,.6g}"
    return str(value)


def _frame_table_html(frame: pd.DataFrame, *, min_width: int | None = None, compact: bool = True) -> str:
    headers = [str(col) for col in frame.columns]
    rows = [[_cell_value(value) for value in row] for row in frame.itertuples(index=False, name=None)]
    return table_html(headers, rows, compact=compact, min_width=min_width)


def _limitations_html(items: list[str]) -> str:
    lis = "".join(f"<li>{esc(item)}</li>" for item in items)
    return (
        '<ul style="margin:4px 0 0 18px;padding:0;color:var(--sctp-text-soft);'
        f'font-size:0.74rem;line-height:1.55">{lis}</ul>'
    )


def page_products() -> None:
    render_brand_header(
        _PAGE,
        "Data Product Control Center · four official contract-checked products, KITTI metadata-only disclosure and additional analytics",
    )
    catalog = get_catalog()
    products = catalog["products"]

    loaded: dict[str, ProductDataset | None] = {}
    failures: dict[str, str] = {}
    for name in PRODUCT_NAMES:
        try:
            loaded[name] = get_product(name)
        except DashboardDataError as exc:
            loaded[name] = None
            failures[name] = str(exc)
    if failures:
        for name, message in failures.items():
            st.error(f"**{name}** failed verification: {message}")

    callout(
        "The official T07 catalogue contains exactly four products: traffic_hourly_v1, "
        "traffic_features_v1, road_image_manifest_v1 and traffic_window_metrics_v1. "
        "tlc_daily_zone_v1 is an additional analytical dataset kept separate.",
        kind="replay",
        title="Catalogue boundary",
        icon="package",
    )

    section_header(
        "Official T07 product cards",
        "Each card shows observed record count, schema verification, quality state, provenance and version",
        kicker="T07 CATALOGUE",
        right=badge("4 official products", "ok"),
    )
    cards: list[dict[str, Any]] = []
    for index, name in enumerate(PRODUCT_NAMES):
        entry = products[name]
        dataset = loaded[name]
        look = _PRODUCT_LOOK.get(name, {"accent": "cyan", "icon": "database", "provenance": "source not recorded"})
        rows_text = f"{dataset.row_count:,}" if dataset else "unavailable"
        validation_block = entry.get("quality_validation") or {}
        validation = validation_block.get("contract_validation") or {}
        passed = bool(dataset and dataset.passed)
        sha_verified = bool(dataset and dataset.integrity.get("files_verified"))
        cards.append(
            {
                "kicker": "Official T07 product",
                "index": f"{index + 1:02d}",
                "name": name,
                "version": f"v{entry.get('version')} · {entry.get('layer')} layer",
                "rows": rows_text,
                "rows_unit": "rows",
                "accent": look["accent"],
                "icon": look["icon"],
                "badges": [
                    ("Contract PASSED" if passed else "Contract unavailable", "ok" if passed else "warn"),
                    (str(entry.get("status", "status not recorded")).replace("_", " "), "info"),
                    ("SHA-256 verified" if sha_verified else "SHA-256 unverified", "violet" if sha_verified else "warn"),
                ],
                "facts": [
                    ("Grain", short(entry.get("grain"), 100)),
                    ("Business key", ", ".join(entry.get("business_key", []))),
                    (
                        "Rules passed",
                        f"{validation_block.get('business_rule_checks_passed')}/{validation_block.get('business_rule_checks_total')}",
                    ),
                    (
                        "Contract check",
                        f"{int(validation.get('rows_checked', 0)):,} rows · {validation.get('rows_failed', 'n/a')} failed"
                        if validation
                        else "not available",
                    ),
                ],
                "provenance": look["provenance"],
                "hint": "Schema, units, limitations & verified samples in details below ↓",
            }
        )
    render_product_grid(cards, cols=4)
    render_source_caption(
        "outputs/products/product_catalog.json · contracts/*.schema.json · "
        "evidence/AC07/readback_copies/ (verified local copies of HDFS /gold/products/*)"
    )

    summary_rows = []
    summary_classes = []
    for name in PRODUCT_NAMES:
        entry = products[name]
        dataset = loaded[name]
        storage = entry.get("storage", {})
        validation = dataset.validation if dataset else {}
        validation_block = entry.get("quality_validation") or {}
        passed = bool(dataset and dataset.passed)
        summary_rows.append(
            [
                name,
                entry.get("version"),
                f"{dataset.row_count:,}" if dataset else "unavailable",
                f"{int(entry.get('record_count', 0)):,}",
                badge(
                    f"PASSED · {int(validation.get('rows_checked', 0)):,} rows · {validation.get('rows_failed', 'n/a')} failed",
                    "ok",
                )
                if passed
                else badge("FAILED / unavailable", "warn"),
                f"{validation_block.get('business_rule_checks_passed')}/{validation_block.get('business_rule_checks_total')}",
                badge("verified", "ok") if dataset and dataset.integrity.get("files_verified") else badge("unverified", "warn"),
                raw(f'<span class="mono" title="{esc(storage.get("dataset_content_sha256"))}">{esc(short(storage.get("dataset_content_sha256"), 18))}</span>'),
                badge(str(entry.get("status", "unknown")).replace("_", " "), "info"),
            ]
        )
        summary_classes.append("sctp-row-ok" if passed else "sctp-row-warn")
    render_table_panel(
        title="Verified read-back summary",
        kicker="CONTRACT & INTEGRITY",
        subtitle="Observed local read-back rows compared with catalogue counts and SHA-256 verification",
        headers=[
            "Product",
            "Version",
            "Observed rows",
            "Catalog rows",
            "Contract validation",
            "Rules passed",
            "File SHA-256",
            "Dataset content SHA-256",
            "Status",
        ],
        rows=summary_rows,
        aligns=["left", "center", "right", "right", "center", "center", "center", "left", "center"],
        row_classes=summary_classes,
        compact=True,
        min_width=1220,
        source="outputs/products/product_catalog.json · evidence/AC07/readback_copies/",
        tone="teal",
    )

    kitti = get_json("evidence/AC07/kitti_limitations.json")
    manifest_ds = loaded["road_image_manifest_v1"]
    section_header(
        "road_image_manifest_v1 — KITTI metadata-only disclosure",
        "Label metadata is published and verified; image pixels, sizes and image SHA-256 are unavailable by design",
        kicker="KITTI DISCLOSURE",
        right=badge("metadata only · 0 images", "warn"),
    )
    callout(
        "<strong>Metadata-only manifest, no image pixels.</strong> "
        f"{kitti['manifest_rows']:,} KITTI label records are available; "
        f"image_available=false for all {kitti['image_available_false_rows']:,} rows; "
        f"image files present: {kitti['image_files_present']}; images downloaded: "
        f"{kitti['images_downloaded']}. Image file sizes and image SHA-256 are unavailable "
        "(null) for every row. No image previews are fabricated or rendered. KITTI imagery is "
        "unrelated to the I-94 traffic sensor and is never joined as traffic counts.",
        kind="warn",
        title="No image pixels stored or shown",
        icon="alert",
    )
    if manifest_ds:
        manifest = manifest_ds.frame
        kitti_items = [
            {
                "label": "Manifest rows (verified)",
                "value": f"{manifest_ds.row_count:,}",
                "description": "KITTI label metadata rows verified against the contract",
                "icon": "file",
                "accent": "cyan",
                "status": "Verified",
                "status_kind": "ok",
            },
            {
                "label": "Label files available",
                "value": f"{int(manifest['label_available'].astype(bool).sum()):,}",
                "description": "All label files present and verified",
                "icon": "check",
                "accent": "teal",
                "status": "true",
                "status_kind": "ok",
            },
            {
                "label": "Images available",
                "value": f"{int(manifest['image_available'].astype(bool).sum()):,}",
                "description": "image_available=false for every row (metadata-only manifest)",
                "icon": "alert",
                "accent": "amber",
                "status": "unavailable",
                "status_kind": "warn",
                "meter": 0.0,
                "meter_label": "0 of 7,481 image files present",
            },
            {
                "label": "Labeled objects",
                "value": f"{int(pd.to_numeric(manifest['object_count']).sum()):,}",
                "description": "Object annotations described by the label metadata",
                "icon": "target",
                "accent": "violet",
                "status": "Metadata",
                "status_kind": "info",
            },
            {
                "label": "Image sizes / SHA-256 available",
                "value": "0 rows",
                "description": "file_size_bytes and sha256 are null for all 7,481 rows",
                "icon": "shield",
                "accent": "red",
                "status": "unavailable",
                "status_kind": "warn",
            },
        ]
        render_kpi_grid(kitti_items, hidden_native_key="sctp_native_products_kitti", cols=5)
        sample = manifest[
            [
                "image_id",
                "image_path_relative",
                "label_path_relative",
                "image_available",
                "label_available",
                "file_size_bytes",
                "sha256",
                "object_count",
                "product_version",
            ]
        ].head(8)
        sample_rows = []
        for row in sample.itertuples(index=False):
            sample_rows.append(
                [
                    row.image_id,
                    row.image_path_relative,
                    row.label_path_relative,
                    badge("false · unavailable", "warn") if not bool(row.image_available) else badge("true", "ok"),
                    badge("true", "ok") if bool(row.label_available) else badge("false · unavailable", "warn"),
                    "unavailable" if pd.isna(row.file_size_bytes) else f"{int(row.file_size_bytes):,}",
                    "unavailable" if pd.isna(row.sha256) else str(row.sha256),
                    f"{int(row.object_count):,}",
                    row.product_version,
                ]
            )
        render_table_panel(
            title="Verified manifest metadata sample",
            kicker="SAMPLE · 8 OF 7,481 ROWS",
            subtitle="Actual verified rows; image fields are intentionally unavailable",
            headers=[
                "Image ID",
                "Image path",
                "Label path",
                "Image available",
                "Label available",
                "File size bytes",
                "SHA-256",
                "Objects",
                "Version",
            ],
            rows=sample_rows,
            aligns=["left", "left", "left", "center", "center", "right", "left", "right", "center"],
            compact=True,
            min_width=1180,
            source="evidence/AC07/readback_copies/road_image_manifest_v1/ · evidence/AC07/kitti_limitations.json",
            tone="amber",
        )
    else:
        callout("road_image_manifest_v1 failed verification; metadata sample is unavailable.", kind="warn")
    st.caption(
        f"KITTI acquisition status: {kitti['acquisition_status']}; official page: "
        f"{kitti['official_page']}; expected images: {kitti['expected_images']:,}. "
        "Adding licensed images is optional and manual outside this repository."
    )

    section_header(
        "Product metadata, schemas and verified samples",
        "Expand each official product for grain, units, contract fields, known limitations, verification and real sample rows",
        kicker="PRODUCT DETAILS",
    )
    for name in PRODUCT_NAMES:
        entry = products[name]
        dataset = loaded[name]
        with st.expander(f"{name} · metadata, contract schema and sample", expanded=False):
            metadata_rows = [
                ["Grain", str(entry.get("grain"))],
                ["Business key", ", ".join(entry.get("business_key", []))],
                ["Engine", str(entry.get("engine"))],
                ["Layer / status", f"{entry.get('layer')} / {entry.get('status')}"],
                ["Published (UTC)", str(entry.get("published_at_utc"))],
                ["HDFS URI", str(entry.get("storage", {}).get("hdfs_uri"))],
                ["Contract", str(entry.get("contract"))],
                ["Contract title", str(entry.get("contract_title"))],
                ["Catalog record count", f"{int(entry.get('record_count', 0)):,}"],
                ["Dataset content SHA-256", str(entry.get("storage", {}).get("dataset_content_sha256"))],
            ]
            st.markdown(
                '<div class="sctp-panel-kicker">METADATA</div>'
                + table_html(["Field", "Value"], metadata_rows, compact=True, min_width=640),
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="sctp-panel-kicker" style="margin-top:12px">UNITS</div>'
                + table_html(
                    ["Field", "Unit / meaning"],
                    [[key, value] for key, value in entry.get("units", {}).items()],
                    compact=True,
                    min_width=560,
                ),
                unsafe_allow_html=True,
            )
            contract = get_json(f"contracts/{name}.schema.json")
            required = set(contract.get("required", []))
            schema_rows = []
            for field_name, props in contract.get("properties", {}).items():
                raw_type = props.get("type")
                type_text = " | ".join(raw_type) if isinstance(raw_type, list) else str(raw_type)
                constraint = props.get("description") or props.get("enum") or props.get("pattern") or ""
                if isinstance(constraint, list):
                    constraint = ", ".join(map(str, constraint))
                schema_rows.append(
                    [
                        field_name,
                        type_text,
                        badge("required", "info") if field_name in required else badge("optional", "neutral"),
                        str(constraint) if constraint else "—",
                    ]
                )
            st.markdown(
                '<div class="sctp-panel-kicker" style="margin-top:12px">CONTRACT SCHEMA FIELDS</div>'
                + table_html(
                    ["Field", "Type", "Required", "Constraints / description"],
                    schema_rows,
                    aligns=["left", "left", "center", "left"],
                    compact=True,
                    min_width=760,
                ),
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="sctp-panel-kicker" style="margin-top:12px">KNOWN LIMITATIONS</div>'
                + _limitations_html([str(item) for item in entry.get("known_limitations", [])]),
                unsafe_allow_html=True,
            )
            if dataset:
                verification_rows = [
                    [
                        "Local files verified against catalog SHA-256",
                        badge(
                            f"{dataset.integrity.get('files_verified')} ({dataset.integrity.get('file_count')} files)",
                            "ok" if dataset.integrity.get("files_verified") else "warn",
                        ),
                    ],
                    ["Verified source files", ", ".join(dataset.source_files)],
                    [
                        "Contract validation",
                        badge(
                            f"{dataset.validation.get('rows_checked'):,} rows checked · "
                            f"{dataset.validation.get('rows_failed')} failed · passed={dataset.passed}",
                            "ok" if dataset.passed else "warn",
                        ),
                    ],
                    ["Dataset content SHA-256 (catalog)", str(entry.get("storage", {}).get("dataset_content_sha256"))],
                ]
                st.markdown(
                    '<div class="sctp-panel-kicker" style="margin-top:12px">VERIFICATION RESULT</div>'
                    + table_html(["Check", "Result"], verification_rows, compact=True, min_width=640),
                    unsafe_allow_html=True,
                )
                sample_frame = dataset.frame.head(5)
                st.markdown(
                    '<div class="sctp-panel-kicker" style="margin-top:12px">SAMPLE ROWS · ACTUAL VERIFIED DATA (FIRST 5)</div>'
                    + _frame_table_html(
                        sample_frame,
                        min_width=max(900, 135 * len(sample_frame.columns)),
                    ),
                    unsafe_allow_html=True,
                )
            else:
                callout(f"Verification details unavailable for {name}.", kind="warn")

    section_header(
        "Additional analytical dataset",
        "Kept separate from the four official T07 products and never a substitute for them",
        kicker="ADDITIONAL ANALYTICS",
    )
    render_source_caption("outputs/products/product_catalog.json · additional_datasets")
    for name, item in catalog.get("additional_datasets", {}).items():
        additional_body = (
            mini_stats_html(
                [
                    ("Rows", f"{int(item.get('row_count', 0)):,}"),
                    ("Layer", str(item.get("layer"))),
                    ("Observed files", str(item.get("observed_file_count", "n/a"))),
                    ("Official T07 product", str(item.get("official_t07_product")).lower()),
                ]
            )
            + f'<p style="margin:8px 0 2px;font-size:0.75rem;line-height:1.55;color:var(--sctp-text-soft)">{esc(item.get("note", ""))}</p>'
            + _limitations_html([str(limit) for limit in item.get("known_limitations", [])])
        )
        st.markdown(
            info_card_html(
                title=name,
                kicker="ADDITIONAL ANALYTICAL DATASET · NOT IN T07 CATALOGUE",
                icon="database",
                accent="amber",
                status=str(item.get("status", "recorded")).replace("_", " "),
                status_kind="warn",
                body=additional_body,
                footer=(
                    f"HDFS path: {item.get('hdfs_path')} · engine: {item.get('engine')} · "
                    "outputs/products/product_catalog.json · additional_datasets"
                ),
            ),
            unsafe_allow_html=True,
        )

    section_header(
        "Extension product kept separate · zone_mobility_graph_v1",
        "Optional X01 output kept outside the official T07 catalogue",
        kicker="EXTENSIONS",
        right=badge("not T07", "warn"),
    )
    try:
        graph_summary = get_json("outputs/extensions/graph/graph_summary.json")
    except DashboardDataError as exc:
        st.caption(f"X01 graph summary unavailable: {exc}")
    else:
        ext_columns = st.columns([1, 1])
        with ext_columns[0]:
            render_product_grid(
                [
                    {
                        "kicker": "Optional extension · not in T07 catalogue",
                        "index": "X01",
                        "name": "zone_mobility_graph_v1",
                        "version": f"v{graph_summary.get('version', '1.0.0')} · NYC TLC origin–destination graph",
                        "rows": f"{int(graph_summary['node_count']):,}",
                        "rows_unit": "zones (nodes)",
                        "accent": "amber",
                        "icon": "graph",
                        "extension": True,
                        "badges": [
                            ("NOT an official T07 product", "warn"),
                            (
                                "Verification passed" if graph_summary.get("all_checks_passed") else "Verification failed",
                                "ok" if graph_summary.get("all_checks_passed") else "danger",
                            ),
                        ],
                        "facts": [
                            ("Directed edges", f"{int(graph_summary['edge_count']):,}"),
                            ("Trips represented", f"{int(graph_summary['represented_trips']):,}"),
                            ("Communities", f"{int(graph_summary['community_count']):,} Louvain communities"),
                            ("Modularity", f"{float(graph_summary['modularity']):.4f}"),
                        ],
                        "provenance": "NYC TLC January 2024 yellow-taxi trips → pickup-to-dropoff zone mobility graph",
                        "hint": "Explore Mobility Graph Analytics →",
                    }
                ],
                cols=1,
            )
        with ext_columns[1]:
            callout(
                "The graph extension is an NYC TLC origin–destination mobility product kept outside "
                "the four official T07 products. It is not a physical road network, no official zone "
                "names or coordinates are available locally, and it is never joined to I-94 sensor counts "
                "as the same semantic.",
                kind="note",
                title="Separate semantic",
                icon="graph",
            )
        render_source_caption(
            "outputs/extensions/graph/graph_summary.json · graph_metadata.json · "
            "outputs/extensions/graph/*.parquet"
        )
