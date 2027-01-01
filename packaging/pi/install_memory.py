"""Install immutable MiniLM assets during image build. No runtime network access."""

from hashlib import sha256
from pathlib import Path
import sys
import urllib.request
from tempfile import TemporaryDirectory
import time

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
ASSETS = {
    "onnx/model_qint8_arm64.onnx": "783fea82d71a58179b830a4dbd2d58447e640609e98eedf9ffa12622d375a672",
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
}


def install(dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "model"
        folder.mkdir()
        for asset, expected in ASSETS.items():
            name = "model.onnx" if asset.endswith("onnx") else asset
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(
                        f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{asset}",
                        timeout=90,
                    ) as response:
                        digest = sha256()
                        with (folder / name).open("wb") as output:
                            while chunk := response.read(1048576):
                                digest.update(chunk)
                                output.write(chunk)
                    break
                except OSError:
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
            if digest.hexdigest() != expected:
                raise ValueError(f"Invalid digest for {asset}")
        (folder / "NOTICE").write_text(
            f"{MODEL} @ {REVISION}\nApache-2.0 https://www.apache.org/licenses/LICENSE-2.0\n"
        )
        folder.rename(dest)


if __name__ == "__main__":
    install(Path(sys.argv[1]))
