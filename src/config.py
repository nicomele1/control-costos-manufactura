"""Rutas del proyecto y lectura de config.yaml."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

RAIZ = Path(__file__).resolve().parents[1]
DATA = RAIZ / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
OUTPUT = RAIZ / "output"
IMG = RAIZ / "docs" / "img"
CONFIG = RAIZ / "config.yaml"


@lru_cache(maxsize=4)
def cargar_config(ruta: str | Path = CONFIG) -> dict[str, Any]:
    """Lee config.yaml y lo devuelve como diccionario (se guarda en caché)."""
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f)


def meses(cfg: dict[str, Any] | None = None) -> pd.PeriodIndex:
    """Meses del horizonte de análisis (ene-2025 a nov-2026 por defecto)."""
    cfg = cfg or cargar_config()
    return pd.period_range(cfg["periodo"]["inicio"], cfg["periodo"]["fin"], freq="M")


def escribir_csv(df: pd.DataFrame, ruta: Path) -> None:
    """Escribe un CSV con formato estable (mismos bytes en cada corrida)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(ruta, index=False, float_format="%.6f", lineterminator="\n")
