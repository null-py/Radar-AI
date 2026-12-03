"""Recognize user-selected screenshot files locally with Apple Vision."""

import json
import os
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path
from sys import platform
from threading import Lock

MAX_IMAGE = 8 * 1024 * 1024
TOOL_SOURCE = Path(__file__).with_name("ocr_macos.m")
MAGIC = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}
BUILD_LOCK = Lock()


class OCRUnavailable(RuntimeError):
    pass


def tool_for(directory):
    if platform != "darwin":
        raise OCRUnavailable("La lectura local de imágenes requiere macOS.")
    source = TOOL_SOURCE.read_bytes()
    target = directory / ("vision-" + sha256(source).hexdigest()[:16])
    with BUILD_LOCK:
        if not target.is_file():
            with tempfile.TemporaryDirectory(dir=directory) as stage:
                compiled = Path(stage) / "vision"
                try:
                    subprocess.run(
                        ["/usr/bin/xcrun", "clang", "-fobjc-arc", str(TOOL_SOURCE),
                         "-framework", "Foundation", "-framework", "Vision", "-framework", "ImageIO",
                         "-o", str(compiled)],
                        capture_output=True, check=True, timeout=30,
                    )
                except (OSError, subprocess.SubprocessError) as exc:
                    raise OCRUnavailable("Radar no pudo preparar el lector de macOS. Revisa Xcode Command Line Tools.") from exc
                os.replace(compiled, target)
    return target


def recognize(data, mime, directory):
    if mime not in MAGIC or not data.startswith(MAGIC[mime]):
        raise ValueError("Selecciona una imagen PNG o JPEG válida.")
    digest = sha256(data).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / digest
    saved_text = destination / "ocr.json"
    if saved_text.is_file():
        lines = json.loads(saved_text.read_text(encoding="utf-8"))
        return {"image_sha256": digest, "text": "\n".join(line["text"] for line in lines)}
    with tempfile.TemporaryDirectory(dir=directory) as stage:
        temp = Path(stage)
        image = temp / ("original.png" if mime == "image/png" else "original.jpg")
        image.write_bytes(data)
        try:
            result = subprocess.run([str(tool_for(directory)), str(image)],
                                    capture_output=True, check=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("No se pudo leer la imagen. Guarda otra captura nítida en PNG o JPEG.") from exc
        lines = json.loads(result.stdout)
        if not lines:
            raise ValueError("No se detectó texto. Recorta la imagen alrededor de una tarifa legible.")
        evidence = temp / "ocr.json"
        evidence.write_text(json.dumps(lines, ensure_ascii=False), encoding="utf-8")
        if not destination.is_dir():
            try:
                os.rename(temp, destination)
            except OSError:
                if not destination.is_dir():
                    raise
    return {"image_sha256": digest, "text": "\n".join(line["text"] for line in lines)}
