"""Alertas de control de costos.

Dos fuentes de alerta:

1. **Desviación presupuestal** por centro de costo y mes: se alerta cuando
   ``|Real − Presupuesto| / Presupuesto`` supera el umbral (±5 % por defecto) y la diferencia
   absoluta supera un monto mínimo, para no reaccionar a centavos.
2. **Control estadístico** de los consumos específicos (gas, energía y materia prima por unidad):
   límites ``media ± 3σ`` calculados con los primeros 12 meses (Fase I), puntos fuera de control
   y rachas de 7 puntos seguidos del mismo lado de la media.

La salida es una sola tabla con planta, indicador, mes, valor, límite, severidad y acción
sugerida (plan correctivo o preventivo).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

INDICADORES_CONTROL = {
    "gas_m3_por_unidad": ("Gas natural", "m³"),
    "kwh_por_unidad": ("Energía eléctrica", "kWh"),
    "kg_mp_por_unidad": ("Materia prima", "kg"),
}

ACCIONES_CUENTA = {
    "710505": "conciliar consumo de pasta contra la fórmula y revisar mermas en molienda",
    "710510": "revisar gramaje de esmalte aplicado y el precio de fritas frente a la orden",
    "710520": "validar consumo de empaque contra unidades despachadas",
    "720505": "revisar horas extra, recargos y dotación frente al plan",
    "730505": "revisar horas extra y personal temporal de apoyo",
    "733505": "revisar quemadores, curva de cocción y tarifa de gas del mes",
    "733510": "revisar precio del kWh en bolsa y consumo de motores y compresores",
    "734505": "separar mantenimiento correctivo de preventivo y revisar órdenes abiertas",
    "736005": "verificar altas de activos y vidas útiles en el módulo de activos fijos",
}

ORDEN_SEVERIDAD = {"alta": 0, "media": 1, "baja": 2}


# ---------------------------------------------------------------------------
# 1. Desviación presupuestal
# ---------------------------------------------------------------------------
def severidad_desviacion(variacion_pct: float, umbrales: dict) -> str:
    """Severidad según el tamaño de la desviación relativa: alta ≥ 20 %, media ≥ 10 %, baja."""
    v = abs(variacion_pct)
    if v >= umbrales["alta"]:
        return "alta"
    if v >= umbrales["media"]:
        return "media"
    return "baja"


def alertas_presupuestales(costos: pd.DataFrame, cfg_alertas: dict) -> pd.DataFrame:
    """Alertas por desviación presupuestal mensual de cada centro de costo.

    La referencia es el presupuesto flexible (``valor_ppto_flex``, ver
    ``kpis.con_presupuesto_flexible``): los costos variables se ajustan al volumen real para
    que una caída de producción no aparezca como ahorro. Se alerta si
    ``|variación %| ≥ umbral`` y ``|variación| ≥ monto mínimo``. La acción sugerida nombra la
    cuenta que más explica la desviación (en el mismo sentido) y su peso.
    """
    umbral = cfg_alertas["umbral_desviacion"]
    minimo = cfg_alertas["monto_minimo_cop"]
    claves = ["mes", "planta", "codigo_cc", "centro_costo"]
    cc = costos.groupby(claves, as_index=False)[["valor_ppto_flex", "valor_real"]].sum()
    cc["variacion"] = cc["valor_real"] - cc["valor_ppto_flex"]
    cc["variacion_pct"] = cc["variacion"] / cc["valor_ppto_flex"]
    marcadas = cc[(cc["variacion_pct"].abs() >= umbral) & (cc["variacion"].abs() >= minimo)]

    por_cuenta = costos.groupby([*claves, "codigo_cuenta", "cuenta"], as_index=False)[
        ["valor_ppto_flex", "valor_real"]
    ].sum()
    por_cuenta["variacion"] = por_cuenta["valor_real"] - por_cuenta["valor_ppto_flex"]

    filas = []
    for _, a in marcadas.iterrows():
        cuentas = por_cuenta[
            (por_cuenta["mes"] == a["mes"]) & (por_cuenta["codigo_cc"] == a["codigo_cc"])
        ]
        signo = np.sign(a["variacion"])
        mismo_sentido = cuentas[np.sign(cuentas["variacion"]) == signo]
        motor = mismo_sentido.loc[mismo_sentido["variacion"].abs().idxmax()]
        peso = motor["variacion"] / a["variacion"]
        desfavorable = a["variacion"] > 0
        if desfavorable:
            accion = (
                f"Plan correctivo: {ACCIONES_CUENTA[motor['codigo_cuenta']]} "
                f"({motor['cuenta']} explica {peso:.0%} del sobrecosto)."
            )
        else:
            accion = (
                f"Verificar el ahorro en {motor['cuenta']} ({peso:.0%} del total): confirmar "
                "que no haya causaciones pendientes ni mantenimiento diferido."
            )
        filas.append(
            {
                "tipo": "Desviación presupuestal",
                "planta": a["planta"],
                "indicador": f"{a['codigo_cc']} {a['centro_costo']}",
                "mes": a["mes"],
                "valor": a["valor_real"],
                "limite": a["valor_ppto_flex"] * (1 + umbral * (1 if desfavorable else -1)),
                "referencia": a["valor_ppto_flex"],
                "desviacion_pct": a["variacion_pct"],
                "severidad": severidad_desviacion(a["variacion_pct"], cfg_alertas["severidad"]),
                "sentido": "desfavorable" if desfavorable else "favorable",
                "regla": f"|variación vs ppto flexible| ≥ {umbral:.0%} y ≥ "
                f"{minimo / 1e6:,.0f} M COP",
                "cuenta_principal": motor["cuenta"],
                "accion_sugerida": accion,
            }
        )
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# 2. Gráficos de control
# ---------------------------------------------------------------------------
def limites_control(
    linea_base: pd.Series,
    sigmas: float = 3.0,
    excluir_atipicos: bool = True,
    meses_excluidos: list[str] | None = None,
) -> dict[str, float]:
    """Media y límites de control con los datos de la línea base (Fase I).

    ``LCS = media + k·σ`` y ``LCI = media − k·σ``, con σ la desviación estándar muestral.
    Antes de calcular se quitan los ``meses_excluidos`` (eventos con causa asignable
    documentada). Si ``excluir_atipicos``, además se eliminan los puntos fuera de los límites
    iniciales y se recalcula una vez, para que un evento puntual no infle σ.
    """
    datos = linea_base.astype(float)
    datos = datos[~datos.index.isin(meses_excluidos or [])]
    media, sigma = datos.mean(), datos.std(ddof=1)
    excluidos = 0
    if excluir_atipicos:
        dentro = datos[(datos - media).abs() <= sigmas * sigma]
        excluidos = len(datos) - len(dentro)
        if excluidos and len(dentro) >= 3:
            media, sigma = dentro.mean(), dentro.std(ddof=1)
    return {
        "media": media,
        "sigma": sigma,
        "lcs": media + sigmas * sigma,
        "lci": media - sigmas * sigma,
        "excluidos_linea_base": excluidos + len(linea_base) - len(datos),
    }


def marcar_rachas(valores: pd.Series, media: float, largo: int = 7) -> pd.Series:
    """Marca los puntos que pertenecen a una racha de ``largo`` o más del mismo lado de la media.

    Un punto exactamente igual a la media corta la racha.
    """
    lado = np.sign(valores.to_numpy() - media)
    marca = np.zeros(len(lado), dtype=bool)
    inicio = 0
    for i in range(1, len(lado) + 1):
        if i == len(lado) or lado[i] != lado[inicio] or lado[i] == 0:
            if lado[inicio] != 0 and i - inicio >= largo:
                marca[inicio:i] = True
            inicio = i
    return pd.Series(marca, index=valores.index)


def graficos_control(especificos: pd.DataFrame, cfg_control: dict) -> pd.DataFrame:
    """Tabla larga con valor, media, límites y marcas de cada consumo específico por planta."""
    n_base = cfg_control["meses_linea_base"]
    filas = []
    for planta, g in especificos.sort_values("mes").groupby("planta"):
        for col in INDICADORES_CONTROL:
            serie = g.set_index("mes")[col]
            lim = limites_control(
                serie.iloc[:n_base],
                cfg_control["sigmas"],
                cfg_control["excluir_atipicos_linea_base"],
                (cfg_control.get("meses_excluidos_linea_base") or {}).get(planta),
            )
            racha = marcar_rachas(serie, lim["media"], cfg_control["racha"])
            d = pd.DataFrame(
                {
                    "planta": planta,
                    "indicador": col,
                    "mes": serie.index,
                    "valor": serie.to_numpy(),
                    "media": lim["media"],
                    "sigma": lim["sigma"],
                    "lcs": lim["lcs"],
                    "lci": lim["lci"],
                    "en_linea_base": np.arange(len(serie)) < n_base,
                    "en_racha": racha.to_numpy(),
                }
            )
            d["fuera_control"] = (d["valor"] > d["lcs"]) | (d["valor"] < d["lci"])
            filas.append(d)
    return pd.concat(filas, ignore_index=True)


def alertas_control(control: pd.DataFrame, unidades: dict[str, str], largo: int) -> pd.DataFrame:
    """Convierte las marcas del gráfico de control en alertas.

    * Punto fuera de control por encima del LCS → severidad alta, plan correctivo.
    * Punto por debajo del LCI → severidad media, verificar medición o estandarizar la mejora.
    * Racha de ``largo`` puntos del mismo lado → severidad media, plan preventivo. Se emite una
      alerta por racha, en el mes en que se completa.
    """
    filas = []
    for (planta, ind), g in control.groupby(["planta", "indicador"], sort=False):
        nombre, unidad_fisica = INDICADORES_CONTROL[ind]
        etiqueta = f"{nombre} ({unidad_fisica}/{unidades[planta]})"
        g = g.sort_values("mes").reset_index(drop=True)
        for _, r in g[g["fuera_control"]].iterrows():
            alto = r["valor"] > r["lcs"]
            filas.append(
                {
                    "tipo": "Control estadístico",
                    "planta": planta,
                    "indicador": etiqueta,
                    "mes": r["mes"],
                    "valor": r["valor"],
                    "limite": r["lcs"] if alto else r["lci"],
                    "referencia": r["media"],
                    "desviacion_pct": r["valor"] / r["media"] - 1,
                    "severidad": "alta" if alto else "media",
                    "sentido": "desfavorable" if alto else "favorable",
                    "regla": "punto fuera de media ± 3σ",
                    "cuenta_principal": nombre,
                    "accion_sugerida": (
                        f"Plan correctivo: análisis de causa raíz del consumo de {nombre.lower()}"
                        " en el mes (equipo, turno, receta) y ajuste inmediato."
                        if alto
                        else "Verificar la medición; si la mejora es real, documentarla y "
                        "estandarizarla."
                    ),
                }
            )
        # Rachas: una alerta por racha, en el punto que completa el largo mínimo
        en_racha = g["en_racha"].to_numpy()
        i = 0
        while i < len(g):
            if not en_racha[i]:
                i += 1
                continue
            j = i
            while (
                j + 1 < len(g)
                and en_racha[j + 1]
                and (
                    np.sign(g.loc[j + 1, "valor"] - g.loc[j + 1, "media"])
                    == np.sign(g.loc[i, "valor"] - g.loc[i, "media"])
                )
            ):
                j += 1
            r = g.loc[i + largo - 1]
            arriba = r["valor"] > r["media"]
            filas.append(
                {
                    "tipo": "Control estadístico",
                    "planta": planta,
                    "indicador": etiqueta,
                    "mes": r["mes"],
                    "valor": r["valor"],
                    "limite": r["media"],
                    "referencia": r["media"],
                    "desviacion_pct": g.loc[i:j, "valor"].mean() / r["media"] - 1,
                    "severidad": "media",
                    "sentido": "desfavorable" if arriba else "favorable",
                    "regla": f"racha de {j - i + 1} puntos {'sobre' if arriba else 'bajo'} la "
                    f"media (desde {g.loc[i, 'mes']})",
                    "cuenta_principal": nombre,
                    "accion_sugerida": (
                        f"Plan preventivo: el consumo de {nombre.lower()} se desplazó de forma "
                        "sostenida; programar inspección y mantenimiento antes de que salga de "
                        "control."
                        if arriba
                        else "Confirmar la causa de la mejora sostenida y actualizar el estándar."
                    ),
                }
            )
            i = j + 1
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# 3. Tabla consolidada
# ---------------------------------------------------------------------------
def tabla_alertas(
    costos: pd.DataFrame,
    especificos: pd.DataFrame,
    plantas: pd.DataFrame,
    cfg_alertas: dict,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (alertas consolidadas, datos de los gráficos de control).

    ``costos`` debe traer la columna ``valor_ppto_flex`` (``kpis.con_presupuesto_flexible``).
    """
    control = graficos_control(especificos, cfg_alertas["control"])
    singular = {"unidades": "unidad"}
    unidades = {
        c: singular.get(u, u)
        for c, u in zip(plantas["codigo_planta"], plantas["unidad"], strict=True)
    }
    unidades["COMP"] = "u"
    tablas = [
        alertas_presupuestales(costos, cfg_alertas),
        alertas_control(control, unidades, cfg_alertas["control"]["racha"]),
    ]
    alertas = pd.concat([t for t in tablas if not t.empty], ignore_index=True)
    alertas["_orden"] = alertas["severidad"].map(ORDEN_SEVERIDAD)
    alertas = (
        alertas.sort_values(["mes", "_orden", "planta"], ascending=[False, True, True])
        .drop(columns="_orden")
        .reset_index(drop=True)
    )
    return alertas, control
