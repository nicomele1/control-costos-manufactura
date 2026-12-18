# Control de costos de manufactura

Modelo de control de gestión para una empresa de cerámica, porcelanato y sanitarios: ejecución
presupuestal, presupuesto flexible, costo unitario, consumos específicos, OEE, alertas y
provisión de inventarios.

Le responde a una vicepresidencia de manufactura tres preguntas cada mes:

1. ¿Por qué el costo real se separó del presupuesto? Lo descompone en volumen, eficiencia,
   precio y gasto fijo.
2. ¿Qué planta, centro de costo o consumo se salió de control y qué hay que hacer?
3. ¿Cuánto hay que provisionar por inventario lento?

La empresa, **Cerámicas Andinas S.A.S.**, es ficticia. Sus datos de producción, costos e
inventario son sintéticos, pero están calibrados con datos públicos reales: precio de bolsa
de energía de XM, IPC e IPP del DANE y estructura de costos de la Encuesta Anual Manufacturera.
La sección [Qué es real y qué es sintético](#qué-es-real-y-qué-es-sintético) lo detalla.

![Dashboard](docs/img/dashboard.png)

## Cómo ejecutarlo

Requiere Python 3.11 o superior.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

`main.py` hace todo el recorrido:

1. Descarga los datos de XM y del DANE.
2. Calibra la estructura de costos y genera los datos sintéticos.
3. Calcula los indicadores.
4. Escribe los reportes en `output/`:
   - `informe_gestion.xlsx`, con 9 hojas.
   - `dashboard.html`, autocontenido: se abre con doble clic, sin servidor ni internet.
   - Los gráficos de `docs/img/`.

Si no hay conexión o una fuente cambió de dirección, usa los CSV de respaldo de `data/raw/` y
lo avisa por consola. Para trabajar sin red desde el principio: `python main.py --sin-conexion`.
Las pruebas se corren con `pytest`.

## Hallazgos

Corte a noviembre de 2026, acumulado del año (YTD).

**El costo de producción va 2,6 % por encima del presupuesto** (585,1 mil millones contra
570,5). Casi todo es precio, no gestión de planta:

![Cascada de variaciones](docs/img/cascada_variaciones.png)

| Paso | Mil millones de COP |
|---|---:|
| Presupuesto | 570,5 |
| Volumen (se produjo 1,7 % menos de lo planeado) | −5,3 |
| Eficiencia (consumos físicos por encima del estándar) | +0,6 |
| Precio | +19,1 |
| Gasto fijo | +0,2 |
| **Real** | **585,1** |

### 1. La energía explica dos tercios del desvío, y viene de datos reales

El precio de bolsa promedio de 2026 va en 503 COP/kWh. El presupuesto supuso 245, el promedio
de enero a octubre de 2025, que era lo que se conocía al prepararlo. A partir de mayo la bolsa
subió y en agosto pasó de 940 COP/kWh. Resultado: la energía va 45 % sobre el presupuesto,
+12,8 mil millones por precio.

En 2025 pasó lo contrario: el presupuesto se hizo con el precio de 2024, año de El Niño
(639 COP/kWh), y la bolsa promedió 246. Eso dio 18,1 mil millones de ahorro por precio, que
no fue mérito de la operación.

La lección para el presupuesto es que el promedio del año anterior es un mal pronóstico del
precio de bolsa, porque se mueve en ciclos hidrológicos. Plan de acción:

- **Presupuestar por escenarios.** El presupuesto 2027 de energía se arma con escenarios
  (hidrología normal, seca y húmeda) y no con un solo promedio.
- **Fijar precio.** Cotizar un contrato bilateral a precio fijo para la mitad de la demanda.
- **Leer bien la variación.** La de precio de energía se informa aparte, para no confundirla
  con eficiencia de planta.

### 2. El gas subió en julio y lo sienten los tres hornos

El gas va 7,1 mil millones sobre el presupuesto por precio. Lo explica el choque del 18 %
desde julio de 2026 (supuesto sintético: escenario de importación). De las 38 alertas
presupuestales desfavorables de 2026, 16 tienen como causa principal el gas y 22 la energía.
Los centros más afectados son los hornos: CC-230 de porcelanato, CC-330 de sanitarios y
CC-140 de revestimiento, con desvíos de 10 % a 15 % frente al presupuesto flexible.

Plan de acción:

- **Contrato.** Renegociar el contrato de suministro de gas.
- **Calor residual.** Evaluar la recuperación de calor de los hornos para los secaderos.
- **Estándar.** Actualizar el estándar de precio del gas para que la variación de eficiencia
  no quede contaminada.

### 3. Las tres anomalías sembradas se detectaron

| Evento | Qué lo detectó | Acción sugerida |
|---|---|---|
| Sobreconsumo de gas en el horno de porcelanato, mar-2026 | Punto fuera de control: 4,26 m³/m² contra un límite de 3,74 (+18 % sobre la media); el centro CC-230 se desvió 15 % del presupuesto flexible | Correctiva: calibrar quemadores y revisar la curva de cocción |
| Paro de la planta de revestimiento, oct-2025 | OEE de 41 %, costo unitario 42 % sobre el presupuesto, gas y energía por m² fuera de control (el horno siguió encendido sin producir) y mantenimiento 17 % arriba | Correctiva: análisis de causa raíz de la falla y plan de mantenimiento predictivo del horno |
| Deriva de energía en sanitarios desde may-2026 | Racha de 7 puntos sobre la media (alerta en nov-2026), con varios puntos ya por encima del límite superior; el consumo subió 4,4 % | Preventiva: inspeccionar compresores y el sistema de aire del colado a presión |

El paro es un buen ejemplo de por qué las alertas presupuestales se calculan contra el
presupuesto flexible. Contra el presupuesto estático, oct-2025 aparecía como ahorro: se gastó
menos en materia prima porque se produjo la mitad. Contra el flexible aparece lo que de verdad
pasó, un sobrecosto de gas por m² y de mantenimiento.

Hay una alerta que no sembré: una racha de 7 meses de consumo de materia prima por debajo de la
media en revestimiento, desde feb-2026. Sale del ruido aleatorio del generador. La dejo porque
ilustra que una regla de rachas también da falsas alarmas: antes de bajar el estándar hay que
confirmar la causa.

![Gráficos de control](docs/img/graficos_control.png)

### 4. Costo unitario

Acumulado del año, el costo unitario real supera el presupuesto en las tres plantas:

| Planta | Presupuesto | Real | Diferencia |
|---|---:|---:|---:|
| Revestimiento (COP/m²) | 29.580 | 30.762 | +4,0 % |
| Porcelanato (COP/m²) | 46.050 | 48.295 | +4,9 % |
| Sanitarios (COP/unidad) | 175.386 | 182.592 | +4,1 % |

La brecha se abre en el segundo semestre, cuando coinciden la energía cara y el choque del
gas.

![Costo unitario](docs/img/costo_unitario.png)

### 5. Inventario

La provisión requerida es de 2.159 millones de COP, el 7,5 % de un inventario de 28.824
millones. Contra el saldo contable anterior (1.650 millones), el ajuste del mes es un gasto de
509 millones:

| Cuenta | Débito | Crédito |
|---|---:|---:|
| 519915 Provisión (deterioro) de inventarios | 508.897.328 | |
| 149905 Provisión de inventarios | | 508.897.328 |

Casi todo está en producto terminado. Hay 8 referencias sin salida hace más de un año, con un
valor de 989 millones y una provisión de 742 millones. Los repuestos rotan 0,6 veces al año
(575 días de inventario) y 23 referencias no se movieron en 12 meses.

Plan de acción:

- **Producto terminado.** Liquidar con descuento las referencias de más de 365 días antes de
  que pierdan más valor.
- **Repuestos.** Revisar los mínimos con mantenimiento: separar los repuestos críticos, que
  justifican el inventario lento, de los que pueden pedirse bajo demanda.

![Provisión por antigüedad](docs/img/provision_antiguedad.png)

### 6. Tablero BSC

Seis indicadores en verde y cuatro en amarillo, ninguno en rojo:

- **Amarillos:** ejecución presupuestal (102,6 %), costo unitario de revestimiento (104,0 %),
  gas contra el estándar (101,0 %), energía contra el estándar (100,6 %) y productividad
  (98,2 % del presupuesto).
- **Verdes:** OEE (77,3 % contra una meta de 75 %), calidad de primera (96,3 %), cumplimiento
  del plan (98,3 %), provisión sobre inventario (7,5 % contra un máximo de 8 %) y capacitación
  (4,1 horas por trabajador al mes).

## El Excel

`output/informe_gestion.xlsx` tiene nueve hojas: Resumen, Ejecución presupuestal, Presupuesto
flexible, Costo unitario, Consumos, OEE, BSC, Alertas y Provisiones. Todas tienen:

- Encabezados con color y formato de miles en COP.
- Semáforo con formato condicional, paneles congelados y anchos ajustados.

| Resumen | BSC |
|---|---|
| ![Excel, hoja Resumen](docs/img/excel_resumen.png) | ![Excel, hoja BSC](docs/img/excel_bsc.png) |

Las capturas son del archivo abierto en LibreOffice, por eso los miles salen con coma; en un
Excel configurado en español salen con punto.

## Metodología

### Ejecución presupuestal

Para cada nivel (gerencia, planta, centro de costo, cuenta) y periodo (mes o acumulado del año):

$$\text{Variación} = \text{Real} - \text{Presupuesto} \qquad \text{Variación \%} = \frac{\text{Real} - \text{Presupuesto}}{\text{Presupuesto}} \qquad \text{Ejecución} = \frac{\text{Real}}{\text{Presupuesto}}$$

Una variación positiva es un sobrecosto (desfavorable).

### Presupuesto flexible y descomposición de variaciones

Para los costos variables de cada planta, con $Q$ las unidades buenas y
$cvu = PE / Q_{ppto}$ el costo variable unitario presupuestado:

$$PE = cvu \cdot Q_{ppto} \qquad PF = cvu \cdot Q_{real}$$

$$\underbrace{R - PE}_{\text{variación total}} = \underbrace{(PF - PE)}_{\text{volumen}} + \underbrace{(R - PF)}_{\text{eficiencia y precio}}$$

Donde hay consumo físico (gas en m³, energía en kWh, materia prima en kg), la segunda parte se
abre con $q$ la cantidad física, $p$ el precio por unidad física y
$q_{std}^{flex} = q_{std} \cdot Q_{real} / Q_{ppto}$:

$$R - PF = \underbrace{(p_{real} - p_{std}) \cdot q_{real}}_{\text{precio}} + \underbrace{(q_{real} - q_{std}^{flex}) \cdot p_{std}}_{\text{eficiencia}}$$

Para esmaltes y empaque, que no tienen dato físico, el efecto precio se estima con el IPP:
$\text{precio} = R \cdot (1 - f_{ppto}/f_{real})$, y la eficiencia es el resto. En los costos
fijos no hay efecto volumen: su variación es $R_{fijo} - PE_{fijo}$ (gasto fijo). Las pruebas
verifican que volumen + eficiencia + precio = $R - PE$ en cada planta, mes y cuenta, y que la
cascada cierra exactamente en el real.

### Costo unitario

$$CU_{total} = \frac{\text{costo fijo} + \text{costo variable}}{\text{unidades buenas}}$$

Mantenimiento y calidad son centros compartidos. Su costo se reparte entre plantas según la
participación de cada una en las horas operativas del mes.

### Consumos específicos y productividad

$$\text{gas} = \frac{m^3}{\text{unidades buenas}} \qquad \text{energía} = \frac{kWh}{\text{unidades buenas}} \qquad \text{MP} = \frac{kg}{\text{unidades buenas}} \qquad \text{productividad} = \frac{\text{unidades buenas}}{\text{horas-hombre}}$$

### OEE simplificado

$$OEE = \underbrace{\frac{\text{horas operativas}}{\text{horas disponibles}}}_{\text{disponibilidad}} \times \underbrace{\frac{\text{unidades totales}}{\text{horas operativas} \cdot \text{velocidad ideal}}}_{\text{rendimiento}} \times \underbrace{\frac{\text{unidades buenas}}{\text{unidades totales}}}_{\text{calidad}}$$

Las horas disponibles ya descuentan las paradas planeadas (mantenimiento de horno en diciembre
y enero).

### Gráficos de control

Con los 12 primeros meses (2025) como línea base, en Fase I:

$$LCS = \bar{x} + 3\sigma \qquad LCI = \bar{x} - 3\sigma$$

con $\sigma$ la desviación estándar muestral. Antes de calcular se excluyen los meses con
causa asignable documentada (el paro de oct-2025) y los puntos que caen fuera de los límites
iniciales; luego se recalcula una vez. Reglas de alerta:

- **Punto fuera de control:** $x_t > LCS$ es severidad alta y requiere plan correctivo.
  $x_t < LCI$ es severidad media: hay que verificar la medición o estandarizar la mejora.
- **Racha:** 7 puntos seguidos del mismo lado de $\bar{x}$ es severidad media y requiere plan
  preventivo. Se emite una alerta por racha, en el mes en que se completa.

### Alertas presupuestales

Se compara el real de cada centro de costo contra su presupuesto flexible: los costos
variables se ajustan al volumen real con el factor $Q_{real}/Q_{ppto}$ de su planta. Se alerta
si $|\text{variación \%}| \geq 5\%$ y $|\text{variación}| \geq 50$ millones de COP. La severidad
es baja por debajo de 10 %, media entre 10 % y 20 % y alta desde 20 %. La acción sugerida nombra
la cuenta que más explica la desviación y su peso. Los umbrales están en `config.yaml`.

### Provisión de inventarios

$$\text{días} = \text{fecha de corte} - \text{última salida} \qquad \text{provisión} = \text{valor} \times \%(\text{categoría}, \text{rango})$$

$$\text{ajuste} = \text{provisión requerida} - \text{provisión anterior}$$

| Categoría | 0-90 | 91-180 | 181-365 | >365 |
|---|---:|---:|---:|---:|
| Materia prima | 0 % | 5 % | 20 % | 50 % |
| Producto en proceso | 0 % | 10 % | 30 % | 70 % |
| Producto terminado | 0 % | 10 % | 35 % | 75 % |
| Repuestos | 0 % | 0 % | 10 % | 30 % |

Si el ajuste es positivo, el asiento sugerido es débito al gasto (519915) y crédito a la
provisión (149905); si es negativo, débito a la provisión y crédito a la recuperación (425050).
Los códigos son tipo PUC e ilustrativos. Bajo NIIF esto aproxima el ajuste al valor neto
realizable de la NIC 2.

$$\text{rotación} = \frac{\text{costo de las salidas de 12 meses}}{\text{inventario al corte}} \qquad \text{días de inventario} = \frac{365}{\text{rotación}}$$

### Tablero BSC

Cuatro perspectivas: financiera, procesos internos, clientes y calidad, y aprendizaje y
crecimiento. Cada indicador tiene meta y sentido (mayor o menor es mejor). El semáforo es verde
si cumple, amarillo si queda a menos de 5 % de la meta y rojo si no. Las metas están en
`config.yaml`.

## Qué es real y qué es sintético

| Dato | Tipo | Fuente o supuesto |
|---|---|---|
| Precio de la energía (real) | Real | Precio de bolsa nacional ponderado diario de XM (API pública, métrica `PPPrecBolsNaci`), promedio mensual + margen fijo de 320 COP/kWh (supuesto) |
| Precio de la energía (presupuesto) | Real | Promedio de bolsa de enero a octubre del año anterior + el mismo margen |
| Inflación para indexar el presupuesto | Real | IPC (nómina) e IPP de la industria (materiales, mantenimiento, gas), anexos del DANE |
| Estructura de costos | Real | EAM 2024 del DANE, clases CIIU 2392 y 2393: materias primas 34,5 %, personal 24,0 %, otros energéticos 15,1 %, otros 12,1 %, energía eléctrica 8,1 % y depreciación 6,1 % |
| Jornada laboral | Real | Ley 2101 de 2021 (46, 44 y 42 horas semanales) |
| Costo unitario base, velocidad de línea, OEE presupuestado, dotación implícita | Sintético | `config.yaml` |
| Producción, consumos, costos reales e inventario | Sintético | `src/generar_datos.py`, semilla fija |
| Precio del gas y su choque del 18 % en jul-2026 | Sintético | `config.yaml` |
| Anomalías (sobreconsumo de gas, paro, deriva de energía) | Sintético, sembradas a propósito | `config.yaml` |
| Saldo anterior de la provisión, porcentajes de provisión y metas del BSC | Sintético | `config.yaml` |

Fuentes, fechas de descarga y licencias: [data/FUENTES.md](data/FUENTES.md).

### Si una descarga falla

- **XM:** `src/datos_reales.py` usa `pydataxm`. Si la API cambia, el modelo sigue con
  `data/raw/xm_precio_bolsa_diario.csv`.
- **DANE IPC e IPP:** el script busca el anexo más reciente probando los últimos meses. Si el
  DANE cambia la ruta, descarga a mano el anexo "Índices – serie de empalme" del
  [IPC](https://www.dane.gov.co/index.php/estadisticas-por-tema/precios-y-costos/indice-de-precios-al-consumidor-ipc)
  y el anexo histórico del
  [IPP](https://www.dane.gov.co/index.php/estadisticas-por-tema/precios-y-costos/indice-de-precios-del-productor-ipp),
  y guárdalos en `data/raw/`. `leer_ipc_xlsx` y `leer_ipp_xlsx` los convierten a los CSV de
  respaldo.
- **EAM:** los anexos por clase industrial se descargan solos. Para calibrar con los
  microdatos, que es más preciso y permite filtrar por departamento o tamaño:
  1. Regístrate en el [catálogo de microdatos del DANE](https://microdatos.dane.gov.co/index.php/catalog/888)
     y descarga la base de la EAM 2024.
  2. Copia el archivo `.csv` o `.dta` en `data/raw/eam/`.
  3. Corre `python -m src.calibrar_eam`.

  Si no encuentra ni microdatos ni anexos, el modelo usa las participaciones por defecto de
  `config.yaml`.

## Estructura del repositorio

```
├── main.py                  # corre todo de punta a punta
├── config.yaml              # supuestos, umbrales, porcentajes de provisión y metas del BSC
├── src/
│   ├── datos_reales.py      # XM, IPC, IPP y anexos de la EAM, con respaldo sin conexión
│   ├── calibrar_eam.py      # participaciones de costo de las clases CIIU 239x
│   ├── generar_datos.py     # datos sintéticos de la empresa ficticia
│   ├── kpis.py              # ejecución, presupuesto flexible, costo unitario, OEE, BSC
│   ├── alertas.py           # desviación presupuestal y gráficos de control
│   ├── inventario.py        # antigüedad, provisión, asiento y rotación
│   ├── modelo.py            # junta todos los cálculos
│   ├── graficos.py          # Plotly para el dashboard y matplotlib para los PNG
│   ├── reporte.py           # Excel, dashboard HTML y PNG
│   ├── carga.py, config.py  # lectura de datos y rutas
├── data/
│   ├── *.csv                # datos sintéticos (plantas, centros, cuentas, presupuesto, real…)
│   ├── raw/                 # extractos de las fuentes públicas (los .xlsx no se versionan)
│   ├── processed/           # precio de energía, índices de precios y estructura de costos
│   └── FUENTES.md
├── docs/img/                # gráficos y capturas del README
├── tests/                   # pytest
└── .github/workflows/       # integración continua
```

## Limitaciones

- **Nómina.** Se indexa con el IPC. En la práctica el aumento sale de la negociación salarial
  y del salario mínimo, que en Colombia suele subir más que la inflación.
- **Precio del kWh.** Es bolsa más un margen fijo. Un usuario industrial con contrato bilateral
  paga un precio más estable; justamente esa es una de las recomendaciones.
- **Rotación.** Usa el saldo al corte como aproximación del inventario promedio, porque no hay
  saldos mensuales por referencia.
- **Calibración por clase.** La estructura de costos de la EAM es un promedio de la clase
  industrial y no de una empresa en particular. Las tres plantas parten de la misma estructura,
  con ajustes ilustrativos en `config.yaml`.

## Licencia

MIT. Ver [LICENSE](LICENSE). Los datos de XM y del DANE conservan sus propios términos de uso.
