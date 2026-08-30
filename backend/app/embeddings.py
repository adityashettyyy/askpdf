import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD


class LSAEmbedder:
    def __init__(self, n_components=100):
        self.n_components = n_components
        self.vectorizer = TfidfVectorizer(stop_words="english", max_features=20000)
        self.svd = None
        self.fitted = False

    def fit(self, texts):
        if len(texts) < 2:
            texts = texts + ["placeholder document for vectorizer stability"]
        tfidf = self.vectorizer.fit_transform(texts)
        n_comp = max(2, min(self.n_components, tfidf.shape[1] - 1, tfidf.shape[0] - 1))
        self.svd = TruncatedSVD(n_components=n_comp, random_state=42)
        self.svd.fit(tfidf)
        self.fitted = True

    def encode(self, texts):
        if not self.fitted:
            raise RuntimeError("Embedder not fitted yet - call fit() after ingesting documents")
        tfidf = self.vectorizer.transform(texts)
        vecs = self.svd.transform(tfidf)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1e-9
        return vecs / norms

    def encode_one(self, text):
        return self.encode([text])[0]
