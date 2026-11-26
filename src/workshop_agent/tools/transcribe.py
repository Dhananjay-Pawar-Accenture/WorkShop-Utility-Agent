import sys
from pathlib import Path

from workshop_agent.config import settings


def format_timestamp(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def transcribe(audio_path, model_size: str | None = None) -> str:
    """Transcribe an audio/video file; return one timestamped line per segment."""
    from faster_whisper import WhisperModel  # imported here so tests stay fast

    model = WhisperModel(model_size or settings.whisper_model, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(audio_path), vad_filter=True)
    return "\n".join(f"[{format_timestamp(seg.start)}] {seg.text.strip()}" for seg in segments)


def main(argv: list[str]) -> None:
    if not argv:
        print("Usage: python -m workshop_agent.tools.transcribe <audio-or-video-file>")
        return
    src = Path(argv[0])
    text = transcribe(src)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    out = settings.output_dir / f"{src.stem}_transcript.txt"
    out.write_text(text, encoding="utf-8")
    print(f"Saved: {out}\n")
    print(text[:600])


if __name__ == "__main__":
    main(sys.argv[1:])