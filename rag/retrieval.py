"""Recherche hybride en lecture seule pour le petit corpus du cours."""

import math
import re
from collections import Counter
from functools import cached_property

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_qdrant import QdrantVectorStore

STOP = frozenset(
    [
        "les",
        "des",
        "une",
        "avec",
        "pour",
        "dans",
        "sur",
        "est",
        "que",
        "qui",
        "quel",
        "quels",
        "quelle",
        "quelles",
        "comment",
        "aux",
        "par",
        "fait",
        "sont",
        "cours",
        "utilise",
        "entre",
        "cette",
        "pourquoi",
        "quand",
    ]
)


def terms(text):
    # « sérialise-t-il » doit retrouver « sérialise », sans casser « train-model ».
    text = re.sub(r"-(?:t-)?(?:il|elle|on|ils|elles)\b", "", text.lower())
    return [t for t in re.findall(r"\w+(?:-\w+)*", text) if len(t) > 2 and t not in STOP]


def is_example(text):
    # Le README du Lab 9 contient des exemples de réponses du golden set.
    return '"ground_truth":' in text


class CourseRetriever(BaseRetriever):
    store: QdrantVectorStore
    k: int = 5

    @cached_property
    def corpus(self):
        """Instantané BM25 en mémoire, renouvelé au redémarrage du processus."""
        rows = []
        frequencies = Counter()
        offset = None
        while True:
            points, offset = self.store.client.scroll(
                collection_name=self.store.collection_name,
                offset=offset,
                limit=256,
                with_payload=True,
                with_vectors=False,
            )
            for point in points:
                text = point.payload["page_content"]
                if is_example(text):
                    continue
                doc = Document(page_content=text, metadata=point.payload["metadata"])
                counts = Counter(terms(text))
                frequencies.update(counts.keys())
                rows.append((point.id, doc, counts, counts.total()))
            if offset is None:
                break
        avg = sum(row[3] for row in rows) / max(len(rows), 1)
        idf = {t: math.log(1 + (len(rows) - n + 0.5) / (n + 0.5)) for t, n in frequencies.items()}
        return rows, avg or 1, idf

    def _get_relevant_documents(self, query, *, run_manager):
        # Fusion par rang : les scores cosinus et BM25 ne sont pas comparables.
        depth = 4 * self.k
        dense = self.store.similarity_search(query, k=depth)
        docs = {d.metadata["_id"]: d for d in dense if not is_example(d.page_content)}
        scores = Counter({key: 1 / (5 + rank) for rank, key in enumerate(docs, 1)})
        rows, avg, idf = self.corpus
        tokens = set(terms(query)) & idf.keys()
        lexical = []
        for key, doc, counts, size in rows:
            norm = 1.2 * (0.25 + 0.75 * size / avg)
            score = sum(idf[t] * counts[t] * 2.2 / (counts[t] + norm) for t in tokens)
            if score:
                lexical.append((score, key, doc))
        lexical.sort(key=lambda row: row[0], reverse=True)
        for rank, (_, key, doc) in enumerate(lexical[:depth], 1):
            docs.setdefault(key, doc)
            scores[key] += 1 / (5 + rank)
        return [docs[key] for key, _ in scores.most_common(self.k)]
