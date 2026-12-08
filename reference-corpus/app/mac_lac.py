"""Portable CPU inference for Baidu LAC 2.1.2's shipped segmentation graph."""
from importlib.metadata import distribution
import os
from pathlib import Path
import struct


def load(model_dir=None):
    # This routine runs in a dedicated voter process. The recurrent matrices are small.
    for name in ("OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[name] = "1"
    import numpy as np

    root = Path(model_dir) if model_dir else distribution("LAC").locate_file("LAC/seg_model")
    conf = root / "conf"
    def pairs(file):
        for line in (conf / file).read_text(encoding="utf-8").split("\n"):
            fields = line.rstrip("\r").split("\t")
            if len(fields) == 2:
                yield fields

    vocab = {word: int(idx) for idx, word in pairs("word.dic")}
    replace = dict(pairs("q2b.dic"))
    starts_word = {int(idx) for idx, tag in pairs("tag.dic") if tag.endswith(("B", "S"))}

    def weight(name, shape):
        data = (root / "model" / name).read_bytes()
        # Paddle's version-0 LoDTensor header, followed by TensorDesc and FP32 data.
        if data[:16] != bytes(16):
            raise ValueError(f"Unexpected LAC tensor format in {name}")
        offset = 20 + struct.unpack_from("<I", data, 16)[0]
        return np.frombuffer(data, dtype="<f4", offset=offset).reshape(shape)

    size = 96
    embeddings = weight("word_emb", (-1, size))
    directions = []
    for i in range(4):
        rec = weight(f"gru_{i}.w_0", (-1,))
        directions.append((
            weight(f"fc_{i}.w_0", (-1, 3 * size)),
            weight(f"fc_{i}.b_0", (-1,)) + weight(f"gru_{i}.b_0", (-1,)),
            rec[:2 * size * size].reshape(size, 2 * size),
            rec[2 * size * size:].reshape(size, size),
        ))
    out_w, out_b = weight("fc_4.w_0", (2 * size, 4)), weight("fc_4.b_0", (4,))
    trans = weight("crfw", (6, 4))
    tag_ids = np.arange(4)

    def recur(inputs, direction):
        projection, bias, gates, candidate = directions[direction]
        sequence = inputs @ projection + bias
        states = np.empty((len(sequence), size), dtype=np.float32)
        state = np.zeros(size, dtype=np.float32)
        indices = range(len(sequence))
        for i in reversed(indices) if direction % 2 else indices:
            z = sequence[i, :2 * size] + np.einsum("i,ij->j", state, gates)
            activations = 1 / (1 + np.exp(-np.clip(z, -40, 40)))
            update, reset = activations[:size], activations[size:]
            proposal = np.tanh(sequence[i, 2 * size:] + np.einsum("i,ij->j", reset * state, candidate))
            state = (1 - update) * state + update * proposal
            states[i] = state
        return states

    def segment(text):
        if not text:
            return []
        ids = [vocab.get(replace.get(c, c), vocab["OOV"]) for c in text]
        layer = embeddings[ids]
        for forward in (0, 2):
            layer = np.concatenate((recur(layer, forward), recur(layer, forward + 1)), axis=1)
        emission = layer @ out_w + out_b
        # The transition table starts with BOS/EOS scores, then previous x next tag.
        score = trans[0] + emission[0]
        back = np.empty((len(text), 4), dtype=np.intp)
        for i in range(1, len(text)):
            paths = score[:, None] + trans[2:]
            back[i] = paths.argmax(axis=0)
            score = paths[back[i], tag_ids] + emission[i]
        tags = np.empty(len(text), dtype=np.intp)
        tags[-1] = (score + trans[1]).argmax()
        for i in range(len(text) - 1, 0, -1):
            tags[i - 1] = back[i, tags[i]]
        begin = [0] + [i for i in range(1, len(text)) if tags[i] in starts_word]
        return [text[a:b] for a, b in zip(begin, begin[1:] + [len(text)])]
    return segment
