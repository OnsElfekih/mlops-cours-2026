"""Vérification des statuts HTTP rédigés par le modèle, sans second appel au LLM."""

import re
from http import HTTPStatus

from config import NO_ANSWER

PHRASES = {status.phrase.lower(): status.value for status in HTTPStatus}
STATUS = re.compile(r"\b([1-5]\d{2})[ \t]+(" + "|".join(map(re.escape, PHRASES)) + r")\b", re.I)
COMMAND = re.compile(r"```(?:bash|sh|shell)\n([^\n]+)\n```")


def grounded_answer(answer: str, docs) -> str:
    """En cas d'erreur, ne restituer que des éléments déjà présents dans les sources."""
    claims = STATUS.findall(answer)
    if not claims:
        return answer
    evidence = {
        (int(code), phrase.lower())
        for doc in docs
        for code, phrase in STATUS.findall(doc.page_content)
        if PHRASES[phrase.lower()] == int(code)
    }
    if all((int(code), phrase.lower()) in evidence for code, phrase in claims):
        return answer
    # Une seule interprétation possible, sinon pas de correction automatique.
    if len(evidence) != 1 or len(claims) != 1:
        return NO_ANSWER
    code, phrase = next(iter(evidence))
    if claims[0][1].lower() != phrase:
        return NO_ANSWER
    status = f"{code} {HTTPStatus(code).phrase}"
    for doc in docs:
        if status.lower() not in doc.page_content.lower():
            continue
        for command in COMMAND.findall(doc.page_content):
            if command in answer:
                return f"Commande documentée : `{command}`. Statut HTTP attendu : `{status}`."
    return f"Statut HTTP documenté : `{status}`."
