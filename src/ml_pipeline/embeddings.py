"""Generación de embeddings contextuales multilingües (Sentence-BERT).

Proyecta los cuatro objetos curriculares (asignaturas, perfiles de egreso,
Knowledge Areas ACM e ofertas laborales) en un mismo espacio vectorial latente
R^d. Utiliza GPU vía PyTorch/CUDA cuando está disponible.
"""

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from . import config


def _resolve_device(device):
    if device == "cuda" and not torch.cuda.is_available():
        print("[embeddings] CUDA no disponible, usando CPU.")
        return "cpu"
    return device


def build_model(model_name=None, device=None):
    """Instancia el modelo Sentence-BERT y lo mueve al dispositivo indicado."""
    model_name = model_name or config.MODEL_NAME
    device = _resolve_device(device or config.DEVICE)
    model = SentenceTransformer(model_name, device=device)
    model.max_seq_length = config.MAX_CHUNK_TOKENS
    print(f"[embeddings] Modelo '{model_name}' cargado en {device}.")
    return model


def _chunk(text, tokenizer, max_tokens):
    """Trocea un texto largo en fragmentos de a lo más ``max_tokens`` tokens."""
    if not text or not text.strip():
        return [""]
    tokens = tokenizer.encode(text, add_special_tokens=False)
    if not tokens:
        return [""]
    chunks = [
        tokens[i : i + max_tokens] for i in range(0, len(tokens), max_tokens)
    ]
    return [tokenizer.decode(c) for c in chunks]


def encode_texts(model, texts, normalize=None, show_progress_bar=True):
    """Codifica textos cortos (ej. nombres de asignaturas) en un lote."""
    normalize = config.NORMALIZE_EMBEDDINGS if normalize is None else normalize
    return model.encode(
        list(texts),
        batch_size=config.BATCH_SIZE,
        normalize_embeddings=normalize,
        show_progress_bar=show_progress_bar,
    )


def encode_long_texts(model, texts, normalize=None):
    """Codifica textos largos troceándolos y promediando sus embeddings.

    Evita la truncación de perfiles de egreso y descripciones de vacantes,
    cuyo largo excede la ventana máxima del modelo.
    """
    normalize = config.NORMALIZE_EMBEDDINGS if normalize is None else normalize
    tokenizer = model.tokenizer
    all_emb = []
    for text in texts:
        chunks = _chunk(text, tokenizer, config.MAX_CHUNK_TOKENS)
        embs = model.encode(
            chunks,
            batch_size=config.BATCH_SIZE,
            normalize_embeddings=normalize,
            show_progress_bar=False,
        )
        all_emb.append(embs.mean(axis=0))
    return np.vstack(all_emb)
