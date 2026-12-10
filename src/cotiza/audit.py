"""Log de decisiones en JSONL con hash encadenado (detección simple de alteraciones)."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from cotiza.models import Decision

Clock = Callable[[], datetime]

ZERO_HASH = "0" * 64


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _ts_utc(moment: datetime) -> str:
    aware = moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
    return aware.astimezone(UTC).isoformat().replace("+00:00", "Z")


def write_decisions(
    path: Path, decisions: tuple[Decision, ...], *, run_id: str, clock: Clock
) -> tuple[dict, ...]:
    """Escribe el log y devuelve los registros con su seq y hash asignados."""
    records: list[dict] = []
    prev_hash = ZERO_HASH
    for seq, decision in enumerate(decisions, start=1):
        record = {
            "seq": seq,
            "run_id": run_id,
            "ts_utc": _ts_utc(clock()),
            "rule_id": decision.rule_id,
            "subject": decision.subject,
            "outcome": decision.outcome,
            "reason": decision.reason,
            "evidence": asdict(decision.evidence) if decision.evidence is not None else None,
            "prev_hash": prev_hash,
        }
        record["hash"] = hashlib.sha256(_canonical(record).encode("utf-8")).hexdigest()
        prev_hash = record["hash"]
        records.append(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(_canonical(record) + "\n" for record in records)
    path.write_text(text, encoding="utf-8", newline="\n")
    return tuple(records)


def verify_chain(path: Path) -> bool:
    """True si seq, prev_hash y hash encajan línea a línea; False ante cualquier alteración."""
    prev_hash = ZERO_HASH
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for expected_seq, line in enumerate(lines, start=1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return False
        if record.get("seq") != expected_seq or record.get("prev_hash") != prev_hash:
            return False
        stored_hash = record.get("hash")
        payload = {key: value for key, value in record.items() if key != "hash"}
        digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
        if stored_hash != digest:
            return False
        prev_hash = stored_hash
    return True
