# Bilan des essais — version Nav2 (26 novembre 2026)

Résumé : la flotte de 3 LMR navigue avec **Nav2** sur une carte construite par **SLAM**, se
localise par **AMCL**, et le coordinateur gère tâches, priorités, pannes et **2 bornes de charge
pour 3 robots**. **20 essais sur 20 vont au bout** (E1 à E14, dont E1 ×3, E3 ×3, E4 2 s rejoué ; mise à jour du 27/11
en bas de page) : toutes les tâches valides sont faites. Résultats dans `~/lmr_resultats/` (un dossier par essai).
Pour tout voir vous-même : `VERIFICATION.md`. Détail et discussion : chapitre 6 du rapport.

L'ancien bilan (version à graphe de voies et verrous, nuit du 24/11) est archivé dans
`~/lmr_archives/BILAN_NUIT_v1.md` ; ses essais dans `~/lmr_resultats/_archive_*` et
`~/lmr_archives/avant_nav2_20261124_1753.tar.gz`.

## Résultats de la série finale (code définitif, 26/11)

| Essai | Ce qu'il montre | Tâches | Durée totale | Distance mini | Arrêts lidar | Accostage moy./max |
|---|---|---|---|---|---|---|
| E1 nominal (×3) | 3 robots, 5 transports, « plus proche » | 5/5 | 256 / 264 / 283 s | 1,47 / 1,36 / 1,28 m | 0 | 0,3–0,4 / ≤ 0,8 cm |
| E2 FIFO | stratégie « premier robot dans l'ordre » | 5/5 | 282 s | 0,99 m | 0 | 0,5 / 1,3 cm |
| E3 sans coordination | règle de priorité et dégagement désactivés | 5/5 | **303 s** | **0,94 m** | 2 | 0,6 / 1,2 cm |
| E4 latence 0,5 s | retard réseau simulé | 5/5 | 260 s | 1,21 m | 3 | 0,7 / 1,5 cm |
| E4 latence 2 s | retard réseau simulé | 5/5 | 251 s | 1,42 m | 0 | 1,5 / **10,1 cm** |
| E5 urgence | préemption d'un robot pour l'ordre urgent | 4/4 | 429 s | 1,38 m | 0 | 0,5 / 1,2 cm |
| E6 panne | panne de r2, réaffectation, évacuation ; r3 en charge | 3/3 | 436 s | 1,12 m | 0 | 0,7 / 1,3 cm |
| E7 refus | 4 ordres impossibles refusés | 1/1 (+4 refus) | 168 s | 2,0 m | 0 | 0,6 cm |
| E8 nominal | 4ᵉ répétition (caméras sans image, voir plus bas) | 5/5 | 262 s | 1,32 m | 1 | 0,5 / 0,9 cm |
| E9 endurance | 7 tâches enchaînées | 7/7 | 441 s | 1,16 m | 7 | 0,6 / 1,9 cm |
| E10 recharge | 3 robots à batterie basse, 2 bornes | 3/3 + 3 recharges | tâches 164 s, fin des charges 762 s | 1,41 m | 0 | 0,6 / 0,9 cm |

Autres mesures :
- erreur de localisation AMCL : 6 à 10 cm en moyenne selon l'essai (pointes à ~40 cm) ;
- position finale réelle des palettes dans Gazebo : sur le bon poste, ≤ 2 cm du centre, sauf
  une palette à 12,8 cm dans E4 (2 s de latence) ;
- E10 : r2 et r3 vont aux bornes après leur tâche ; r1 passe sous 25 % au parking et
  **attend 119 s** qu'une borne se libère ; chaque robot quitte la borne à 90 %.

Ce qu'on peut en conclure :
- **plus rapide que la première version** : nominal en 256–283 s contre 438 s (≈ 40 %), car
  les robots prennent le plus court chemin et ne s'arrêtent plus aux verrous ;
- **la coordination reste utile avec Nav2** : sans elle, deux robots passent à 0,94 m au départ
  des parkings et l'essai dure 14 % de plus (un seul essai) ;
- **la distance de 1,8 m n'est plus garantie** (pas de verrous) : la règle de priorité réduit les
  rapprochements sans les interdire ;
- **moins reproductible** : ±10 % sur la durée du nominal (petites différences de Nav2).

## Problèmes trouvés et corrigés le 26/11
1. **Accostage bloqué** : un robot arrivé au point d'approche avec ~20 cm de décalage voyait le
   bout d'un muret comme un obstacle et restait arrêté. Corrigé : zone lidar réduite à une bande
   centrale de 40 cm pendant l'entrée, recul de 50 cm et nouvel essai après 15 s.
2. **Interblocage face à face** : deux robots à 0,8 m l'un de l'autre, le contrôleur de Nav2 de
   chacun refusant de tourner (« collision ahead »). Corrigé : **dégagement** — si deux robots
   à moins de 1,8 m restent immobiles 10 s, le moins prioritaire fait 1,2 m en ligne droite.
3. **Recharge** : les parkings rechargeaient tous les robots. Maintenant seules les 2 bornes
   rechargent (action `charger`) ; parkings = attente (`garer`) ; file FIFO pour les bornes.
4. **Scénario panne** : le déclenchement « quand r2 passe sur le nœud O0 » n'avait plus de sens
   sans voies ; panne à t = 20 s.
5. **Tableaux de bord** : ils lisaient encore les voies et les verrous ; adaptés (colonne
   « cède à », bornes sur le plan web).

## Points restés ouverts
- ~~E4 (2 s) : palette posée à 12,8 cm du centre, cause non établie~~ → **expliqué et corrigé le 27/11** (voir en bas).
- E5 : un robot chargé reste bloqué ~160 s juste avant la zone où marche le piéton ; Nav2
  abandonne 3 fois avant de passer (réglage Nav2 pour robot chargé à améliorer).
- Caméras de capture (`cameras:=true`) : créées dans Gazebo, elles publient bien leurs images,
  mais l'enregistrement automatique sur disque (`<save>`) ne produit rien, avec ou sans fenêtre.
  Contournement utilisé pour le rapport : pont ROS sur `/world/cellule/model/vue_*/link/link/sensor/camera/image`
  et petit script qui enregistre les PNG (vues dans `~/lmr_resultats/captures_nav2/captures/`).

## Ajouts du 26/11
- 2 bornes S1, S2 (hall sud-ouest) + scénario `recharge` (E10) ;
- règle de dégagement, accostage robuste ;
- 15 tests unitaires réécrits pour la version Nav2 (`python3 -m pytest -q test/`) ;
- marquage des voies retiré du monde et du plan ; `cellule.yaml` sans voies ;
- `lancer_essais.sh` : `rviz:=false`, E10 ; analyse : cessions, dégagements, état « en charge ».
- palettes affichées semi-transparentes (`models/palette_600kg`) : un robot qui porte une palette restait caché dessous (palette 1,2 m, robot 0,95 m) ; collisions et capteurs inchangés ; captures du chapitre 3 refaites.

## Mise à jour du 27/11
- **Accostage corrigé** (`agent_robot.py`, `TOLERANCE_MURETS`) : dans E4 2 s, le dépassement de 13 cm
  ne venait pas de la latence. r1 traversait à 1,7 m devant r2 ; ses points ont été pris pour un bout
  de muret et r2 a cru le milieu du support plus loin. Une mesure des murets qui éloigne le milieu de
  plus de 10 cm par rapport à l'odométrie est maintenant rejetée.
- Rejoué avec ce correctif : **E4 2 s** 255,0 s, accostage max 1,1 cm, palettes ≤ 0,7 cm ;
  **E14** (nominal, non-régression) 264,0 s, mêmes affectations, dmin 1,48 m.
- **E3 répété** : 303,4 / 243,6 / 273,2 s (moy. 273 s contre 265 s avec coordination) ; dmin 0,94 /
  0,91 / 0,81 m ; 2 / 3 / 3 arrêts lidar. Le gain de temps de 14 % du 1er essai n'est **pas confirmé** :
  la coordination apporte de la sécurité, sans ralentir.
- E11 silence (162 s, robot muet détecté en 5 s) et E12 coincement (203 s, escalade à 107 s) :
  essais filmés `~/lmr_resultats/captures_rapport_*` ; E13 non-régression après le LLM : 262,8 s.
- Point ouvert : 2 décalages **latéraux** d'accostage (6,1 cm E3 rép. 3, 3,3 cm E14), sans robot proche,
  cause non établie.
- Évaluation LLM (31 phrases, `scripts/evaluer_llm.py`) : 30/31 (gemini-3.1-flash-lite, 1,9 s moy.),
  31/31 (3.5-flash-lite, 4,2 s) ; 39 tests unitaires.
