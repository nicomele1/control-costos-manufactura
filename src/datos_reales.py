"""Descarga y preparación de los datos públicos reales que alimentan el modelo.

Fuentes (detalle, fechas y licencias en data/FUENTES.md):

* XM: precio de bolsa nacional ponderado diario (métrica ``PPPrecBolsNaci``) con ``pydataxm``.
* DANE: IPC total (serie de empalme) e IPP de producción nacional (anexo histórico).
* DANE: anexos de la Encuesta Anual Manufacturera 2024 (los usa ``calibrar_eam.py``).

Cada descarga guarda el archivo crudo en ``data/raw/`` y un CSV limpio que también se versiona.
Si la descarga falla (sin internet, cambio de URL, servidor caído), se usa ese CSV de respaldo y
se informa por consola, de modo que ``python main.py`` siempre corre de punta a punta.
"""

from __future__ import annotations

import datetime as dt
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.config import PROCESSED, RAW, cargar_config, escribir_csv

URL_DANE = "https://www.dane.gov.co/files/operaciones"
AGENTE = "Mozilla/5.0 (X11; Linux x86_64) control-costos-manufactura"
MESES_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
ABREV = {v: k[:3] for k, v in MESES_ES.items()}

# CSV limpios (versionados) que sirven de respaldo
CSV_BOLSA = RAW / "xm_precio_bolsa_diario.csv"
CSV_IPC = RAW / "dane_ipc_indices.csv"
CSV_IPP = RAW / "dane_ipp_historico.csv"


@dataclass
class EstadoFuentes:
    """Registro de qué fuente se descargó y cuál se tomó del respaldo."""

    detalle: dict[str, str] = field(default_factory=dict)

    def anotar(self, fuente: str, estado: str) -> None:
        self.detalle[fuente] = estado
        print(f"  [{fuente}] {estado}")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


def _mes_es(texto: object) -> int | None:
    """Convierte 'Noviembre (pr*)' o 'Septiembre' en el número de mes."""
    if texto is None:
        return None
    palabra = _sin_tildes(str(texto)).strip().lower().split(" ")[0]
    return MESES_ES.get(palabra)


def descargar_archivo(url: str, destino: Path, timeout: int = 60) -> Path:
    """Descarga ``url`` a ``destino``; lanza una excepción si la respuesta no es válida."""
    resp = requests.get(url, headers={"User-Agent": AGENTE}, timeout=timeout)
    resp.raise_for_status()
    if len(resp.content) < 1000 or resp.content[:2] != b"PK":
        raise ValueError(f"{url} no devolvió un archivo de Excel válido")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(resp.content)
    return destino


def _meses_recientes(fin: pd.Period, n: int = 4) -> list[pd.Period]:
    """Últimos ``n`` meses hasta ``fin`` (el anexo más reciente puede no existir aún)."""
    return [fin + 1 - i for i in range(n + 1)]


# ---------------------------------------------------------------------------
# XM: precio de bolsa
# ---------------------------------------------------------------------------
def descargar_precio_bolsa(inicio: str, fin: str) -> pd.DataFrame:
    """Descarga el precio de bolsa nacional ponderado diario (COP/kWh) desde la API de XM."""
    from pydataxm.pydataxm import ReadDB  # import diferido: solo hace falta al descargar

    api = ReadDB()
    df = api.request_data(
        "PPPrecBolsNaci", "Sistema", dt.date.fromisoformat(inicio), dt.date.fromisoformat(fin)
    )
    if df is None or df.empty:
        raise ValueError("La API de XM no devolvió datos")
    salida = pd.DataFrame(
        {
            "fecha": pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d"),
            "precio_bolsa_cop_kwh": pd.to_numeric(df["Value"]),
        }
    )
    return salida.sort_values("fecha").drop_duplicates("fecha").reset_index(drop=True)


def precio_energia_mensual(diario: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Precio mensual de la energía para las plantas, real y presupuestado.

    * Precio real del kWh = promedio mensual del precio de bolsa diario + margen fijo.
    * Precio presupuestado del año Y = promedio de bolsa de enero al mes de corte del año Y-1
      + el mismo margen: es lo que se esperaba a inicio de año, así la variación de precio de
      la energía sale de datos observados.
    """
    dr = cfg["datos_reales"]
    margen = dr["margen_comercializacion_cop_kwh"]
    d = diario.copy()
    d["mes"] = pd.to_datetime(d["fecha"]).dt.to_period("M")
    mensual = (
        d.groupby("mes")
        .agg(precio_bolsa_cop_kwh=("precio_bolsa_cop_kwh", "mean"), dias=("fecha", "count"))
        .reset_index()
    )
    mensual["anio"] = mensual["mes"].dt.year
    corte = dr["mes_corte_expectativa_energia"]
    esperado = {}
    for anio in mensual["anio"].unique():
        previo = mensual[(mensual["anio"] == anio - 1) & (mensual["mes"].dt.month <= corte)]
        if len(previo) == corte:
            esperado[anio] = previo["precio_bolsa_cop_kwh"].mean()
    mensual["precio_bolsa_esperado"] = mensual["anio"].map(esperado)
    mensual["margen_cop_kwh"] = margen
    mensual["precio_kwh_real"] = mensual["precio_bolsa_cop_kwh"] + margen
    mensual["precio_kwh_ppto"] = mensual["precio_bolsa_esperado"] + margen
    mensual = mensual.dropna(subset=["precio_kwh_ppto"]).copy()
    mensual["mes"] = mensual["mes"].astype(str)
    return mensual.drop(columns="anio")


# ---------------------------------------------------------------------------
# DANE: IPC e IPP
# ---------------------------------------------------------------------------
def leer_ipc_xlsx(ruta: Path) -> pd.DataFrame:
    """Lee el anexo 'Índices - serie de empalme' del IPC (meses en filas, años en columnas)."""
    crudo = pd.read_excel(ruta, header=None)
    fila_enc = crudo.index[crudo.iloc[:, 0].astype(str).str.strip().eq("Mes")][0]
    anios = crudo.iloc[fila_enc, 1:]
    filas = []
    for _, fila in crudo.iloc[fila_enc + 1 :].iterrows():
        mes = _mes_es(fila.iloc[0])
        if mes is None:
            continue
        for col, anio in anios.items():
            valor = fila[col]
            if pd.notna(anio) and pd.notna(valor):
                filas.append({"mes": f"{int(anio)}-{mes:02d}", "ipc": float(valor)})
    return pd.DataFrame(filas).sort_values("mes").reset_index(drop=True)


def leer_ipp_xlsx(ruta: Path) -> pd.DataFrame:
    """Lee el anexo histórico del IPP (base dic-2014 = 100).

    Se conservan las columnas de producción nacional: total, agricultura, minería e industria.
    """
    crudo = pd.read_excel(ruta, header=None)
    filas = []
    anio = None
    for _, fila in crudo.iterrows():
        celda_anio = str(fila.iloc[0]).strip()
        if celda_anio.isdigit() and len(celda_anio) == 4:
            anio = int(celda_anio)
        mes = _mes_es(fila.iloc[1])
        if anio is None or mes is None or pd.isna(fila.iloc[2]):
            continue
        filas.append(
            {
                "mes": f"{anio}-{mes:02d}",
                "ipp_produccion_nacional": float(fila.iloc[2]),
                "ipp_agricultura": float(fila.iloc[3]),
                "ipp_mineria": float(fila.iloc[4]),
                "ipp_industria": float(fila.iloc[5]),
            }
        )
    return pd.DataFrame(filas).sort_values("mes").reset_index(drop=True)


def descargar_ipc(fin: pd.Period, timeout: int) -> pd.DataFrame:
    """Busca el anexo de índices del IPC más reciente y lo convierte en tabla."""
    ultimo_error: Exception | None = None
    for p in _meses_recientes(fin):
        etiqueta = f"{ABREV[p.month]}{p.year}"
        url = f"{URL_DANE}/IPC/{etiqueta}/anex-IPC-Indices-{etiqueta}.xlsx"
        try:
            ruta = descargar_archivo(url, RAW / f"anex-IPC-Indices-{etiqueta}.xlsx", timeout)
            return leer_ipc_xlsx(ruta)
        except Exception as e:  # noqa: BLE001 - se prueba con el mes anterior
            ultimo_error = e
    raise RuntimeError(f"No se pudo descargar el IPC: {ultimo_error}")


def descargar_ipp(fin: pd.Period, timeout: int) -> pd.DataFrame:
    """Busca el anexo histórico del IPP más reciente y lo convierte en tabla."""
    ultimo_error: Exception | None = None
    for p in _meses_recientes(fin):
        etiqueta = f"{ABREV[p.month]}{p.year}"
        url = f"{URL_DANE}/IPP/anex-IPP-historicos-{etiqueta}.xlsx"
        try:
            ruta = descargar_archivo(url, RAW / f"anex-IPP-historicos-{etiqueta}.xlsx", timeout)
            return leer_ipp_xlsx(ruta)
        except Exception as e:  # noqa: BLE001
            ultimo_error = e
    raise RuntimeError(f"No se pudo descargar el IPP: {ultimo_error}")


def descargar_anexos_eam(timeout: int) -> list[Path]:
    """Descarga los anexos públicos de la EAM 2024 (cuadros por clase industrial)."""
    rutas = []
    for nombre in ("anex-EAM-2024.xlsx", "anex-EAM-desagregacion-2024.xlsx"):
        rutas.append(descargar_archivo(f"{URL_DANE}/EAM/{nombre}", RAW / nombre, timeout))
    return rutas


def _var12(serie: pd.Series, mes: pd.Period) -> float:
    return serie[mes] / serie[mes - 12] - 1


def indices_precios(ipc: pd.DataFrame, ipp: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Factores de precio real y presupuestado por mes, con base dic-2024 = 1.

    * Real: ``factor_real(t) = I(t) / I(base)``.
    * Presupuesto del año Y: se toma el último índice conocido al preparar el presupuesto
      (septiembre de Y-1) y se proyecta 9 meses con la variación anual de ese mes:
      ``factor_ppto(Y) = I(sep Y-1) / I(base) × (1 + v12(sep Y-1)) ^ (9/12)``.
    * Salarios: el aumento real de enero del año Y es la variación del IPC a diciembre de Y-1;
      el presupuesto usa la variación a septiembre de Y-1 sobre el salario vigente.
    """
    dr = cfg["datos_reales"]
    base = pd.Period(dr["base_precios"], "M")
    mes_ref = dr["mes_indice_presupuesto"]
    expo = dr["meses_proyeccion_presupuesto"] / 12
    serie_ipc = ipc.assign(mes=pd.PeriodIndex(ipc["mes"], freq="M")).set_index("mes")["ipc"]
    serie_ipp = ipp.assign(mes=pd.PeriodIndex(ipp["mes"], freq="M")).set_index("mes")[
        "ipp_industria"
    ]
    meses = pd.period_range(cfg["periodo"]["inicio"], cfg["periodo"]["fin"], freq="M")

    salario_real: dict[int, float] = {}
    salario_ppto: dict[int, float] = {}
    nivel = 1.0
    for anio in sorted({m.year for m in meses}):
        dic_prev = pd.Period(f"{anio - 1}-12", "M")
        ref_prev = pd.Period(f"{anio - 1}-{mes_ref:02d}", "M")
        salario_ppto[anio] = nivel * (1 + _var12(serie_ipc, ref_prev))
        nivel = nivel * (1 + _var12(serie_ipc, dic_prev))
        salario_real[anio] = nivel

    filas = []
    for m in meses:
        ref = pd.Period(f"{m.year - 1}-{mes_ref:02d}", "M")
        fila = {"mes": str(m), "ipc": serie_ipc[m], "ipp_industria": serie_ipp[m]}
        for nombre, serie in (("ipc", serie_ipc), ("ipp", serie_ipp)):
            fila[f"factor_real_{nombre}"] = serie[m] / serie[base]
            fila[f"factor_ppto_{nombre}"] = (serie[ref] / serie[base]) * (
                1 + _var12(serie, ref)
            ) ** expo
        fila["factor_real_salario"] = salario_real[m.year]
        fila["factor_ppto_salario"] = salario_ppto[m.year]
        filas.append(fila)
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------
def _con_respaldo(
    nombre: str, descargar, respaldo: Path, estado: EstadoFuentes, usar_red: bool
) -> pd.DataFrame:
    """Intenta descargar; si falla, lee el CSV de respaldo de data/raw/."""
    if usar_red:
        try:
            df = descargar()
            escribir_csv(df, respaldo)
            estado.anotar(nombre, f"descargado ({len(df)} filas)")
            return df
        except Exception as e:  # noqa: BLE001 - cualquier fallo cae al respaldo
            estado.anotar(nombre, f"descarga fallida ({type(e).__name__}); se usa el respaldo")
    if not respaldo.exists():
        raise FileNotFoundError(
            f"No hay respaldo para {nombre} en {respaldo}. Ver instrucciones en el README."
        )
    if not usar_red:
        estado.anotar(nombre, "modo sin conexión; se usa el respaldo")
    return pd.read_csv(respaldo, dtype={"mes": str, "fecha": str})


def actualizar(usar_red: bool = True, cfg: dict | None = None) -> EstadoFuentes:
    """Descarga (o recupera del respaldo) las fuentes reales y escribe data/processed/."""
    cfg = cfg or cargar_config()
    dr = cfg["datos_reales"]
    timeout = dr["timeout_segundos"]
    fin = pd.Period(cfg["periodo"]["fin"], "M")
    estado = EstadoFuentes()
    print("Datos reales:")

    bolsa = _con_respaldo(
        "XM precio de bolsa",
        lambda: descargar_precio_bolsa(dr["xm_inicio"], dr["xm_fin"]),
        CSV_BOLSA,
        estado,
        usar_red,
    )
    ipc = _con_respaldo("DANE IPC", lambda: descargar_ipc(fin, timeout), CSV_IPC, estado, usar_red)
    ipp = _con_respaldo("DANE IPP", lambda: descargar_ipp(fin, timeout), CSV_IPP, estado, usar_red)

    if usar_red:
        try:
            descargar_anexos_eam(timeout)
            estado.anotar("DANE EAM 2024 (anexos)", "descargado")
        except Exception as e:  # noqa: BLE001
            estado.anotar("DANE EAM 2024 (anexos)", f"descarga fallida ({type(e).__name__})")

    energia = precio_energia_mensual(bolsa, cfg)
    escribir_csv(energia, PROCESSED / "precio_energia_mensual.csv")
    indices = indices_precios(ipc, ipp, cfg)
    escribir_csv(indices, PROCESSED / "indices_precios.csv")
    return estado


def cargar_procesados() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (precio de energía mensual, índices de precios) desde data/processed/."""
    energia = pd.read_csv(PROCESSED / "precio_energia_mensual.csv", dtype={"mes": str})
    indices = pd.read_csv(PROCESSED / "indices_precios.csv", dtype={"mes": str})
    return energia, indices


def resumen_variaciones(indices: pd.DataFrame) -> pd.DataFrame:
    """Variación anual promedio real y presupuestada de cada índice (para el README)."""
    d = indices.assign(anio=indices["mes"].str[:4])
    filas = []
    for anio, g in d.groupby("anio"):
        filas.append(
            {
                "anio": anio,
                "brecha_ipc": float(np.mean(g["factor_real_ipc"] / g["factor_ppto_ipc"] - 1)),
                "brecha_ipp": float(np.mean(g["factor_real_ipp"] / g["factor_ppto_ipp"] - 1)),
            }
        )
    return pd.DataFrame(filas)


if __name__ == "__main__":
    actualizar()
