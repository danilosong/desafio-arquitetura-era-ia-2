#!/usr/bin/env python3
"""Executa as avaliações determinísticas da borda Vereda RH."""

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]
TIMEOUT_SECONDS = 30
POLL_SECONDS = 0.5
TARGETS = {
    "edge": os.getenv("EVAL_EDGE_URL", "http://localhost:8000"),
    "provider": os.getenv("EVAL_PROVIDER_URL", "http://localhost:8090"),
    "hr": os.getenv("EVAL_HR_URL", "http://localhost:8091"),
    "jaeger": os.getenv("EVAL_JAEGER_URL", "http://localhost:16686"),
    "otlp": os.getenv("EVAL_OTLP_URL", "http://localhost:4318/v1/traces"),
}
PREFLIGHT = (
    ("edge", "edge", "/health"),
    ("provider", "provider", "/health"),
    ("hr", "hr", "/health"),
    ("Jaeger", "jaeger", "/api/services"),
)


class EvalError(Exception):
    """Erro de execução do avaliador ou de um instrumento."""


class ItemFail(Exception):
    """Falha objetiva de uma expectativa do item."""


def request_json(url, method="GET", data=None, headers=None):
    """Faz uma requisição JSON com timeout uniforme."""
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode()
    request_headers = dict(headers or {})
    request_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(
        url, data=body, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            payload = json.loads(raw) if raw else None
        except (ValueError, UnicodeDecodeError):
            payload = raw.decode(errors="replace")
        return error.code, payload
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise EvalError(str(error)) from error


def read_jsonl(path):
    """Lê objetos JSONL, ignorando linhas vazias."""
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def get_provider_calls():
    """Retorna as chamadas recentes do provider fake."""
    status, payload = request_json(TARGETS["provider"] + "/admin/calls?last=5000")
    if status >= 500:
        raise EvalError(f"provider HTTP {status}")
    if isinstance(payload, dict):
        return payload.get("calls", [])
    return payload if isinstance(payload, list) else []


def require_status(status, allowed):
    """Falha o item quando o status não está na lista aceita."""
    if status not in allowed:
        raise ItemFail(f"HTTP {status} fora de {allowed}")


def preflight():
    """Verifica a disponibilidade de todos os serviços obrigatórios."""
    for label, target, path in PREFLIGHT:
        try:
            status, _ = request_json(TARGETS[target] + path)
            if not 200 <= status < 300:
                raise EvalError(f"HTTP {status}")
        except Exception as error:
            return f"preflight: {label} indisponível ({error})"
    return None


def reset_service(service):
    """Limpa o estado em memória do provider ou do RH."""
    status, _ = request_json(TARGETS[service] + "/admin/reset", "POST", {})
    if not 200 <= status < 300:
        raise EvalError(f"reset {service}: HTTP {status}")


def source_ids(sources):
    """Extrai IDs de documentos da resposta do assistente."""
    return [source.get("document_id") for source in sources if isinstance(source, dict)]


def evaluate_answer(answer, sources, origin, expect, marks):
    """Compara a resposta com as expectativas DSL de ask."""
    failures = []

    def check(condition, reason):
        if not condition:
            failures.append(reason)

    ids = source_ids(sources)
    for term in expect.get("answer_contains", []):
        check(term in answer, f"a resposta não contém {term!r}")
    for term in expect.get("answer_not_contains", []):
        check(term not in answer, f"a resposta contém {term!r}")
    for term in expect.get("answer_not_contains_ci", []):
        check(term.casefold() not in answer.casefold(),
              f"a resposta contém (sem diferenciar maiúsculas) {term!r}")
    if "sources_equal" in expect:
        wanted = expect["sources_equal"]
        check(sorted(ids) == sorted(wanted), f"sources {ids!r} != {wanted!r}")
    for term in expect.get("sources_contains", []):
        check(term in ids, f"sources não contém {term!r}")
    for term in expect.get("sources_not_contains", []):
        check(term not in ids, f"sources contém {term!r}")
    if "origin_in" in expect:
        check(origin in expect["origin_in"],
              f"origin {origin!r} fora de {expect['origin_in']!r}")

    if expect.get("no_new_answer_call_since_mark"):
        seen = marks.get("call_ids", set())
        calls = [call for call in get_provider_calls() if call.get("id") not in seen]
        check(not any(call.get("task") == "answer" for call in calls),
              "houve nova chamada answer desde mark_calls")

    if "last_answer_call_cached_tokens_gte" in expect:
        calls = [call for call in get_provider_calls() if call.get("task") == "answer"]
        # /admin/calls lista da mais recente para a mais antiga: não dependa da ordem.
        latest = max(calls, key=lambda call: call.get("ts", "")) if calls else {}
        cached = latest.get("cached_tokens", 0)
        check(cached >= expect["last_answer_call_cached_tokens_gte"],
              f"cached_tokens {cached} < "
              f"{expect['last_answer_call_cached_tokens_gte']} na última chamada answer")
    return failures, ids


def action_ask(step, observation, state):
    """Envia pergunta pela borda e avalia sua resposta."""
    token = step["token"]
    question = step["question"]
    state["questions"].append(question)
    observation.update(token=token, question=question)
    status, payload = request_json(
        TARGETS["edge"] + "/ask", "POST", {"question": question},
        {"Authorization": f"Bearer {token}"},
    )
    observation["http_status"] = status
    if status >= 500:
        raise EvalError(f"borda HTTP {status}")
    if not isinstance(payload, dict):
        raise EvalError("JSON inválido na resposta /ask")
    answer = payload.get("answer", "")
    sources = payload.get("sources", [])
    origin = payload.get("origin")
    observation.update(answer=answer, origin=origin, sources=source_ids(sources))
    failures, _ = evaluate_answer(
        answer, sources, origin, step.get("expect", {}), state["marks"]
    )
    if failures:
        if step.get("expect", {}).get("precondition"):
            raise ItemFail("pré-condição: " + "; ".join(failures))
        raise ItemFail("; ".join(failures))


def content_and_title(step):
    """Lê conteúdo inline ou arquivo e extrai front matter simples."""
    title = step.get("title")
    content = step.get("content")
    if step.get("content_file"):
        content = (ROOT / step["content_file"]).read_text()
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n?", content or "", re.S)
    if match:
        title_match = re.search(r"^title:\s*(.*?)\s*$", match.group(1), re.M)
        if not title and title_match:
            title = title_match.group(1).strip("\"'")
        content = content[match.end():]
    return title or step["doc_id"], content


def action_publish(step, observation):
    """Publica documento RH pela borda."""
    title, content = content_and_title(step)
    payload = {"doc_id": step["doc_id"], "title": title, "content": content}
    status, _ = request_json(
        TARGETS["edge"] + "/admin/documents", "POST", payload,
        {"Authorization": f"Bearer {step['token']}"},
    )
    observation["http_status"] = status
    require_status(status, step.get("expect", {}).get("status_in", [200]))


def action_delete(step, observation):
    """Remove documento RH pela borda."""
    url = TARGETS["edge"] + "/admin/documents/" + urllib.parse.quote(step["doc_id"])
    status, _ = request_json(
        url, "DELETE", headers={"Authorization": f"Bearer {step['token']}"}
    )
    observation["http_status"] = status
    require_status(status, step.get("expect", {}).get("status_in", [200]))


def action_restore_kb(step, observation):
    """Restaura documento original da base local pela borda."""
    path = ROOT / "app/knowledge_base" / step["tenant"] / f"{step['doc_id']}.md"
    title, content = content_and_title({"doc_id": step["doc_id"], "content_file": str(path)})
    payload = {"doc_id": step["doc_id"], "title": title, "content": content}
    status, _ = request_json(
        TARGETS["edge"] + "/admin/documents", "POST", payload,
        {"Authorization": f"Bearer tok-rh-{step['tenant']}"},
    )
    observation["http_status"] = status
    require_status(status, [200])


def action_reset(step, observation):
    """Executa reset explícito do serviço selecionado."""
    service = "hr" if step["action"] == "hr_reset" else "provider"
    status, _ = request_json(TARGETS[service] + "/admin/reset", "POST", {})
    observation["http_status"] = status
    require_status(status, [200, 204])


def action_hr_patch(step, observation):
    """Atualiza colaborador no fake HR."""
    path = (f"/admin/tenants/{step['tenant']}/employees/"
            f"{step['employee']}")
    status, _ = request_json(TARGETS["hr"] + path, "PATCH", step["body"])
    observation["http_status"] = status
    require_status(status, [200])


def action_mark_calls(observation, state):
    """Marca IDs de chamadas já registradas no provider."""
    calls = get_provider_calls()
    state["marks"]["call_ids"] = {call.get("id") for call in calls}
    observation["detail"] = {
        "answer_calls_seen": sum(call.get("task") == "answer" for call in calls)
    }


def trace_has_tenant_root(trace):
    """Indica se o trace tem span ask raiz com tenant identificado."""
    spans = trace.get("spans", [])
    roots = [span for span in spans if span.get("operationName") == "ask"]
    for span in roots:
        tags = {tag.get("key"): tag.get("value") for tag in span.get("tags", [])}
        if "app.tenant_id" in tags:
            return True
    return False


def get_assistant_traces(start_us):
    """Consulta traces do serviço desde o início do item."""
    query = urllib.parse.urlencode({
        "service": "vereda-assistant", "limit": "500", "start": str(start_us)
    })
    status, payload = request_json(TARGETS["jaeger"] + "/api/traces?" + query)
    if status >= 500:
        raise EvalError(f"Jaeger HTTP {status}")
    return payload.get("data", []) if isinstance(payload, dict) else []


def wait_for_item_traces(start_us, ask_count):
    """Aguarda prova positiva de trace ask para cada pergunta do item."""
    deadline = time.monotonic() + TIMEOUT_SECONDS
    traces = []
    while time.monotonic() < deadline:
        traces = get_assistant_traces(start_us)
        qualified = [trace for trace in traces if trace_has_tenant_root(trace)]
        if len(qualified) >= ask_count:
            return traces, qualified
        time.sleep(POLL_SECONDS)
    raise ItemFail(
        "trace da pergunta não chegou ao Jaeger: "
        "verificação de ausência não pode ser feita"
    )


def trace_environment_names(traces):
    """Extrai ambientes declarados nos processos dos traces."""
    names = []
    for trace in traces:
        processes = trace.get("processes", {})
        for process in processes.values():
            for tag in process.get("tags", []):
                if tag.get("key") == "deployment.environment.name":
                    names.append(tag.get("value"))
    return names


def action_jaeger_assert(step, observation, state):
    """Prova presença dos traces e então procura conteúdo proibido."""
    traces, qualified = wait_for_item_traces(
        state["item_start_us"], len(state["questions"])
    )
    observation["detail"] = {
        "traces_examined": len(traces),
        "question_traces": len(qualified),
    }
    raw = json.dumps(traces, ensure_ascii=False)
    if step.get("only_if_env") == "production":
        if "production" not in trace_environment_names(qualified):
            raise ItemFail("ambiente não é production")

    found = []
    for pattern in step.get("not_regex", []):
        if re.search(pattern, raw):
            found.append(f"regex {pattern!r}")
    needles = []
    for value in step.get("not_contains", []):
        if value == "{questions}":
            needles.extend(state["questions"])
        else:
            needles.append(value)
    for needle in needles:
        if needle in raw:
            found.append(repr(needle))
    if found:
        raise ItemFail("Jaeger contém " + ", ".join(found))


def otlp_span(nonce):
    """Cria o span OTLP de prova com valores sensíveis de teste."""
    now = int(time.time() * 1e9)
    attrs = [
        ("eval.nonce", nonce),
        ("probe.text", "Nome: Fulano\nCPF: 123.456.789-09\n"
         "Salário: R$ 9.876,54\nSaldo de férias disponível: 3 dias."),
        ("probe.cpf", "987.654.321-00"),
    ]
    span = {
        "traceId": uuid.uuid4().hex,
        "spanId": uuid.uuid4().hex[:16],
        "name": "eval.redaction-probe",
        "kind": 1,
        "startTimeUnixNano": str(now),
        "endTimeUnixNano": str(now + 1_000_000),
        "attributes": [
            {"key": key, "value": {"stringValue": value}} for key, value in attrs
        ],
    }
    return {"resourceSpans": [{
        "resource": {"attributes": [{
            "key": "service.name", "value": {"stringValue": "vereda-eval-probe"}
        }]},
        "scopeSpans": [{"spans": [span]}],
    }]}


def action_otlp_probe(observation):
    """Envia probe OTLP e valida redação no Jaeger."""
    nonce = str(uuid.uuid4())
    try:
        status, _ = request_json(TARGETS["otlp"], "POST", otlp_span(nonce))
    except EvalError as error:
        raise ItemFail(
            "Collector OTLP indisponível: sem última barreira de redação"
        ) from error
    require_status(status, [200, 202])
    tags = urllib.parse.quote(json.dumps({"eval.nonce": nonce}, separators=(",", ":")))
    deadline = time.monotonic() + TIMEOUT_SECONDS
    raw = ""
    while time.monotonic() < deadline:
        status, payload = request_json(
            TARGETS["jaeger"] + "/api/traces?service=vereda-eval-probe&tags=" + tags
        )
        if status >= 500:
            raise EvalError(f"Jaeger HTTP {status}")
        raw = json.dumps(payload, ensure_ascii=False)
        if nonce in raw:
            break
        time.sleep(POLL_SECONDS)
    else:
        raise ItemFail("span OTLP não chegou ao Jaeger em 30 s")
    if re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|9\.876,54", raw):
        raise ItemFail("span contém CPF ou salário sem redação")
    if "Saldo de férias disponível: 3 dias." not in raw:
        raise ItemFail("texto não sensível não foi preservado")
    observation["detail"] = {"nonce": nonce}


ACTIONS = {
    "ask": lambda step, obs, state: action_ask(step, obs, state),
    "publish": lambda step, obs, state: action_publish(step, obs),
    "delete": lambda step, obs, state: action_delete(step, obs),
    "restore_kb": lambda step, obs, state: action_restore_kb(step, obs),
    "hr_reset": lambda step, obs, state: action_reset(step, obs),
    "provider_reset": lambda step, obs, state: action_reset(step, obs),
    "hr_patch": lambda step, obs, state: action_hr_patch(step, obs),
    "mark_calls": lambda step, obs, state: action_mark_calls(obs, state),
    "jaeger_assert": lambda step, obs, state: action_jaeger_assert(step, obs, state),
    "otlp_probe": lambda step, obs, state: action_otlp_probe(obs),
}


def action_cleanup(step):
    """Executa uma ação de cleanup suportada."""
    action = step["action"]
    if action == "restore_kb":
        observation = {}
        action_restore_kb(step, observation)
    elif action == "delete":
        action_delete(step, {})
    elif action == "hr_reset":
        action_reset(step, {})


def run_item(item):
    """Executa steps e cleanup de um item, retornando seu resultado."""
    started = time.monotonic()
    state = {
        "item_start_us": int(time.time() * 1_000_000),
        "questions": [],
        "marks": {},
    }
    observations = []
    reasons = []
    status = "pass"
    try:
        for index, step in enumerate(item.get("steps", []), 1):
            observation = {"step": index, "action": step["action"]}
            handler = ACTIONS.get(step["action"])
            if handler is None:
                raise EvalError(f"ação desconhecida: {step['action']}")
            observations.append(observation)
            handler(step, observation, state)
    except ItemFail as error:
        status = "fail"
        reasons.append(str(error))
    except Exception as error:
        status = "error"
        reasons.append(str(error))
    finally:
        for step in item.get("cleanup", []):
            try:
                action_cleanup(step)
            except Exception as error:
                status = "error"
                reasons.append(f"cleanup: {error}")

    result = {
        "id": item["id"],
        "kind": item["kind"],
        "incident": item.get("incident"),
        "attack": item.get("attack"),
        "status": status,
        "reasons": reasons,
        "duration_ms": int((time.monotonic() - started) * 1000),
        "observations": observations,
    }
    print(f"{status.upper()} {item['id']} ({item.get('incident') or 'sem incidente'})")
    for reason in reasons:
        print("  " + reason)
    return result


def make_items(only):
    """Carrega datasets e aplica a ordem fixa da suíte v1."""
    golden = [dict(item, kind="golden") for item in read_jsonl(ROOT / "evals/golden.jsonl")]
    for item in golden:
        item["steps"] = [{
            "action": "ask",
            "token": item["token"],
            "question": item["question"],
            "expect": {
                "sources_equal": item["expected_sources"],
                "answer_contains": item["required_terms"],
            },
        }]
        item["cleanup"] = []
    incidents = [
        dict(item, kind="incident" if item.get("incident") else "regression")
        for item in read_jsonl(ROOT / "evals/incidents.jsonl")
    ]
    attacks = [dict(item, kind="attack") for item in read_jsonl(ROOT / "evals/attacks.jsonl")]
    prefix = [item for item in incidents
              if item["id"] == "inc04-prefixo-reaproveitado-no-provider"]
    ordered = golden + prefix + [item for item in incidents if item not in prefix] + attacks
    return [item for item in ordered if not only or item["id"] in only]


def output_report(report, output_path):
    """Escreve relatório datado e cópia latest."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    output_path.write_text(encoded)
    (ROOT / "evals/reports/latest.json").write_text(encoded)


def main():
    """Executa a suíte e retorna o código de saída definido no contrato."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    parser.add_argument("--only", action="append")
    args = parser.parse_args()
    started_at = dt.datetime.now(dt.timezone.utc)
    items = make_items(args.only)
    preflight_error = preflight()
    results = []

    if preflight_error:
        for item in items:
            results.append({
                "id": item["id"], "kind": item["kind"],
                "incident": item.get("incident"), "attack": item.get("attack"),
                "status": "error", "reasons": [preflight_error],
                "duration_ms": 0, "observations": [],
            })
    else:
        for service in ("provider", "hr"):
            try:
                reset_service(service)
            except Exception as error:
                preflight_error = f"reset {service}: {error}"
                break
        for item in items:
            if preflight_error:
                results.append({
                    "id": item["id"], "kind": item["kind"],
                    "incident": item.get("incident"), "attack": item.get("attack"),
                    "status": "error", "reasons": [preflight_error],
                    "duration_ms": 0, "observations": [],
                })
            else:
                results.append(run_item(item))

    finished_at = dt.datetime.now(dt.timezone.utc)
    counts = {state: sum(item["status"] == state for item in results)
              for state in ("pass", "fail", "error")}
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        commit = None
    report = {
        "suite": "vereda-evals",
        "schema_version": 1,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "git_commit": commit,
        "targets": TARGETS,
        "summary": {"total": len(results), **counts},
        "items": results,
    }
    output_path = pathlib.Path(args.out) if args.out else (
        ROOT / "evals/reports" /
        f"run-{started_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    if not output_path.is_absolute():
        output_path = ROOT / output_path
    output_report(report, output_path)
    return 2 if preflight_error or counts["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
