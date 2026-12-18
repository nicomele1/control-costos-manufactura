"""Indicadores de control de costos de manufactura.

Todas las funciones son puras: reciben DataFrames y devuelven DataFrames nuevos, sin leer ni
escribir archivos. Las fórmulas están en cada docstring y en la sección "Metodología" del README.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Cuentas con consumo físico registrado en consumos.csv
CUENTAS_FISICAS = {"733505": "gas_m3", "733510": "kwh", "710505": "kg_mp"}


# ---------------------------------------------------------------------------
# Base de costos
# ---------------------------------------------------------------------------
def tabla_costos(
    presupuesto: pd.DataFrame,
    real: pd.DataFrame,
    centros: pd.DataFrame,
    cuentas: pd.DataFrame,
) -> pd.DataFrame:
    """Une presupuesto y real por mes, centro de costo y cuenta, con sus atributos."""
    base = presupuesto.merge(real, on=["mes", "codigo_cc", "codigo_cuenta"], how="outer")
    base[["valor_ppto", "valor_real"]] = base[["valor_ppto", "valor_real"]].fillna(0.0)
    base = base.merge(centros, on="codigo_cc", how="left").merge(
        cuentas, on="codigo_cuenta", how="left"
    )
    base["anio"] = base["mes"].str[:4].astype(int)
    return base


def con_presupuesto_flexible(costos: pd.DataFrame, produccion: pd.DataFrame) -> pd.DataFrame:
    """Agrega ``valor_ppto_flex``: el presupuesto ajustado al volumen real.

    Cuentas variables: ``presupuesto × Q_real / Q_ppto`` de su planta. Cuentas fijas y centros
    compartidos: el mismo presupuesto.
    """
    factor = produccion.assign(
        factor_volumen=produccion["unidades_buenas"] / produccion["produccion_ppto"]
    )[["planta", "mes", "factor_volumen"]]
    d = costos.merge(factor, on=["planta", "mes"], how="left")
    d["factor_volumen"] = d["factor_volumen"].fillna(1.0)
    variable = d["comportamiento"] == "variable"
    d["valor_ppto_flex"] = np.where(
        variable, d["valor_ppto"] * d["factor_volumen"], d["valor_ppto"]
    )
    return d.drop(columns="factor_volumen")


def _variaciones(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["variacion"] = df["valor_real"] - df["valor_ppto"]
    df["variacion_pct"] = np.where(
        df["valor_ppto"] != 0, df["variacion"] / df["valor_ppto"], np.nan
    )
    df["ejecucion"] = np.where(df["valor_ppto"] != 0, df["valor_real"] / df["valor_ppto"], np.nan)
    return df


# ---------------------------------------------------------------------------
# 1. Ejecución presupuestal
# ---------------------------------------------------------------------------
def ejecucion_presupuestal(
    costos: pd.DataFrame, nivel: list[str], meses: list[str] | None = None
) -> pd.DataFrame:
    """Real frente a presupuesto agregado por ``nivel`` (p. ej. ``["gerencia"]``).

    * Variación absoluta = Real − Presupuesto (positiva = sobrecosto, desfavorable).
    * Variación % = (Real − Presupuesto) / Presupuesto.
    * Ejecución = Real / Presupuesto.

    ``meses`` filtra el periodo; sin él se agregan todos los meses.
    """
    datos = costos if meses is None else costos[costos["mes"].isin(meses)]
    agg = datos.groupby(nivel, as_index=False)[["valor_ppto", "valor_real"]].sum()
    return _variaciones(agg)


def meses_ytd(mes_corte: str) -> list[str]:
    """Meses de enero al ``mes_corte`` del mismo año (acumulado YTD)."""
    fin = pd.Period(mes_corte, "M")
    return [str(p) for p in pd.period_range(f"{fin.year}-01", fin, freq="M")]


def ejecucion_ytd(costos: pd.DataFrame, nivel: list[str], mes_corte: str) -> pd.DataFrame:
    """Ejecución presupuestal acumulada de enero al mes de corte (year to date)."""
    return ejecucion_presupuestal(costos, nivel, meses_ytd(mes_corte))


def ejecucion_mensual(costos: pd.DataFrame, nivel: list[str]) -> pd.DataFrame:
    """Ejecución presupuestal mes a mes para el ``nivel`` dado."""
    return ejecucion_presupuestal(costos, ["mes", *nivel])


# ---------------------------------------------------------------------------
# 2. Presupuesto flexible y descomposición de variaciones
# ---------------------------------------------------------------------------
def presupuesto_flexible(
    costos: pd.DataFrame,
    produccion: pd.DataFrame,
    consumos: pd.DataFrame,
    indices: pd.DataFrame,
) -> pd.DataFrame:
    """Descompone la variación de costos variables por planta, mes y cuenta.

    Con ``Q`` = unidades buenas y ``cvu`` = costo variable unitario presupuestado:

    * Presupuesto estático: ``PE = cvu × Q_ppto``
    * Presupuesto flexible: ``PF = cvu × Q_real``
    * Variación por volumen: ``PF − PE``
    * Variación por eficiencia y precio: ``Real − PF``

    Esta última se abre en dos:

    * Cuentas con consumo físico (gas, energía, materia prima), con ``q`` = cantidad física y
      ``p`` = precio por unidad física:
      ``precio = (p_real − p_std) × q_real`` y ``eficiencia = (q_real − q_std_flex) × p_std``,
      donde ``q_std_flex = q_std × Q_real / Q_ppto``.
    * Cuentas sin dato físico (esmaltes, empaque): el efecto precio se estima con el IPP,
      ``precio = Real × (1 − f_ppto / f_real)``, y la eficiencia es el resto.

    Por construcción ``volumen + eficiencia + precio = Real − PE`` en cada fila.
    """
    var = costos[costos["comportamiento"] == "variable"]
    agg = var.groupby(["planta", "mes", "codigo_cuenta", "cuenta"], as_index=False)[
        ["valor_ppto", "valor_real"]
    ].sum()
    prod = produccion[["planta", "mes", "produccion_ppto", "unidades_buenas"]]
    d = agg.merge(prod, on=["planta", "mes"], how="left")
    d = d.rename(columns={"valor_ppto": "ppto_estatico", "valor_real": "real"})
    d["cvu_ppto"] = d["ppto_estatico"] / d["produccion_ppto"]
    d["ppto_flexible"] = d["cvu_ppto"] * d["unidades_buenas"]
    d["var_volumen"] = d["ppto_flexible"] - d["ppto_estatico"]
    d["var_eficiencia_precio"] = d["real"] - d["ppto_flexible"]

    # Apertura precio / eficiencia
    fis = consumos.melt(
        id_vars=["planta", "mes"],
        value_vars=list(CUENTAS_FISICAS.values()),
        var_name="medida",
        value_name="q_real",
    )
    std = consumos.melt(
        id_vars=["planta", "mes"],
        value_vars=[f"{m}_estandar" for m in CUENTAS_FISICAS.values()],
        var_name="medida",
        value_name="q_std",
    )
    std["medida"] = std["medida"].str.replace("_estandar", "", regex=False)
    fis = fis.merge(std, on=["planta", "mes", "medida"])
    fis["codigo_cuenta"] = fis["medida"].map({v: k for k, v in CUENTAS_FISICAS.items()})
    d = d.merge(fis.drop(columns="medida"), on=["planta", "mes", "codigo_cuenta"], how="left")
    d = d.merge(indices[["mes", "factor_ppto_ipp", "factor_real_ipp"]], on="mes", how="left")

    con_fisico = d["q_real"].notna()
    p_std = d["ppto_estatico"] / d["q_std"]
    p_real = d["real"] / d["q_real"]
    q_std_flex = d["q_std"] * d["unidades_buenas"] / d["produccion_ppto"]
    precio_fisico = (p_real - p_std) * d["q_real"]
    precio_indice = d["real"] * (1 - d["factor_ppto_ipp"] / d["factor_real_ipp"])
    d["var_precio"] = np.where(con_fisico, precio_fisico, precio_indice)
    d["var_eficiencia"] = d["var_eficiencia_precio"] - d["var_precio"]
    d["var_total"] = d["real"] - d["ppto_estatico"]
    d["precio_std"] = np.where(con_fisico, p_std, np.nan)
    d["precio_real"] = np.where(con_fisico, p_real, np.nan)
    d["q_std_flex"] = np.where(con_fisico, q_std_flex, np.nan)
    columnas = [
        "planta",
        "mes",
        "codigo_cuenta",
        "cuenta",
        "produccion_ppto",
        "unidades_buenas",
        "ppto_estatico",
        "ppto_flexible",
        "real",
        "var_volumen",
        "var_eficiencia",
        "var_precio",
        "var_total",
        "q_real",
        "q_std_flex",
        "precio_std",
        "precio_real",
    ]
    return d[columnas].sort_values(["planta", "mes", "codigo_cuenta"]).reset_index(drop=True)


def cascada_variaciones(
    costos: pd.DataFrame, flexible: pd.DataFrame, meses: list[str]
) -> pd.DataFrame:
    """Puente del presupuesto total al real total para un periodo (gráfico de cascada).

    Presupuesto total → volumen → eficiencia → precio (costos variables) → gasto fijo → Real.
    La variación de gasto fijo es ``Real fijo − Presupuesto fijo`` (los fijos no cambian con
    el volumen, así que su presupuesto flexible es el mismo estático).
    """
    c = costos[costos["mes"].isin(meses)]
    f = flexible[flexible["mes"].isin(meses)]
    fijos = c[c["comportamiento"] == "fijo"]
    ppto = c["valor_ppto"].sum()
    real = c["valor_real"].sum()
    pasos = [
        ("Presupuesto", ppto),
        ("Volumen", f["var_volumen"].sum()),
        ("Eficiencia", f["var_eficiencia"].sum()),
        ("Precio", f["var_precio"].sum()),
        ("Gasto fijo", fijos["valor_real"].sum() - fijos["valor_ppto"].sum()),
        ("Real", real),
    ]
    return pd.DataFrame(pasos, columns=["concepto", "valor"])


# ---------------------------------------------------------------------------
# 3. Costo unitario
# ---------------------------------------------------------------------------
def _prorrateo_compartidos(
    costos: pd.DataFrame, produccion: pd.DataFrame, columna_valor: str, columna_horas: str
) -> pd.DataFrame:
    """Costo por planta, mes y comportamiento con los centros compartidos prorrateados.

    Los centros de apoyo (mantenimiento, calidad) se reparten entre plantas según la
    participación de cada una en las horas operativas del mes.
    """
    propios = costos[costos["planta"] != "COMP"]
    comp = costos[costos["planta"] == "COMP"]
    base = propios.groupby(["planta", "mes", "comportamiento"], as_index=False)[columna_valor].sum()
    horas = produccion[["planta", "mes", columna_horas]].copy()
    horas["peso"] = horas[columna_horas] / horas.groupby("mes")[columna_horas].transform("sum")
    comp_mes = comp.groupby(["mes", "comportamiento"], as_index=False)[columna_valor].sum()
    asignado = comp_mes.merge(horas[["planta", "mes", "peso"]], on="mes")
    asignado[columna_valor] = asignado[columna_valor] * asignado["peso"]
    total = pd.concat([base, asignado[base.columns]])
    return total.groupby(["planta", "mes", "comportamiento"], as_index=False)[columna_valor].sum()


def costo_unitario(costos: pd.DataFrame, produccion: pd.DataFrame) -> pd.DataFrame:
    """Costo unitario total, fijo y variable por planta y mes, real y presupuestado.

    ``CU = costo de la planta (incluye su parte de centros compartidos) / unidades buenas``.
    Se expresa en COP/m² (Revestimiento, Porcelanato) o COP/unidad (Sanitarios).
    """
    filas = []
    for col_valor, col_horas, col_q, sufijo in (
        ("valor_real", "horas_operativas", "unidades_buenas", "real"),
        ("valor_ppto", "horas_operativas_ppto", "produccion_ppto", "ppto"),
    ):
        c = _prorrateo_compartidos(costos, produccion, col_valor, col_horas)
        tabla = c.pivot_table(
            index=["planta", "mes"], columns="comportamiento", values=col_valor, aggfunc="sum"
        ).reset_index()
        tabla = tabla.merge(produccion[["planta", "mes", col_q]], on=["planta", "mes"])
        tabla[f"cu_fijo_{sufijo}"] = tabla["fijo"] / tabla[col_q]
        tabla[f"cu_variable_{sufijo}"] = tabla["variable"] / tabla[col_q]
        tabla[f"cu_total_{sufijo}"] = (tabla["fijo"] + tabla["variable"]) / tabla[col_q]
        tabla[f"costo_total_{sufijo}"] = tabla["fijo"] + tabla["variable"]
        metricas = [k for k in tabla.columns if k.endswith(f"_{sufijo}") and k != col_q]
        filas.append(tabla[["planta", "mes", col_q, *metricas]])
    salida = filas[0].merge(filas[1], on=["planta", "mes"])
    salida["cu_vs_ppto"] = salida["cu_total_real"] / salida["cu_total_ppto"] - 1
    return salida


# ---------------------------------------------------------------------------
# 4. Consumos específicos y productividad
# ---------------------------------------------------------------------------
def consumos_especificos(consumos: pd.DataFrame, produccion: pd.DataFrame) -> pd.DataFrame:
    """Consumo por unidad buena: m³ de gas, kWh y kg de materia prima por m² (o unidad).

    ``consumo específico = consumo del mes / unidades buenas``; el estándar es
    ``consumo estándar / producción presupuestada``.
    """
    d = consumos.merge(
        produccion[["planta", "mes", "unidades_buenas", "produccion_ppto"]], on=["planta", "mes"]
    )
    for medida in CUENTAS_FISICAS.values():
        d[f"{medida}_por_unidad"] = d[medida] / d["unidades_buenas"]
        d[f"{medida}_por_unidad_std"] = d[f"{medida}_estandar"] / d["produccion_ppto"]
    columnas = ["planta", "mes"] + [c for c in d.columns if "_por_unidad" in c]
    return d[columnas]


def productividad(produccion: pd.DataFrame) -> pd.DataFrame:
    """Unidades buenas por hora-hombre, real y presupuestada.

    ``productividad = unidades buenas / horas-hombre``.
    """
    d = produccion[["planta", "mes"]].copy()
    d["productividad_real"] = produccion["unidades_buenas"] / produccion["horas_hombre"]
    d["productividad_ppto"] = produccion["produccion_ppto"] / produccion["horas_hombre_ppto"]
    d["productividad_vs_ppto"] = d["productividad_real"] / d["productividad_ppto"]
    return d


# ---------------------------------------------------------------------------
# 5. OEE
# ---------------------------------------------------------------------------
def oee(produccion: pd.DataFrame, plantas: pd.DataFrame) -> pd.DataFrame:
    """OEE simplificado = disponibilidad × rendimiento × calidad.

    * Disponibilidad = horas operativas / horas disponibles (descontadas paradas planeadas).
    * Rendimiento = unidades totales / (horas operativas × velocidad ideal por hora).
    * Calidad = unidades buenas / unidades totales.
    """
    d = produccion.merge(
        plantas[["codigo_planta", "velocidad_ideal_h"]],
        left_on="planta",
        right_on="codigo_planta",
    )
    totales = d["unidades_buenas"] + d["unidades_defectuosas"]
    salida = d[["planta", "mes"]].copy()
    salida["disponibilidad"] = d["horas_operativas"] / d["horas_disponibles"]
    salida["rendimiento"] = totales / (d["horas_operativas"] * d["velocidad_ideal_h"])
    salida["calidad"] = d["unidades_buenas"] / totales
    salida["oee"] = salida["disponibilidad"] * salida["rendimiento"] * salida["calidad"]
    return salida


# ---------------------------------------------------------------------------
# 6. Tablero BSC
# ---------------------------------------------------------------------------
def semaforo(real: float, meta: float, sentido: str, tolerancia: float) -> str:
    """Verde si cumple la meta, amarillo si está dentro de la tolerancia relativa, rojo si no.

    ``sentido = "mayor"``: mejor cuanto más alto. ``sentido = "menor"``: mejor cuanto más bajo.
    """
    if sentido == "mayor":
        if real >= meta:
            return "verde"
        return "amarillo" if real >= meta * (1 - tolerancia) else "rojo"
    if real <= meta:
        return "verde"
    return "amarillo" if real <= meta * (1 + tolerancia) else "rojo"


def valores_bsc(
    costos: pd.DataFrame,
    produccion: pd.DataFrame,
    consumos: pd.DataFrame,
    plantas: pd.DataFrame,
    ratio_provision: float,
    mes_corte: str,
) -> dict[str, float]:
    """Valor acumulado del año (YTD) de cada indicador del BSC."""
    ytd = meses_ytd(mes_corte)
    c = costos[costos["mes"].isin(ytd)]
    p = produccion[produccion["mes"].isin(ytd)]
    cons = consumos[consumos["mes"].isin(ytd)].merge(
        p[["planta", "mes", "unidades_buenas", "produccion_ppto"]], on=["planta", "mes"]
    )
    cu = costo_unitario(costos[costos["mes"].isin(ytd)], p)
    rev = cu[cu["planta"] == "REV"]
    o = oee(p, plantas)
    totales = p["unidades_buenas"] + p["unidades_defectuosas"]

    def vs_estandar(medida: str) -> float:
        flex = cons[f"{medida}_estandar"] / cons["produccion_ppto"] * cons["unidades_buenas"]
        return float(cons[medida].sum() / flex.sum())

    por_planta = p.groupby("planta")[
        ["unidades_buenas", "produccion_ppto", "horas_hombre", "horas_hombre_ppto"]
    ].sum()
    prod_real = por_planta["unidades_buenas"] / por_planta["horas_hombre"]
    prod_ppto = por_planta["produccion_ppto"] / por_planta["horas_hombre_ppto"]
    return {
        "Ejecución presupuestal YTD": float(c["valor_real"].sum() / c["valor_ppto"].sum()),
        "Costo unitario Revestimiento vs presupuesto": float(
            (rev["costo_total_real"].sum() / rev["unidades_buenas"].sum())
            / (rev["costo_total_ppto"].sum() / rev["produccion_ppto"].sum())
        ),
        "Provisión / valor de inventario": float(ratio_provision),
        "OEE promedio": float(o["oee"].mean()),
        "Consumo de gas vs estándar": vs_estandar("gas_m3"),
        "Consumo de energía vs estándar": vs_estandar("kwh"),
        "Calidad de primera": float(p["unidades_buenas"].sum() / totales.sum()),
        "Cumplimiento del plan de producción": float(
            (por_planta["unidades_buenas"] / por_planta["produccion_ppto"]).mean()
        ),
        "Productividad vs presupuesto": float((prod_real / prod_ppto).mean()),
        "Horas de capacitación por trabajador": float(
            p["horas_capacitacion"].sum() / p.groupby("mes")["trabajadores"].sum().sum()
        ),
    }


def tablero_bsc(valores: dict[str, float], definicion: dict) -> pd.DataFrame:
    """Tablero de las 4 perspectivas con meta, real, cumplimiento y semáforo.

    ``definicion`` es la sección ``bsc`` de config.yaml. Cumplimiento = real / meta para
    indicadores de "mayor es mejor" y meta / real para los de "menor es mejor".
    """
    tol = definicion["tolerancia_amarillo"]
    filas = []
    for ind in definicion["indicadores"]:
        real = valores[ind["indicador"]]
        meta = ind["meta"]
        cumplimiento = real / meta if ind["sentido"] == "mayor" else meta / real
        filas.append(
            {
                "perspectiva": ind["perspectiva"],
                "indicador": ind["indicador"],
                "unidad": ind["unidad"],
                "sentido": "mayor es mejor" if ind["sentido"] == "mayor" else "menor es mejor",
                "meta": meta,
                "real": real,
                "cumplimiento": cumplimiento,
                "semaforo": semaforo(real, meta, ind["sentido"], tol),
            }
        )
    return pd.DataFrame(filas)
