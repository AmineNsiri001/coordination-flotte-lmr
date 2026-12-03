#!/usr/bin/env bash
# Compile les deux versions du rapport, range les PDF et les zips Overleaf dans livrables/,
# puis supprime les fichiers temporaires de LaTeX.
#   bash compiler.sh
set -e
cd "$(dirname "$0")"
for m in main main_court; do
  latexmk -pdf -interaction=nonstopmode "$m.tex" > /dev/null 2>&1 || { echo "Erreur de compilation : voir $m.log"; exit 1; }
  echo "$m.tex : $(pdfinfo "$m.pdf" | awk '/Pages/ {print $2}') pages, $(grep -a -c Warning "$m.log") avertissement(s)"
done
mkdir -p livrables
mv main.pdf livrables/Rapport_complet.pdf
mv main_court.pdf livrables/Rapport_court.pdf
rm -f livrables/Rapport_overleaf.zip livrables/Rapport_court_overleaf.zip
zip -qr livrables/Rapport_overleaf.zip main.tex references.bib enisobib.bst chapitres pages images -x "*.aux"
zip -qr livrables/Rapport_court_overleaf.zip main_court.tex references.bib enisobib.bst chapitres_court chapitres/2_conception.tex chapitres/2b_chapitre3.tex \
    chapitres/bibliographie.tex chapitres/perspectives_llm.tex pages images -x "*.aux"
latexmk -c main.tex main_court.tex > /dev/null 2>&1
rm -f chapitres/*.aux chapitres_court/*.aux main*.bbl
echo "PDF et zips dans livrables/"
