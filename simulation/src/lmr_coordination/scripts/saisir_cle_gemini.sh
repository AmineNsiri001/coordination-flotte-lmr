#!/usr/bin/env bash
# Enregistre la clé Gemini dans ~/.config/lmr/gemini_api_key (droits 600), sans l'afficher.
set -e
mkdir -p ~/.config/lmr
read -rsp "Cle Gemini (rien ne s'affiche) : " K
echo
printf '%s' "$K" > ~/.config/lmr/gemini_api_key
chmod 600 ~/.config/lmr/gemini_api_key
unset K
echo "-> enregistree dans ~/.config/lmr/gemini_api_key"
