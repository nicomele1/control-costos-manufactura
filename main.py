"""Corre el modelo de punta a punta.

1. Descarga (o recupera del respaldo) los datos reales de XM y del DANE.
2. Calibra la estructura de costos con la EAM y genera los datos sintéticos.
3. Calcula KPIs, alertas y provisiones.
4. Escribe output/informe_gestion.xlsx, output/dashboard.html y los PNG de docs/img/.

Uso:
    python main.py                # intenta descargar las fuentes reales
    python main.py --sin-conexion # usa los CSV de respaldo de data/raw/
"""

from __future__ import annotations

import argparse
import time

from src import datos_reales, generar_datos, reporte
from src.carga import cargar_datos
from src.config import IMG, OUTPUT, cargar_config
from src.modelo import calcular


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--sin-conexion", action="store_true", help="no descargar; usar los respaldos de data/raw"
    )
    args = parser.parse_args()
    inicio = time.perf_counter()
    cfg = cargar_config()

    datos_reales.actualizar(usar_red=not args.sin_conexion, cfg=cfg)
    generar_datos.generar(cfg)
    resultados = calcular(cargar_datos(), cfg)

    excel = reporte.escribir_excel(resultados, OUTPUT / "informe_gestion.xlsx")
    dashboard = reporte.escribir_dashboard(resultados, OUTPUT / "dashboard.html")
    pngs = reporte.escribir_pngs(resultados, IMG)

    alertas = resultados.alertas[resultados.alertas["mes"].isin(resultados.meses_ytd)]
    print("\nResultados:")
    print(f"  {excel.relative_to(OUTPUT.parent)}")
    print(f"  {dashboard.relative_to(OUTPUT.parent)}")
    for p in pngs:
        print(f"  {p.relative_to(OUTPUT.parent)}")
    print(
        f"  Alertas {resultados.mes_corte[:4]}: "
        + ", ".join(f"{n} {s}" for s, n in alertas["severidad"].value_counts().items())
    )
    print(f"Listo en {time.perf_counter() - inicio:.1f} s")


if __name__ == "__main__":
    main()
