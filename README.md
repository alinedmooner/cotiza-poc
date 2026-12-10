# cotiza

PoC que procesa cotizaciones de proveedores **sin inventar datos**: detecta duplicados y faltantes, compara solo lo comparable y deja cada decisión registrada. Los borradores de consulta se generan, pero **nunca se envían**.

Requisitos: Python 3.13 y [uv](https://docs.astral.sh/uv/).

## Instalar y ejecutar

bash:

```bash
uv sync
uv run cotiza run --data data --out out
```

PowerShell:

```powershell
uv sync
uv run cotiza run --data data --out out
```

La ejecución termina bien (código 0) aunque haya hallazgos de negocio; el código 2 indica un error fatal de datos o de configuración.

## Qué es y cómo funciona

Comparar cotizaciones parece trivial hasta que una viene en kVA y otra en kW, una omite la garantía y otra es la copia exacta de una anterior. La comparación habitual «resuelve» eso asumiendo equivalencias y completando huecos: decide con datos inventados. **cotiza se niega a inventar**: si un dato falta, es ambiguo o no es comparable, lo dice y sigue, en lugar de adivinarlo.

Procesa las ofertas en cinco etapas —**leer, normalizar, verificar, evaluar/comparar y registrar**— sin dependencias de ejecución:

1. Lee las tablas CSV y los documentos guardando la fuente exacta de cada dato (`archivo:línea`).
2. Detecta duplicados y datos faltantes o con formato no válido.
3. Evalúa la potencia solo si unidad y régimen coinciden con el requisito; si no, queda `UNVERIFIABLE` y nunca se convierte con un factor asumido.
4. Convierte monedas solo con una tasa directa registrada y compara por criterio (precio, entrega, garantía), sin puntaje global.
5. Registra cada decisión en un log con hash encadenado y genera borradores de consulta que **nunca se envían**.

## Los documentos de la demo

Los datos de `data/` son ficticios. El requisito a cumplir es **R1: potencia ≥ 1.200 kW en régimen COP**.

| Doc | Proveedor | Qué trae | Resultado |
|---|---|---|---|
| **A** | Proveedor A | 1.200 kW COP · USD 185.000 · 21 días · garantía 12 meses | Activo, `PASS`, elegible para comparar |
| **A2** | Proveedor A | Copia exacta de A | `DUPLICATE_DOCUMENT`: se excluye por completo |
| **B** | Proveedor B | 1.500 kVA PRP · USD 160.000 · 14 días · sin línea de garantía | Activo, `UNVERIFIABLE` (kVA≠kW, PRP≠COP), no elegible; su precio se lista sin posición |
| **C** | Proveedor C | 1.250 kW COP · EUR 170.000 · 35 días · garantía vacía | Activo, `PASS`; 187.000,00 USD (170.000 × 1,10, tasa `FX1`); le falta la garantía |

Comparando solo A y C: A es 2.000 USD más barata y entrega 14 días antes. La garantía no se puede comparar porque solo la informa A. La conclusión honesta no es «gana A», sino **«A lidera en lo comparable; la decisión final requiere la respuesta de B y C»**, y para eso quedan generados los borradores de consulta de B y C.

## Dataset amplio para pruebas

`data-extended/` trae 8 proveedores y 14 documentos que cubren todos los bordes de las reglas (umbral exacto y fallo por 0,01, kVA, regímenes distintos o ausentes, duplicado con variaciones de formato, copia de otro proveedor, GBP sin tasa, errores de formato y empates en los rankings). Se ejecuta igual y la suite lo afirma en `tests/integration/test_pipeline_extended.py`:

```bash
uv run cotiza run --data data-extended --out out-extended
```

## Qué genera y cómo leerlo

Todo queda en la carpeta indicada con `--out`:

| Archivo | Qué es |
|---|---|
| `report.md` | El reporte completo: datos extraídos con su fuente (`archivo:línea`), duplicados, faltantes, evaluación, comparación y qué no se puede concluir. |
| `decisions.jsonl` | Una línea por decisión, con el `seq` que cita el reporte y un hash encadenado para detectar alteraciones simples. |
| `drafts/consulta_<doc>.md` | Borrador de consulta por proveedor con dudas (aquí, B y C). Lleva la cabecera `BORRADOR – NO ENVIADO`. |

Para entender el porqué de cada decisión técnica, lee [docs/decisiones.md](docs/decisiones.md).

## Desarrollo

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest
```
