"""Salidas del informe: Excel de gestión, dashboard HTML autocontenido y PNG para el README."""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.io as pio
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from plotly.offline import get_plotlyjs

from src import graficos as gr
from src.modelo import Resultados

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def mes_texto(mes: str | pd.Period) -> str:
    """'2026-11' → 'nov-2026'."""
    periodo = pd.Period(mes, "M")
    return f"{MESES[periodo.month - 1]}-{periodo.year}"


EMPRESA = "Cerámicas Andinas S.A.S."
AVISO = (
    "Empresa ficticia. Datos de producción, costos e inventario sintéticos; precios de energía "
    "(XM), IPC/IPP (DANE) y estructura de costos (EAM 2024, DANE) reales."
)

# ---------------------------------------------------------------------------
# Estilos de Excel
# ---------------------------------------------------------------------------
AZUL_OSCURO = "1F3B5C"
FILL_ENCABEZADO = PatternFill("solid", fgColor=AZUL_OSCURO)
FILL_SECCION = PatternFill("solid", fgColor="E8EEF5")
FONT_ENCABEZADO = Font(bold=True, color="FFFFFF")
FONT_TITULO = Font(bold=True, size=14, color=AZUL_OSCURO)
FONT_SUBTITULO = Font(italic=True, size=9, color="666666")
FONT_SECCION = Font(bold=True, size=11, color=AZUL_OSCURO)
BORDE = Border(bottom=Side(style="thin", color="D9D9D9"))
SEMAFORO = {
    "verde": (PatternFill("solid", fgColor="C6EFCE"), Font(color="006100")),
    "amarillo": (PatternFill("solid", fgColor="FFEB9C"), Font(color="9C5700")),
    "rojo": (PatternFill("solid", fgColor="FFC7CE"), Font(color="9C0006")),
}
FMT_COP = "#,##0;[Red]-#,##0"
FMT_PCT = "0.0%"
FMT_DEC = "#,##0.00"
FMT_DEC3 = "#,##0.000"

ENCABEZADOS = {
    "gerencia": "Gerencia",
    "planta": "Planta",
    "codigo_cc": "Centro de costo",
    "centro_costo": "Nombre del centro",
    "codigo_cuenta": "Cuenta",
    "cuenta": "Nombre de la cuenta",
    "comportamiento": "Comportamiento",
    "valor_ppto": "Presupuesto",
    "valor_real": "Real",
    "variacion": "Variación",
    "variacion_pct": "Variación %",
    "ejecucion": "Ejecución",
    "mes": "Mes",
    "ppto_estatico": "Presupuesto estático",
    "ppto_flexible": "Presupuesto flexible",
    "real": "Real",
    "var_volumen": "Var. volumen",
    "var_eficiencia": "Var. eficiencia",
    "var_precio": "Var. precio",
    "var_total": "Var. total",
    "concepto": "Concepto",
    "valor": "Valor",
    "unidades_buenas": "Unidades buenas",
    "produccion_ppto": "Producción ppto",
    "cu_total_real": "CU total real",
    "cu_total_ppto": "CU total ppto",
    "cu_fijo_real": "CU fijo",
    "cu_variable_real": "CU variable",
    "cu_vs_ppto": "CU vs ppto",
    "gas_m3_por_unidad": "Gas m³/u",
    "gas_m3_por_unidad_std": "Gas m³/u estándar",
    "kwh_por_unidad": "kWh/u",
    "kwh_por_unidad_std": "kWh/u estándar",
    "kg_mp_por_unidad": "kg MP/u",
    "kg_mp_por_unidad_std": "kg MP/u estándar",
    "productividad_real": "Productividad real (u/HH)",
    "productividad_ppto": "Productividad ppto (u/HH)",
    "productividad_vs_ppto": "Productividad vs ppto",
    "disponibilidad": "Disponibilidad",
    "rendimiento": "Rendimiento",
    "calidad": "Calidad",
    "oee": "OEE",
    "perspectiva": "Perspectiva",
    "indicador": "Indicador",
    "unidad": "Unidad",
    "sentido": "Sentido",
    "meta": "Meta",
    "cumplimiento": "Cumplimiento",
    "semaforo": "Semáforo",
    "tipo": "Tipo",
    "limite": "Límite",
    "referencia": "Referencia",
    "desviacion_pct": "Desviación %",
    "severidad": "Severidad",
    "regla": "Regla",
    "cuenta_principal": "Causa principal",
    "accion_sugerida": "Acción sugerida",
    "categoria_nombre": "Categoría",
    "rango": "Rango (días)",
    "referencias": "Referencias",
    "provision": "Provisión",
    "porcentaje_provision": "% provisión",
    "valor_inventario": "Valor inventario",
    "costo_salidas_12m": "Costo salidas 12 meses",
    "rotacion": "Rotación (veces)",
    "dias_inventario": "Días de inventario",
    "sin_movimiento_12m": "Ref. sin movimiento 12 m",
    "debito": "Débito",
    "credito": "Crédito",
    "codigo": "Código",
    "referencia_inv": "Referencia",
    "descripcion": "Descripción",
    "dias_sin_salida": "Días sin salida",
    "cantidad": "Cantidad",
    "costo_unitario": "Costo unitario",
    "media": "Media línea base",
    "lcs": "LCS",
    "lci": "LCI",
}
COLUMNAS_COP = {
    "valor_ppto",
    "valor_real",
    "variacion",
    "ppto_estatico",
    "ppto_flexible",
    "real",
    "var_volumen",
    "var_eficiencia",
    "var_precio",
    "var_total",
    "valor",
    "cu_total_real",
    "cu_total_ppto",
    "cu_fijo_real",
    "cu_variable_real",
    "provision",
    "valor_inventario",
    "costo_salidas_12m",
    "debito",
    "credito",
    "costo_unitario",
    "unidades_buenas",
    "produccion_ppto",
    "cantidad",
}
COLUMNAS_PCT = {
    "variacion_pct",
    "ejecucion",
    "cu_vs_ppto",
    "disponibilidad",
    "rendimiento",
    "calidad",
    "oee",
    "cumplimiento",
    "desviacion_pct",
    "porcentaje_provision",
    "productividad_vs_ppto",
}
COLUMNAS_DEC = {"rotacion", "productividad_real", "productividad_ppto"}
COLUMNAS_DEC3 = {
    "gas_m3_por_unidad",
    "gas_m3_por_unidad_std",
    "kwh_por_unidad",
    "kwh_por_unidad_std",
    "kg_mp_por_unidad",
    "kg_mp_por_unidad_std",
    "media",
    "lcs",
    "lci",
}
ANCHOS = {
    "accion_sugerida": 70,
    "regla": 34,
    "indicador": 40,
    "cuenta": 36,
    "cuenta_principal": 30,
    "descripcion": 30,
    "centro_costo": 30,
    "perspectiva": 24,
    "nombre": 30,
}


def _titulo(ws: Worksheet, titulo: str, subtitulo: str = AVISO) -> int:
    ws["A1"] = titulo
    ws["A1"].font = FONT_TITULO
    ws["A2"] = subtitulo
    ws["A2"].font = FONT_SUBTITULO
    return 4


def _seccion(ws: Worksheet, fila: int, texto: str) -> int:
    ws.cell(row=fila, column=1, value=texto).font = FONT_SECCION
    return fila + 1


def _formato_columna(col: str) -> str | None:
    if col in COLUMNAS_COP:
        return FMT_COP
    if col in COLUMNAS_PCT:
        return FMT_PCT
    if col in COLUMNAS_DEC:
        return FMT_DEC
    if col in COLUMNAS_DEC3:
        return FMT_DEC3
    return None


def _tabla(ws: Worksheet, df: pd.DataFrame, fila: int, col: int = 1) -> tuple[int, int]:
    """Escribe ``df`` con encabezado formateado. Devuelve (primera fila de datos, última fila)."""
    for j, nombre in enumerate(df.columns, start=col):
        c = ws.cell(row=fila, column=j, value=ENCABEZADOS.get(nombre, nombre))
        c.fill, c.font = FILL_ENCABEZADO, FONT_ENCABEZADO
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[fila].height = 32
    for i, registro in enumerate(df.itertuples(index=False), start=fila + 1):
        for j, (nombre, valor) in enumerate(zip(df.columns, registro, strict=True), start=col):
            if isinstance(valor, float) and pd.isna(valor):
                valor = None
            c = ws.cell(row=i, column=j, value=valor)
            c.border = BORDE
            formato = _formato_columna(nombre)
            if formato:
                c.number_format = formato
            envolver = nombre in ("accion_sugerida", "regla")
            c.alignment = Alignment(wrap_text=envolver, vertical="top")
    return fila + 1, fila + len(df)


def _columna(df: pd.DataFrame, nombre: str, col_inicio: int = 1) -> str:
    return get_column_letter(list(df.columns).index(nombre) + col_inicio)


def _regla(operador: str, formula: list[str], color: str, solo_fuente: bool = False):
    """Regla de formato condicional; el estilo debe ir en el constructor para que se guarde."""
    relleno, fuente = SEMAFORO[color]
    if solo_fuente:
        return CellIsRule(operator=operador, formula=formula, font=fuente)
    return CellIsRule(operator=operador, formula=formula, fill=relleno, font=fuente)


def _semaforo_variacion(ws: Worksheet, rango: str, umbral: float = 0.05) -> None:
    """Variación de costo: ≤ 0 verde, entre 0 y el umbral amarillo, > umbral rojo."""
    for operador, formula, color in (
        ("greaterThan", [str(umbral)], "rojo"),
        ("between", ["0.0000001", str(umbral)], "amarillo"),
        ("lessThanOrEqual", ["0"], "verde"),
    ):
        ws.conditional_formatting.add(rango, _regla(operador, formula, color))


def _semaforo_texto(ws: Worksheet, rango: str, mapa: dict[str, str]) -> None:
    for texto, color in mapa.items():
        ws.conditional_formatting.add(rango, _regla("equal", [f'"{texto}"'], color))


def _anchos(ws: Worksheet, minimo: int = 10, maximo: int = 60) -> None:
    """Ajusta el ancho de cada columna al texto más largo (con tope)."""
    anchos: dict[int, int] = {}
    for fila in ws.iter_rows():
        for c in fila:
            if c.value is None or c.row <= 2:
                continue
            if isinstance(c.value, float | int):
                largo = len(f"{c.value:,.0f}") + 3
            else:
                largo = max(len(x) for x in str(c.value).split("\n")) + 2
            anchos[c.column] = max(anchos.get(c.column, 0), largo)
    for col, ancho in anchos.items():
        ws.column_dimensions[get_column_letter(col)].width = max(minimo, min(maximo, ancho))


def _alto_filas(ws: Worksheet, ini: int, fin: int, columnas: dict[str, int]) -> None:
    """Alto de fila según las líneas que ocupa el texto envuelto (openpyxl no lo calcula)."""
    for f in range(ini, fin + 1):
        lineas = 1
        for letra, ancho in columnas.items():
            texto = str(ws[f"{letra}{f}"].value or "")
            lineas = max(lineas, -(-len(texto) // int(ancho * 0.95)))
        ws.row_dimensions[f].height = 15 * lineas + 2


def _hoja_resumen(wb: Workbook, r: Resultados) -> None:
    ws = wb.active
    ws.title = "Resumen"
    corte = pd.Period(r.mes_corte, "M")
    fila = _titulo(ws, f"Informe de gestión de costos de manufactura · {EMPRESA}")
    ws.cell(
        row=3,
        column=1,
        value=f"Corte: {mes_texto(corte)} · acumulado de enero a {mes_texto(corte)} · "
        "cifras en COP",
    ).font = FONT_SUBTITULO

    c = r.costos[r.costos["mes"].isin(r.meses_ytd)]
    ppto, real = c["valor_ppto"].sum(), c["valor_real"].sum()
    casc = r.cascadas[str(corte.year)].set_index("concepto")["valor"]
    oee_ytd = r.oee[r.oee["mes"].isin(r.meses_ytd)]["oee"].mean()
    al = r.alertas[r.alertas["mes"].isin(r.meses_ytd)]
    aj = r.provision_ajuste
    filas = [
        ("Costo de producción", None, None),
        ("Presupuesto YTD", ppto, FMT_COP),
        ("Real YTD", real, FMT_COP),
        ("Variación YTD (real − presupuesto)", real - ppto, FMT_COP),
        ("Variación YTD %", real / ppto - 1, FMT_PCT),
        ("Descomposición de la variación YTD", None, None),
        ("Por volumen", casc["Volumen"], FMT_COP),
        ("Por eficiencia", casc["Eficiencia"], FMT_COP),
        ("Por precio", casc["Precio"], FMT_COP),
        ("Por gasto fijo", casc["Gasto fijo"], FMT_COP),
        ("Operación", None, None),
        ("OEE promedio YTD", oee_ytd, FMT_PCT),
        ("Alertas YTD de severidad alta", int((al["severidad"] == "alta").sum()), "0"),
        ("Alertas YTD de severidad media", int((al["severidad"] == "media").sum()), "0"),
        ("Inventario", None, None),
        ("Valor del inventario al corte", r.provision_detalle["valor"].sum(), FMT_COP),
        ("Provisión requerida", aj["provision_requerida"], FMT_COP),
        ("Provisión anterior (saldo contable)", aj["provision_anterior"], FMT_COP),
        ("Ajuste del periodo", aj["ajuste"], FMT_COP),
    ]
    fila_variacion_pct = fila + [f[0] for f in filas].index("Variación YTD %")
    for etiqueta, valor, formato in filas:
        celda = ws.cell(row=fila, column=1, value=etiqueta)
        if valor is None:
            celda.font = FONT_SECCION
            celda.fill = FILL_SECCION
            ws.cell(row=fila, column=2).fill = FILL_SECCION
        else:
            v = ws.cell(row=fila, column=2, value=float(valor))
            v.number_format = formato
            v.border = BORDE
        fila += 1
    _semaforo_variacion(ws, f"B{fila_variacion_pct}")

    fila = _seccion(ws, fila + 1, "Costo unitario YTD por planta")
    cu = r.costo_unitario[r.costo_unitario["mes"].isin(r.meses_ytd)]
    g = cu.groupby("planta")[
        ["costo_total_real", "unidades_buenas", "costo_total_ppto", "produccion_ppto"]
    ].sum()
    nombres = dict(zip(r.plantas["codigo_planta"], r.plantas["planta"], strict=True))
    unidades = gr.unidades_singular(r.plantas)
    tabla = pd.DataFrame(
        {
            "planta": [f"{nombres[p]} (COP/{unidades[p]})" for p in g.index],
            "cu_total_ppto": g["costo_total_ppto"] / g["produccion_ppto"],
            "cu_total_real": g["costo_total_real"] / g["unidades_buenas"],
        }
    )
    tabla["cu_vs_ppto"] = tabla["cu_total_real"] / tabla["cu_total_ppto"] - 1
    ini, fin = _tabla(ws, tabla, fila)
    _semaforo_variacion(ws, f"D{ini}:D{fin}")
    ws.freeze_panes = "A4"
    _anchos(ws)
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 22


def _hoja_ejecucion(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("Ejecución presupuestal")
    fila = _titulo(ws, "Ejecución presupuestal acumulada (YTD)")
    nombres = {
        **dict(zip(r.plantas["codigo_planta"], r.plantas["planta"], strict=True)),
        "COMP": "Compartidos",
    }
    bloques = [
        ("Por gerencia", r.ejecucion["gerencia"]),
        ("Por planta", r.ejecucion["planta"].assign(planta=lambda d: d["planta"].map(nombres))),
        ("Por cuenta", r.ejecucion["cuenta"]),
        ("Por centro de costo", r.ejecucion["centro"].drop(columns="gerencia")),
        ("Por centro de costo y cuenta", r.ejecucion["centro_cuenta"]),
    ]
    for titulo, df in bloques:
        fila = _seccion(ws, fila, titulo)
        ini, fin = _tabla(ws, df, fila)
        letra = _columna(df, "variacion_pct")
        _semaforo_variacion(ws, f"{letra}{ini}:{letra}{fin}")
        fila = fin + 2
    ws.freeze_panes = "A4"
    _anchos(ws)


def _hoja_flexible(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("Presupuesto flexible")
    fila = _titulo(ws, "Presupuesto flexible y descomposición de variaciones (YTD)")
    ws.cell(
        row=3,
        column=1,
        value="Variación positiva = sobrecosto. Volumen = PF − PE; "
        "eficiencia y precio = Real − PF; las tres suman Real − PE.",
    ).font = FONT_SUBTITULO
    fila = _seccion(ws, fila, "Cascada del costo total por año")
    for anio, casc in r.cascadas.items():
        df = casc.rename(columns={"valor": f"valor_{anio}"})
        if anio == min(r.cascadas):
            ultima = df
        else:
            ultima = ultima.merge(df, on="concepto")
    ultima.columns = ["concepto", *[f"Año {a}" for a in r.cascadas]]
    ini, fin = _tabla(ws, ultima, fila)
    for col in range(2, len(ultima.columns) + 1):
        for f in range(ini, fin + 1):
            ws.cell(row=f, column=col).number_format = FMT_COP
    fila = fin + 2
    fila = _seccion(ws, fila, "Costos variables YTD por planta y cuenta")
    df = r.flexible_ytd.copy()
    ini, fin = _tabla(ws, df, fila)
    for nombre in ("var_volumen", "var_eficiencia", "var_precio", "var_total"):
        letra = _columna(df, nombre)
        rango = f"{letra}{ini}:{letra}{fin}"
        ws.conditional_formatting.add(rango, _regla("greaterThan", ["0"], "rojo", True))
        ws.conditional_formatting.add(rango, _regla("lessThan", ["0"], "verde", True))
    fila = fin + 2
    fila = _seccion(ws, fila, "Detalle mensual (cuentas con consumo físico: precio y cantidad)")
    det = r.flexible[
        [
            "planta",
            "mes",
            "cuenta",
            "ppto_estatico",
            "ppto_flexible",
            "real",
            "var_volumen",
            "var_eficiencia",
            "var_precio",
            "var_total",
        ]
    ]
    _tabla(ws, det, fila)
    ws.freeze_panes = "A5"
    _anchos(ws)


def _hoja_costo_unitario(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("Costo unitario")
    fila = _titulo(ws, "Costo unitario por planta (COP por m² o por unidad buena)")
    ws.cell(
        row=3,
        column=1,
        value="Incluye la parte de mantenimiento y calidad prorrateada por horas operativas.",
    ).font = FONT_SUBTITULO
    df = r.costo_unitario[
        [
            "planta",
            "mes",
            "unidades_buenas",
            "cu_fijo_real",
            "cu_variable_real",
            "cu_total_real",
            "produccion_ppto",
            "cu_total_ppto",
            "cu_vs_ppto",
        ]
    ]
    ini, fin = _tabla(ws, df, fila)
    letra = _columna(df, "cu_vs_ppto")
    _semaforo_variacion(ws, f"{letra}{ini}:{letra}{fin}")
    ws.freeze_panes = ws.cell(row=fila + 1, column=3)
    ws.auto_filter.ref = f"A{fila}:{get_column_letter(len(df.columns))}{fin}"
    _anchos(ws)


def _hoja_consumos(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("Consumos")
    fila = _titulo(ws, "Consumos específicos y productividad")
    df = r.especificos.merge(
        r.productividad[
            ["planta", "mes", "productividad_real", "productividad_ppto", "productividad_vs_ppto"]
        ],
        on=["planta", "mes"],
    )
    ini, fin = _tabla(ws, df, fila)
    # Resalta el consumo real que supera el estándar en más de 5 %
    for medida in ("gas_m3_por_unidad", "kwh_por_unidad", "kg_mp_por_unidad"):
        letra, std = _columna(df, medida), _columna(df, f"{medida}_std")
        relleno, fuente = SEMAFORO["rojo"]
        regla = FormulaRule(formula=[f"{letra}{ini}>{std}{ini}*1.05"], fill=relleno, font=fuente)
        ws.conditional_formatting.add(f"{letra}{ini}:{letra}{fin}", regla)
    fila = fin + 2
    fila = _seccion(ws, fila, "Límites de control (media ± 3σ, línea base 2025)")
    lim = r.control.groupby(["planta", "indicador"], as_index=False)[["media", "lcs", "lci"]]
    lim = lim.first()
    _tabla(ws, lim, fila)
    ws.freeze_panes = ws.cell(row=5, column=3)
    _anchos(ws)


def _hoja_oee(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("OEE")
    fila = _titulo(ws, "OEE simplificado = disponibilidad × rendimiento × calidad")
    df = r.oee
    ini, fin = _tabla(ws, df, fila)
    for nombre in ("disponibilidad", "rendimiento", "calidad", "oee"):
        letra = _columna(df, nombre)
        ws.conditional_formatting.add(
            f"{letra}{ini}:{letra}{fin}",
            ColorScaleRule(
                start_type="min",
                start_color="F8696B",
                mid_type="percentile",
                mid_value=50,
                mid_color="FFEB84",
                end_type="max",
                end_color="63BE7B",
            ),
        )
    ws.freeze_panes = ws.cell(row=fila + 1, column=3)
    ws.auto_filter.ref = f"A{fila}:{get_column_letter(len(df.columns))}{fin}"
    _anchos(ws)


def _hoja_bsc(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("BSC")
    fila = _titulo(ws, f"Tablero de mando integral (acumulado a {mes_texto(r.mes_corte)})")
    df = r.bsc
    ini, fin = _tabla(ws, df, fila)
    for f in range(ini, fin + 1):
        unidad = ws.cell(row=f, column=3).value
        formato = FMT_PCT if unidad == "%" else FMT_DEC
        for nombre in ("meta", "real"):
            ws.cell(row=f, column=list(df.columns).index(nombre) + 1).number_format = formato
    letra = _columna(df, "semaforo")
    _semaforo_texto(ws, f"{letra}{ini}:{letra}{fin}", {k: k for k in SEMAFORO})
    ws.freeze_panes = ws.cell(row=fila + 1, column=3)
    _anchos(ws)


def _hoja_alertas(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("Alertas")
    fila = _titulo(ws, "Alertas de desviación presupuestal y de control estadístico")
    df = r.alertas[
        [
            "mes",
            "tipo",
            "planta",
            "indicador",
            "valor",
            "limite",
            "desviacion_pct",
            "severidad",
            "sentido",
            "regla",
            "cuenta_principal",
            "accion_sugerida",
        ]
    ]
    ini, fin = _tabla(ws, df, fila)
    # Valor y límite: COP en alertas presupuestales, consumo físico en las de control
    for f in range(ini, fin + 1):
        if ws.cell(row=f, column=2).value == "Control estadístico":
            for col in (5, 6):
                ws.cell(row=f, column=col).number_format = FMT_DEC3
        else:
            for col in (5, 6):
                ws.cell(row=f, column=col).number_format = FMT_COP
    letra = _columna(df, "severidad")
    _semaforo_texto(
        ws, f"{letra}{ini}:{letra}{fin}", {"alta": "rojo", "media": "amarillo", "baja": "verde"}
    )
    ws.freeze_panes = ws.cell(row=fila + 1, column=4)
    ws.auto_filter.ref = f"A{fila}:{get_column_letter(len(df.columns))}{fin}"
    _anchos(ws)
    ws.column_dimensions[_columna(df, "accion_sugerida")].width = 70
    ws.column_dimensions[_columna(df, "regla")].width = 32
    _alto_filas(ws, ini, fin, {_columna(df, "accion_sugerida"): 70, _columna(df, "regla"): 32})


def _hoja_provisiones(wb: Workbook, r: Resultados) -> None:
    ws = wb.create_sheet("Provisiones")
    fila = _titulo(ws, f"Provisión de inventarios por antigüedad (corte {mes_texto(r.mes_corte)})")
    aj = r.provision_ajuste
    fila = _seccion(ws, fila, "Ajuste del periodo")
    for etiqueta, valor in (
        ("Provisión requerida", aj["provision_requerida"]),
        ("Provisión anterior", aj["provision_anterior"]),
        ("Ajuste (requerida − anterior)", aj["ajuste"]),
    ):
        ws.cell(row=fila, column=1, value=etiqueta)
        ws.cell(row=fila, column=2, value=float(valor)).number_format = FMT_COP
        fila += 1
    fila = _seccion(ws, fila + 1, f"Asiento sugerido: {aj['descripcion']}")
    _, fin = _tabla(ws, aj["asiento"], fila)
    fila = _seccion(ws, fin + 2, "Resumen por categoría y rango de antigüedad")
    res = r.provision_resumen[
        ["categoria_nombre", "rango", "referencias", "valor", "porcentaje_provision", "provision"]
    ]
    _, fin = _tabla(ws, res, fila)
    fila = _seccion(ws, fin + 2, "Rotación y días de inventario")
    rot = r.rotacion[
        [
            "categoria_nombre",
            "referencias",
            "valor_inventario",
            "costo_salidas_12m",
            "rotacion",
            "dias_inventario",
            "sin_movimiento_12m",
            "provision",
        ]
    ].replace(float("inf"), None)
    _, fin = _tabla(ws, rot, fila)
    for f in range(fin - len(rot) + 1, fin + 1):
        ws.cell(row=f, column=6).number_format = "#,##0"
    fila = _seccion(ws, fin + 2, "Referencias con provisión")
    det = r.provision_detalle[r.provision_detalle["provision"] > 0].sort_values(
        "provision", ascending=False
    )
    det = det.rename(columns={"referencia": "referencia_inv"})[
        [
            "referencia_inv",
            "descripcion",
            "categoria",
            "planta",
            "dias_sin_salida",
            "rango",
            "cantidad",
            "costo_unitario",
            "valor",
            "porcentaje_provision",
            "provision",
        ]
    ]
    det["rango"] = det["rango"].astype(str)
    _tabla(ws, det, fila)
    ws.freeze_panes = "A4"
    _anchos(ws)


def escribir_excel(r: Resultados, ruta: Path) -> Path:
    """Genera el informe de gestión en Excel con formato profesional."""
    wb = Workbook()
    _hoja_resumen(wb, r)
    _hoja_ejecucion(wb, r)
    _hoja_flexible(wb, r)
    _hoja_costo_unitario(wb, r)
    _hoja_consumos(wb, r)
    _hoja_oee(wb, r)
    _hoja_bsc(wb, r)
    _hoja_alertas(wb, r)
    _hoja_provisiones(wb, r)
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.properties.creator = EMPRESA
    wb.properties.title = "Informe de gestión de costos de manufactura"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    wb.save(ruta)
    return ruta


# ---------------------------------------------------------------------------
# Dashboard HTML
# ---------------------------------------------------------------------------
CSS = """
:root { --tinta:#191919; --tenue:#666; --rejilla:#e6e6e6; --azul:#257de0; --fondo:#f6f7f9; }
* { box-sizing: border-box; }
body { margin:0; font-family: Inter, "Segoe UI", Arial, sans-serif; color:var(--tinta);
       background:var(--fondo); }
header { background:#1f3b5c; color:white; padding:24px 32px; }
header h1 { margin:0 0 4px; font-size:22px; }
header p { margin:0; opacity:.85; font-size:13px; }
main { max-width:1280px; margin:0 auto; padding:24px 32px 48px; }
.aviso { background:#fff8e1; border:1px solid #f3d27a; border-radius:8px; padding:10px 14px;
         font-size:13px; margin-bottom:20px; }
.tarjetas { display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:14px;
            margin-bottom:24px; }
.tarjeta { background:white; border:1px solid var(--rejilla); border-radius:10px;
           padding:14px 16px; }
.tarjeta .etiqueta { font-size:12px; color:var(--tenue); text-transform:uppercase;
                     letter-spacing:.04em; }
.tarjeta .valor { font-size:26px; font-weight:700; margin:6px 0 2px; }
.tarjeta .nota { font-size:12px; color:var(--tenue); }
.malo { color:#b42318; } .bueno { color:#1e7b45; } .medio { color:#9c5700; }
section { background:white; border:1px solid var(--rejilla); border-radius:10px;
          padding:16px 18px; margin-bottom:20px; }
section h2 { font-size:17px; margin:0 0 4px; }
section p.desc { font-size:13px; color:var(--tenue); margin:0 0 8px; }
.dos { display:grid; grid-template-columns:1fr 1fr; gap:20px; }
@media (max-width:900px) { .dos { grid-template-columns:1fr; } }
table { border-collapse:collapse; width:100%; font-size:13px; }
th { text-align:left; background:#f0f3f7; padding:7px 8px; font-weight:600; }
td { padding:6px 8px; border-bottom:1px solid var(--rejilla); vertical-align:top; }
td.num { text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; }
td:first-child { white-space:nowrap; }
.chip { display:inline-block; padding:2px 8px; border-radius:10px; font-size:12px;
        font-weight:600; }
.chip.verde, .chip.baja { background:#c6efce; color:#006100; }
.chip.amarillo, .chip.media { background:#ffeb9c; color:#9c5700; }
.chip.rojo, .chip.alta { background:#ffc7ce; color:#9c0006; }
footer { font-size:12px; color:var(--tenue); max-width:1280px; margin:0 auto;
         padding:0 32px 32px; }
"""


def _div(fig) -> str:
    return pio.to_html(
        fig,
        include_plotlyjs=False,
        full_html=False,
        config={"displaylogo": False, "responsive": True},
    )


def _tarjeta(etiqueta: str, valor: str, nota: str, clase: str = "") -> str:
    return (
        f'<div class="tarjeta"><div class="etiqueta">{etiqueta}</div>'
        f'<div class="valor {clase}">{valor}</div><div class="nota">{nota}</div></div>'
    )


def _tabla_html(filas: list[list[str]], encabezados: list[str], numericas: set[int]) -> str:
    cab = "".join(f"<th>{h}</th>" for h in encabezados)
    cuerpo = "".join(
        "<tr>"
        + "".join(
            f'<td class="num">{v}</td>' if j in numericas else f"<td>{v}</td>"
            for j, v in enumerate(fila)
        )
        + "</tr>"
        for fila in filas
    )
    return f"<table><thead><tr>{cab}</tr></thead><tbody>{cuerpo}</tbody></table>"


def escribir_dashboard(r: Resultados, ruta: Path) -> Path:
    """Dashboard HTML autocontenido (Plotly embebido, funciona sin servidor ni internet)."""
    corte = pd.Period(r.mes_corte, "M")
    anio = str(corte.year)
    c = r.costos[r.costos["mes"].isin(r.meses_ytd)]
    ppto, real = c["valor_ppto"].sum(), c["valor_real"].sum()
    var = real / ppto - 1
    casc = r.cascadas[anio].set_index("concepto")["valor"]
    flex = r.flexible_ytd.groupby("cuenta")["var_precio"].sum()
    oee_ytd = r.oee[r.oee["mes"].isin(r.meses_ytd)]["oee"].mean()
    meta_oee = float(r.bsc.loc[r.bsc["indicador"] == "OEE promedio", "meta"].iloc[0])
    al = r.alertas[r.alertas["mes"].isin(r.meses_ytd)]
    aj = r.provision_ajuste

    tarjetas = "".join(
        [
            _tarjeta(
                f"Costo de producción {anio} YTD",
                gr.mm(real),
                f"Presupuesto {gr.mm(ppto)} · <b>{'+' if var > 0 else ''}{gr.pct(var)}</b>",
                "malo" if var > 0.05 else "medio" if var > 0 else "bueno",
            ),
            _tarjeta(
                "Variación por precio YTD",
                f"{'+' if casc['Precio'] > 0 else ''}{gr.mm(casc['Precio'])}",
                f"Energía {gr.mm(flex.get('Energía eléctrica', 0))} · gas "
                f"{gr.mm(flex.get('Gas natural', 0))}",
                "malo" if casc["Precio"] > 0 else "bueno",
            ),
            _tarjeta(
                "OEE promedio YTD",
                gr.pct(oee_ytd),
                f"Meta {gr.pct(meta_oee, 0)}",
                "bueno" if oee_ytd >= meta_oee else "malo",
            ),
            _tarjeta(
                f"Alertas {anio}",
                f"{int((al['severidad'] == 'alta').sum())} altas",
                f"{int((al['severidad'] == 'media').sum())} medias · "
                f"{int((al['severidad'] == 'baja').sum())} bajas",
                "malo",
            ),
            _tarjeta(
                "Provisión de inventario",
                gr.mm(aj["provision_requerida"]),
                f"Ajuste del mes {'+' if aj['ajuste'] > 0 else ''}{gr.mm(aj['ajuste'], 2)}"
                f" · {gr.pct(aj['provision_requerida'] / r.provision_detalle['valor'].sum())}"
                " del inventario",
            ),
        ]
    )

    nombres = {
        **dict(zip(r.plantas["codigo_planta"], r.plantas["planta"], strict=True)),
        "COMP": "Compartidos",
    }
    alertas_rel = al[al["severidad"].isin(["alta", "media"])].head(25)
    filas_alertas = []
    for _, a in alertas_rel.iterrows():
        es_cop = a["tipo"] == "Desviación presupuestal"
        valor = gr.mm(a["valor"], 2) if es_cop else gr.num(a["valor"], 3)
        limite = gr.mm(a["limite"], 2) if es_cop else gr.num(a["limite"], 3)
        filas_alertas.append(
            [
                a["mes"],
                nombres.get(a["planta"], a["planta"]),
                html.escape(a["indicador"]),
                valor,
                limite,
                f'<span class="chip {a["severidad"]}">{a["severidad"]}</span>',
                html.escape(a["regla"]),
                html.escape(a["accion_sugerida"]),
            ]
        )
    tabla_alertas = _tabla_html(
        filas_alertas,
        ["Mes", "Planta", "Indicador", "Valor", "Límite", "Severidad", "Regla", "Acción sugerida"],
        {3, 4},
    )

    filas_bsc = []
    for _, b in r.bsc.iterrows():
        fmt = (lambda v: gr.pct(v)) if b["unidad"] == "%" else (lambda v: gr.num(v, 1))
        filas_bsc.append(
            [
                b["perspectiva"],
                b["indicador"],
                fmt(b["meta"]),
                fmt(b["real"]),
                f'<span class="chip {b["semaforo"]}">{b["semaforo"]}</span>',
            ]
        )
    tabla_bsc = _tabla_html(
        filas_bsc, ["Perspectiva", "Indicador", "Meta", "Real", "Estado"], {2, 3}
    )

    filas_rot = [
        [
            x["categoria_nombre"],
            gr.mm(x["valor_inventario"], 2),
            gr.num(x["rotacion"], 1),
            gr.num(x["dias_inventario"]),
            gr.mm(x["provision"], 2),
        ]
        for _, x in r.rotacion.iterrows()
    ]
    tabla_rot = _tabla_html(
        filas_rot, ["Categoría", "Inventario", "Rotación", "Días", "Provisión"], {1, 2, 3, 4}
    )

    anios = sorted(r.cascadas)
    cuerpo = f"""
<header>
  <h1>Control de costos de manufactura · {EMPRESA}</h1>
  <p>Corte {mes_texto(corte)} · acumulado del año (YTD) · cifras en COP ·
     generado el {date.today().isoformat()}</p>
</header>
<main>
  <div class="aviso">{AVISO}</div>
  <div class="tarjetas">{tarjetas}</div>
  <div class="dos">
    <section><h2>Del presupuesto al real, {anios[-1]} YTD</h2>
      <p class="desc">Rojo = sobrecosto, verde = ahorro. El precio de la energía (bolsa XM) y
      el gas explican la mayor parte del desvío.</p>{
        _div(gr.fig_cascada(r.cascadas[anios[-1]], ""))
    }</section>
    <section><h2>Del presupuesto al real, {anios[0]}</h2>
      <p class="desc">En {anios[0]} la bolsa de energía estuvo muy por debajo de lo esperado
      tras El Niño de 2024.</p>{_div(gr.fig_cascada(r.cascadas[anios[0]], ""))}</section>
  </div>
  <section><h2>Variación mensual frente al presupuesto estático, por planta</h2>
    {_div(gr.fig_ejecucion_mensual(r.ejecucion_mensual, r.plantas))}</section>
  <section><h2>Tendencia del costo unitario</h2>
    {_div(gr.fig_costo_unitario(r.costo_unitario, r.plantas))}</section>
  <section><h2>Gráficos de control</h2>
    <p class="desc">Límites media ± 3σ con la línea base de 2025 (se excluye el paro de oct-2025).
    Rojo: punto fuera de control. Naranja: racha de 7 o más puntos del mismo lado de la
    media.</p>{_div(gr.fig_control(r.control, r.plantas))}</section>
  <section><h2>Alertas {anio} de severidad alta y media</h2>{tabla_alertas}</section>
  <div class="dos">
    <section><h2>Provisión de inventario</h2>{_div(gr.fig_provision(r.provision_resumen))}
      {tabla_rot}</section>
    <section><h2>Tablero BSC</h2>{tabla_bsc}</section>
  </div>
</main>
<footer>Fuentes: XM (precio de bolsa, API pública vía pydataxm), DANE (IPC, IPP y anexos de la
Encuesta Anual Manufacturera 2024). Datos de la empresa sintéticos, generados con semilla
fija.</footer>
"""
    documento = (
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Control de costos · {EMPRESA}</title><style>{CSS}</style>"
        f'<script type="text/javascript">{get_plotlyjs()}</script></head>'
        f"<body>{cuerpo}</body></html>"
    )
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(documento, encoding="utf-8")
    return ruta


def escribir_pngs(r: Resultados, carpeta: Path) -> list[Path]:
    """PNG de los gráficos principales para el README."""
    carpeta.mkdir(parents=True, exist_ok=True)
    anio = max(r.cascadas)
    rutas = {
        "cascada": carpeta / "cascada_variaciones.png",
        "costo_unitario": carpeta / "costo_unitario.png",
        "control": carpeta / "graficos_control.png",
        "provision": carpeta / "provision_antiguedad.png",
    }
    gr.png_cascada(
        r.cascadas[anio],
        f"Del presupuesto al real del costo de producción, ene a {mes_texto(r.mes_corte)}",
        rutas["cascada"],
    )
    gr.png_costo_unitario(r.costo_unitario, r.plantas, rutas["costo_unitario"])
    gr.png_control(r.control, r.plantas, rutas["control"])
    gr.png_provision(r.provision_resumen, rutas["provision"])
    return list(rutas.values())
