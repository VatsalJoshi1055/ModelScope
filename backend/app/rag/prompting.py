"""Build the augmented prompt from retrieved chunks. Scoring stays in app.scoring."""


def build_augmented_prompt(question: str, chunks: list[dict]) -> str:
    if chunks:
        blocks = []
        for index, chunk in enumerate(chunks, start=1):
            score = chunk.get("score")
            score_text = "n/a" if score is None else f"{float(score):.4f}"
            blocks.append(
                f"[{index}] document={chunk.get('document_id', '')} score={score_text}\n{chunk.get('text', '')}"
            )
        context = "\n\n".join(blocks)
    else:
        context = "(no context was retrieved)"
    return (
        "Answer the question using only the context below. "
        "If the context does not contain the answer, reply with exactly unknown.\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}"
    )


def retrieval_relevance(chunks: list[dict], source_document: str) -> tuple[float, bool]:
    if not chunks:
        return 0.0, False
    hits = sum(1 for chunk in chunks if chunk.get("document_id") == source_document)
    return hits / len(chunks), hits > 0
