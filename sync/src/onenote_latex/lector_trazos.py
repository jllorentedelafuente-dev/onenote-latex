"""Lee fórmulas a partir de los trazos del lápiz con InkTeX adaptado a la letra del usuario.

Necesita torch, numpy y el código de InkTeX (https://github.com/Wosca/inktex, commit a1b381cef211, licencia
MIT). Se cargan al crear el lector para que el resto del programa funcione sin ellos.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .tinta import Trazo

HAZ = 5
FIN = 3
ESPECIALES = 4  # los símbolos 0-4 del vocabulario no son texto


@dataclass(frozen=True)
class Propuesta:
    texto: str
    total: float  # logaritmo de la probabilidad, media de leer hacia delante y hacia atrás


class LectorTrazos:
    def __init__(self, codigo: Path, pesos: Path, hilos: int = 4):
        ruta = str(codigo / "ml")
        if ruta not in sys.path:
            sys.path.insert(0, ruta)
        import torch
        from v2.ink_preprocess import InkPreprocessV2Config, chunk_ink_v2
        from v3.model_v3 import load_v3_checkpoint
        from v3.shards_v3 import collate_v3_batch
        from v3.tokenizer_v3 import safe_standardize_v3
        from v3.vision_raster_v3 import render_strokes_to_strip_v3, strip_to_array

        torch.set_num_threads(hilos)
        self._torch = torch
        self._trocear = lambda t: chunk_ink_v2(t, None, InkPreprocessV2Config())
        self._lote = collate_v3_batch
        self._normal = safe_standardize_v3
        self._tira, self._matriz = render_strokes_to_strip_v3, strip_to_array
        self._modelo, self._vocabulario, _ = load_v3_checkpoint(str(pesos))
        self._modelo.eval()

    def _entrada(self, trazos: Sequence[Trazo]) -> dict[str, Any]:
        import numpy as np

        t = [np.asarray(x.puntos, np.float32) for x in trazos]
        trozos, tira = self._trocear(t), self._tira(t)
        n, de = max(trozos.valid_chunks, 1), self._torch.from_numpy
        v = self._vocabulario
        fila = {
            "id": "",
            "source": "",
            "writer_id": None,
            "latex": "",
            "normalized_latex": "",
            "synthetic": False,
            "coarsened": trozos.coarsened,
            "image": de(np.ascontiguousarray(self._matriz(tira))),
            "image_width": int(tira.image_width),
            "l2r_tokens": self._torch.tensor([v.bos_l2r_id, v.eos_id]),
            "r2l_tokens": self._torch.tensor([v.bos_r2l_id, v.eos_id]),
        }
        partes = ("chunk_points", "chunk_point_mask", "chunk_meta", "chunk_mask")
        fila |= {k: de(getattr(trozos, k)[:n].copy()) for k in partes}
        lote = self._lote([fila], pad_id=v.pad_id, static_buckets=False)
        return {k: lote[k] for k in (*partes, "images", "image_widths")}

    def leer(self, trazos: Sequence[Trazo], ajenas: Sequence[str] = ()) -> list[Propuesta]:
        """Sus lecturas y la puntuación de las ajenas, de mejor a peor."""
        with self._torch.inference_mode():
            m = self._modelo
            memoria, mascara, _ = m.encode(**self._entrada(trazos), modality_mode="auto")
            haz = m.decoder.decode_beam_cached(
                memoria, mascara, beam_size=HAZ, length_penalty=0.6, r2l_alpha=0.4
            )["beam_tokens"][0]
            listas = [[t for t in (h[: h.index(FIN)] if FIN in h else h) if t > ESPECIALES] for h in haz]
            listas += [self._vocabulario.encode_body(self._normal(x)) for x in ajenas]
            unicas = {self._vocabulario.decode(h): h for h in listas if h}
            hs = list(unicas.values())
            preparada = m.decoder._prepare_memory(memoria, mascara)
            ida, vuelta = (
                m.decoder.score_sequences_cached(hs, [0] * len(hs), *preparada, direction=d)[0]
                for d in ("l2r", "r2l")
            )
        r = [Propuesta(x, float(sum(a) + sum(b)) / 2) for x, a, b in zip(unicas, ida, vuelta, strict=True)]
        return sorted(r, key=lambda p: -p.total)
