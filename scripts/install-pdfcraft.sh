#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=0.23.2
case "$(uname -m)" in
 x86_64) arch=x86_64; sha=39a39bffa0509b3579639c6588024a7bc3b5e749d7701a41ec41ddcc95b7e4d1 ;;
 aarch64|arm64) arch=aarch64; sha=ded1d375cf279804524f76d2f1b5f5efd9303d5829231a01e54e5e57517d6ed6 ;;
 *) echo "Arquitetura não suportada pelo instalador Linux."; exit 1 ;;
esac
[[ "$(uname -s)" == Linux ]] || { echo "Instalador exclusivo para Linux/Codespaces."; exit 1; }
base="$PWD/workspace_data/pdfcraft"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [[ ! -x "$base/bin/pdfcraft-cli" ]]; then
asset="pdfcraft-cli-$version-linux-$arch.tar.gz"
curl --fail --location --retry 2 --max-time 300 "https://github.com/storytold/pdfcraft/releases/download/v$version/$asset" -o "$tmp/$asset"
printf '%s  %s\n' "$sha" "$tmp/$asset" | sha256sum -c -
python3 - "$tmp/$asset" "$tmp/unpacked" "$base" <<'PY'
import sys,tarfile,shutil,os
from pathlib import Path
archive,unpacked,base=map(Path,sys.argv[1:])
unpacked.mkdir()
with tarfile.open(archive,'r:gz') as t:
    for m in t.getmembers():
        if m.issym() or m.islnk() or not (m.isfile() or m.isdir()) or not (unpacked/m.name).resolve().is_relative_to(unpacked.resolve()):
            raise SystemExit('Pacote contém caminho ou link não suportado.')
    t.extractall(unpacked)
bins=list(unpacked.rglob('pdfcraft-cli'))
bins=[p for p in bins if p.is_file()]
if len(bins)!=1:raise SystemExit('CLI não encontrada no pacote oficial.')
base.mkdir(parents=True,exist_ok=True)
(base/'bin').mkdir(exist_ok=True)
# Keep the complete release layout, including possible model assets and attribution.
release=base/'release'
if release.exists():shutil.rmtree(release)
shutil.move(str(unpacked),release)
binary=release/bins[0].relative_to(unpacked)
binary.chmod(binary.stat().st_mode|0o100)
models=[p for p in release.rglob('models') if p.is_dir()]
if len(models)==1 and not (base/'models').exists():(base/'models').symlink_to(models[0],target_is_directory=True)
target=base/'bin'/'pdfcraft-cli'
if target.exists() or target.is_symlink():target.unlink()
target.symlink_to(binary)
PY
fi
# CLI release omits OCRS models. Install the exact upstream pair, even on existing installs.
# Model attribution: Robert Knight, CC-BY-SA-4.0, PDFCraft v0.23.2 ATTRIBUTION.toml.
mkdir -p "$base/models"
fetch_model() {
 local file="$1" hash="$2"
 if [[ -f "$base/models/$file" ]] && printf '%s  %s\n' "$hash" "$base/models/$file" | sha256sum -c --status -; then return; fi
 curl --fail --location --retry 2 --max-time 300 "https://ocrs-models.s3-accelerate.amazonaws.com/$file" -o "$tmp/$file"
 printf '%s  %s\n' "$hash" "$tmp/$file" | sha256sum -c -
 install -m 0644 "$tmp/$file" "$base/models/$file"
}
fetch_model text-detection.onnx a917b23dbd9524b465df7e922641b3ff2981623df4ded5a0234004ef2fee7cfe
fetch_model text-recognition.onnx 86c145c2edb96c8caed5b1ebb8f44d706408922211451c309c625157dd6061c5
printf '%s\n' 'OCRS models: Robert Knight, CC-BY-SA-4.0' 'https://github.com/robertknight/ocrs' 'https://creativecommons.org/licenses/by-sa/4.0/' 'https://github.com/storytold/pdfcraft/blob/v0.23.2/ATTRIBUTION.toml' > "$base/models/ATTRIBUTION.txt"
export PDFCRAFT_MODELS="$base/models"
"$base/bin/pdfcraft-cli" run ocr_status
echo "PDFCraft instalado. Para OCR Tesseract em português, instale opcionalmente tesseract-ocr e tesseract-ocr-por."
