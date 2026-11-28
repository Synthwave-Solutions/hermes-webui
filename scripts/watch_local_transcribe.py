"""Local Whisper adapter for Hermes HERMES_LOCAL_STT_COMMAND on the watch host."""
import sys
from pathlib import Path

from faster_whisper import WhisperModel


def main(input_path, output_dir):
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=3,
                         local_files_only=True)
    segments, _ = model.transcribe(input_path, beam_size=3)
    (Path(output_dir) / "transcript.txt").write_text(
        " ".join(s.text.strip() for s in segments).strip(), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
