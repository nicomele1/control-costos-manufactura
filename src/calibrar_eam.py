"""Calibración de la estructura de costos con la Encuesta Anual Manufacturera (EAM 2024, DANE).

Calcula la participación de materias primas, energía eléctrica, otros energéticos (gas natural
y demás combustibles), personal de producción, depreciación y otros consumos en el costo de
producción de las clases CIIU 239x (productos minerales no metálicos). Esa estructura reparte el
costo unitario de cada planta sintética entre cuentas contables.

Orden de prioridad de las fuentes:

1. Microdatos anonimizados de la EAM 2024 en ``data/raw/eam/`` (descarga manual desde
   microdatos.dane.gov.co, ver README). Se aceptan ``.csv``, ``.txt`` y ``.dta``.
2. Extracto de los anexos públicos por clase industrial, ``data/raw/eam_2024_anexos_239x.csv``,
   que se genera solo si están los anexos ``anex-EAM-2024.xlsx`` y
   ``anex-EAM-desagregacion-2024.xlsx`` (los descarga ``datos_reales.py``).
3. Participaciones por defecto de ``config.yaml`` (calculadas con los mismos anexos).

Uso: ``python -m src.calibrar_eam``
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.config import PROCESSED, RAW, cargar_config, escribir_csv

DIR_MICRODATOS = RAW / "eam"
CSV_ANEXOS = RAW / "eam_2024_anexos_239x.csv"
ANEXO_PRINCIPAL = RAW / "anex-EAM-2024.xlsx"
ANEXO_DESAGREGACION = RAW / "anex-EAM-desagregacion-2024.xlsx"

COMPONENTES = [
    "materias_primas",
    "energia_electrica",
    "otros_energeticos",
    "personal",
    "depreciacion",
    "otros",
]

# Variables de los microdatos (diccionario EAM 2024, valores en miles de pesos)
VARIABLES_MICRODATOS = {
    "materias_primas": ["consmate"],  # consumo de materias primas, materiales y empaques
    "energia_electrica": ["c3r19c3"],  # valor de la energía eléctrica comprada
    "otros_energeticos": ["totalv"],  # total valor de otros energéticos consumidos
    "personal": ["c3r10pt", "c3r10c1"],  # costo total del personal vinculado a producción
    "depreciacion": ["deprecia"],
    "consumo_intermedio": ["consin2"],  # total consumo intermedio
}


# ---------------------------------------------------------------------------
# Anexos públicos
# ---------------------------------------------------------------------------
def _filas_239(ruta: Path, hoja: str) -> pd.DataFrame:
    """Filas de las clases 2391-2399 de un cuadro de los anexos (grupo 239, clase 1-9)."""
    crudo = pd.read_excel(ruta, sheet_name=hoja, header=None)
    grupo = crudo.iloc[:, 0].astype(str).str.strip()
    clase = pd.to_numeric(crudo.iloc[:, 2], errors="coerce")
    filas = crudo[(grupo == "239") & clase.notna()].copy()
    filas.insert(0, "clase", 2390 + clase[filas.index].astype(int))
    return filas


def _columna(ruta: Path, hoja: str, *palabras: str) -> int:
    """Índice de la columna cuyo encabezado contiene todas las ``palabras``."""
    crudo = pd.read_excel(ruta, sheet_name=hoja, header=None, nrows=20)
    # Las columnas 0-3 son grupo, descripción, clase y número de establecimientos; el título
    # del cuadro (columna 0) también menciona la variable, por eso se excluyen salvo que se
    # busque explícitamente el número de establecimientos.
    inicio = 3 if "ESTABLECIMIENTOS" in palabras else 4
    for j in range(inicio, crudo.shape[1]):
        texto = " ".join(str(x) for x in crudo.iloc[:, j].dropna()).upper()
        if all(p.upper() in texto for p in palabras):
            return j
    raise KeyError(f"No se encontró la columna {palabras} en la hoja {hoja} de {ruta.name}")


def extraer_anexos(
    principal: Path = ANEXO_PRINCIPAL, desagregacion: Path = ANEXO_DESAGREGACION
) -> pd.DataFrame:
    """Arma una tabla por clase 239x con las variables de costo de los anexos de la EAM 2024."""
    c31 = _filas_239(principal, "3.1")
    c51 = _filas_239(desagregacion, "5.1")
    c518 = _filas_239(desagregacion, "5.18")
    c58 = _filas_239(desagregacion, "5.8")

    def col(df: pd.DataFrame, ruta: Path, hoja: str, *palabras: str) -> pd.Series:
        return pd.to_numeric(df.iloc[:, _columna(ruta, hoja, *palabras) + 1]).to_numpy()

    tabla = pd.DataFrame(
        {
            "clase": c31["clase"].to_numpy(),
            "descripcion": c31.iloc[:, 2]
            .astype(str)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
            .to_numpy(),
            "establecimientos": col(c31, principal, "3.1", "ESTABLECIMIENTOS"),
            "produccion_bruta": col(c31, principal, "3.1", "PRODUCCIÓN BRUTA"),
            "energia_kwh": col(c31, principal, "3.1", "KWH"),
            "consumo_intermedio": col(c51, desagregacion, "5.1", "TOTAL CONSUMO"),
            "materias_primas": col(c51, desagregacion, "5.1", "MATERIAS PRIMAS"),
            "energia_electrica": col(c51, desagregacion, "5.1", "ENERGÍA", "ELÉCTRICA"),
            "otros_energeticos": col(c51, desagregacion, "5.1", "OTROS", "ENERGÉTICOS"),
            "personal": col(c518, desagregacion, "5.18", "LABORALES DE PRODUCCIÓN"),
            "depreciacion": col(c58, desagregacion, "5.8", "TOTAL", "DEPRECIACIÓN"),
        }
    )
    tabla["fuente"] = "Anexos EAM 2024p (DANE), miles de pesos"
    return tabla


# ---------------------------------------------------------------------------
# Microdatos
# ---------------------------------------------------------------------------
def leer_microdatos(directorio: Path = DIR_MICRODATOS) -> pd.DataFrame | None:
    """Lee la base de microdatos de la EAM si existe y la agrega por clase 239x."""
    if not directorio.exists():
        return None
    archivos = sorted(
        p for p in directorio.iterdir() if p.suffix.lower() in {".csv", ".txt", ".dta"}
    )
    if not archivos:
        return None
    ruta = archivos[0]
    if ruta.suffix.lower() == ".dta":
        base = pd.read_stata(ruta)
    else:
        base = pd.read_csv(ruta, sep=None, engine="python", encoding="latin-1")
    base.columns = [c.strip().lower() for c in base.columns]
    base["ciiu4"] = pd.to_numeric(base["ciiu4"], errors="coerce")
    base = base[base["ciiu4"].between(2390, 2399)]
    agregado = pd.DataFrame({"clase": base["ciiu4"].astype(int)})
    for comp, variables in VARIABLES_MICRODATOS.items():
        agregado[comp] = sum(pd.to_numeric(base[v], errors="coerce").fillna(0) for v in variables)
    agregado["establecimientos"] = 1
    tabla = agregado.groupby("clase", as_index=False).sum()
    tabla["descripcion"] = ""
    tabla["fuente"] = f"Microdatos EAM 2024 ({ruta.name}), miles de pesos"
    return tabla


# ---------------------------------------------------------------------------
# Participaciones
# ---------------------------------------------------------------------------
def participaciones(tabla: pd.DataFrame) -> pd.Series:
    """Participación de cada componente en el costo de producción.

    Costo = consumo intermedio + personal de producción + depreciación, donde el consumo
    intermedio se abre en materias primas, energía eléctrica, otros energéticos y otros:
    ``otros = consumo intermedio − materias primas − energía eléctrica − otros energéticos``.
    """
    suma = tabla[
        [
            "consumo_intermedio",
            "materias_primas",
            "energia_electrica",
            "otros_energeticos",
            "personal",
            "depreciacion",
        ]
    ].sum()
    otros = (
        suma["consumo_intermedio"]
        - suma["materias_primas"]
        - suma["energia_electrica"]
        - suma["otros_energeticos"]
    )
    valores = pd.Series(
        {
            "materias_primas": suma["materias_primas"],
            "energia_electrica": suma["energia_electrica"],
            "otros_energeticos": suma["otros_energeticos"],
            "personal": suma["personal"],
            "depreciacion": suma["depreciacion"],
            "otros": otros,
        }
    )
    return valores / valores.sum()


def calibrar(cfg: dict | None = None, escribir: bool = True) -> tuple[pd.Series, str]:
    """Devuelve las participaciones calibradas y una descripción de la fuente usada."""
    cfg = cfg or cargar_config()
    clases = cfg["eam"]["clases_calibracion"]

    tabla = leer_microdatos()
    fuente = "microdatos EAM 2024"
    if tabla is None:
        if ANEXO_PRINCIPAL.exists() and ANEXO_DESAGREGACION.exists():
            tabla = extraer_anexos()
            escribir_csv(tabla, CSV_ANEXOS)
        elif CSV_ANEXOS.exists():
            tabla = pd.read_csv(CSV_ANEXOS)
        fuente = "anexos EAM 2024p por clase industrial"

    if tabla is None:
        part = pd.Series(cfg["eam"]["participaciones_por_defecto"])[COMPONENTES]
        fuente = "participaciones por defecto de config.yaml"
    else:
        part = participaciones(tabla[tabla["clase"].isin(clases)])
        if escribir:
            detalle = []
            for clase, g in tabla.groupby("clase"):
                p = participaciones(g)
                detalle.append({"clase": clase, **p.round(6).to_dict()})
            detalle.append(
                {"clase": "calibracion " + "+".join(map(str, clases)), **part.round(6).to_dict()}
            )
            escribir_csv(pd.DataFrame(detalle), PROCESSED / "estructura_costos_eam.csv")
    print(f"Estructura de costos: {fuente} (clases {clases})")
    return part, fuente


if __name__ == "__main__":
    p, f = calibrar()
    print(p.round(4).to_string())
