"""Cálculo de todos los resultados del informe a partir de las tablas de entrada."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src import alertas as al
from src import inventario as inv
from src import kpis
from src.carga import Datos


@dataclass
class Resultados:
    """Tablas de salida que consumen el Excel, el dashboard y los gráficos."""

    mes_corte: str
    meses_ytd: list[str]
    costos: pd.DataFrame
    ejecucion: dict[str, pd.DataFrame]
    ejecucion_mensual: pd.DataFrame
    flexible: pd.DataFrame
    flexible_ytd: pd.DataFrame
    cascadas: dict[str, pd.DataFrame]
    costo_unitario: pd.DataFrame
    especificos: pd.DataFrame
    productividad: pd.DataFrame
    oee: pd.DataFrame
    bsc: pd.DataFrame
    alertas: pd.DataFrame
    control: pd.DataFrame
    provision_detalle: pd.DataFrame
    provision_resumen: pd.DataFrame
    provision_ajuste: dict
    rotacion: pd.DataFrame
    plantas: pd.DataFrame


def calcular(datos: Datos, cfg: dict) -> Resultados:
    """Corre todos los módulos de indicadores, alertas e inventario."""
    mes_corte = cfg["periodo"]["fin"]
    ytd = kpis.meses_ytd(mes_corte)
    costos = kpis.tabla_costos(datos.presupuesto, datos.real, datos.centros, datos.cuentas)
    costos = kpis.con_presupuesto_flexible(costos, datos.produccion)

    ejecucion = {
        nombre: kpis.ejecucion_ytd(costos, nivel, mes_corte)
        for nombre, nivel in {
            "gerencia": ["gerencia"],
            "planta": ["planta"],
            "centro": ["gerencia", "planta", "codigo_cc", "centro_costo"],
            "cuenta": ["codigo_cuenta", "cuenta", "comportamiento"],
            "centro_cuenta": ["planta", "codigo_cc", "centro_costo", "codigo_cuenta", "cuenta"],
        }.items()
    }
    flexible = kpis.presupuesto_flexible(costos, datos.produccion, datos.consumos, datos.indices)
    columnas_var = [
        "ppto_estatico",
        "ppto_flexible",
        "real",
        "var_volumen",
        "var_eficiencia",
        "var_precio",
        "var_total",
    ]
    flexible_ytd = (
        flexible[flexible["mes"].isin(ytd)]
        .groupby(["planta", "codigo_cuenta", "cuenta"], as_index=False)[columnas_var]
        .sum()
    )
    anios = sorted({m[:4] for m in costos["mes"]})
    cascadas = {
        anio: kpis.cascada_variaciones(
            costos, flexible, sorted(m for m in costos["mes"].unique() if m.startswith(anio))
        )
        for anio in anios
    }

    especificos = kpis.consumos_especificos(datos.consumos, datos.produccion)
    alertas, control = al.tabla_alertas(costos, especificos, datos.plantas, cfg["alertas"])

    detalle = inv.calcular_provision(datos.inventario, cfg["inventario"])
    requerida = float(detalle["provision"].sum())
    ajuste = inv.ajuste_periodo(
        requerida,
        cfg["inventario"]["provision_anterior_cop"],
        cfg["inventario"]["cuentas_asiento"],
    )
    ratio_provision = requerida / float(detalle["valor"].sum())

    valores = kpis.valores_bsc(
        costos, datos.produccion, datos.consumos, datos.plantas, ratio_provision, mes_corte
    )
    return Resultados(
        mes_corte=mes_corte,
        meses_ytd=ytd,
        costos=costos,
        ejecucion=ejecucion,
        ejecucion_mensual=kpis.ejecucion_mensual(costos, ["planta"]),
        flexible=flexible,
        flexible_ytd=flexible_ytd,
        cascadas=cascadas,
        costo_unitario=kpis.costo_unitario(costos, datos.produccion),
        especificos=especificos,
        productividad=kpis.productividad(datos.produccion),
        oee=kpis.oee(datos.produccion, datos.plantas),
        bsc=kpis.tablero_bsc(valores, cfg["bsc"]),
        alertas=alertas,
        control=control,
        provision_detalle=detalle,
        provision_resumen=inv.resumen_provision(detalle),
        provision_ajuste=ajuste,
        rotacion=inv.rotacion(detalle),
        plantas=datos.plantas,
    )
