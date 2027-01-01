"""The two small models behind the search.

The embedder turns text into a vector, so that "may I fly business" finds "economy class on all
flights". The reranker reads a question together with a passage and says how likely it is that the
passage answers it. Both are open models that run on the CPU, so no document leaves the machine
for a search.
"""

import hashlib
import math
import re
import shutil
import threading
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np

from app.config import get_settings
from app.models import DIMENSIONS

MAX_TOKENS = 512
BATCH = 16

STOP_WORDS = frozenset(
    re.findall(
        r"\w+",
        "a about an and any are as at be by can do does for from get have how i if in is it may "
        "me my of on or our should that the their there they this to us was we what when where "
        "which who will with you your",
    )
)


def stems(text: str) -> list[str]:
    """Lower-case words without common endings, for matching words exactly."""
    result = []
    for word in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()):
        if word in STOP_WORDS:
            continue
        for ending in ("ments", "ment", "ings", "ing", "ies", "es", "ed", "s"):
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                break
        result.append(word.rstrip("e") if len(word) > 4 else word)
    return result


class RetrievalModels(Protocol):
    # A passage that scores lower is not an answer. Chosen with app.evals.retrieval.
    threshold: float

    def embed(self, texts: list[str]) -> list[np.ndarray]: ...
    def embed_query(self, text: str) -> np.ndarray: ...
    def rate(self, query: str, texts: list[str]) -> list[float]: ...


@dataclass(frozen=True)
class Source:
    """A model at a fixed revision. The checksum makes sure that it is the one we tested."""

    folder: str
    repository: str
    revision: str
    sha256: str

    def fetch(self) -> Path:
        folder = get_settings().model_cache / self.folder
        folder.mkdir(parents=True, exist_ok=True)
        base = f"https://huggingface.co/{self.repository}/resolve/{self.revision}"
        for name, url in (
            ("tokenizer.json", f"{base}/tokenizer.json"),
            ("model.onnx", f"{base}/onnx/model_int8.onnx"),
        ):
            if not (folder / name).exists():
                partial = folder / f"{name}.part"
                with urllib.request.urlopen(url, timeout=60) as answer, partial.open("wb") as file:  # noqa: S310
                    shutil.copyfileobj(answer, file)
                partial.replace(folder / name)
        if hashlib.sha256((folder / "model.onnx").read_bytes()).hexdigest() != self.sha256:
            raise RuntimeError(f"{folder / 'model.onnx'} is damaged. Delete it and try again")
        return folder


EMBEDDER = Source(
    "embedder",
    "Xenova/bge-small-en-v1.5",
    "ea104dacec62c0de699686887e3f920caeb4f3e3",
    "bf64d05457cb391fa88d045faf5927a15ea36d96228ddf23ea970087afdc1197",
)
RERANKER = Source(
    "reranker",
    "Xenova/ms-marco-MiniLM-L-6-v2",
    "a09144355adeed5f58c8ed011d209bf8ee5a1fec",
    "a13ec391ca99f49886694e12d3e800521f36d4267d7d448c34421c541a2baf50",
)


class _Onnx:
    def __init__(self, source: Source) -> None:
        import onnxruntime
        from tokenizers import Padding, Tokenizer, Truncation

        folder = source.fetch()
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        self._session = onnxruntime.InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self._inputs = {item.name for item in self._session.get_inputs()}
        self._tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json")).compile()
        self._options = {"padding": Padding(), "truncation": Truncation(MAX_TOKENS)}

    def run(self, texts: list) -> np.ndarray:
        """The model's output for each text or pair of texts."""
        results = []
        for start in range(0, len(texts), BATCH):
            encoded = self._tokenizer.encode_batch(texts[start : start + BATCH], **self._options)
            inputs = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
            }
            used = {name: value for name, value in inputs.items() if name in self._inputs}
            output = self._session.run(None, used)[0]
            # The embedder answers for every token. The first one stands for the whole text.
            results.append(output[:, 0] if output.ndim == 3 else output)
        return np.concatenate(results)


class LocalModels:
    # The reranker is strict with questions in other words than the document: right passages often
    # get less than 1%. Wrong ones get far less than that.
    threshold = 0.001
    # The embedder was trained with this in front of questions.
    _QUESTION = "Represent this sentence for searching relevant passages: "

    def __init__(self) -> None:
        self._embedder, self._reranker = _Onnx(EMBEDDER), _Onnx(RERANKER)

    def embed(self, texts: list[str]) -> list[np.ndarray]:
        vectors = self._embedder.run(texts)
        return list(vectors / np.linalg.norm(vectors, axis=1, keepdims=True))

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed([self._QUESTION + text])[0]

    def rate(self, query: str, texts: list[str]) -> list[float]:
        scores = self._reranker.run([(query, text) for text in texts])
        return [1 / (1 + math.exp(-float(score))) for score in scores.ravel()]


class HashingModels:
    """Counts shared words. Knows nothing about meaning, but is instant and always the same."""

    threshold = 0.45

    def embed(self, texts: list[str]) -> list[np.ndarray]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> np.ndarray:
        vector = np.zeros(DIMENSIONS, dtype=np.float32)
        for stem in stems(text):
            digest = int.from_bytes(hashlib.blake2b(stem.encode(), digest_size=8).digest())
            vector[digest % DIMENSIONS] += 1 if digest >> 63 else -1
        length = float(np.linalg.norm(vector))
        return vector / length if length else vector

    def rate(self, query: str, texts: list[str]) -> list[float]:
        wanted = set(stems(query))
        return [len(wanted & set(stems(text))) / max(1, len(wanted)) for text in texts]


_loading = threading.Lock()


@lru_cache
def _load(kind: str) -> RetrievalModels:
    return LocalModels() if kind == "local" else HashingModels()


def get_models() -> RetrievalModels:
    with _loading:  # the first question of two people at once must not load the models twice
        return _load(get_settings().retrieval_models)


if __name__ == "__main__":  # fills the cache while the Docker image is built
    EMBEDDER.fetch()
    RERANKER.fetch()
