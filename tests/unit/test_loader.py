from decimal import Decimal
from pathlib import Path

import pytest

from cotiza.loader import canonicalize_text, load_dataset
from cotiza.models import DataError, FieldStatus, FindingCode, Money, Power, Severity

ROOT = Path(__file__).parents[2]

SUPPLIERS = "supplier_id,name\nS1,Proveedor A\n"
DOCS_HEADER = "doc_id,supplier_id,filename\n"
REQUIREMENTS = "requirement_id,field,operator,value,unit,regime\nR1,power,>=,1200,kW,COP\n"
FX = "rate_id,from_ccy,to_ccy,rate,source,note\nFX1,EUR,USD,1.10,enunciado,tasa ficticia\n"
DOC_A = (
    "Proveedor: Proveedor A\nPotencia: 1.200 kW COP\nPrecio: USD 185.000\n"
    "Entrega: 21 días\nGarantía: 12 meses\n"
)


def build_data(tmp_path: Path, documents: dict[str, bytes], docs_csv: str | None = None) -> Path:
    data = tmp_path / "data"
    (data / "documents").mkdir(parents=True)
    (data / "suppliers.csv").write_text(SUPPLIERS, encoding="utf-8")
    (data / "requirements.csv").write_text(REQUIREMENTS, encoding="utf-8")
    (data / "fx_rates.csv").write_text(FX, encoding="utf-8")
    if docs_csv is None:
        rows = "".join(f"{Path(name).stem},S1,{name}\n" for name in documents)
        docs_csv = DOCS_HEADER + rows
    (data / "documents.csv").write_text(docs_csv, encoding="utf-8")
    for name, content in documents.items():
        (data / "documents" / name).write_bytes(content)
    return data


def test_load_real_dataset() -> None:
    result = load_dataset(ROOT / "data")
    docs = {doc.doc_id: doc for doc in result.documents}
    assert set(docs) == {"A", "A2", "B", "C"}
    power = docs["A"].field("power")
    assert power is not None and isinstance(power.value, Power)
    assert power.value.value == Decimal("1200")
    assert power.evidence.file == "offer_A.txt" and power.evidence.line_no == 2
    price_c = docs["C"].field("price")
    assert price_c is not None and price_c.value == Money(Decimal("170000"), "EUR")
    assert docs["B"].field("warranty").status is FieldStatus.MISSING  # type: ignore[union-attr]
    # Etiqueta presente pero vacía también es MISSING.
    assert docs["C"].field("warranty").status is FieldStatus.MISSING  # type: ignore[union-attr]
    assert result.requirements[0].value == Decimal("1200")
    assert result.fx_rates[0].rate == Decimal("1.10")
    assert result.findings == ()


def test_canonicalize_text_ignores_crlf_blanks_and_case() -> None:
    crlf = DOC_A.replace("\n", "\r\n").upper().encode("utf-8").decode("utf-8")
    assert canonicalize_text(crlf) == canonicalize_text(DOC_A)
    assert canonicalize_text("a  b\n\n c ") == "a b\nc"


@pytest.mark.parametrize(
    ("content", "field", "status"),
    [
        (DOC_A.replace("USD 185.000", "mucho dinero"), "price", FieldStatus.PARSE_ERROR),
        (DOC_A.replace("USD 185.000", "US$ 185.000"), "price", FieldStatus.PARSE_ERROR),
        (DOC_A.replace("1.200 kW COP", "1.200"), "power", FieldStatus.PARSE_ERROR),
        (DOC_A.replace("USD 185.000", "USD 1,200.50"), "price", FieldStatus.PARSE_ERROR),
    ],
)
def test_field_parse_errors(tmp_path: Path, content: str, field: str, status: FieldStatus) -> None:
    data = build_data(tmp_path, {"offer_X.txt": content.encode("utf-8")}, None)
    # build_data usa el nombre de archivo como doc_id; renombramos la fila
    doc = load_dataset(data).documents[0]
    parsed = doc.field(field)
    assert parsed is not None and parsed.status is status


def test_gbp_price_parses_without_fx(tmp_path: Path) -> None:
    content = DOC_A.replace("USD 185.000", "GBP 100.000")
    data = build_data(tmp_path, {"X": content.encode("utf-8")})
    doc = load_dataset(data).documents[0]
    price = doc.field("price")
    assert price is not None and price.value == Money(Decimal("100000"), "GBP")


def test_empty_file_marks_all_required_missing(tmp_path: Path) -> None:
    data = build_data(tmp_path, {"X": b""})
    doc = load_dataset(data).documents[0]
    assert doc.readable
    for name in ("power", "price", "delivery", "warranty"):
        field = doc.field(name)
        assert field is not None and field.status is FieldStatus.MISSING


def test_non_utf8_file_is_unreadable_and_does_not_stop_others(tmp_path: Path) -> None:
    data = build_data(
        tmp_path,
        {"bad.txt": b"\xff\xfe no utf8", "good.txt": DOC_A.encode("utf-8")},
        DOCS_HEADER + "BAD,S1,bad.txt\nGOOD,S1,good.txt\n",
    )
    result = load_dataset(data)
    docs = {doc.doc_id: doc for doc in result.documents}
    assert not docs["BAD"].readable
    assert docs["GOOD"].readable
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.code is FindingCode.UNREADABLE_DOCUMENT
    assert finding.severity is Severity.ERROR
    assert finding.doc_id == "BAD"


def test_repeated_field_distinct_values_is_parse_error(tmp_path: Path) -> None:
    content = DOC_A + "Precio: USD 999\n"
    data = build_data(tmp_path, {"X": content.encode("utf-8")})
    doc = load_dataset(data).documents[0]
    price = doc.field("price")
    assert price is not None and price.status is FieldStatus.PARSE_ERROR


def test_repeated_field_equal_values_keeps_first(tmp_path: Path) -> None:
    content = DOC_A + "Precio: USD 185.000\n"
    data = build_data(tmp_path, {"X": content.encode("utf-8")})
    doc = load_dataset(data).documents[0]
    price = doc.field("price")
    assert price is not None and price.status is FieldStatus.PARSED
    assert price.evidence.line_no == 3


def test_filename_escape_is_data_error(tmp_path: Path) -> None:
    data = build_data(tmp_path, {}, DOCS_HEADER + "X,S1,../x.txt\n")
    with pytest.raises(DataError):
        load_dataset(data)


def test_unknown_supplier_fk_is_data_error(tmp_path: Path) -> None:
    data = build_data(tmp_path, {"x.txt": DOC_A.encode("utf-8")}, DOCS_HEADER + "X,S9,x.txt\n")
    with pytest.raises(DataError):
        load_dataset(data)


def test_case_insensitive_labels_and_unknown_ignored(tmp_path: Path) -> None:
    content = DOC_A.replace("Potencia:", "POTENCIA:").replace(
        "Garantía: 12 meses", "garantia: 12 meses\nColor: rojo"
    )
    data = build_data(tmp_path, {"X": content.encode("utf-8")})
    doc = load_dataset(data).documents[0]
    assert doc.field("power").status is FieldStatus.PARSED  # type: ignore[union-attr]
    assert doc.field("warranty").status is FieldStatus.PARSED  # type: ignore[union-attr]
