# Fuentes de datos

Fecha de descarga de los archivos versionados: **18 de diciembre de 2026**. Para repetir la
descarga, corre `python main.py`. Si alguna fuente falla, el modelo usa el CSV de respaldo de
`data/raw/` y lo informa por consola.

## Datos reales

| Archivo en `data/raw/` | Fuente | Qué contiene | Uso en el modelo |
|---|---|---|---|
| `xm_precio_bolsa_diario.csv` | XM S.A. E.S.P., API pública de datos del mercado (métrica `PPPrecBolsNaci`, entidad `Sistema`), consultada con la librería [`pydataxm`](https://github.com/EquipoAnaliticaXM/API_XM) | Precio de bolsa nacional ponderado diario en COP/kWh, ene-2024 a nov-2026 | Precio real del kWh de las plantas (promedio mensual + margen fijo) y precio esperado para el presupuesto |
| `dane_ipc_indices.csv` (crudo: `anex-IPC-Indices-nov2026.xlsx`) | DANE, Índice de Precios al Consumidor, anexo "Índices – serie de empalme", publicado el 7-dic-2026 | IPC total mensual 2003 a nov-2026 (base dic-2018 = 100) | Indexación de la nómina (aumento salarial de cada enero) |
| `dane_ipp_historico.csv` (crudo: `anex-IPP-historicos-nov2026.xlsx`) | DANE, Índice de Precios del Productor, anexo histórico, publicado el 4-dic-2026 | IPP de producción nacional (total, agricultura, minería, industria) jun-1999 a nov-2026 (base dic-2014 = 100); nov-2026 es provisional | Indexación de materias primas, esmaltes, empaque, mantenimiento y gas |
| `eam_2024_anexos_239x.csv` (crudos: `anex-EAM-2024.xlsx`, `anex-EAM-desagregacion-2024.xlsx`) | DANE, Encuesta Anual Manufacturera 2024p, anexos por clase industrial (cuadros 3.1, 5.1, 5.8 y 5.18) | Producción bruta, consumo intermedio, materias primas, energía eléctrica, otros energéticos, costos laborales de producción y depreciación de las clases CIIU 2391 a 2399, en miles de pesos | Estructura de costos (participaciones) que calibra las plantas sintéticas |

Los `.xlsx` originales se descargan en `data/raw/` pero no se versionan (pesan varios MB); los CSV
limpios sí, para que el proyecto corra sin conexión y en la integración continua.

### Microdatos de la EAM (opcional, descarga manual)

`src/calibrar_eam.py` prefiere los microdatos anonimizados de la EAM 2024 si los encuentra en
`data/raw/eam/`. Se descargan a mano desde el
[catálogo de microdatos del DANE](https://microdatos.dane.gov.co/index.php/catalog/888): requieren
registro y aceptar los términos de uso. Variables usadas, según el diccionario de datos:
`ciiu4`, `CONSMATE`, `c3r19c3`, `TOTALV`, `c3r10pt`, `c3r10c1`, `DEPRECIA` y `CONSIN2`.

### Licencias y términos de uso

- **DANE:** la información estadística publicada en dane.gov.co es pública y su reutilización
  exige citar la fuente. Los microdatos tienen términos propios que se aceptan al descargarlos;
  por eso no se incluyen en el repositorio.
- **XM:** la información del mercado de energía mayorista que XM publica en su API y en Sinergox
  es pública; se cita la fuente. Revisa los términos vigentes en el portal de XM antes de
  reutilizarla con fines comerciales.

Este repositorio solo redistribuye extractos agregados y cita cada fuente.

## Datos procesados (`data/processed/`)

| Archivo | Cómo se obtiene |
|---|---|
| `precio_energia_mensual.csv` | Promedio mensual del precio de bolsa + margen fijo de 320 COP/kWh (supuesto). El precio presupuestado del año Y es el promedio de bolsa de ene a oct de Y-1 + el mismo margen. |
| `indices_precios.csv` | Factores de precio real y presupuestado con base dic-2024 = 1, para IPC, IPP industria y salarios. |
| `estructura_costos_eam.csv` | Participaciones de costo por clase 239x y la calibración usada (clases 2392 y 2393). |

## Datos sintéticos (`data/*.csv`)

Plantas, centros de costo, cuentas, presupuesto, real, producción, consumos e inventario de
**Cerámicas Andinas S.A.S.**, una empresa ficticia. Los genera `src/generar_datos.py` con semilla
fija. No representan a ninguna empresa real. Los supuestos están en `config.yaml`, marcados
como tales.
