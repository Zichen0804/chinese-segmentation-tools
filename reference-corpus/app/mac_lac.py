"""Run Baidu's original seg model with Paddle's CPU executor on Apple Silicon."""
from pathlib import Path


def load():
    import numpy as np
    import paddle
    from LAC.lac import DEFAULT_SEG
    from LAC.reader import SegDataset
    from LAC.utils import DefaultArgs

    args = DefaultArgs(DEFAULT_SEG)
    dataset = SegDataset(args)
    place = paddle.CPUPlace()
    paddle.enable_static()
    executor = paddle.static.Executor(place)
    model = Path(args.init_checkpoint)
    parameters = next((name for name in ("__params__", "params") if (model / name).is_file()), None)
    program, feeds, fetches = paddle.static.load_inference_model(
        str(model), executor, model_filename="__model__", params_filename=parameters)

    def segment(text):
        if not text:
            return []
        ids = np.asarray(dataset.word_to_ids(text), dtype="int64").reshape(-1, 1)
        tensor = paddle.base.create_lod_tensor(ids, [[len(ids)]], place)
        output, = executor.run(program, feed={feeds[0]: tensor}, fetch_list=fetches, return_numpy=False)
        labels = np.asarray(output).ravel()
        if len(labels) != len(text):
            raise ValueError("Baidu LAC returned a different number of character labels.")
        words = []
        for char, label in zip(text, labels):
            if not words or dataset.id2label_dict[str(label)].endswith(("B", "S")):
                words.append(char)
            else:
                words[-1] += char
        return words
    return segment
