# Decisiones técnicas

Cada tema ocupa una sección breve: qué se decidió, por qué y qué límite deja.

## Sin dependencias de ejecución

El núcleo usa solo la biblioteca estándar (`csv`, `decimal`, `hashlib`, `pathlib`). En desarrollo solo `pytest` y `ruff`, gestionados con `uv` y `uv.lock` versionado.

**Por qué:** quien evalúa la PoC debe poder reproducirla en minutos; cada herramienta extra es algo más que instalar y entender. La puerta de calidad es una sola: `ruff check`, `ruff format --check` y `pytest`.

## Sin equivalencias de potencia

En el código no existe ningún factor de conversión entre kVA y kW (un test con `ast` comprueba que no aparece esa constante en `src/`). La potencia solo es `PASS`/`FAIL` si unidad y régimen coinciden con el requisito; si no, es `UNVERIFIABLE` y se explica el motivo.

**Por qué:** convertir kVA a kW exige asumir un factor de potencia que el documento no declara. Asumirlo sería inventar el dato que decide la compra.

## Log de decisiones encadenado, y su límite

Cada decisión se escribe en `decisions.jsonl` como JSON canónico con `seq`, `run_id`, marca de tiempo UTC y `hash = sha256(registro sin hash)`, encadenado con `prev_hash`. `verify_chain(path)` comprueba la cadena en tests.

**Límite:** esto detecta alteraciones simples de un archivo ya escrito, nada más. No es una firma digital: quien controle el archivo puede reescribirlo entero y recalcular la cadena. Se documenta para no venderlo como lo que no es.

## IA fuera del núcleo

Ningún componente del núcleo usa IA ni red. Si algún día se añadiera un lector con IA para documentos menos estructurados, entraría solo tras una interfaz de lectura de documentos, sustituyendo al lector actual sin tocar reglas ni reporte.

**Por qué:** las reglas deben ser deterministas y auditables; un modelo no lo es. La frontera está puesta para que esa sustitución no contamine el resto.

## Seguridad

Sin red, sin credenciales, sin `eval`, sin envío de nada. Las rutas de documentos están confinadas a `data/documents/` (una ruta con `..` o absoluta es un error fatal de datos). Los datos del ejemplo son ficticios.

## Manejo de errores

| Fallo | Qué pasa |
|---|---|
| Dato faltante o vacío | Hallazgo `REQUIRED_FIELD_MISSING` y se continúa. |
| Formato raro o ambiguo | `PARSE_ERROR` en ese campo y se continúa; nunca se adivina. |
| Archivo no UTF-8 | `UNREADABLE_DOCUMENT` (ERROR); ese documento queda fuera y los demás siguen. |
| Potencia no comparable | `UNVERIFIABLE` + `POWER_UNVERIFIABLE`; no se convierte. |
| Moneda sin tasa directa | `FX_RATE_MISSING`; el precio no entra en la comparación. |
| Tabla ausente, FK rota o ruta no confinada | Error fatal: el CLI sale con código 2. |

La ejecución termina con código 0 aunque haya hallazgos de negocio: un hallazgo no es un fallo del programa.

## Costos

El núcleo cuesta cero: sin servicios, sin llamadas externas, sin licencias. Una futura lectura con IA tendría tope de llamadas, caché de resultados y la prohibición de usar datos reales sin autorización explícita.

## Glosario

| Sigla | Significado |
|---|---|
| kW | Kilovatio: potencia activa, la que realiza trabajo. |
| kVA | Kilovoltamperio: potencia aparente; no equivale a kW sin conocer el factor de potencia. |
| COP | Régimen continuo (*Continuous Power*). |
| PRP | Régimen principal (*Prime Power*). |
| FP | Factor de potencia: relación entre kW y kVA. Esta PoC no lo asume nunca. |
