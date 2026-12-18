"""Pruebas de provisiones de inventario y rotación."""

from __future__ import annotations

import pandas as pd
import pytest

from src import inventario as inv


@pytest.fixture(scope="module")
def detalle(datos, cfg):
    return inv.calcular_provision(datos.inventario, cfg["inventario"])


def test_rangos_de_antiguedad_en_los_limites(cfg):
    base = pd.DataFrame(
        {
            "referencia": list("abcdefg"),
            "categoria": ["PT"] * 7,
            "cantidad": [1] * 7,
            "costo_unitario": [100.0] * 7,
            "fecha_ultima_salida": [
                "2026-11-30",
                "2026-09-01",
                "2026-08-31",
                "2026-06-02",
                "2026-06-01",
                "2025-11-30",
                "2025-11-29",
            ],
        }
    )
    etiquetas = cfg["inventario"]["etiquetas_rangos"]
    d = inv.clasificar_antiguedad(base, "2026-11-30", [90, 180, 365], etiquetas)
    assert d["dias_sin_salida"].tolist() == [0, 90, 91, 181, 182, 365, 366]
    assert d["rango"].astype(str).tolist() == [
        "0-90",
        "0-90",
        "91-180",
        "181-365",
        "181-365",
        "181-365",
        ">365",
    ]


def test_provision_coherente_con_porcentajes(detalle, cfg):
    tabla = cfg["inventario"]["porcentajes_provision"]
    etiquetas = cfg["inventario"]["etiquetas_rangos"]
    for _, r in detalle.iterrows():
        esperado = tabla[r["categoria"]][etiquetas.index(str(r["rango"]))]
        assert r["porcentaje_provision"] == esperado
        assert r["provision"] == pytest.approx(r["valor"] * esperado)
    assert (detalle["provision"] <= detalle["valor"]).all()
    assert (detalle["provision"] >= 0).all()


def test_resumen_cuadra_con_detalle(detalle):
    r = inv.resumen_provision(detalle)
    assert r["provision"].sum() == pytest.approx(detalle["provision"].sum())
    assert r["valor"].sum() == pytest.approx(detalle["valor"].sum())
    assert r["referencias"].sum() == len(detalle)
    assert len(r) == 16  # 4 categorías × 4 rangos


def test_provision_crece_con_la_antiguedad(cfg):
    for porcentajes in cfg["inventario"]["porcentajes_provision"].values():
        assert porcentajes == sorted(porcentajes)


@pytest.mark.parametrize(("requerida", "anterior"), [(1_500.0, 1_000.0), (800.0, 1_000.0)])
def test_asiento_cuadra(cfg, requerida, anterior):
    aj = inv.ajuste_periodo(requerida, anterior, cfg["inventario"]["cuentas_asiento"])
    asiento = aj["asiento"]
    assert asiento["debito"].sum() == asiento["credito"].sum() == abs(requerida - anterior)
    assert aj["ajuste"] == requerida - anterior
    gasto = cfg["inventario"]["cuentas_asiento"]["gasto"]["codigo"]
    if requerida > anterior:
        assert asiento.loc[asiento["codigo"] == gasto, "debito"].item() == 500
    else:
        assert gasto not in asiento["codigo"].tolist()


def test_rotacion_y_dias(detalle):
    r = inv.rotacion(detalle).set_index("categoria")
    assert r["valor_inventario"].sum() == pytest.approx(detalle["valor"].sum())
    pt = r.loc["PT"]
    assert pt["dias_inventario"] == pytest.approx(365 / pt["rotacion"])
    # Los repuestos rotan menos que la materia prima
    assert r.loc["REP", "rotacion"] < r.loc["MP", "rotacion"]


def test_sin_salidas_si_lleva_mas_de_un_anio_quieto(detalle):
    viejas = detalle[detalle["dias_sin_salida"] > 365]
    assert (viejas["salidas_12m_cantidad"] == 0).all()
