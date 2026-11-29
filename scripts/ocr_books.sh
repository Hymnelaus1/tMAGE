#!/bin/bash
# OCR of scanned textbooks into page-separated text (pages joined by form feed, same format as knowledge/golden90/books/*.txt).
# Usage: scripts/ocr_books.sh <book.pdf> [jobs]    -> <book>.txt next to the PDF (books stay local, git-ignored)
# Needs: pdftoppm (poppler-utils), tesseract (+ tesseract-langpack-eng).
set -u
PDF="${1:?usage: ocr_books.sh <book.pdf> [jobs]}"
JOBS="${2:-6}"
OUT="${PDF%.pdf}.txt"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/ocr_XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
command -v tesseract >/dev/null || { echo "tesseract not installed"; exit 1; }
N=$(pdfinfo "$PDF" | awk '/^Pages:/{print $2}')
echo "$(date +%T) OCR $PDF: $N pages, $JOBS jobs"
ocr_page() {   # $1 page number; 300 dpi gray render, tesseract page segmentation 1 (auto with orientation)
  p=$(printf '%04d' "$1")
  pdftoppm -f "$1" -l "$1" -r 300 -gray -png "$PDF" "$TMP/p$p" >/dev/null 2>&1
  img=$(ls "$TMP"/p"$p"*.png 2>/dev/null | head -1)
  if [ -n "$img" ]; then tesseract "$img" "$TMP/t$p" --psm 1 -l eng >/dev/null 2>&1; rm -f "$img"; fi
  [ -f "$TMP/t$p.txt" ] || : > "$TMP/t$p.txt"
}
export -f ocr_page; export PDF TMP
seq 1 "$N" | xargs -P "$JOBS" -I{} bash -c 'ocr_page {}'
: > "$OUT"
for i in $(seq 1 "$N"); do
  cat "$TMP/t$(printf '%04d' "$i").txt" >> "$OUT"; printf '\f' >> "$OUT"
done
echo "$(date +%T) wrote $OUT ($(wc -w < "$OUT") words, $N pages)"
