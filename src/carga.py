"""Lectura de las tablas de data/ en un solo objeto."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.config import DATA, PROCESSED


@dataclass
class Datos:
    """Tablas de entrada del modelo (sintéticas y reales procesadas)."""

    plantas: pd.DataFrame
    centros: pd.DataFrame
    cuentas: pd.DataFrame
    presupuesto: pd.DataFrame
    real: pd.DataFrame
    produccion: pd.DataFrame
    consumos: pd.DataFrame
    inventario: pd.DataFrame
    indices: pd.DataFrame
    energia: pd.DataFrame


def cargar_datos() -> Datos:
    """Lee los CSV de data/ y data/processed/ con los tipos correctos."""
    texto = {"mes": str, "codigo_cuenta": str, "codigo_cc": str}

    def leer(nombre: str, carpeta=DATA) -> pd.DataFrame:
        return pd.read_csv(carpeta / f"{nombre}.csv", dtype=texto)

    return Datos(
        plantas=leer("plantas"),
        centros=leer("centros_costo"),
        cuentas=leer("cuentas"),
        presupuesto=leer("presupuesto"),
        real=leer("real"),
        produccion=leer("produccion"),
        consumos=leer("consumos"),
        inventario=leer("inventario"),
        indices=leer("indices_precios", PROCESSED),
        energia=leer("precio_energia_mensual", PROCESSED),
    )
