"""Lazy NLP model loading. A model that cannot load is reported in status(); it is never silently replaced."""
from __future__ import annotations

import logging
import re
import threading
import time
from contextlib import contextmanager
from functools import cached_property
from pathlib import Path

import numpy as np

from .. import compact
from ..compact import COMPACT
from ..config import Settings

log = logging.getLogger(__name__)
LEGAL = re.compile(r"\b(?:Private |Pvt\.? )?(?:Limited|LIMITED|Ltd|LTD)\b\.?")


class NLP:
    def __init__(self, s: Settings):
        self.s, self._lock, self._m, self.errors = s, threading.RLock(), {}, {}
        self._waiting = 0  # analyst requests in progress, which background scoring gives way to
        self._count = threading.Lock()

    @contextmanager
    def _front(self):
        with self._count:
            self._waiting += 1
        try:
            yield
        finally:
            with self._count:
                self._waiting -= 1

    def _get(self, key: str, load):
        with self._lock:
            if key not in self._m:
                try:
                    self._m[key] = load()
                    self.errors.pop(key, None)
                except Exception as e:  # any loader failure means "this model is off", with the reason kept
                    log.warning("NLP model %s unavailable: %s", key, e)
                    self._m[key], self.errors[key] = None, f"{type(e).__name__}: {" ".join(str(e).replace("*", "").split())[:160]}"
            return self._m[key]

    def retry(self) -> None:
        with self._lock:
            self._m = {k: v for k, v in self._m.items() if v is not None}

    @property
    def finbert(self):
        def load():
            if not self.s.enable_transformers:
                raise RuntimeError("Transformers are switched off in config")
            if COMPACT:
                from ..compact.language import FinBert
                return FinBert()
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            kw = {"revision": self.s.finbert_revision} if self.s.finbert_revision else {}
            tok = AutoTokenizer.from_pretrained(self.s.finbert_model, **kw)
            mdl = AutoModelForSequenceClassification.from_pretrained(self.s.finbert_model, **kw).eval()
            labels = {v.lower(): int(k) for k, v in mdl.config.id2label.items()}
            if not {"positive", "negative", "neutral"} <= set(labels):
                raise RuntimeError(f"Unexpected FinBERT labels {labels}")
            return tok, mdl, labels
        return self._get("finbert", load)

    @property
    def embedder(self):
        def load():
            if not self.s.enable_transformers:
                raise RuntimeError("Transformers are switched off in config")
            if COMPACT:
                from ..compact.language import MiniLm
                return MiniLm()
            from sentence_transformers import SentenceTransformer
            return SentenceTransformer(self.s.embedding_model, revision=self.s.embedding_revision, device="cpu")
        return self._get("sentence_transformer", load)

    @property
    def spacy(self):
        if COMPACT:  # headlines are still matched by company name; only the list of people and places is missing
            return None

        def load():
            import spacy
            return spacy.load("en_core_web_sm", disable=["lemmatizer", "tagger", "parser", "attribute_ruler"])
        return self._get("spacy", load)

    @cached_property
    def lm(self):
        import pysentiment2 as ps
        return ps.LM()

    @cached_property
    def stopwords(self) -> frozenset[str]:
        def load():
            if COMPACT:
                return frozenset((Path(compact.__file__).parent / "stopwords.txt").read_text(encoding="utf-8").split())
            import nltk
            from nltk.corpus import stopwords
            d = str((self.s.data_dir / "nltk_data").resolve())  # filled by `terminal fetch-models`
            if d not in nltk.data.path:
                nltk.data.path.insert(0, d)
            return frozenset(stopwords.words("english"))
        return self._get("nltk_stopwords", load) or frozenset("the a an of to in on for and or is are was were with as at by from its it this that".split())

    def finbert_scores(self, texts: list[str], background: bool = False) -> list[dict] | None:
        if background:
            return self._finbert(texts, True)
        with self._front():
            return self._finbert(texts, False)

    def _finbert(self, texts: list[str], background: bool) -> list[dict] | None:
        fb = self.finbert
        if fb is None:
            return None
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths together means less padding
        texts, out = [texts[i] for i in order], []
        for i in range(0, len(texts), 16):
            while background and self._waiting:
                time.sleep(0.05)
            with self._lock:
                out += fb.probabilities(texts[i:i + 16]) if COMPACT else self._torch(fb, texts[i:i + 16])
        back = dict(zip(order, out, strict=True))
        return [back[i] for i in range(len(out))]

    @staticmethod
    def _torch(fb: tuple, texts: list[str]) -> list[dict]:
        import torch
        tok, mdl, lab = fb
        with torch.inference_mode():
            p = torch.softmax(mdl(**tok(texts, padding=True, truncation=True, max_length=256, return_tensors="pt")).logits, -1).numpy()
        return [{k: float(r[lab[k]]) for k in ("positive", "negative", "neutral")} for r in p]

    def lm_score(self, text: str, names: tuple[str, ...] = ()) -> tuple[float, int]:
        """Loughran-McDonald polarity and the number of dictionary hits behind it.

        Company names are removed first: "Limited" is a negative word in this dictionary, so without this every
        "XYZ Limited ..." headline would score negative."""
        for n in sorted(names, key=len, reverse=True):
            text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", " ", text, flags=re.I)
        text = LEGAL.sub(" ", text)
        with self._lock:
            s = self.lm.get_score(self.lm.tokenize(text))
        n = int(s["Positive"] + s["Negative"])
        return (float(s["Positive"] - s["Negative"]) / n if n else 0.0), n

    def embed(self, texts: list[str]) -> np.ndarray | None:
        m = self.embedder
        if m is None:
            return None
        with self._front(), self._lock:
            return np.asarray(m.encode(texts, normalize_embeddings=True, show_progress_bar=False))

    def entities(self, texts: list[str]) -> list[list[str]]:
        n = self.spacy
        if n is None:
            return [[] for _ in texts]
        with self._front(), self._lock:
            return [sorted({e.text for e in d.ents if e.label_ in ("ORG", "PERSON", "GPE")}) for d in n.pipe(texts, batch_size=32)]

    def keywords(self, text: str) -> list[str]:
        from nltk.tokenize import RegexpTokenizer
        return [w for w in RegexpTokenizer(r"[A-Za-z][A-Za-z&'-]{2,}").tokenize(text.lower()) if w not in self.stopwords and not re.fullmatch(r"(ltd|limited|shares?|stocks?|india|says?)", w)]

    def status(self) -> dict:
        return {k: ("not loaded yet" if k not in self._m else "ready" if self._m[k] is not None else f"unavailable: {self.errors.get(k)}")
                for k in ("finbert", "sentence_transformer", *(() if COMPACT else ("spacy",)), "nltk_stopwords")}
