"""Gráficos del dashboard (Plotly) y de la documentación (PNG con matplotlib).

Convenciones visuales:

* Azul = real; gris = presupuesto o estándar; naranja = punto que requiere atención.
* En la cascada de costos, subir es desfavorable (rojo) y bajar es favorable (verde).
* Formato numérico colombiano: punto para miles y coma para decimales.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from plotly.subplots import make_subplots  # noqa: E402

from src.alertas import INDICADORES_CONTROL  # noqa: E402

AZUL = "#257de0"
NARANJA = "#f47230"
VERDE_AGUA = "#00b894"
MORADO = "#7c5cd6"
GRIS = "#9aa0a6"
TINTA = "#191919"
TENUE = "#666666"
REJILLA = "#e6e6e6"
VERDE = "#2e9e5b"
AMARILLO = "#e3a008"
ROJO = "#d64545"
COLORES_CATEGORIA = {"MP": AZUL, "PP": NARANJA, "PT": VERDE_AGUA, "REP": MORADO}
NOMBRE_CATEGORIA = {
    "MP": "Materia prima",
    "PP": "Producto en proceso",
    "PT": "Producto terminado",
    "REP": "Repuestos",
}
MIL_MILLONES = 1e9


# ---------------------------------------------------------------------------
# Formato
# ---------------------------------------------------------------------------
def num(valor: float, decimales: int = 0) -> str:
    """Número con formato colombiano: 1.234.567,8 (con signo menos tipográfico)."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".").replace("-", "−")


def pct(valor: float, decimales: int = 1) -> str:
    return f"{num(valor * 100, decimales)} %"


def mm(valor: float, decimales: int = 1) -> str:
    """Valor en miles de millones de COP."""
    return f"{num(valor / MIL_MILLONES, decimales)} mil M"


def _nombres_plantas(plantas: pd.DataFrame) -> dict[str, str]:
    return dict(zip(plantas["codigo_planta"], plantas["planta"], strict=True))


def unidades_singular(plantas: pd.DataFrame) -> dict[str, str]:
    """Unidad de producción en singular, para rótulos del tipo 'COP/unidad'."""
    singular = {"unidades": "unidad"}
    return {
        c: singular.get(u, u)
        for c, u in zip(plantas["codigo_planta"], plantas["unidad"], strict=True)
    }


def _layout(fig: go.Figure, titulo: str, alto: int = 420) -> go.Figure:
    fig.update_layout(
        title={"text": titulo, "x": 0, "xanchor": "left", "font": {"size": 16, "color": TINTA}},
        template="plotly_white",
        font={"family": "Inter, Segoe UI, Arial, sans-serif", "color": TINTA, "size": 12},
        separators=",.",
        height=alto,
        margin={"l": 60, "r": 20, "t": 70 if titulo else 20, "b": 50},
        hoverlabel={"bgcolor": "white", "font": {"color": TINTA}},
        legend={"orientation": "h", "y": -0.15, "x": 0},
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor=REJILLA,
        tickfont={"color": TENUE},
        type="category",
        nticks=8,
    )
    fig.update_yaxes(gridcolor=REJILLA, zeroline=False, tickfont={"color": TENUE})
    return fig


def _rango_cascada(valores: pd.Series) -> tuple[float, float]:
    """Eje Y de la cascada: empieza cerca del menor acumulado para que se vean los pasos."""
    acumulado = valores.iloc[:-1].cumsum()
    piso = min(acumulado.min(), valores.iloc[-1]) * 0.94
    techo = max(acumulado.max(), valores.iloc[-1]) * 1.03
    return float(piso), float(techo)


# ---------------------------------------------------------------------------
# Plotly (dashboard)
# ---------------------------------------------------------------------------
def fig_cascada(cascada: pd.DataFrame, titulo: str) -> go.Figure:
    """Puente presupuesto → volumen → eficiencia → precio → gasto fijo → real."""
    valores = cascada["valor"] / MIL_MILLONES
    medidas = ["absolute"] + ["relative"] * (len(cascada) - 2) + ["total"]
    textos = [
        num(v, 1) if m != "relative" else f"{'+' if v > 0 else ''}{num(v, 1)}"
        for v, m in zip(valores, medidas, strict=True)
    ]
    fig = go.Figure(
        go.Waterfall(
            x=cascada["concepto"],
            y=valores,
            measure=medidas,
            text=textos,
            textposition="outside",
            connector={"line": {"color": REJILLA}},
            increasing={"marker": {"color": ROJO}},
            decreasing={"marker": {"color": VERDE}},
            totals={"marker": {"color": AZUL}},
            hovertemplate="%{x}: %{y:,.2f} mil millones COP<extra></extra>",
        )
    )
    piso, techo = _rango_cascada(valores)
    fig.update_yaxes(title="Miles de millones de COP", range=[piso, techo])
    return _layout(fig, titulo)


def fig_costo_unitario(cu: pd.DataFrame, plantas: pd.DataFrame) -> go.Figure:
    """Costo unitario real vs presupuesto, una gráfica por planta (unidades distintas)."""
    nombres, unidades = _nombres_plantas(plantas), unidades_singular(plantas)
    codigos = list(nombres)
    fig = make_subplots(
        rows=1,
        cols=len(codigos),
        shared_xaxes=True,
        subplot_titles=[f"{nombres[c]} (COP/{unidades[c]})" for c in codigos],
    )
    for i, codigo in enumerate(codigos, start=1):
        d = cu[cu["planta"] == codigo].sort_values("mes")
        fig.add_trace(
            go.Scatter(
                x=_meses_cortos(d["mes"]),
                y=d["cu_total_ppto"],
                name="Presupuesto",
                mode="lines",
                line={"color": GRIS, "dash": "dash", "width": 2},
                showlegend=i == 1,
                hovertemplate="%{x}<br>Presupuesto: %{y:,.0f} COP<extra></extra>",
            ),
            row=1,
            col=i,
        )
        fig.add_trace(
            go.Scatter(
                x=_meses_cortos(d["mes"]),
                y=d["cu_total_real"],
                name="Real",
                mode="lines+markers",
                line={"color": AZUL, "width": 2},
                marker={"size": 6},
                showlegend=i == 1,
                customdata=d[["cu_fijo_real", "cu_variable_real", "cu_vs_ppto"]],
                hovertemplate=(
                    "%{x}<br>Real: %{y:,.0f} COP<br>Fijo: %{customdata[0]:,.0f}"
                    "<br>Variable: %{customdata[1]:,.0f}<br>vs ppto: %{customdata[2]:.1%}"
                    "<extra></extra>"
                ),
            ),
            row=1,
            col=i,
        )
    return _layout(fig, "", 380)


def fig_control(control: pd.DataFrame, plantas: pd.DataFrame) -> go.Figure:
    """Gráficos de control de los consumos específicos (filas: insumo; columnas: planta)."""
    nombres, unidades = _nombres_plantas(plantas), unidades_singular(plantas)
    codigos = list(nombres)
    indicadores = list(INDICADORES_CONTROL)
    titulos = [
        f"{nombres[c]}: {INDICADORES_CONTROL[ind][0].lower()} "
        f"({INDICADORES_CONTROL[ind][1]}/{unidades[c]})"
        for ind in indicadores
        for c in codigos
    ]
    fig = make_subplots(
        rows=len(indicadores),
        cols=len(codigos),
        subplot_titles=titulos,
        vertical_spacing=0.09,
        horizontal_spacing=0.06,
    )
    leyenda_marcas: set[str] = set()
    for r, ind in enumerate(indicadores, start=1):
        for c, codigo in enumerate(codigos, start=1):
            d = control[(control["planta"] == codigo) & (control["indicador"] == ind)]
            d = d.sort_values("mes")
            primera = r == 1 and c == 1
            for col, nombre, estilo in (
                ("lcs", "Límite ±3σ", {"color": GRIS, "dash": "dot", "width": 1}),
                ("lci", "Límite ±3σ", {"color": GRIS, "dash": "dot", "width": 1}),
                ("media", "Media línea base", {"color": GRIS, "width": 1}),
            ):
                fig.add_trace(
                    go.Scatter(
                        x=_meses_cortos(d["mes"]),
                        y=d[col],
                        mode="lines",
                        line=estilo,
                        name=nombre,
                        showlegend=primera and col != "lci",
                        hoverinfo="skip",
                        legendgroup=nombre,
                    ),
                    row=r,
                    col=c,
                )
            fig.add_trace(
                go.Scatter(
                    x=_meses_cortos(d["mes"]),
                    y=d["valor"],
                    mode="lines+markers",
                    name="Consumo real",
                    line={"color": AZUL, "width": 2},
                    marker={"size": 5},
                    showlegend=primera,
                    legendgroup="real",
                    hovertemplate="%{x}: %{y:,.3f}<extra></extra>",
                ),
                row=r,
                col=c,
            )
            for mascara, nombre, color, simbolo in (
                (d["en_racha"] & ~d["fuera_control"], "Racha de 7", NARANJA, "diamond"),
                (d["fuera_control"], "Fuera de control", ROJO, "circle"),
            ):
                p = d[mascara]
                en_leyenda = not p.empty and nombre not in leyenda_marcas
                if en_leyenda:
                    leyenda_marcas.add(nombre)
                fig.add_trace(
                    go.Scatter(
                        x=_meses_cortos(p["mes"]),
                        y=p["valor"],
                        mode="markers",
                        name=nombre,
                        marker={
                            "color": color,
                            "size": 10,
                            "symbol": simbolo,
                            "line": {"color": "white", "width": 2},
                        },
                        showlegend=en_leyenda,
                        legendgroup=nombre,
                        hovertemplate=f"{nombre}<br>%{{x}}: %{{y:,.3f}}<extra></extra>",
                    ),
                    row=r,
                    col=c,
                )
    fig.update_annotations(font={"size": 12, "color": TINTA})
    return _layout(fig, "", 820)


def fig_provision(resumen: pd.DataFrame) -> go.Figure:
    """Provisión por rango de antigüedad, apilada por categoría."""
    fig = go.Figure()
    for cat, color in COLORES_CATEGORIA.items():
        d = resumen[resumen["categoria"] == cat]
        fig.add_trace(
            go.Bar(
                x=d["rango"],
                y=d["provision"] / 1e6,
                name=NOMBRE_CATEGORIA[cat],
                marker={"color": color, "line": {"color": "white", "width": 2}},
                hovertemplate="%{x} días: %{y:,.0f} M COP<extra>"
                + NOMBRE_CATEGORIA[cat]
                + "</extra>",
            )
        )
    fig.update_layout(barmode="stack")
    fig.update_xaxes(title="Días desde la última salida")
    fig.update_yaxes(title="Millones de COP")
    return _layout(fig, "", 380)


def fig_ejecucion_mensual(ejec: pd.DataFrame, plantas: pd.DataFrame) -> go.Figure:
    """Variación % mensual frente al presupuesto por planta."""
    nombres = {**_nombres_plantas(plantas), "COMP": "Compartidos"}
    colores = {"REV": AZUL, "POR": NARANJA, "SAN": VERDE_AGUA, "COMP": MORADO}
    fig = go.Figure()
    for codigo, color in colores.items():
        d = ejec[ejec["planta"] == codigo].sort_values("mes")
        fig.add_trace(
            go.Scatter(
                x=_meses_cortos(d["mes"]),
                y=d["variacion_pct"],
                name=nombres[codigo],
                mode="lines+markers",
                line={"color": color, "width": 2},
                marker={"size": 5},
                hovertemplate="%{x}: %{y:.1%}<extra>" + nombres[codigo] + "</extra>",
            )
        )
    fig.add_hline(y=0, line={"color": TENUE, "width": 1})
    fig.update_yaxes(tickformat=".0%", title="Real vs presupuesto")
    return _layout(fig, "", 380)


# ---------------------------------------------------------------------------
# PNG para el README (matplotlib)
# ---------------------------------------------------------------------------
def _estilo_mpl() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.edgecolor": REJILLA,
            "axes.labelcolor": TENUE,
            "axes.titlecolor": TINTA,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": REJILLA,
            "xtick.color": TENUE,
            "ytick.color": TENUE,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.dpi": 110,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
            "axes.axisbelow": True,
        }
    )


def _formato_eje(decimales: int = 0) -> FuncFormatter:
    return FuncFormatter(lambda v, _: num(v, decimales))


def _meses_cortos(meses: pd.Series) -> list[str]:
    abrev = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    return [f"{abrev[int(m[5:7]) - 1]}-{m[2:4]}" for m in meses]


def png_cascada(cascada: pd.DataFrame, titulo: str, ruta: Path) -> None:
    _estilo_mpl()
    v = (cascada["valor"] / MIL_MILLONES).to_numpy()
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    acumulado = v[0]
    for i, valor in enumerate(v):
        if i in (0, len(v) - 1):
            ax.bar(i, valor, color=AZUL, width=0.6)
            ax.text(i, valor, num(valor, 1), ha="center", va="bottom", color=TINTA)
            continue
        color = ROJO if valor > 0 else VERDE
        inicio = acumulado if valor > 0 else acumulado + valor
        ax.bar(i, abs(valor), bottom=inicio, color=color, width=0.6)
        ax.text(
            i,
            max(acumulado, acumulado + valor),
            f"{'+' if valor > 0 else ''}{num(valor, 1)}",
            ha="center",
            va="bottom",
            color=TINTA,
        )
        acumulado += valor
    ax.set_xticks(range(len(v)), cascada["concepto"])
    ax.set_ylim(*_rango_cascada(pd.Series(v)))
    ax.yaxis.set_major_formatter(_formato_eje())
    ax.set_ylabel("Miles de millones de COP")
    ax.set_title(titulo)
    ax.grid(axis="x", visible=False)
    ax.text(
        1.0,
        -0.13,
        "Eje vertical truncado para que se vean las variaciones. Rojo: sobrecosto; verde: ahorro.",
        transform=ax.transAxes,
        ha="right",
        fontsize=8,
        color=TENUE,
    )
    fig.savefig(ruta)
    plt.close(fig)


def png_costo_unitario(cu: pd.DataFrame, plantas: pd.DataFrame, ruta: Path) -> None:
    _estilo_mpl()
    nombres, unidades = _nombres_plantas(plantas), unidades_singular(plantas)
    fig, ejes = plt.subplots(1, 3, figsize=(12, 3.6))
    for ax, codigo in zip(ejes, nombres, strict=True):
        d = cu[cu["planta"] == codigo].sort_values("mes")
        x = range(len(d))
        ax.plot(x, d["cu_total_ppto"], color=GRIS, ls="--", lw=1.8, label="Presupuesto")
        ax.plot(x, d["cu_total_real"], color=AZUL, lw=2, marker="o", ms=3, label="Real")
        etiquetas = _meses_cortos(d["mes"])
        ax.set_xticks(list(x)[::6], etiquetas[::6])
        ax.yaxis.set_major_formatter(_formato_eje())
        ax.set_title(f"{nombres[codigo]} (COP/{unidades[codigo]})")
    ejes[0].legend(frameon=False, loc="upper left")
    fig.suptitle(
        "Costo unitario total, real vs presupuesto",
        x=0.01,
        ha="left",
        fontweight="bold",
        color=TINTA,
    )
    fig.tight_layout()
    fig.savefig(ruta)
    plt.close(fig)


def png_control(control: pd.DataFrame, plantas: pd.DataFrame, ruta: Path) -> None:
    """Los tres gráficos de control con anomalías sembradas."""
    _estilo_mpl()
    nombres, unidades = _nombres_plantas(plantas), unidades_singular(plantas)
    casos = [
        ("POR", "gas_m3_por_unidad"),
        ("REV", "gas_m3_por_unidad"),
        ("SAN", "kwh_por_unidad"),
    ]
    fig, ejes = plt.subplots(1, 3, figsize=(12, 3.7))
    for ax, (codigo, ind) in zip(ejes, casos, strict=True):
        d = control[(control["planta"] == codigo) & (control["indicador"] == ind)]
        d = d.sort_values("mes").reset_index(drop=True)
        x = range(len(d))
        ax.axvspan(-0.5, 11.5, color="#f4f6f8", zorder=0)
        ax.plot(x, d["valor"], color=AZUL, lw=1.8, marker="o", ms=3, zorder=2)
        for col, estilo in (("media", "-"), ("lcs", ":"), ("lci", ":")):
            ax.plot(x, d[col], color=GRIS, ls=estilo, lw=1)
        racha = d[d["en_racha"] & ~d["fuera_control"]]
        fuera = d[d["fuera_control"]]
        ax.scatter(
            racha.index,
            racha["valor"],
            s=46,
            color=NARANJA,
            marker="D",
            edgecolor="white",
            zorder=3,
            label="Racha de 7",
        )
        ax.scatter(
            fuera.index,
            fuera["valor"],
            s=60,
            color=ROJO,
            edgecolor="white",
            zorder=4,
            label="Fuera de ±3σ",
        )
        etiquetas = _meses_cortos(d["mes"])
        ax.set_xticks(list(x)[::6], etiquetas[::6])
        ax.yaxis.set_major_formatter(_formato_eje(2))
        nombre, unidad_fisica = INDICADORES_CONTROL[ind]
        ax.set_title(f"{nombres[codigo]}: {nombre.lower()} ({unidad_fisica}/{unidades[codigo]})")
        ax.text(
            5.5,
            ax.get_ylim()[0],
            "línea base 2025",
            ha="center",
            va="bottom",
            color=TENUE,
            fontsize=8,
        )
    ejes[0].legend(frameon=False, loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(ruta)
    plt.close(fig)


def png_provision(resumen: pd.DataFrame, ruta: Path) -> None:
    _estilo_mpl()
    rangos = list(dict.fromkeys(resumen["rango"]))
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    base = pd.Series(0.0, index=rangos)
    for cat, color in COLORES_CATEGORIA.items():
        d = resumen[resumen["categoria"] == cat].set_index("rango").reindex(rangos)
        valores = d["provision"].fillna(0) / 1e6
        ax.bar(
            rangos,
            valores,
            bottom=base,
            color=color,
            edgecolor="white",
            linewidth=1.5,
            label=NOMBRE_CATEGORIA[cat],
            width=0.6,
        )
        base += valores
    for i, total in enumerate(base):
        ax.text(i, total, num(total), ha="center", va="bottom", color=TINTA)
    ax.yaxis.set_major_formatter(_formato_eje())
    ax.set_ylabel("Millones de COP")
    ax.set_xlabel("Días desde la última salida")
    ax.set_title("Provisión de inventario requerida por antigüedad")
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="x", visible=False)
    fig.savefig(ruta)
    plt.close(fig)
