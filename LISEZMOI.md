# Projet semestriel 5 — Coordination d'une flotte de robots mobiles latents (ENISo)

Dossier de travail, rangé par étape du projet.

| Dossier / fichier | Contenu |
|---|---|
| `Documents_reference/` | documents reçus : rapport modèle (Trabelsi Hamza), `from_jasser/` (monde et robot d'origine de Jasser) |
| `Etat_de_l_art/` | état de l'art : sources LaTeX, images, PDF final `etat_de_l_art_vf_PS5.pdf` |
| `Conception/documents/` | plan de conception et étapes de dessin des pièces (md, tex, zip Overleaf) |
| `Conception/blender/` | modèle 3D Blender du robot (v3) et ses scripts ; voir son `LISEZMOI.md` |
| `Conception/blender/presentation/` | vues de présentation du robot |
| `Conception/blender/versions/` | anciennes versions du modèle (v1, v2) et anciens fichiers |
| `simulation/` | espace de travail ROS 2 (`build/`, `install/`, `log/` sont générés par colcon) |
| `simulation/src/lmr_coordination/` | paquet ROS 2 du projet (coordinateur, agents, LLM, tableau de bord) ; voir son `README.md` |
| `simulation/src/lmr_coordination/VERIFICATION.md` | guide pas à pas pour tout relancer et vérifier |
| `simulation/src/lmr_coordination/BILAN_NUIT.md` | résultats de tous les essais |
| `Rapport/` | sources LaTeX : `main.tex` (complet), `main_court.tex` (court), `chapitres/`, `chapitres_court/`, `pages/`, `images/` |
| `Rapport/compiler.sh` | compile les deux rapports et met PDF + zips Overleaf dans `livrables/` |
| `Rapport/livrables/` | **`Rapport_complet.pdf`** (93 p.), **`Rapport_court.pdf`** (56 p.), zips Overleaf ; anciennes versions dans `anciennes_versions/` |
| `Rapport/notes/` | `A_VERIFIER.md` (état final, chiffres clés), `plan_rapport.md` |
| `~/lmr_resultats/` | résultats bruts des essais (un dossier par essai), hors de ce dossier |
| `~/lmr_archives/` | anciennes versions (rapport, code avant Nav2, modèle du robot), hors de ce dossier |

Reste à faire : chapitre 2 (conception) dans `Rapport/chapitres/2_conception.tex`, commun aux deux versions.
