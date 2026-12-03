"""Lectura segura de bibliotecas externas Figaro1K.

No copia ni modifica fotografías, máscaras, bases de datos ni aprendizajes.
Solo lee manifiestos e índices JSONL y comprueba las rutas declaradas.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


FIGARO_CLASSES = {
    0: "Liso",
    1: "Ondulado",
    2: "Rizado",
    3: "Muy rizado",
    4: "Trenzas",
    5: "Rastas",
    6: "Pelo corto masculino",
}


@dataclass
class SplitReport:
    name: str
    path: Path
    records: int = 0
    images_found: int = 0
    masks_found: int = 0
    missing_images: int = 0
    missing_masks: int = 0
    labels: Counter = field(default_factory=Counter)
    errors: list[str] = field(default_factory=list)


@dataclass
class FigaroLibraryReport:
    path: Path
    splits: list[SplitReport] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def records(self) -> int:
        return sum(item.records for item in self.splits)

    @property
    def images_found(self) -> int:
        return sum(item.images_found for item in self.splits)

    @property
    def masks_found(self) -> int:
        return sum(item.masks_found for item in self.splits)

    @property
    def is_valid(self) -> bool:
        return bool(self.splits) and not self.errors and all(
            not item.errors and not item.missing_images and not item.missing_masks
            for item in self.splits
        )


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"El manifiesto no contiene un objeto JSON: {path.name}")
    return value


def _safe_child(root: Path, relative: str | None) -> Path | None:
    if not relative:
        return None
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Ruta fuera de la biblioteca: {relative}") from exc
    return candidate


def inspect_figaro_split(split_path: Path, split_name: str) -> SplitReport:
    split_path = Path(split_path).resolve()
    report = SplitReport(name=split_name, path=split_path)
    manifest_path = split_path / "Metadatos" / "manifest.json"
    records_path = split_path / "Metadatos" / "registros.jsonl"
    labels_path = split_path / "Etiquetas" / "etiquetas.jsonl"

    if not manifest_path.is_file():
        report.errors.append("Falta Metadatos/manifest.json")
        return report
    if not records_path.is_file():
        report.errors.append("Falta Metadatos/registros.jsonl")
        return report
    if not labels_path.is_file():
        report.errors.append("Falta Etiquetas/etiquetas.jsonl")
        return report

    try:
        manifest = _read_json(manifest_path)
        if manifest.get("library") != "Figaro1K":
            report.errors.append("El manifiesto no identifica la biblioteca Figaro1K")
        if not manifest.get("mask_field_selected"):
            report.errors.append("El manifiesto indica que no se seleccionaron máscaras")

        label_index: dict[str, Any] = {}
        with labels_path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                    if isinstance(item, dict) and item.get("id") is not None:
                        label_index[str(item["id"])] = item.get("label")
                except json.JSONDecodeError:
                    report.errors.append(f"etiquetas.jsonl: línea {line_number} no es JSON válido")

        with records_path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                    if not isinstance(item, dict):
                        raise ValueError("el registro no es un objeto")
                    report.records += 1
                    image = _safe_child(split_path, item.get("image"))
                    mask = _safe_child(split_path, item.get("mask"))
                    if image is not None and image.is_file():
                        report.images_found += 1
                    else:
                        report.missing_images += 1
                    if mask is not None and mask.is_file():
                        report.masks_found += 1
                    else:
                        report.missing_masks += 1
                    label = item.get("label", label_index.get(str(item.get("id", ""))))
                    report.labels[label if isinstance(label, (str, int, float, type(None))) else str(label)] += 1
                except (json.JSONDecodeError, ValueError, OSError) as exc:
                    report.errors.append(f"registros.jsonl: línea {line_number}: {exc}")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report.errors.append(str(exc))
    return report


def discover_figaro_library(data_root: Path) -> Path | None:
    """Busca Figaro1K junto al ejecutable o en la ubicación de biblioteca de Datos."""
    root = Path(data_root).resolve()
    candidates = (
        root.parent / "Figaro1K",
        root / "Figaro1K",
        root / "Aprendizaje" / "AprendizajeAdaptado" / "BibliotecaExterna" / "Figaro1K",
    )
    for candidate in candidates:
        if candidate.is_dir() and (
            (candidate / "Train" / "Metadatos" / "manifest.json").is_file()
            or (candidate / "Test" / "Metadatos" / "manifest.json").is_file()
        ):
            return candidate
    return None


def inspect_figaro_library(path: Path) -> FigaroLibraryReport:
    root = Path(path).resolve()
    report = FigaroLibraryReport(path=root)
    if not root.is_dir():
        report.errors.append("No existe la carpeta Figaro1K.")
        return report
    for name in ("Train", "Test"):
        split = root / name
        if split.is_dir():
            report.splits.append(inspect_figaro_split(split, name))
    if not report.splits:
        report.errors.append("No se encontraron las carpetas Train ni Test.")
    return report


def format_figaro_report(report: FigaroLibraryReport) -> str:
    lines = [
        f"Biblioteca: {report.path}",
        f"Registros comprobados: {report.records}",
        f"Imágenes localizadas: {report.images_found}",
        f"Máscaras localizadas: {report.masks_found}",
        "",
    ]
    for split in report.splits:
        lines.extend([
            f"{split.name}: {split.records} registros · "
            f"{split.images_found} imágenes · {split.masks_found} máscaras",
        ])
        if split.labels:
            lines.append("  Etiquetas: " + ", ".join(
                f"{key!s} ({FIGARO_CLASSES.get(key, 'categoría sin traducir') if isinstance(key, int) else key}): {count}"
                for key, count in sorted(split.labels.items(), key=lambda pair: str(pair[0]))
            ))
        lines.extend(f"  Aviso: {error}" for error in split.errors)
        if split.missing_images:
            lines.append(f"  Faltan imágenes: {split.missing_images}")
        if split.missing_masks:
            lines.append(f"  Faltan máscaras: {split.missing_masks}")
    lines.extend(report.errors)
    lines.extend([
        "",
        "Esta lectura es de solo consulta: no importa, copia, modifica ni entrena con los archivos.",
        "Las etiquetas y máscaras quedan disponibles para la siguiente fase de integración.",
    ])
    return "\n".join(lines)
