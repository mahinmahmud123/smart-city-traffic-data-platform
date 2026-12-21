"""KITTI object-detection label metadata acquisition (no image redistribution)."""

from __future__ import annotations

import csv
import json
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from src.common.config import Config
from src.common.download import download
from src.common.logging_utils import get_logger
from src.common.manifest import atomic_write_json, file_descriptor, sha256_file, utc_now

LOGGER = get_logger(__name__)
LABEL_SUFFIX = ".txt"
EXPECTED_TRAIN_IMAGES = 7481


def _extract_labels(archive: Path, destination: Path, force: bool) -> list[Path]:
    """Extract flat KITTI label text files and reject unsafe archive members."""
    destination.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            name = member.filename
            if member.is_dir() or not name.lower().endswith(LABEL_SUFFIX):
                continue
            base = Path(name).name
            if not (len(base) == 10 and base[:6].isdigit() and base.endswith(".txt")):
                continue
            target = destination / base
            if target.is_file() and target.stat().st_size > 0 and not force:
                extracted.append(target)
                continue
            with bundle.open(member) as source, target.open("wb") as sink:
                while True:
                    block = source.read(1024 * 1024)
                    if not block:
                        break
                    sink.write(block)
            extracted.append(target)
    return sorted(extracted)


def _profile_labels(label_paths: list[Path]) -> dict[str, Any]:
    """Parse KITTI label files and summarize classes and object counts."""
    class_counts: Counter[str] = Counter()
    total_objects = 0
    empty_files = 0
    malformed_lines = 0
    for path in label_paths:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            empty_files += 1
            continue
        for line in text.splitlines():
            parts = line.split()
            if len(parts) < 15:
                malformed_lines += 1
                continue
            class_counts[parts[0]] += 1
            total_objects += 1
    return {
        "label_file_count": len(label_paths),
        "image_count_expected": len(label_paths),
        "total_objects": total_objects,
        "empty_label_files": empty_files,
        "malformed_label_lines": malformed_lines,
        "class_distribution": dict(class_counts.most_common()),
    }


def build_rows(label_paths: list[Path], license_note: str) -> list[dict[str, Any]]:
    """Create metadata-only manifest rows with deterministic relative paths."""
    rows: list[dict[str, Any]] = []
    for path in label_paths:
        image_id = path.stem
        object_count = 0
        classes: set[str] = set()
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            for line in text.splitlines():
                parts = line.split()
                if len(parts) >= 15:
                    object_count += 1
                    classes.add(parts[0])
        rows.append(
            {
                "image_id": image_id,
                "image_path_relative": f"image_2/{image_id}.png",
                "label_path_relative": f"label_2/{path.name}",
                "file_size_bytes": None,
                "image_format": "png",
                "origin": "kitti_object_detection",
                "license_note": license_note,
                "split": "train",
                "image_available": False,
                "label_available": True,
                "sha256": None,
                "label_sha256": sha256_file(path),
                "object_count": object_count,
                "object_classes": "|".join(sorted(classes)),
                "product_version": "1.0.0",
            }
        )
    return rows


def _download_labels(usage: dict[str, Any], destination: Path, *, force: bool) -> tuple[dict[str, Any], str]:
    """Download labels from the official host, else from the documented mirror.

    The official S3 endpoint resets connections from some networks and the KITTI
    site only releases the file after e-mail registration. The mirror carries the
    same official archive (verified: 7,481 ``training/label_2`` files). The chosen
    origin is recorded in the manifest rather than hidden.
    """
    try:
        metadata = download(usage["labels_url"], destination, force=force, retries=1)
        return metadata, "official_s3"
    except RuntimeError as error:
        LOGGER.warning(
            "official KITTI archive unreachable; using documented mirror",
            extra={"extra_fields": {"url": usage["labels_url"], "error": str(error)}},
        )
        metadata = download(usage["labels_mirror_url"], destination, force=force)
        metadata["fallback_reason"] = str(error)
        return metadata, "mirror_huggingface"


def acquire(config: Config, *, force: bool = False) -> dict[str, Any]:
    """Acquire official KITTI label archives and publish a metadata plan.

    The 12 GB image archive is deliberately not downloaded. The official image
    download requires registration and is far outside the available resources;
    the manifest honestly marks images as unavailable until a licensed local copy
    is supplied.
    """
    usage = config.require("sources.kitti")
    raw_dir = config.path("paths.raw") / "kitti"
    manifest_dir = config.path("paths.manifests")
    labels_zip = raw_dir / "data_object_label_2.zip"
    devkit_zip = raw_dir / "devkit_object.zip"
    labels_dir = raw_dir / "label_2"

    manifest_path = manifest_dir / "kitti_object_detection.manifest.json"
    previous_devkit_available: bool | None = None
    if manifest_path.is_file() and not force:
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(previous.get("devkit_available"), bool):
                previous_devkit_available = previous["devkit_available"]
        except (OSError, json.JSONDecodeError):
            previous_devkit_available = None

    labels_meta, labels_origin = _download_labels(usage, labels_zip, force=force)
    devkit_meta = None
    if (
        not force
        and previous_devkit_available is False
        and not devkit_zip.is_file()
    ):
        # The optional devkit is not already local and the previous manifest
        # records that it was unavailable. Avoid a network attempt on every
        # idempotent rerun so re-ingestion stays offline and byte-stable.
        LOGGER.info(
            "optional KITTI development kit not retried; previous manifest records devkit_available=false",
            extra={"extra_fields": {"url": usage["devkit_url"]}},
        )
    else:
        try:
            devkit_meta = download(usage["devkit_url"], devkit_zip, force=force, retries=1)
        except RuntimeError as error:
            LOGGER.warning(
                "KITTI development kit unavailable; continuing with labels only",
                extra={"extra_fields": {"url": usage["devkit_url"], "error": str(error)}},
            )
            devkit_meta = None
    label_paths = _extract_labels(labels_zip, labels_dir, force=force)
    if not label_paths:
        raise ValueError("No KITTI label files were extracted")
    profile = _profile_labels(label_paths)
    rows = build_rows(label_paths, usage["license"])

    source_csv = raw_dir / "road_image_manifest_source.csv"
    fields = list(rows[0])
    with source_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    manifest = {
        "source_id": usage["source_id"],
        "source_name": "KITTI Object Detection",
        "official_page": usage["official_page"],
        "registration_url": usage["registration_url"],
        "license": usage["license"],
        "retrieved_at_utc": labels_meta["retrieved_at_utc"],
        "acquisition_status": "partial_metadata_only",
        "acquisition_pattern": "official label archives (file download); images require registration",
        "archive_origin": labels_origin,
        "archive_download_url": labels_meta["url"],
        "archive_sha256": labels_meta["sha256"],
        "devkit_available": devkit_meta is not None,
        "files": [
            {"file_name": labels_zip.name, "file_size_bytes": labels_zip.stat().st_size,
             "sha256": labels_meta["sha256"], "label": "official_training_labels",
             "download_url": labels_meta["url"]},
            *(
                [{"file_name": devkit_zip.name, "file_size_bytes": devkit_zip.stat().st_size,
                  "sha256": devkit_meta["sha256"], "label": "official_development_kit"}]
                if devkit_meta
                else []
            ),
            file_descriptor(source_csv, label="metadata_only_manifest"),
        ],
        "label_file_count": profile["label_file_count"],
        "image_count_expected": profile["image_count_expected"],
        "total_objects": profile["total_objects"],
        "empty_label_files": profile["empty_label_files"],
        "malformed_label_lines": profile["malformed_label_lines"],
        "class_distribution": profile["class_distribution"],
        "image_availability": False,
        "label_availability": True,
        "coverage": {
            "split": "training",
            "expected_images": EXPECTED_TRAIN_IMAGES,
            "images_downloaded": 0,
            "label_files_acquired": len(label_paths),
            "spatial": "Karlsruhe, Germany (KITTI driving scenes)",
        },
        "known_limitations": [
            "Only label metadata is acquired; no image pixels are downloaded or redistributed.",
            "The official image archive is 12 GB and the KITTI site requires registered access.",
            "Image-level size/format/hash fields remain null until a licensed local copy exists.",
            "This manifest is not a claim that CV training data are available in the submission.",
        ],
        "manual_access_steps": [
            "Register at https://www.cvlibs.net/datasets/kitti/user_login.php and accept the terms.",
            "Download the left colour images of the object detection set (12 GB) if resources allow.",
            "Place image_2/ and label_2/ under a local licensed directory outside this repository.",
            "Adding licensed images is optional and manual; supply them locally outside this repository and follow docs/DATA_PRODUCTS.md. The project does not download or redistribute KITTI image pixels.",
        ],
        "profiled_at_utc": utc_now(),
    }
    atomic_write_json(manifest_path, manifest)
    LOGGER.info(
        "KITTI metadata acquisition complete",
        extra={"extra_fields": {"labels": len(label_paths), "objects": profile["total_objects"]}},
    )
    return manifest
