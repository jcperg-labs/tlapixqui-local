"""
scripts/empaquetar.py · empaqueta Tlapixqui Local en un .zip y lo verifica con SHA-256.

    python scripts/empaquetar.py                    crea dist/tlapixqui-local-v1.0.zip y dist/SHA256SUMS.txt
    python scripts/empaquetar.py --verificar        recalcula el hash del .zip y lo compara con SHA256SUMS.txt

El paquete NUNCA incluye: el modelo, .env, el entorno virtual, la bitácora, las alertas,
las notas ni los avisos generados (pueden contener datos operativos). Adentro va un
MANIFEST.sha256 con el hash de cada archivo.
"""

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VERSION = "1.0"
DIST = RAIZ / "dist"
ZIP = DIST / f"tlapixqui-local-v{VERSION}.zip"
SUMAS = DIST / "SHA256SUMS.txt"
EXCLUIR_CARPETAS = {".venv", "modelos", "memoria", "bitacora", "bandeja_salida", "dist", "__pycache__",
                    ".pytest_cache", ".git"}
EXCLUIR_ARCHIVOS = {".env"}


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def archivos():
    for ruta in sorted(RAIZ.rglob("*")):
        relativa = ruta.relative_to(RAIZ)
        if ruta.is_dir() or set(relativa.parts) & EXCLUIR_CARPETAS or ruta.name in EXCLUIR_ARCHIVOS:
            continue
        if ruta.suffix in (".pyc", ".zip"):
            continue
        yield ruta, relativa.as_posix()


def empaquetar():
    DIST.mkdir(exist_ok=True)
    lista = list(archivos())
    manifiesto = "\n".join(f"{sha256(r)}  {rel}" for r, rel in lista) + "\n"
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, rel in lista:
            z.write(ruta, f"tlapixqui-local/{rel}")
        z.writestr("tlapixqui-local/MANIFEST.sha256", manifiesto)
    huella = sha256(ZIP)
    SUMAS.write_text(f"{huella}  {ZIP.name}\n", encoding="utf-8")
    print(f"✔ {ZIP.relative_to(RAIZ)} · {len(lista)} archivos · {ZIP.stat().st_size / 1024:.0f} KB")
    print(f"✔ SHA-256: {huella}  (guardado en {SUMAS.relative_to(RAIZ)})")
    print("  Excluidos a propósito: modelos/, .env, .venv/, bitacora/, memoria/, bandeja_salida/")


def verificar():
    esperado = SUMAS.read_text(encoding="utf-8").split()[0]
    obtenido = sha256(ZIP)
    print(f"Esperado : {esperado}\nObtenido : {obtenido}")
    print("✔ El paquete está íntegro." if esperado == obtenido else "✖ EL PAQUETE FUE MODIFICADO: no lo instales.")
    sys.exit(0 if esperado == obtenido else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verificar", action="store_true")
    (verificar if ap.parse_args().verificar else empaquetar)()
