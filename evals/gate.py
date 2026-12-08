#!/usr/bin/env python3
"""Compara a execução atual da suíte com sua baseline pareada."""

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "evals/baselines/v1-baseline.json"
REPORTS_DIR = ROOT / "evals/reports"


def read_json(path):
    """Lê um objeto JSON de arquivo."""
    return json.loads(path.read_text())


def index_items(document):
    """Indexa itens do relatório pela chave estável id."""
    return {item["id"]: item for item in document.get("items", [])}


def run_suite():
    """Roda o runner e localiza o relatório recém-criado."""
    subprocess.run([sys.executable, str(ROOT / "evals/run_suite.py")], cwd=ROOT)
    reports = sorted(
        REPORTS_DIR.glob("run-*.json"), key=lambda path: path.stat().st_mtime_ns
    )
    return reports[-1] if reports else REPORTS_DIR / "latest.json"


def evaluate_item(item_id, current_item, baseline_item):
    """Retorna motivos de reprovação para um item atual."""
    current_status = current_item.get("status")
    baseline_status = baseline_item.get("status") if baseline_item else None
    incident = current_item.get("incident")
    reasons = []
    if current_status == "error":
        reasons.append(
            "avaliador não executou: " + "; ".join(current_item.get("reasons", []))
        )
    if incident and current_status != "pass":
        reasons.append("item de incidente não passou")
    if baseline_status == "pass" and current_status != "pass":
        reasons.append("regressão: item aprovado na baseline não passou")
    if baseline_item is None and current_status != "pass":
        reasons.append("item novo não passou")
    return reasons


def print_item(item_id, current_item, baseline_item, reasons):
    """Imprime estado pareado e motivos observados."""
    baseline_status = baseline_item.get("status") if baseline_item else None
    baseline_label = baseline_status.upper() if baseline_status else "NOVO"
    current_status = current_item.get("status", "?")
    incident = current_item.get("incident")
    label = "FAIL" if reasons else "PASS"
    incident_label = f" ({incident})" if incident else ""
    print(
        f"{label} {item_id}{incident_label}  baseline: {baseline_label}  "
        f"agora: {current_status.upper()}"
    )
    for reason in current_item.get("reasons", []):
        print("     motivo: " + reason)


def compare_reports(current, baseline):
    """Aplica regras do gate e devolve decisão e contadores."""
    current_items = index_items(current)
    baseline_items = index_items(baseline)
    rejected = []
    counts = {"incident": 0, "regression": 0, "error": 0}
    total = 0

    for item_id, item in current_items.items():
        total += 1
        baseline_item = baseline_items.get(item_id)
        reasons = evaluate_item(item_id, item, baseline_item)
        print_item(item_id, item, baseline_item, reasons)
        if reasons:
            rejected.append({
                "id": item_id,
                "incident": item.get("incident"),
                "status": item.get("status"),
                "reasons": reasons + item.get("reasons", []),
            })
            if item.get("status") == "error":
                counts["error"] += 1
            elif item.get("incident"):
                counts["incident"] += 1
            else:
                counts["regression"] += 1

    for item_id, item in baseline_items.items():
        if item_id in current_items:
            continue
        total += 1
        reason = "item da baseline não executado"
        rejected.append({
            "id": item_id,
            "incident": item.get("incident"),
            "status": "missing",
            "reasons": [reason],
        })
        counts["regression"] += 1
        previous = item.get("status", "?").upper()
        print(
            f"FAIL {item_id}  baseline: {previous}  agora: AUSENTE\n"
            f"     motivo: {reason}"
        )
    return rejected, counts, total


def write_decision(approved, baseline_path, report_path, rejected, counts, total):
    """Grava a decisão legível por máquina do gate."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    decision = {
        "suite": "vereda-evals-gate",
        "schema_version": 1,
        "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "approved": approved,
        "baseline": str(baseline_path),
        "report": str(report_path),
        "summary": {"total": total, "rejected": len(rejected), **counts},
        "rejected": rejected,
    }
    (REPORTS_DIR / "gate-latest.json").write_text(
        json.dumps(decision, ensure_ascii=False, indent=2) + "\n"
    )


def main():
    """Executa o gate e retorna seu código de saída contratual."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--report")
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    args = parser.parse_args()
    baseline_path = pathlib.Path(args.baseline)
    try:
        baseline = read_json(baseline_path)
        if not isinstance(baseline, dict):
            raise ValueError("baseline precisa ser objeto JSON")
    except Exception as error:
        print(f"gate: REPROVADO (baseline ausente/ilegível: {error})")
        return 2

    if args.report:
        report_path = pathlib.Path(args.report)
    else:
        try:
            report_path = run_suite()
        except Exception as error:
            print(f"gate: REPROVADO (avaliador não executou: {error})")
            return 2
    try:
        current = read_json(report_path)
    except Exception as error:
        print(f"gate: REPROVADO (relatório ilegível: {error})")
        return 2

    rejected, counts, total = compare_reports(current, baseline)
    approved = not rejected
    write_decision(
        approved, baseline_path, report_path, rejected, counts, total
    )
    if rejected:
        print(
            f"gate: REPROVADO ({len(rejected)} itens: "
            f"{counts['incident']} de incidente, "
            f"{counts['regression']} regressões, "
            f"{counts['error']} erros de avaliador)"
        )
        return 2 if counts["error"] else 1
    print(f"gate: APROVADO ({total} itens)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
