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

## Demo breve

Con los datos de ejemplo (`data/`, ficticios) se obtiene este resumen:

- **A**: cumple la potencia pedida (1.200 kW COP) y cuesta 185.000,00 USD.
- **A2**: es una copia exacta de A → duplicado, se excluye.
- **B**: su potencia viene en kVA PRP, así que **no se puede verificar** contra el requisito en kW COP, y no informa garantía. Su precio (160.000,00 USD) se lista, pero sin posición.
- **C**: cumple la potencia y cuesta 187.000,00 USD (170.000 EUR × 1,10, tasa `FX1`), pero su garantía viene vacía.

Comparando solo A y C: A es 2.000 USD más barata y entrega 14 días antes. La garantía no se puede comparar porque solo la informa A, así que la decisión final requiere la respuesta de B y C.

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
