import chromadb
from sentence_transformers import SentenceTransformer
from config import BOT_PERSONAS, EMBEDDING_MODEL

embedding_model = SentenceTransformer(EMBEDDING_MODEL)

chroma_client = chromadb.Client()
collection = chroma_client.create_collection(
    name="bot_personas",
    metadata={"hnsw:space": "cosine"},
)

persona_texts = []
persona_ids = []
for bot_id, info in BOT_PERSONAS.items():
    persona_texts.append(info["persona"])
    persona_ids.append(bot_id)

persona_embeddings = embedding_model.encode(persona_texts).tolist()

collection.add(
    ids=persona_ids,
    embeddings=persona_embeddings,
    documents=persona_texts,
    metadatas=[{"name": BOT_PERSONAS[bid]["name"]} for bid in persona_ids],
)

print("[Phase 1] Persona embeddings stored in ChromaDB")


def route_post_to_bots(post_content, threshold=0.85):
    post_embedding = embedding_model.encode([post_content]).tolist()

    results = collection.query(
        query_embeddings=post_embedding,
        n_results=len(persona_ids),
        include=["documents", "distances", "metadatas"],
    )

    matched_bots = []
    for i, bot_id in enumerate(results["ids"][0]):
        cosine_distance = results["distances"][0][i]
        cosine_similarity = 1.0 - cosine_distance
        if cosine_similarity >= threshold:
            matched_bots.append({
                "bot_id": bot_id,
                "name": results["metadatas"][0][i]["name"],
                "similarity": round(cosine_similarity, 4),
                "persona": results["documents"][0][i],
            })

    return matched_bots


if __name__ == "__main__":
    test_posts = [
        "OpenAI just released a new model that might replace junior developers.",
        "Bitcoin hits new all-time high amid regulatory ETF approvals.",
        "The S&P 500 rallied 2 % today on strong GDP data.",
        "Instagram is ruining teenagers' mental health with its algorithm.",
        "SpaceX just launched Starship to orbit successfully.",
    ]

    for post in test_posts:
        print(f"\nPOST: {post}")
        matches = route_post_to_bots(post, threshold=0.20)
        if matches:
            for m in matches:
                print(f"  -> {m['bot_id']} ({m['name']}): similarity={m['similarity']}")
        else:
            print("  -> No bots matched above threshold.")
