"""Receive one document and return bounded, named artifacts over standard streams."""
import base64
import json
import resource
import sys
import tempfile
from pathlib import Path

from exogena_reader import ReaderError, read_report
from extraction import ExtractionError, extract, extract_f210_preliminar

MAX_INPUT = 10 * 1024 * 1024
MAX_IMAGES = 20 * 1024 * 1024


def process(kind, raw):
    if kind == "xlsx":
        return {"result": read_report(raw)}
    if kind not in ("pdf", "employment", "receipt", "f210"):
        raise ValueError("Tipo de documento no admitido.")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        original = path / "input.pdf"
        original.write_bytes(raw)
        if kind == "f210":
            return {"result": extract_f210_preliminar(original)}
        result = extract(original, path, employment=kind == "employment", render_only=kind == "receipt")
        images = [path / f"{page}.png" for page in range(1, len(result["pages"]) + 1)]
        if sum(image.stat().st_size for image in images) > MAX_IMAGES:
            raise ExtractionError("Vistas previas demasiado grandes. Usa un PDF más corto.")
        return {"result": result, "images": [base64.b64encode(image.read_bytes()).decode("ascii") for image in images]}


if __name__ == "__main__":
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (18, 18))
        resource.setrlimit(resource.RLIMIT_FSIZE, (24 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if not 0 < len(raw) <= MAX_INPUT:
            raise ValueError("Tamaño fuera del alcance.")
        print(json.dumps(process(sys.argv[1], raw), allow_nan=False))
    except Exception as error:
        message = str(error) if type(error) in (ReaderError, ExtractionError) else "Documento no legible o fuera del alcance."
        print(json.dumps({"error": message[:220]}))
        sys.exit(1)
