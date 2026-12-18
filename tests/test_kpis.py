"""Pruebas de los indicadores: cierre de variaciones, OEE, costo unitario y BSC."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src import kpis


def test_descomposicion_cierra_en_cada_fila(flexible):
    suma = flexible["var_volumen"] + flexible["var_eficiencia"] + flexible["var_precio"]
    np.testing.assert_allclose(suma, flexible["var_total"], rtol=0, atol=1e-4)
    np.testing.assert_allclose(
        flexible["var_total"], flexible["real"] - flexible["ppto_estatico"], rtol=0, atol=1e-4
    )


def test_presupuesto_flexible_es_cvu_por_volumen_real(flexible):
    cvu = flexible["ppto_estatico"] / flexible["produccion_ppto"]
    np.testing.assert_allclose(flexible["ppto_flexible"], cvu * flexible["unidades_buenas"])


@pytest.mark.parametrize("anio", ["2025", "2026"])
def test_cascada_va_del_presupuesto_al_real(costos, flexible, anio):
    meses = sorted(m for m in costos["mes"].unique() if m.startswith(anio))
    cascada = kpis.cascada_variaciones(costos, flexible, meses).set_index("concepto")["valor"]
    pasos = cascada.drop(["Presupuesto", "Real"]).sum()
    assert cascada["Presupuesto"] + pasos == pytest.approx(cascada["Real"], abs=1e-3)
    periodo = costos[costos["mes"].isin(meses)]
    assert cascada["Real"] == pytest.approx(periodo["valor_real"].sum())


def test_descomposicion_con_ejemplo_a_mano():
    """Gas: presupuesto 100 u × 2 m³ × 1.000 COP; real 90 u, 189 m³ a 1.100 COP."""
    costos = pd.DataFrame(
        {
            "planta": ["P"],
            "mes": ["2025-01"],
            "codigo_cuenta": ["733505"],
            "cuenta": ["Gas natural"],
            "comportamiento": ["variable"],
            "valor_ppto": [200_000.0],
            "valor_real": [207_900.0],
        }
    )
    produccion = pd.DataFrame(
        {"planta": ["P"], "mes": ["2025-01"], "produccion_ppto": [100], "unidades_buenas": [90]}
    )
    consumos = pd.DataFrame(
        {
            "planta": ["P"],
            "mes": ["2025-01"],
            "gas_m3": [189],
            "kwh": [0],
            "kg_mp": [0],
            "gas_m3_estandar": [200],
            "kwh_estandar": [0],
            "kg_mp_estandar": [0],
        }
    )
    indices = pd.DataFrame({"mes": ["2025-01"], "factor_ppto_ipp": [1.0], "factor_real_ipp": [1.0]})
    f = kpis.presupuesto_flexible(costos, produccion, consumos, indices).iloc[0]
    assert f["ppto_flexible"] == pytest.approx(180_000)  # 2.000 COP/u × 90 u
    assert f["var_volumen"] == pytest.approx(-20_000)
    assert f["var_eficiencia"] == pytest.approx(9_000)  # (189 − 180) m³ × 1.000
    assert f["var_precio"] == pytest.approx(18_900)  # (1.100 − 1.000) × 189 m³


def test_oee_y_componentes_entre_0_y_1(datos):
    o = kpis.oee(datos.produccion, datos.plantas)
    for col in ("disponibilidad", "rendimiento", "calidad", "oee"):
        assert o[col].between(0, 1).all(), col
    np.testing.assert_allclose(o["oee"], o["disponibilidad"] * o["rendimiento"] * o["calidad"])


def test_paro_de_planta_baja_la_disponibilidad(datos, cfg):
    paro = next(a for a in cfg["anomalias"] if a["tipo"] == "paro_planta")
    o = kpis.oee(datos.produccion, datos.plantas).set_index(["planta", "mes"])
    planta = o.loc[paro["planta"]]
    assert planta.loc[paro["mes"], "disponibilidad"] == pytest.approx(paro["disponibilidad"], 0.01)
    assert planta["oee"].idxmin() == paro["mes"]


def test_costo_unitario_reparte_todo_el_costo(costos, datos):
    cu = kpis.costo_unitario(costos, datos.produccion)
    assert cu["costo_total_real"].sum() == pytest.approx(costos["valor_real"].sum())
    assert cu["costo_total_ppto"].sum() == pytest.approx(costos["valor_ppto"].sum())
    np.testing.assert_allclose(
        cu["cu_total_real"], cu["cu_fijo_real"] + cu["cu_variable_real"], rtol=1e-12
    )


def test_ejecucion_ytd_suma_enero_a_corte(costos):
    ytd = kpis.ejecucion_ytd(costos, ["planta"], "2026-11")
    meses = [f"2026-{m:02d}" for m in range(1, 12)]
    esperado = costos[costos["mes"].isin(meses)]["valor_real"].sum()
    assert ytd["valor_real"].sum() == pytest.approx(esperado)
    fila = ytd.iloc[0]
    assert fila["variacion_pct"] == pytest.approx(fila["variacion"] / fila["valor_ppto"])


def test_ejecucion_cuadra_entre_niveles(costos):
    total = costos["valor_real"].sum()
    for nivel in (["gerencia"], ["planta"], ["codigo_cc"], ["codigo_cuenta"]):
        assert kpis.ejecucion_presupuestal(costos, nivel)["valor_real"].sum() == pytest.approx(
            total
        )


@pytest.mark.parametrize(
    ("real", "meta", "sentido", "esperado"),
    [
        (0.80, 0.75, "mayor", "verde"),
        (0.72, 0.75, "mayor", "amarillo"),
        (0.60, 0.75, "mayor", "rojo"),
        (0.99, 1.00, "menor", "verde"),
        (1.03, 1.00, "menor", "amarillo"),
        (1.10, 1.00, "menor", "rojo"),
    ],
)
def test_semaforo(real, meta, sentido, esperado):
    assert kpis.semaforo(real, meta, sentido, 0.05) == esperado


def test_bsc_tiene_cuatro_perspectivas(datos, costos, cfg):
    valores = kpis.valores_bsc(
        costos, datos.produccion, datos.consumos, datos.plantas, 0.07, "2026-11"
    )
    bsc = kpis.tablero_bsc(valores, cfg["bsc"])
    assert bsc["perspectiva"].nunique() == 4
    assert set(bsc["semaforo"]) <= {"verde", "amarillo", "rojo"}
    assert bsc["real"].notna().all()
