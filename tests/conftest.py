"""Datos compartidos por las pruebas: se generan en memoria con la semilla de config.yaml."""

from __future__ import annotations

import pytest

from src import kpis
from src.carga import Datos
from src.config import cargar_config
from src.datos_reales import cargar_procesados
from src.generar_datos import generar


@pytest.fixture(scope="session")
def cfg() -> dict:
    return cargar_config()


@pytest.fixture(scope="session")
def datos(cfg) -> Datos:
    t = generar(cfg, escribir=False)
    energia, indices = cargar_procesados()
    return Datos(
        plantas=t["plantas"],
        centros=t["centros_costo"],
        cuentas=t["cuentas"],
        presupuesto=t["presupuesto"],
        real=t["real"],
        produccion=t["produccion"],
        consumos=t["consumos"],
        inventario=t["inventario"],
        indices=indices,
        energia=energia,
    )


@pytest.fixture(scope="session")
def costos(datos):
    return kpis.tabla_costos(datos.presupuesto, datos.real, datos.centros, datos.cuentas)


@pytest.fixture(scope="session")
def flexible(datos, costos):
    return kpis.presupuesto_flexible(costos, datos.produccion, datos.consumos, datos.indices)
