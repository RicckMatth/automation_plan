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
if [[ -x "$base/bin/pdfcraft-cli" ]]; then
 if [[ -d "$base/models" ]]; then export PDFCRAFT_MODELS="$base/models"; fi
 "$base/bin/pdfcraft-cli" run ocr_status
 exit
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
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
if [[ -d "$base/models" ]]; then export PDFCRAFT_MODELS="$base/models"; fi
"$base/bin/pdfcraft-cli" run ocr_status
echo "PDFCraft instalado. Para OCR Tesseract em português, instale opcionalmente tesseract-ocr e tesseract-ocr-por."
