"""Provisión (deterioro) de inventarios por antigüedad y rotación.

Política (porcentajes en config.yaml): cada referencia se clasifica por los días transcurridos
desde su última salida hasta la fecha de corte, y se provisiona un porcentaje de su valor según
su categoría (materia prima, producto en proceso, producto terminado o repuestos) y su rango
de antigüedad. Bajo NIIF (NIC 2) es una aproximación al ajuste al valor neto realizable.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NOMBRES_CATEGORIA = {
    "MP": "Materia prima",
    "PP": "Producto en proceso",
    "PT": "Producto terminado",
    "REP": "Repuestos",
}


def clasificar_antiguedad(
    inventario: pd.DataFrame, fecha_corte: str, limites: list[int], etiquetas: list[str]
) -> pd.DataFrame:
    """Agrega días sin salida y rango de antigüedad.

    ``días = fecha de corte − fecha de última salida``. Con límites ``[90, 180, 365]`` los rangos
    son 0-90, 91-180, 181-365 y >365 días (cada límite pertenece al rango inferior).
    """
    d = inventario.copy()
    corte = pd.Timestamp(fecha_corte)
    d["dias_sin_salida"] = (corte - pd.to_datetime(d["fecha_ultima_salida"])).dt.days
    cortes = [-np.inf, *limites, np.inf]
    d["rango"] = pd.cut(d["dias_sin_salida"], bins=cortes, labels=etiquetas, right=True)
    d["valor"] = d["cantidad"] * d["costo_unitario"]
    return d


def calcular_provision(inventario: pd.DataFrame, cfg_inv: dict) -> pd.DataFrame:
    """Provisión requerida por referencia: ``valor × porcentaje(categoría, rango)``."""
    d = clasificar_antiguedad(
        inventario, cfg_inv["fecha_corte"], cfg_inv["rangos_dias"], cfg_inv["etiquetas_rangos"]
    )
    etiquetas = cfg_inv["etiquetas_rangos"]
    tabla = {
        (cat, etiquetas[i]): pct
        for cat, porcentajes in cfg_inv["porcentajes_provision"].items()
        for i, pct in enumerate(porcentajes)
    }
    d["porcentaje_provision"] = [
        tabla[(c, str(r))] for c, r in zip(d["categoria"], d["rango"], strict=True)
    ]
    d["provision"] = d["valor"] * d["porcentaje_provision"]
    return d


def resumen_provision(detalle: pd.DataFrame) -> pd.DataFrame:
    """Valor y provisión por categoría y rango de antigüedad (incluye combinaciones vacías)."""
    r = (
        detalle.groupby(["categoria", "rango"], observed=False)
        .agg(
            referencias=("referencia", "count"),
            valor=("valor", "sum"),
            provision=("provision", "sum"),
            porcentaje_provision=("porcentaje_provision", "max"),
        )
        .reset_index()
    )
    r["porcentaje_provision"] = r["porcentaje_provision"].fillna(0.0)
    r["categoria_nombre"] = r["categoria"].map(NOMBRES_CATEGORIA)
    r["rango"] = r["rango"].astype(str)
    return r


def ajuste_periodo(provision_requerida: float, provision_anterior: float, cuentas: dict) -> dict:
    """Ajuste del periodo y asiento contable sugerido.

    ``ajuste = provisión requerida − provisión anterior``. Si es positivo se reconoce un gasto
    (débito al gasto, crédito a la provisión); si es negativo, una recuperación (débito a la
    provisión, crédito al ingreso por recuperación).
    """
    ajuste = provision_requerida - provision_anterior
    monto = round(abs(ajuste))
    if ajuste >= 0:
        lineas = [
            (cuentas["gasto"], monto, 0),
            (cuentas["provision"], 0, monto),
        ]
        descripcion = "Reconocimiento de provisión de inventarios por antigüedad"
    else:
        lineas = [
            (cuentas["provision"], monto, 0),
            (cuentas["recuperacion"], 0, monto),
        ]
        descripcion = "Recuperación de provisión de inventarios"
    asiento = pd.DataFrame(
        [
            {"codigo": c["codigo"], "cuenta": c["nombre"], "debito": deb, "credito": cred}
            for c, deb, cred in lineas
        ]
    )
    return {
        "provision_requerida": provision_requerida,
        "provision_anterior": provision_anterior,
        "ajuste": ajuste,
        "descripcion": descripcion,
        "asiento": asiento,
    }


def rotacion(detalle: pd.DataFrame) -> pd.DataFrame:
    """Rotación y días de inventario por categoría.

    * Costo de las salidas 12 meses = Σ salidas_12m_cantidad × costo unitario.
    * Rotación = costo de las salidas 12 meses / valor del inventario al corte.
    * Días de inventario = 365 / rotación.

    Se usa el saldo al corte como aproximación del inventario promedio (no hay saldos
    mensuales por referencia).
    """
    salidas = detalle["salidas_12m_cantidad"] * detalle["costo_unitario"]
    d = detalle.assign(costo_salidas_12m=salidas)
    r = d.groupby("categoria", as_index=False).agg(
        valor_inventario=("valor", "sum"),
        costo_salidas_12m=("costo_salidas_12m", "sum"),
        provision=("provision", "sum"),
        referencias=("referencia", "count"),
        sin_movimiento_12m=("salidas_12m_cantidad", lambda s: int((s == 0).sum())),
    )
    r["rotacion"] = r["costo_salidas_12m"] / r["valor_inventario"]
    r["dias_inventario"] = np.where(r["rotacion"] > 0, 365 / r["rotacion"], np.inf)
    r["categoria_nombre"] = r["categoria"].map(NOMBRES_CATEGORIA)
    return r
