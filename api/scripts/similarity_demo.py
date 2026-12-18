"""A look inside embeddings: similar meanings give similar vectors, even with no shared
words; a version number has almost no "meaning" to match on. Run:
    uv run python -m scripts.similarity_demo     (from api/)
"""

from __future__ import annotations

from app.rag.embed import cosine, embed_passages, embed_query

question = "the game stutters during big fights"
passages = [
    "Fixed frame drops when many enemies are on screen",  # same meaning, no shared words
    "Improved performance in crowded combat encounters",  # same meaning, other words
    "The game stutters during big fights",  # the same words
    "New cosmetic bundle available in the store",  # unrelated
    "Patch 8.0.1",  # a version number alone
]

q = embed_query(question)
print(f'Question: "{question}"\n')
print("similarity  passage")
for text, vector in sorted(
    zip(passages, embed_passages(passages), strict=True), key=lambda tv: -cosine(q, tv[1])
):
    print(f"   {cosine(q, vector):.2f}    {text}")

print(f"\nThe vector itself: {len(q)} numbers, starting {[round(float(x), 3) for x in q[:5]]}")
same = cosine(q, embed_passages([question])[0])
with_instruction = cosine(q, embed_query(question, instruction=True))
print(f"Question path vs passage path, same text: {same:.3f} (1.000: embedded the same way)")
print(f"Question with vs without the search instruction: {with_instruction:.3f}")
