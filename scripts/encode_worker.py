"""Processus éphémère BGE-M3 pour le profil CPU à mémoire limitée."""
import json
import os
import sys

import torch
from sentence_transformers import SentenceTransformer

torch.set_num_threads(2)
texts = json.load(sys.stdin)
device = os.getenv("MAINTIDOC_EMBED_DEVICE", "cpu")
model = SentenceTransformer(sys.argv[1], device=device, model_kwargs={"dtype": torch.float16})
vectors = model.encode(texts, normalize_embeddings=True, batch_size=4 if device == "mps" else 1)
print(json.dumps(vectors.astype("float32").tolist()))
