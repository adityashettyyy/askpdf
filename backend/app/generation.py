from . import llm_client, config


def _extractive_answer(question, chunks):
    if not chunks:
        return "No relevant passages were found in the uploaded documents for this question."
    lines = [f"[{c['doc_title']} - chunk {c['chunk_index']}] {c['text'][:280].strip()}..." for c in chunks[:3]]
    return (
        "Offline mode (no LLM key configured) - showing the top supporting passages "
        "verbatim instead of a generated answer:\n\n" + "\n\n".join(lines)
    )


def answer_sub_query(question, chunks):
    if not config.LLM_ENABLED:
        return _extractive_answer(question, chunks)

    if not chunks:
        return "No relevant passages were found in the uploaded documents for this question."

    context = "\n\n".join(
        f"[Source {i+1}: {c['doc_title']}, chunk {c['chunk_index']}]\n{c['text']}"
        for i, c in enumerate(chunks)
    )
    system = (
        "Answer the user's question using ONLY the provided sources. "
        "Cite sources inline like [Source 1]. If the sources don't contain the answer, say so plainly - "
        "do not use outside knowledge."
    )
    user = f"Sources:\n{context}\n\nQuestion: {question}"
    try:
        return llm_client.complete(system, user, max_tokens=700)
    except llm_client.LLMError as e:
        return f"Generation failed ({e}). Falling back to extractive answer:\n\n" + _extractive_answer(question, chunks)


def synthesize(question, sub_answers):
    """sub_answers: list of {question, answer, sources}"""
    if len(sub_answers) == 1:
        return sub_answers[0]["answer"]

    if not config.LLM_ENABLED:
        parts = [f"**{sa['question']}**\n{sa['answer']}" for sa in sub_answers]
        return "Offline mode - combined sub-answers (no synthesis LLM call):\n\n" + "\n\n".join(parts)

    combined = "\n\n".join(f"Sub-question: {sa['question']}\nSub-answer: {sa['answer']}" for sa in sub_answers)
    system = (
        "You are combining answers to sub-questions into one coherent final answer to the "
        "user's original question. Preserve source citations like [Source 1] from the sub-answers. "
        "Be direct and avoid repeating yourself. Use only facts present in the sub-answers. "
        "When comparing, first put quantities in the same unit (e.g. 90 days is about 3 months) "
        "and state plainly whether they are shorter, longer or roughly equal; never claim a "
        "difference the numbers do not show. Prefer a short comparison table or bullets followed "
        "by one sentence of conclusion. Say who or what each figure applies to (e.g. internal staff, regulators, customers) and do not treat figures about different things as directly comparable. Never add a concluding judgment (such as 'all deadlines are consistent') unless a source states it."
    )
    user = f"Original question: {question}\n\n{combined}"
    try:
        return llm_client.complete(system, user, max_tokens=800)
    except llm_client.LLMError as e:
        parts = [f"**{sa['question']}**\n{sa['answer']}" for sa in sub_answers]
        return f"Synthesis failed ({e}). Combined sub-answers:\n\n" + "\n\n".join(parts)