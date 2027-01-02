"""Read-only demo passages and normalized MiniLM vectors. No visitor state."""

import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from langchain_chroma.vectorstores import maximal_marginal_relevance
from langchain_core.documents import Document

from .vectors import DIMENSIONS, MODEL_NAME, embedding_model


class DemoIndex:
    def __init__(self):
        with ZipFile(Path(__file__).resolve().parents[1] / "demo.zip") as archive:
            if archive.read("model.txt").decode() != MODEL_NAME:
                raise ValueError("Rebuild demo.zip with the current embedding model")
            self.chunks = [
                Document(**item) for item in json.loads(archive.read("chunks.json"))
            ]
            with archive.open("vectors.npy") as source:
                self.vectors = np.load(source, allow_pickle=False)
        if self.vectors.shape != (len(self.chunks), DIMENSIONS):
            raise ValueError("Demo index does not match the passages")
        self.model = embedding_model()

    def invoke(self, query):
        vector = np.asarray(self.model.embed_query(query), dtype=np.float32)
        candidates = np.argsort(-(self.vectors @ vector))[:50]
        selected = maximal_marginal_relevance(vector, self.vectors[candidates], k=15)
        return [self.chunks[candidates[i]] for i in selected]
