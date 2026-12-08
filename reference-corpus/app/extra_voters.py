"""Optional local segmentation engines."""
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import tempfile

from setup_runtime import run_command

LABELS = {"combo": "COMBO-SEG", "jieba": "Jieba", "hanlp": "HanLP", "thulac": "THULAC",
          "lac": "Baidu LAC", "pkuseg": "PKUSEG", "corenlp": "Stanford CoreNLP"}


@dataclass(frozen=True)
class Options:
    pkuseg: bool = True
    corenlp: Path = None
    lac: bool = True

    def check(self):
        if self.corenlp:
            folder = self.corenlp
            program = any("-models" not in p.name and p.is_file() for p in folder.glob("stanford-corenlp*.jar"))
            if not program or not any(folder.glob("*models-chinese*.jar")):
                raise ValueError("Choose the CoreNLP folder containing the program and Chinese model JARs.")
            if not shutil.which("java"):
                raise ValueError("Stanford CoreNLP requires Java on PATH. Install Java or deselect CoreNLP.")


def corenlp_words(raw, text):
    # Java's offsets count UTF-16 code units, including two units for an astral character.
    surface = text.encode("utf-16-le")
    words = []
    end = 0
    for sentence in raw["sentences"]:
        for token in sentence["tokens"]:
            left, right = token["characterOffsetBegin"], token["characterOffsetEnd"]
            if not end <= left < right <= len(surface) // 2:
                raise ValueError("CoreNLP returned invalid character offsets.")
            words.append(surface[2 * left:2 * right].decode("utf-16-le"))
            end = right
    return words


def run_corenlp(folder, sentences, log):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        inputs = work / "input"
        outputs = work / "output"
        inputs.mkdir()
        outputs.mkdir()
        for i, sentence in enumerate(sentences):
            (inputs / f"{i}.txt").write_bytes(sentence.text.encode("utf-8"))
        run_command(["java", "-Xmx5g", "-cp", folder / "*", "edu.stanford.nlp.pipeline.StanfordCoreNLP",
                     "-props", "chinese", "-annotators", "tokenize,ssplit", "-file", inputs,
                     "-encoding", "UTF-8", "-outputFormat", "json", "-outputExtension", ".json",
                     "-replaceExtension", "false", "-outputDirectory", outputs], work, log)
        results = {}
        for i, sentence in enumerate(sentences):
            path = outputs / f"{i}.txt.json"
            if not path.is_file():
                raise ValueError(f"CoreNLP produced no output for {sentence.sid}. Check its Java log.")
            results[sentence.sid] = corenlp_words(json.loads(path.read_text(encoding="utf-8")), sentence.text)
        return results
