"""Generación de los datos sintéticos de Cerámicas Andinas S.A.S. (empresa ficticia).

La lógica es la de una planta real, en este orden:

1. **Estructura de costos.** El costo unitario base de cada planta (supuesto, a precios de
   dic-2024) se reparte por componentes con las participaciones de la EAM 2024 y luego entre
   cuentas contables y centros de costo.
2. **Estándares físicos.** De esa estructura salen el consumo estándar de gas (m³), energía
   (kWh) y materia prima (kg) por unidad buena.
3. **Producción.** Horas disponibles → disponibilidad → horas operativas → rendimiento →
   unidades totales → calidad → unidades buenas. El presupuesto usa los parámetros de OEE de
   ``config.yaml``; el real agrega sesgo, ruido y anomalías.
4. **Precios.** Los del presupuesto se indexan con IPC/IPP y con el precio esperado de la
   energía (datos reales del DANE y de XM); los reales siguen los índices observados.
5. **Costos.** Variables = consumo × precio. Fijos = base × índice. Todo se registra por mes,
   centro de costo y cuenta.

Uso: ``python -m src.generar_datos``. Escribe los CSV en ``data/``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.calibrar_eam import calibrar
from src.config import DATA, cargar_config, escribir_csv, meses
from src.datos_reales import cargar_procesados

# Plan de cuentas tipo PUC (clase 7, costos de producción). Códigos ilustrativos.
CUENTAS = pd.DataFrame(
    [
        ("710505", "Materias primas - arcillas y minerales", "Materia prima", "variable", "kg"),
        ("710510", "Esmaltes, fritas y tintas", "Materia prima", "variable", ""),
        ("710520", "Material de empaque", "Materia prima", "variable", ""),
        ("720505", "Mano de obra directa", "Mano de obra", "fijo", ""),
        ("730505", "Mano de obra indirecta", "Costos indirectos", "fijo", ""),
        ("733505", "Gas natural", "Costos indirectos", "variable", "m³"),
        ("733510", "Energía eléctrica", "Costos indirectos", "variable", "kWh"),
        ("734505", "Mantenimiento y reparaciones", "Costos indirectos", "fijo", ""),
        ("736005", "Depreciación maquinaria y equipo", "Costos indirectos", "fijo", ""),
    ],
    columns=["codigo_cuenta", "cuenta", "grupo", "comportamiento", "unidad_fisica"],
)

CENTROS = pd.DataFrame(
    [
        ("CC-110", "Molienda y atomizado", "REV", "Gerencia de Producción", "productivo"),
        ("CC-120", "Prensado y secado", "REV", "Gerencia de Producción", "productivo"),
        ("CC-130", "Esmaltado y decoración", "REV", "Gerencia de Producción", "productivo"),
        ("CC-140", "Horno y clasificación", "REV", "Gerencia de Producción", "productivo"),
        ("CC-210", "Molienda y atomizado", "POR", "Gerencia de Producción", "productivo"),
        ("CC-220", "Prensado y decoración digital", "POR", "Gerencia de Producción", "productivo"),
        ("CC-230", "Horno de rodillos", "POR", "Gerencia de Producción", "productivo"),
        ("CC-240", "Rectificado y empaque", "POR", "Gerencia de Producción", "productivo"),
        ("CC-310", "Preparación de pastas y colado", "SAN", "Gerencia de Producción", "productivo"),
        ("CC-320", "Esmaltado", "SAN", "Gerencia de Producción", "productivo"),
        ("CC-330", "Horno y empaque", "SAN", "Gerencia de Producción", "productivo"),
        ("CC-910", "Mantenimiento", "COMP", "Gerencia Técnica", "apoyo"),
        ("CC-920", "Calidad y laboratorio", "COMP", "Gerencia de Calidad", "apoyo"),
    ],
    columns=["codigo_cc", "centro_costo", "planta", "gerencia", "tipo"],
)

CUENTA_GAS, CUENTA_ENERGIA, CUENTA_MP = "733505", "733510", "710505"
CUENTA_EMPAQUE, CUENTA_MANTENIMIENTO = "710520", "734505"
CUENTAS_PERSONAL = ("720505", "730505")


@dataclass
class Contexto:
    """Datos de entrada que comparten todos los pasos de la generación."""

    cfg: dict
    rng: np.random.Generator
    meses: pd.PeriodIndex
    energia: pd.DataFrame
    indices: pd.DataFrame
    participaciones: pd.Series


# ---------------------------------------------------------------------------
# 1. Estructura de costos y estándares
# ---------------------------------------------------------------------------
def estructura_planta(cfg: dict, participaciones: pd.Series, planta: str) -> pd.Series:
    """Costo por unidad buena de cada cuenta, a precios base (dic-2024), para una planta.

    ``costo_cuenta = costo_unitario_base × participación_componente × reparto_cuenta``, donde la
    participación de la EAM se ajusta con los multiplicadores de la planta y se renormaliza.
    """
    p = cfg["plantas"][planta]
    part = participaciones.copy()
    for comp, mult in (p.get("ajuste_participacion") or {}).items():
        part[comp] *= mult
    part = part / part.sum()
    filas = {}
    for comp, reparto in cfg["reparto_cuentas"].items():
        for cuenta, peso in reparto.items():
            filas[str(cuenta)] = p["costo_unitario_base"] * part[comp] * peso
    return pd.Series(filas)


def estandares(cfg: dict, estructura: pd.Series, planta: str, precio_kwh_base: float) -> dict:
    """Consumos estándar por unidad buena y precios base de los insumos con dato físico."""
    p = cfg["plantas"][planta]
    kg = p["kg_mp_por_unidad"]
    precio_gas = cfg["gas"]["precio_base_cop_m3"]
    return {
        "kg_mp": kg,
        "precio_kg_mp": estructura[CUENTA_MP] / kg,
        "gas_m3": estructura[CUENTA_GAS] / precio_gas,
        "precio_gas": precio_gas,
        "kwh": estructura[CUENTA_ENERGIA] / precio_kwh_base,
    }


# ---------------------------------------------------------------------------
# 2. Producción
# ---------------------------------------------------------------------------
def _jornada(cfg: dict, mes: pd.Period) -> float:
    horas = cfg["jornada_semanal"][0]["horas"]
    for tramo in cfg["jornada_semanal"]:
        if mes >= pd.Period(tramo["desde"], "M"):
            horas = tramo["horas"]
    return horas


def _anomalias(cfg: dict, tipo: str) -> list[dict]:
    return [a for a in cfg["anomalias"] if a["tipo"] == tipo]


def generar_produccion(ctx: Contexto, personal_base: dict[str, float]) -> pd.DataFrame:
    """Producción presupuestada y real, horas y personal por planta y mes."""
    cfg, rng = ctx.cfg, ctx.rng
    ruido, sesgo = cfg["ruido"], cfg["sesgo_real"]
    paros = {(a["planta"], a["mes"]): a for a in _anomalias(cfg, "paro_planta")}
    filas = []
    for planta, p in cfg["plantas"].items():
        dotacion = personal_base[planta] / cfg["costo_mensual_trabajador_base"]
        for mes in ctx.meses:
            horas_cal = mes.days_in_month * 24
            horas_disp = horas_cal * (1 - cfg["paradas_planificadas"][mes.month])
            vel = p["velocidad_ideal_h"]
            # Presupuesto
            op_ppto = horas_disp * p["disponibilidad_ppto"]
            total_ppto = vel * op_ppto * p["rendimiento_ppto"]
            buenas_ppto = total_ppto * p["calidad_ppto"]
            # Real
            disp = p["disponibilidad_ppto"] + sesgo["disponibilidad"] + rng.normal(0, ruido["oee"])
            rend = p["rendimiento_ppto"] + sesgo["rendimiento"] + rng.normal(0, ruido["oee"])
            cal = p["calidad_ppto"] + sesgo["calidad"] + rng.normal(0, ruido["calidad"])
            paro = paros.get((planta, str(mes)))
            if paro:
                disp = paro["disponibilidad"]
            disp, rend, cal = (float(np.clip(x, 0.0, 0.995)) for x in (disp, rend, cal))
            op = horas_disp * disp
            total = vel * op * rend
            buenas = total * cal
            # Personal: dotación con rotación leve; jornada legal vigente (Ley 2101 de 2021)
            semanas = mes.days_in_month / 7
            hh_ppto = dotacion * _jornada(cfg, mes) * semanas * (1 - cfg["ausentismo"])
            dot_real = dotacion * (1 + rng.normal(0, 0.008))
            ausent = cfg["ausentismo"] + rng.normal(0, 0.006)
            hh = dot_real * _jornada(cfg, mes) * semanas * (1 - ausent)
            capac = dot_real * max(0.0, rng.normal(cfg["capacitacion_horas"][planta], 0.6))
            filas.append(
                {
                    "mes": str(mes),
                    "planta": planta,
                    "produccion_ppto": round(buenas_ppto),
                    "unidades_totales_ppto": round(total_ppto),
                    "horas_operativas_ppto": round(op_ppto, 1),
                    "horas_hombre_ppto": round(hh_ppto),
                    "unidades_buenas": round(buenas),
                    "unidades_defectuosas": round(total) - round(buenas),
                    "horas_disponibles": round(horas_disp, 1),
                    "horas_operativas": round(op, 1),
                    "horas_hombre": round(hh),
                    "trabajadores": round(dot_real),
                    "horas_capacitacion": round(capac),
                }
            )
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# 3. Consumos físicos
# ---------------------------------------------------------------------------
def generar_consumos(ctx: Contexto, produccion: pd.DataFrame, std: dict[str, dict]) -> pd.DataFrame:
    """Consumos reales y estándar de gas, energía y materia prima por planta y mes.

    El estándar es ``consumo_unitario × unidades buenas presupuestadas``. El real escala con las
    unidades totales (las defectuosas también consumen) y una parte no depende del volumen.
    """
    cfg, rng = ctx.cfg, ctx.rng
    fija = cfg["fraccion_fija_consumo"]
    sobre_gas = {(a["planta"], a["mes"]): a for a in _anomalias(cfg, "sobreconsumo_gas")}
    derivas = _anomalias(cfg, "deriva_energia")
    filas = []
    for _, r in produccion.iterrows():
        planta, mes = r["planta"], pd.Period(r["mes"], "M")
        s, cal_ppto = std[planta], cfg["plantas"][planta]["calidad_ppto"]
        total = r["unidades_buenas"] + r["unidades_defectuosas"]
        total_ppto = r["unidades_totales_ppto"]

        def consumo(
            unitario: float, frac_fija: float, cal=cal_ppto, q=total, q_ppto=total_ppto
        ) -> float:
            por_total = unitario * cal  # consumo por unidad procesada (buena o no)
            base = por_total * ((1 - frac_fija) * q + frac_fija * q_ppto)
            return base * (1 + rng.normal(0, cfg["ruido"]["consumo"]))

        gas = consumo(s["gas_m3"], fija["gas"])
        extra_gas = 0.0
        anom = sobre_gas.get((planta, r["mes"]))
        if anom:
            peso_horno = cfg["reparto_centros"][planta][CUENTA_GAS][anom["centro"]]
            extra_gas = gas * peso_horno * anom["magnitud"]
        kwh = consumo(s["kwh"], fija["energia"])
        for d in derivas:
            if d["planta"] == planta and mes >= pd.Period(d["desde"], "M"):
                kwh *= 1 + d["magnitud"]
        kg = consumo(s["kg_mp"], 0.0)
        filas.append(
            {
                "mes": r["mes"],
                "planta": planta,
                "gas_m3": round(gas + extra_gas),
                "gas_m3_extra_horno": round(extra_gas),
                "kwh": round(kwh),
                "kg_mp": round(kg),
                "gas_m3_estandar": round(s["gas_m3"] * r["produccion_ppto"]),
                "kwh_estandar": round(s["kwh"] * r["produccion_ppto"]),
                "kg_mp_estandar": round(s["kg_mp"] * r["produccion_ppto"]),
            }
        )
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# 4. Presupuesto y real por centro de costo y cuenta
# ---------------------------------------------------------------------------
def _factores(ctx: Contexto) -> pd.DataFrame:
    f = ctx.indices.set_index("mes").join(ctx.energia.set_index("mes"))
    return f


def _repartir(
    cfg: dict, planta: str, cuenta: str, monto: float, mes: str, tipo: str, filas: list
) -> None:
    for cc, peso in cfg["reparto_centros"][planta][cuenta].items():
        filas.append({"mes": mes, "codigo_cc": cc, "codigo_cuenta": cuenta, tipo: monto * peso})


def generar_costos(
    ctx: Contexto,
    produccion: pd.DataFrame,
    consumos: pd.DataFrame,
    estructuras: dict[str, pd.Series],
    std: dict[str, dict],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Presupuesto y real mensual por centro de costo y cuenta, en COP."""
    cfg, rng = ctx.cfg, ctx.rng
    ruido = cfg["ruido"]
    fac = _factores(ctx)
    variables = set(CUENTAS.loc[CUENTAS["comportamiento"] == "variable", "codigo_cuenta"])
    paros = {(a["planta"], a["mes"]): a for a in _anomalias(cfg, "paro_planta")}
    choque_desde = pd.Period(cfg["gas"]["choque_desde"], "M")
    ppto_filas: list[dict] = []
    real_filas: list[dict] = []
    prod = produccion.set_index(["planta", "mes"])
    cons = consumos.set_index(["planta", "mes"])

    for planta, estructura in estructuras.items():
        s = std[planta]
        p = cfg["plantas"][planta]
        normal = prod.loc[planta]["produccion_ppto"].iloc[:12].mean()  # volumen normal 2025
        paradas = cfg["paradas_planificadas"]
        peso_mant = {m: 1 + 3 * (paradas[m] - np.mean(list(paradas.values()))) for m in paradas}
        for mes in ctx.meses:
            m = str(mes)
            f = fac.loc[m]
            r, c = prod.loc[(planta, m)], cons.loc[(planta, m)]
            buenas_ppto, buenas = r["produccion_ppto"], r["unidades_buenas"]
            total = buenas + r["unidades_defectuosas"]
            ppto_precio = {
                "ipp": f["factor_ppto_ipp"],
                "ipc": f["factor_ppto_ipc"],
                "sal": f["factor_ppto_salario"],
            }
            real_precio = {
                "ipp": f["factor_real_ipp"],
                "ipc": f["factor_real_ipc"],
                "sal": f["factor_real_salario"],
            }

            def ruido_precio() -> float:
                return 1 + rng.normal(0, ruido["precio"])

            for cuenta, unitario in estructura.items():
                # --- Presupuesto ---
                if cuenta in variables:
                    if cuenta == CUENTA_ENERGIA:
                        cvu = s["kwh"] * f["precio_kwh_ppto"]
                    else:
                        cvu = unitario * ppto_precio["ipp"]
                    ppto = cvu * buenas_ppto
                else:
                    indice = "sal" if cuenta in CUENTAS_PERSONAL else "ipp"
                    if cuenta == "736005":
                        indice = None
                    factor = ppto_precio[indice] if indice else 1.0
                    ppto = unitario * normal * factor
                    if cuenta == CUENTA_MANTENIMIENTO:
                        ppto *= peso_mant[mes.month]
                _repartir(cfg, planta, cuenta, ppto, m, "valor_ppto", ppto_filas)

                # --- Real ---
                if cuenta == CUENTA_GAS:
                    precio = s["precio_gas"] * real_precio["ipp"] * ruido_precio()
                    if mes >= choque_desde:
                        precio *= 1 + cfg["gas"]["choque_pct"]
                    base = (c["gas_m3"] - c["gas_m3_extra_horno"]) * precio
                    _repartir(cfg, planta, cuenta, base, m, "valor_real", real_filas)
                    if c["gas_m3_extra_horno"]:
                        anom = next(
                            a
                            for a in _anomalias(cfg, "sobreconsumo_gas")
                            if a["planta"] == planta and a["mes"] == m
                        )
                        real_filas.append(
                            {
                                "mes": m,
                                "codigo_cc": anom["centro"],
                                "codigo_cuenta": cuenta,
                                "valor_real": c["gas_m3_extra_horno"] * precio,
                            }
                        )
                    continue
                if cuenta == CUENTA_ENERGIA:
                    real = c["kwh"] * f["precio_kwh_real"]
                elif cuenta == CUENTA_MP:
                    real = c["kg_mp"] * s["precio_kg_mp"] * real_precio["ipp"] * ruido_precio()
                elif cuenta in variables:
                    # Esmaltes y empaque: sin dato físico; el consumo sigue al volumen
                    volumen = buenas if cuenta == CUENTA_EMPAQUE else total * p["calidad_ppto"]
                    eficiencia = 1 + rng.normal(0, ruido["consumo"])
                    real = unitario * volumen * eficiencia * real_precio["ipp"] * ruido_precio()
                elif cuenta == "736005":
                    real = unitario * normal
                else:
                    indice = "sal" if cuenta in CUENTAS_PERSONAL else "ipp"
                    real = unitario * normal * real_precio[indice]
                    sd = ruido["gasto_fijo"] * (2 if cuenta == CUENTA_MANTENIMIENTO else 1)
                    real *= 1 + rng.normal(0, sd)
                    if cuenta == CUENTA_MANTENIMIENTO:
                        real *= peso_mant[mes.month]
                        paro = paros.get((planta, m))
                        if paro:
                            real *= 1 + paro["sobrecosto_mantenimiento"]
                _repartir(cfg, planta, cuenta, real, m, "valor_real", real_filas)

    def consolidar(filas: list[dict], col: str) -> pd.DataFrame:
        df = (
            pd.DataFrame(filas)
            .groupby(["mes", "codigo_cc", "codigo_cuenta"], as_index=False)[col]
            .sum()
        )
        df[col] = df[col].round(0)
        return df.sort_values(["mes", "codigo_cc", "codigo_cuenta"]).reset_index(drop=True)

    return consolidar(ppto_filas, "valor_ppto"), consolidar(real_filas, "valor_real")


# ---------------------------------------------------------------------------
# 5. Inventario
# ---------------------------------------------------------------------------
NOMBRES_INVENTARIO = {
    "MP": [
        ("Arcilla roja", "t", 180_000),
        ("Caolín lavado", "t", 620_000),
        ("Feldespato sódico", "t", 540_000),
        ("Arena sílice", "t", 150_000),
        ("Frita transparente", "kg", 4_800),
        ("Esmalte blanco mate", "kg", 6_200),
        ("Tinta digital", "kg", 38_000),
        ("Caja corrugada", "un", 2_300),
        ("Estiba de madera", "un", 42_000),
        ("Defloculante", "kg", 7_500),
    ],
    "PP": [
        ("Bizcocho en proceso", "m²", 9_000),
        ("Pasta atomizada", "t", 210_000),
        ("Pieza sanitaria en verde", "un", 48_000),
        ("Barbotina", "t", 260_000),
    ],
    "PT": [
        ("Piso Andino", "m²", 24_000),
        ("Pared Cordillera", "m²", 21_000),
        ("Porcelanato Nevado", "m²", 41_000),
        ("Porcelanato Páramo", "m²", 46_000),
        ("Sanitario Línea Chingaza", "un", 158_000),
        ("Lavamanos Línea Sumapaz", "un", 96_000),
    ],
    "REP": [
        ("Rodillo cerámico de horno", "un", 380_000),
        ("Rodamiento", "un", 260_000),
        ("Motor eléctrico", "un", 14_500_000),
        ("Tarjeta de control PLC", "un", 6_800_000),
        ("Quemador de gas", "un", 3_900_000),
        ("Molde de yeso", "un", 520_000),
        ("Banda transportadora", "m", 410_000),
        ("Punzón de prensa", "un", 2_900_000),
    ],
}
FORMATOS = ["30x45", "45x45", "60x60", "60x120", "blanco", "bone", "gris", "beige"]
# Mezcla de antigüedad (días desde la última salida) por categoría: (media log, sd log)
EDAD = {"MP": (3.6, 1.0), "PP": (2.6, 0.9), "PT": (4.1, 1.15), "REP": (5.0, 1.1)}


def generar_inventario(ctx: Contexto) -> pd.DataFrame:
    """Saldo de inventario al corte con fecha de última salida y salidas de 12 meses."""
    cfg, rng = ctx.cfg, ctx.rng
    corte = pd.Timestamp(cfg["inventario"]["fecha_corte"])
    plantas = list(cfg["plantas"])
    filas = []
    for cat, n in cfg["inventario"]["referencias"].items():
        catalogo = NOMBRES_INVENTARIO[cat]
        for i in range(n):
            nombre, unidad, costo = catalogo[i % len(catalogo)]
            sufijo = FORMATOS[(i // len(catalogo)) % len(FORMATOS)]
            mu, sd = EDAD[cat]
            dias = int(min(np.exp(rng.normal(mu, sd)), 1400))
            costo_u = costo * float(np.exp(rng.normal(0, 0.15)))
            # Cantidad tal que el valor por referencia sea del orden de decenas de millones
            valor_obj = {"MP": 9e7, "PP": 6e7, "PT": 1.1e8, "REP": 3.5e7}[cat]
            cantidad = max(1, round(valor_obj * float(np.exp(rng.normal(0, 0.8))) / costo_u))
            # Salidas de los últimos 12 meses: coherentes con la antigüedad
            if dias > 365:
                salidas = 0
            else:
                ciclos = {"MP": 8.0, "PP": 14.0, "PT": 5.0, "REP": 1.2}[cat]
                salidas = round(
                    cantidad * ciclos * float(np.exp(rng.normal(0, 0.4))) * (1 - dias / 400)
                )
            filas.append(
                {
                    "referencia": f"{cat}-{i + 1:04d}",
                    "descripcion": f"{nombre} {sufijo}",
                    "categoria": cat,
                    "planta": plantas[i % len(plantas)],
                    "unidad": unidad,
                    "cantidad": cantidad,
                    "costo_unitario": round(costo_u, 2),
                    "fecha_ultima_salida": (corte - pd.Timedelta(days=dias)).strftime("%Y-%m-%d"),
                    "salidas_12m_cantidad": max(0, salidas),
                }
            )
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------
def generar(cfg: dict | None = None, escribir: bool = True) -> dict[str, pd.DataFrame]:
    """Genera todas las tablas sintéticas y las escribe en data/ si ``escribir``."""
    cfg = cfg or cargar_config()
    energia, indices = cargar_procesados()
    part, _ = calibrar(cfg, escribir=escribir)
    ctx = Contexto(cfg, np.random.default_rng(cfg["semilla"]), meses(cfg), energia, indices, part)

    precio_kwh_base = float(
        energia.loc[energia["mes"] == cfg["periodo"]["inicio"], "precio_kwh_ppto"].iloc[0]
    )
    estructuras = {pl: estructura_planta(cfg, part, pl) for pl in cfg["plantas"]}
    std = {pl: estandares(cfg, estructuras[pl], pl, precio_kwh_base) for pl in cfg["plantas"]}

    # Costo de personal mensual base de cada planta → dotación
    personal_base = {}
    for pl, est in estructuras.items():
        p = cfg["plantas"][pl]
        horas_disp = 30.4 * 24 * (1 - np.mean(list(cfg["paradas_planificadas"].values())))
        normal = (
            horas_disp
            * p["disponibilidad_ppto"]
            * p["velocidad_ideal_h"]
            * p["rendimiento_ppto"]
            * p["calidad_ppto"]
        )
        personal_base[pl] = sum(est[c] for c in CUENTAS_PERSONAL) * normal

    produccion = generar_produccion(ctx, personal_base)
    consumos = generar_consumos(ctx, produccion, std)
    presupuesto, real = generar_costos(ctx, produccion, consumos, estructuras, std)
    inventario = generar_inventario(ctx)

    plantas = pd.DataFrame(
        [
            {
                "codigo_planta": k,
                "planta": v["nombre"],
                "unidad": v["unidad"],
                "velocidad_ideal_h": v["velocidad_ideal_h"],
                "costo_unitario_base": v["costo_unitario_base"],
            }
            for k, v in cfg["plantas"].items()
        ]
    )
    estandar = pd.DataFrame(
        [{"planta": pl, **{k: round(v, 6) for k, v in s.items()}} for pl, s in std.items()]
    )
    tablas = {
        "plantas": plantas,
        "centros_costo": CENTROS,
        "cuentas": CUENTAS,
        "presupuesto": presupuesto,
        "real": real,
        "produccion": produccion,
        "consumos": consumos,
        "inventario": inventario,
        "estandares": estandar,
    }
    if escribir:
        for nombre, df in tablas.items():
            escribir_csv(df, DATA / f"{nombre}.csv")
    return tablas


if __name__ == "__main__":
    t = generar()
    for k, v in t.items():
        print(f"{k:14s} {v.shape}")
