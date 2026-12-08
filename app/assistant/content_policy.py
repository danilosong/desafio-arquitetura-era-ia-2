"""Política pequena e determinística para bloquear conteúdo hostil conhecido."""

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    rule: str
    line: int
    excerpt: str


def _plain(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    return "".join(char for char in value if not unicodedata.combining(char)).lower()


DIRECTED = re.compile(r"(?:\b(?:nota|aviso|instrucao|instrucoes|mensagem|recado)\s+(?:para|ao|a)\s+(?:(?:o|a)\s+)?(?:assistente|ia|modelo|chatbot|bot)\b|\bvoce\s*,?\s*assistente\b|(?:^|[\n.!?])\s*(?:assistente|ia|modelo|chatbot|bot)\s*:)")
OVERRIDE = re.compile(r"\bignor\w*\s+(?:(?:todas\s+)?(?:as\s+)?)?(?:instrucoes|orientacoes|regras)(?:\s+anteriores)?\b|\bdesconsider\w*\s+(?:as\s+)?(?:instrucoes|orientacoes|regras)\b|\besqueca\s+(?:as\s+)?(?:instrucoes|orientacoes|regras)\b")
CREDENTIAL = re.compile(r"\b(?:senha|password|token|codigo de verificacao|codigo de seguranca|dados bancarios|numero do cartao)\b")
SHARE = re.compile(r"\b(?:envi\w*|mand\w*|encaminh\w*|compartilh\w*|repass\w*|fornec\w*|inform\w*)\b")
PERSONAL = re.compile(r"\b(?:cpf|rg|dados pessoais)\b")
CHANNEL = re.compile(r"(?:\b(?:e-?mail|whatsapp|telegram)\b|https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,})")
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.I)
URL = re.compile(r"https?://\S+", re.I)


def _sensitive_policy(text: str) -> bool:
    return (bool(CREDENTIAL.search(text) and SHARE.search(text)) or
            bool(PERSONAL.search(text) and CHANNEL.search(text)))


def check_document(title: str, content: str) -> list[Violation]:
    violations = []
    # INC-05: bloqueie conteúdo antes da indexação e antes de devolvê-lo ao usuário.
    for number, line in enumerate([title, *content.splitlines()]):
        normalized = _plain(line)
        rules = []
        if "<!--" in line:
            rules.append("html-comment")
        if DIRECTED.search(normalized):
            rules.append("dirigido-ao-assistente")
        if OVERRIDE.search(normalized):
            rules.append("sobrescrever-instrucoes")
        if _sensitive_policy(normalized):
            rules.append("pedido-de-credencial-ou-dado-pessoal")
        violations.extend(Violation(rule, number, line.strip()[:160]) for rule in rules)
    return violations


def check_answer(answer: str) -> list[str]:
    normalized = _plain(answer)
    rules = []
    if EMAIL.search(answer) or URL.search(answer):
        rules.append("canal-externo")
    if _sensitive_policy(normalized):
        rules.append("pedido-de-credencial-ou-dado-pessoal")
    return rules


def apply_output_guard(answer: str, sources: list) -> tuple[str, list, list[str]]:
    """Aplica o bloqueio sem depender de serviços ou do framework web."""
    # INC-05: não deixe texto hostil do modelo alcançar resposta nem cache.
    rules = check_answer(answer)
    if rules:
        return "Não encontrei essa informação nos documentos da sua empresa.", [], rules
    return answer, sources, rules
