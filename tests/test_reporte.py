"""Pruebas de las salidas: el Excel abre con sus hojas y el dashboard es autocontenido."""

from __future__ import annotations

import re

import openpyxl
import pytest

from src import reporte
from src.modelo import calcular

HOJAS = [
    "Resumen",
    "Ejecución presupuestal",
    "Presupuesto flexible",
    "Costo unitario",
    "Consumos",
    "OEE",
    "BSC",
    "Alertas",
    "Provisiones",
]


@pytest.fixture(scope="module")
def resultados(datos, cfg):
    return calcular(datos, cfg)


def test_excel_tiene_las_hojas_y_formato(resultados, tmp_path):
    ruta = reporte.escribir_excel(resultados, tmp_path / "informe.xlsx")
    wb = openpyxl.load_workbook(ruta)
    assert wb.sheetnames == HOJAS
    for ws in wb.worksheets:
        assert ws.freeze_panes is not None, ws.title
    assert len(wb["BSC"].conditional_formatting) > 0
    assert len(wb["Alertas"].conditional_formatting) > 0
    # El estilo del semáforo debe quedar guardado en la regla (dxf), no solo en memoria
    regla = next(iter(wb["BSC"].conditional_formatting)).rules[0]
    assert regla.dxf is not None and regla.dxf.fill is not None


def test_dashboard_autocontenido(resultados, tmp_path):
    ruta = reporte.escribir_dashboard(resultados, tmp_path / "dashboard.html")
    texto = ruta.read_text(encoding="utf-8")
    assert texto.startswith("<!DOCTYPE html>")
    assert not re.search(r"<script[^>]+src=", texto), "no debe cargar scripts externos"
    assert texto.count('class="plotly-graph-div"') >= 6
    assert "Empresa ficticia" in texto


def test_mes_texto():
    assert reporte.mes_texto("2026-11") == "nov-2026"
