"""Registro de auditoria em JSONL (sem segredos). Fonte de evidência da APLICAÇÃO,
independente do texto gerado pelo modelo."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SEGREDO = re.compile(r"(senha|password|token|segredo|secret|api[_-]?key)", re.I)


def _limpar(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("[removido]" if _SEGREDO.search(str(k)) else _limpar(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_limpar(v) for v in obj]
    return obj


class Auditor:
    def __init__(self, caminho: Path | None = None):
        self.caminho = Path(caminho) if caminho else None
        if self.caminho:
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.registros: list[dict] = []
        self._seq = 0

    def registrar(self, tipo: str, **campos: Any) -> dict:
        self._seq += 1
        rec = {"seq": self._seq, "ts": datetime.now(timezone.utc).isoformat(), "tipo": tipo, **_limpar(campos)}
        self.registros.append(rec)
        if self.caminho:
            with self.caminho.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec
