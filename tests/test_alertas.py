"""Pruebas de alertas: reglas del gráfico de control y detección de las anomalías sembradas."""

from __future__ import annotations

import pandas as pd
import pytest

from src import alertas, kpis


@pytest.fixture(scope="module")
def resultado(datos, costos, cfg):
    flex = kpis.con_presupuesto_flexible(costos, datos.produccion)
    esp = kpis.consumos_especificos(datos.consumos, datos.produccion)
    return alertas.tabla_alertas(flex, esp, datos.plantas, cfg["alertas"])


def _anomalia(cfg, tipo):
    return next(a for a in cfg["anomalias"] if a["tipo"] == tipo)


def test_detecta_sobreconsumo_de_gas_en_horno(resultado, cfg):
    a, _ = resultado
    anom = _anomalia(cfg, "sobreconsumo_gas")
    control = a[
        (a["tipo"] == "Control estadístico")
        & (a["planta"] == anom["planta"])
        & a["indicador"].str.startswith("Gas")
        & (a["mes"] == anom["mes"])
        & a["regla"].str.contains("fuera")
    ]
    assert len(control) == 1 and control.iloc[0]["severidad"] == "alta"
    presupuesto = a[
        (a["tipo"] == "Desviación presupuestal")
        & a["indicador"].str.startswith(anom["centro"])
        & (a["mes"] == anom["mes"])
    ]
    assert len(presupuesto) == 1
    assert presupuesto.iloc[0]["sentido"] == "desfavorable"
    assert presupuesto.iloc[0]["cuenta_principal"] == "Gas natural"


def test_detecta_paro_de_planta(resultado, cfg):
    a, _ = resultado
    anom = _anomalia(cfg, "paro_planta")
    del_mes = a[a["mes"] == anom["mes"]]
    de_la_planta = del_mes[del_mes["planta"] == anom["planta"]]
    gas = de_la_planta[de_la_planta["indicador"].str.startswith("Gas")]
    assert (gas["severidad"] == "alta").any()
    mantenimiento = del_mes[del_mes["indicador"].str.contains("Mantenimiento")]
    assert (mantenimiento["sentido"] == "desfavorable").all() and len(mantenimiento) == 1


def test_paro_no_se_confunde_con_ahorro(resultado, cfg):
    """Con el presupuesto flexible, la caída de volumen no genera alertas favorables altas."""
    a, _ = resultado
    anom = _anomalia(cfg, "paro_planta")
    del_mes = a[(a["mes"] == anom["mes"]) & (a["tipo"] == "Desviación presupuestal")]
    assert not ((del_mes["sentido"] == "favorable") & (del_mes["severidad"] == "alta")).any()


def test_detecta_deriva_de_energia_con_regla_de_racha(resultado, cfg):
    a, _ = resultado
    anom = _anomalia(cfg, "deriva_energia")
    rachas = a[
        (a["planta"] == anom["planta"])
        & a["indicador"].str.startswith("Energía")
        & a["regla"].str.contains("racha")
    ]
    assert len(rachas) == 1
    assert f"desde {anom['desde']}" in rachas.iloc[0]["regla"]
    assert rachas.iloc[0]["accion_sugerida"].startswith("Plan preventivo")


def test_tabla_tiene_columnas_requeridas(resultado):
    a, _ = resultado
    requeridas = {"planta", "indicador", "mes", "valor", "limite", "severidad", "accion_sugerida"}
    assert requeridas <= set(a.columns)
    assert set(a["severidad"]) <= {"alta", "media", "baja"}
    patron = r"^(Plan correctivo|Plan preventivo|Verificar|Confirmar)"
    assert a["accion_sugerida"].str.match(patron).all()


def test_umbral_presupuestal_se_respeta(resultado, cfg):
    a, _ = resultado
    p = a[a["tipo"] == "Desviación presupuestal"]
    assert (p["desviacion_pct"].abs() >= cfg["alertas"]["umbral_desviacion"]).all()


def test_limites_de_control_excluyen_atipicos():
    serie = pd.Series([10.0, 10.2, 9.8, 10.1, 9.9, 10.0, 10.1, 9.9, 10.0, 10.2, 9.8, 14.0])
    sin_excluir = alertas.limites_control(serie, 3, excluir_atipicos=False)
    con_excluir = alertas.limites_control(serie, 3, excluir_atipicos=True)
    assert con_excluir["sigma"] < sin_excluir["sigma"]
    assert con_excluir["media"] == pytest.approx(serie.iloc[:11].mean())
    assert con_excluir["lcs"] == pytest.approx(con_excluir["media"] + 3 * con_excluir["sigma"])


def test_limites_excluyen_meses_documentados():
    serie = pd.Series([1.0, 2.0, 3.0, 50.0], index=["a", "b", "c", "d"])
    lim = alertas.limites_control(serie, 3, excluir_atipicos=False, meses_excluidos=["d"])
    assert lim["media"] == pytest.approx(2.0)
    assert lim["excluidos_linea_base"] == 1


@pytest.mark.parametrize(
    ("valores", "esperado"),
    [
        ([1, 1, 1, 1, 1, 1, 1], [True] * 7),
        ([1, 1, 1, 1, 1, 1, -1], [False] * 7),
        ([-1, 1, 1, 1, 1, 1, 1, 1, -1], [False] + [True] * 7 + [False]),
        ([1, 1, 1, 0, 1, 1, 1, 1], [False] * 8),
    ],
)
def test_marcar_rachas(valores, esperado):
    assert alertas.marcar_rachas(pd.Series(valores, dtype=float), 0.0, 7).tolist() == esperado
