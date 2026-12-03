# Dashboard web et coordinateur LLM de la flotte — version Nav2

## Lancer
```bash
cd ~/Projects/Projet_semestriel_5/simulation && source /opt/ros/jazzy/setup.bash && source install/setup.bash
./src/lmr_coordination/scripts/arreter_sim.sh               # aucune simulation orpheline
ros2 launch lmr_coordination simulation.launch.py          # terminal 1 (simulation sans scénario)
ros2 run lmr_coordination dashboard                       # terminal 2, puis ouvrir http://localhost:8080
```
Aucune dépendance à installer : serveur HTTP de la bibliothèque standard Python, flux temps réel en
Server-Sent Events.

## Fichiers
| Fichier | Rôle |
|---|---|
| `lmr_coordination/dashboard.py` | nœud ROS + serveur web (`/api/cellule`, `/api/flux`, `/api/ordre`, `/api/chat`, `/api/plan`) |
| `lmr_coordination/llm.py` | coordinateur LLM : phrase -> plan d'ordres (robot choisi par ordre), boucle de correction avec le vérificateur (Gemini, secours Ollama) |
| `test/test_llm.py` | tests de la boucle de correction (faux LLM) et des contrôles du coordinateur |
| `scripts/saisir_cle_gemini.sh` | enregistre la clé dans `~/.config/lmr/gemini_api_key` (droits 600, saisie masquée) |
| `dashboard/index.html` | page « FLEET COMMAND » : carte en direct (zoom, calques, sélection), flotte, tâches, coordinateur IA (plan à confirmer), journal filtrable, panneau manuel |

## Fait
- 24/11 (testé avec de fausses données) : plan 2D, tableaux robots / tâches, journal du
  coordinateur, ordre manuel (transport, évacuation) -> `/coordination/ordres`, chat qui affiche
  l'ordre proposé avec **Confirmer / Annuler**.
- 26/11, adaptation à la version Nav2 :
  - plus de voies ni de verrous : le plan montre les postes, les parkings d'attente, les
    **bornes de charge** (en rouge), les axes d'entrée des postes (orange), les palettes et les
    robots orientés ; les points d'accès ne sont plus dessinés ;
  - colonne « cède à » (robot à qui il cède le passage) au lieu de « verrous » ;
  - les statuts de recharge apparaissent dans le tableau des robots (`vers_borne`,
    `attente_borne`, `charge`) ;
  - vérifié : le nœud démarre, `/api/cellule` et la page répondent. **Pas encore revu en direct
    avec Gazebo** depuis le passage à Nav2.

- 26/11 soir, **LLM branché** (`llm.py`, bibliothèque standard seulement) : Gemini avec sortie
  JSON imposée par un schéma, température 0, état de la cellule (palettes, robots, tâches) dans la
  consigne ; l'ordre rendu est recontrôlé (postes et robots existants) avant d'être proposé.
  Clé : `GEMINI_API_KEY` ou `~/.config/lmr/gemini_api_key`. Modèles essayés dans l'ordre
  `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-flash-lite-latest`, `gemini-3.8-flash`
  (la série 2.5 renvoie 404 aux nouvelles clés ; les flash complets sont souvent saturés, 503 ou
  sans réponse) ; forcer un modèle avec `LMR_GEMINI_MODELE`. Secours : Ollama (`LMR_OLLAMA_MODELE`,
  défaut qwen2.5:3b), **non installé** sur ce PC. Premier test hors Gazebo, 7 phrases : 7/7 correctes
  (transport, urgence implicite « vite fait », évacuation, refus « quel stock ? », refus « pas de
  palette sur Q2 », question batterie), 1 à 3 s par réponse ; `/api/chat` testé via le dashboard.

- 26/11 soir, **test avec Gazebo** (simulation sans scénario, essai `test_dashboard_llm`) :
  « amène la palette du stock 2 au quai 1, c'est urgent » -> Confirmer -> T1 K2->Q1 urgente (r3) ;
  « prends ce qu'il y a sur K1 et pose-le au poste de travail 1 » -> T2 K1->P1 (r2) ;
  « déplace la palette de K2 vers P2 » -> refus du LLM (palette déjà demandée par T1, lu dans
  l'état en direct). 2/2 tâches terminées en 159 s, accostage moy 0,3 cm (max 0,9), palettes
  vérifiées dans Gazebo (≤ 0,8 cm), dist min 1,55 m, 1 arrêt lidar. Plan, tableaux, journal et
  chat se mettent à jour en direct.

## Circuit d'une demande (26/11 nuit, conforme à l'état de l'art)
1. L'opérateur écrit une phrase dans le chat (une ou plusieurs demandes).
2. Le LLM (`llm.planifier`) la **découpe en ordres** et **choisit le robot** de chaque transport ; il
   reçoit l'état de la cellule (palettes, robots, tâches en cours, distance de chaque robot à
   chaque poste).
3. Le **vérificateur contrôle le plan à blanc** (`{"type": "verifier_plan"}` -> `/coordination/reponses`,
   rien n'est créé) : postes, palettes, réservations, robot choisi (ni en panne, ni en recharge,
   batterie suffisante s'il est libre). Les ordres refusés sont **renvoyés au LLM avec les raisons**,
   qui corrige le plan (2 corrections au plus).
4. Le plan vérifié est montré à l'opérateur : **Confirmer** ou **Annuler**.
5. Après confirmation, le dashboard envoie les ordres un par un (avec un `id`) ; le vérificateur
   les recontrôle à la réception (l'état a pu changer) et sa réponse s'affiche dans le chat
   (« Envoyé -> tâche T3 » ou « Refusé : raison »).
6. Le chat reçoit aussi les **alertes et comptes rendus** du coordinateur (`/coordination/evenements`) :
   panne, blocage, tâche bloquée, réaffectation, batterie faible, attente de borne, dégagement,
   ordre refusé, évacuation, palette posée, toutes les tâches finies.
7. Chaque décision est enregistrée dans `~/lmr_resultats/llm_decisions.csv` : modèle, nombre
   d'appels, durée de chaque appel, durée totale de la décision (objectif < 5 s), ordres proposés,
   refus restants, issue (proposé / confirmé / annulé / sans ordre), réponses du coordinateur.

Côté coordinateur, les champs `robot` et `id` sont facultatifs : les scénarios d'essai (sans ces
champs) suivent exactement l'ancien chemin. Robot choisi occupé : la tâche l'attend ; s'il tombe
en panne avant, le choix est abandonné (`choix_abandonne`) et la tâche suit l'affectation normale ;
une urgence ne peut préempter que le robot choisi. L'évacuation est refusée pour un robot qui
n'est ni en panne ni bloqué (action irréversible : retrait du modèle dans Gazebo).

### Essai avec Gazebo (26/11 ~19h, essai `test_llm_plans`)
| Demande | Résultat |
|---|---|
| « apporte la palette du stock 1 au poste de travail 1, et envoie celle du poste 3 au quai 2 en urgence » | 2 ordres, K1->P1 par r3 (le plus proche, 5,0 m) et P3->Q2 urgent par r1 (le plus proche, 15,0 m) ; 3,6 s, 1 appel ; confirmés -> T1, T2, terminées |
| (r2 mis en panne) | alerte « Panne de r2 » dans le chat |
| « r2, amène la palette du stock 2 au poste de travail 2 » | refus par le LLM lui-même (r2 en panne dans l'état), 1,3 s |
| « r2 est réparé, utilise r2 pour ... » | plan avec r2 -> **refusé par le vérificateur** -> LLM corrige avec r3 ; 6,3 s, 2 appels |
| plan ci-dessus confirmé après qu'une autre demande (P1->P2 urgent, T3) a réservé P2 | refusé à la réception (« poste P2 déjà réservé par T3 ») : le recontrôle à l'envoi rattrape un plan devenu périmé |
| comptes rendus | « Tâche T1 terminée par r3 : palette posée en P1 », etc. |

Temps de décision : 1,3 à 3,7 s avec un seul appel ; 6 à 7,4 s quand le vérificateur fait corriger
le plan (2 appels) — au-dessus de l'objectif de 5 s dans ce cas. Modèle : gemini-3.5-flash-lite
(les modèles Pro / flash complets sont indisponibles ou saturés avec la clé gratuite).

### Non-régression (26/11 ~20h, essai `regression_llm_nominal`, scénario nominal sans GUI)
Avec le code du coordinateur LLM, le scénario nominal (ordres sans `robot` ni `id`) donne :
5/5 tâches, makespan 264,0 s, dist min 1,29 m, accostage moy 0,5 cm (max 0,8), palettes ≤ 0,9 cm,
0 arrêt lidar, 1 cession, 0 dégagement, aucun refus ; **mêmes affectations que E1** (r3, r2, r1,
r2, r3). Dans la plage des E1 (256 / 264 / 283 s, dmin 1,28–1,47 m) : les essais E1–E10 restent valables.

### Évaluation sur 31 phrases (26/11 ~19h35, `scripts/evaluer_llm.py`, résultats dans ~/lmr_resultats/eval_llm)
Sans Gazebo : vrai circuit `llm.planifier` (Gemini) + contrôle à blanc par le vrai nœud coordinateur,
état fixé (robots aux parkings, palettes initiales) modifié selon le cas (robot en panne, en
recharge, tâche en cours). 7 catégories : simple (6), urgence (4), plusieurs ordres (4), choix /
contrainte de robot (5), ambigu ou impossible (7), question (3), évacuation (2).
- **31/31 plans corrects** (toutes catégories) ; 2 décisions corrigées grâce au vérificateur (A3 :
  poste P3 occupé, A6 : palette K2 déjà demandée -> le LLM retire l'ordre et l'explique).
- Robot choisi : le libre le plus proche dans 11/14 cas, à moins de 0,4 m du plus proche dans
  14/14 (les 3 parkings sont à 2 m l'un de l'autre).
- Temps : décision moyenne 4,2 s, médiane 4,3 s, max 8,4 s ; **20/31 décisions sous 5 s** ; par appel
  Gemini (34 appels) moyenne 3,8 s, max 6,6 s, 24/34 sous 5 s. Les dépassements viennent des
  corrections (2 ou 3 appels) et de la variabilité du service gratuit (une 1re passe : moyenne
  3,5 s, 24/31 sous 5 s). Modèle : gemini-3.5-flash-lite.
- 1re passe (distances arrondies au mètre dans la consigne) : aussi 31/31, mais robot le plus
  proche 5/14 (égalités artificielles) -> distances au décimètre depuis ; fichiers
  `*_distances_arrondies_au_metre.*`.

### Choix du modèle (26/11 ~19h45)
Même jeu de 31 phrases, juste après : **gemini-3.1-flash-lite** décision moyenne 1,85 s, médiane
1,2 s, 29/31 sous 5 s, 30/31 correctes (le cas raté M2 = délai de 10 s dépassé, aucune réponse ;
rejoué 3 fois : 3/3 corrects en 1,2 à 4,4 s) ; gemini-3.5-flash-lite 4,2 s, 20/31 sous 5 s, 31/31.
Aucun jeton de « réflexion » dans les deux (usageMetadata). -> 3.1-flash-lite en premier,
3.5-flash-lite en secours, délai ramené à 7 s par modèle. Fichiers `*_gemini-3.1-flash-lite.*` et
`*_gemini-3.5-flash-lite.*` dans ~/lmr_resultats/eval_llm (bilan.json = 3.1-flash-lite).
Nuance sur le 31/31 de 3.5-flash-lite : R4 (« r2 est réparé, utilise r2... ») = refus expliqué au
lieu d'une réaffectation à r1/r3 (admis par le cas, mais pas le meilleur plan).

### Essai en direct, scénario recharge + chat (essai `test_recharge_dashboard`)
Vus dans le chat / la page avec Gazebo : cession de passage (« cède à r3 »), batterie faible
(r3 24 %, r2 25 % -> borne), robot en charge, dégagement (r2 bloqué contre r1 à 0,93 m),
comptes rendus de fin de tâche. Plan du chat (K3 -> Q2, robot occupé r3 choisi : la tâche
l'attendra) devenu périmé avant confirmation (même trajet envoyé par le formulaire manuel) :
refus à la réception affiché **une seule fois**. Robot choisi parti en recharge : le choix est
abandonné (`choix_abandonne`) et la tâche suit l'affectation normale (test unitaire).

### Robot bloqué : panne, silence, coincement (26/11 soir)
- **Panne ou silence** (robot qui ne publie plus son état depuis 5 s) : panne déclarée, sa tâche
  est réaffectée ; à la reprise, palette levée -> il finit sa tâche bloquée, sinon retour au
  parking. Scénario `silence` (r2 muet de t=20 à 90 s) : détecté à t=30, T2 passée à r1, r2
  revenu au parking C2, tout fini à 154,8 s (essai `test_silence`).
- **Coincement** (mur, obstacle, aucun robot à moins de 1,8 m) : immobile en route 15 s, ou sans
  0,5 m de progrès vers son but depuis 30 s (il tourne autour de l'obstacle), ou Nav2 en échec ->
  aide du coordinateur (dégagement de 1 m au plus vers l'espace libre du lidar, cartes de coût
  effacées, but renvoyé), 2 aides à 30 s d'écart ; toujours coincé 60 s après la 1re aide ->
  escalade : à vide, tâche réaffectée et retour au parking ; chargé, arrêt et tâche bloquée.
  Scénario `coincement` (caisse 1,2 m sur l'approche de K1, retirée après l'escalade), essai
  `test_coincement` : aides à 67 et 97 s, escalade à 127 s, T1 passée à r1, r3 revenu en C3 à
  140 s, tout fini à 236,6 s (accostage 0,4 cm). Premier essai archivé
  (`_archive_essais_provisoires/test_coincement_aides_remises_a_zero`) : le robot oscillait
  autour de la caisse, chaque petit rapprochement remettait les aides à zéro, escalade à 260 s
  seulement ; corrigé (suivi par but, résolu seulement 1 m plus près que jamais ou but atteint,
  test unitaire de l'oscillation).
- `GZ_IP=127.0.0.1` dans les lancements : Gazebo ne dépend plus du wifi (une coupure avait figé
  un essai).

### Refonte « FLEET COMMAND » (26/11 ~20h30)
Page réécrite (thème sombre, palette #0B1120 / #3B82F6 / #06B6D4, police Inter + mono), **sans
changer** les points d'accès (`/api/cellule`, `/api/flux`, `/api/ordre`, `/api/chat`, `/api/plan`),
le coordinateur, le LLM ni l'affectation ; tout ce qui est affiché vient du flux en direct.
Ancienne page : `~/lmr_archives/dashboard_index_avant_refonte_20261126_2024.html`.
- en-tête : état du système, de la liaison et de la simulation (temps figé détecté), cloche des
  alertes (compteur non lus), réglages (animations, suivi du journal ; mémorisés dans le navigateur) ;
- carte : grille 1 m / 5 m, postes par rôle, palettes, robots avec anneau d'état (mouvement,
  défaut, arrêt de sécurité, charge, retour, attente), traces, destinations, cercles de sécurité
  (1,8 m), liens de cession ; zoom à la molette, glisser, ajuster, calques, légende, sélection
  d'un robot (clic sur la carte ou sur sa fiche) ;
- flotte : fiches (statut, activité, jauge de batterie avec les deux seuils, tâche, destination) ;
- tâches : badges de priorité et d'état ; résumé actives / terminées / en échec ;
- coordinateur IA : carte « Plan proposé » (robot, origine, destination, priorité, motif calculé
  sur l'état en direct), Confirmer / Annuler, temps de décision, modèle, corrections ; alertes et
  comptes rendus dans le fil ;
- journal : catégories (tâches, trafic, énergie, alertes, LLM, robots / système) filtrables,
  bouton Effacer ; panneau manuel (transport normal / urgent, évacuation).
Vérifié en direct (1920×1080, 1280, 375 px sans défilement horizontal) pendant le scénario
coincement : plan LLM proposé puis annulé, alertes de coincement / escalade / résolution,
filtres, calques, zoom, sélection. Corrigé pendant la vérification : clic sur un robot de la
carte sans effet (capture du pointeur), alerte `coincement` classée « trafic » au lieu
d'« alerte », journal vide sans message, accords (« 1 actives »), carte trop petite sur mobile.

### Identité « Precision Engineering Console » (26/11 ~22h, remplace le thème sombre)
Deuxième refonte, sur demande (le thème sombre faisait « tableau de bord IA générique ») :
interface claire inspirée du dessin technique et des consoles industrielles, toujours sans
changer les points d'accès, le coordinateur, le LLM ni l'affectation (seuls couleurs, libellés et
gabarits HTML changent dans le script ; diff vérifié). Version sombre archivée :
`~/lmr_archives/dashboard_index_fleet_command_sombre_20261126.html`.
- palette claire (#F1F2EE / #FAFAF7, pétrole #245B62, bleu #426A85, orange sécurité #D77A35,
  vert #39836A, rouge #BD5148), IBM Plex Sans / Mono (repli Noto Sans / DejaVu Sans Mono hors
  ligne), angles de 3 px, pas de lueur ni de dégradé, majuscules réduites, sections numérotées
  01 à 06 ;
- couleurs d'identité des robots (acier, graphite, aubergine) distinctes des couleurs d'état ;
- espace de travail en plan coté : repères de cadre, cotes x / y tous les 5 m, glyphe des axes,
  postes avec coins de repérage et croix de centre, réticule de destination, viseur de sélection,
  cartouche (échelle graphique, flotte, postes, distance de sécurité) et nomenclature (masquable
  par les calques) ;
- flotte en bandeau d'instruments (jauge graduée avec les deux seuils) ; missions en tableau
  (priorité urgente : marqueur ▲ orange ; terminées estompées ; échecs barrés) ;
- dispatch LLM en chronologie : commande opérateur, interprétation, « Plan de coordination »
  (séquence, robot, origine, destination, priorité, justification, contrôle du vérificateur :
  conflits = ordres non retenus avec leurs raisons), puis retours accepté / rejeté / terminé ;
- journal en console de diagnostic (marqueurs de catégorie, filtres soulignés, alertes teintées) ;
  commande manuelle marquée « MAN » (le dispatch « LLM »), évacuation en bouton de danger.
Vérifié avec captures pleine résolution (Chrome sans fenêtre piloté par CDP) en 1920, 1366 et
375 px, et en direct : identifiants du script tous présents, filtres, Effacer, cloche, réglages,
calques, zoom, sélection, plan LLM réel (2 ordres, vérifié). Pendant ces essais, un serveur
Gazebo orphelin (resté d'un lancement en arrière-plan) a faussé un essai de démonstration :
archivé (`_archive_essais_provisoires/demo_design_deux_gazebo`) ; la non-régression, elle, avait
tourné avec un seul serveur.

### Non-régression après silence / coincement (essai `regression_coinc_nominal`)
5/5 tâches, 272,2 s (E1 : 256–283), mêmes affectations que E1, aucune aide de coincement à tort ;
distance min 1,13 m (E1 : 1,28–1,47) lors d'un croisement r1/r3 réglé par cession puis dégagement
(mécanisme existant, comme E1 rép. 3) ; accostage moy 0,8 cm (max 2,8).

### Alignement sur place ≠ coincement ; captures pour le rapport (26/11 nuit)
Pendant les captures, l'essai nominal a reçu une aide de coincement à tort : r3 tournait sur
place ~28 s avant l'accostage de K1 (normal pour Nav2/RPP). Règle ajoutée dans `aider_coinces` :
à moins de `DISTANCE_ALIGNEMENT` = 2 m du but, un robot qui a tourné (> 0,2 rad) dans les 3 s et
reste dans un rayon de 0,3 m depuis ≥ 10 s s'aligne, il n'est pas coincé. Un robot qui tourne
**et** se déplace près du but (oscillation contre la caisse) reste un coincement. Deux tests
ajoutés (39 tests passent). Revalidation : `test_coincement` aides 47,3 / 77,3 s, escalade
107,3 s, fin 207,4 s ; nominal `regression_alignement_nominal` 5/5, 262,8 s, dmin 1,32 m,
accostage 0,5 / 1,0 cm, mêmes affectations que E1, 0 aide à tort.
Leçon : le dashboard garde l'historique des alertes depuis son démarrage → le relancer avant
chaque essai capturé.
Captures : `~/lmr_resultats/captures_rapport/` (`dashboard/` 01–14 nominal + LLM, 20–24 silence,
30–35 coincement, 2× = 3840×2160 ; `figures_llm/` ; `rviz/` ; `gazebo/`).

### Raffinement UI/UX du dashboard (27/11 nuit)
Même identité (ivoire, graphite, pétrole), mêmes points d'accès et même logique ; seule addition
côté serveur : `dashboard.py` s'abonne en lecture à `/rX/plan` (nav_msgs/Path de Nav2), sous-échantillonné
tous les 0,25 m, et l'envoie dans le flux (`chemins`). Sauvegarde de la version précédente :
`~/lmr_archives/dashboard_index_precision_console_avant_raffinement_20261127_0051.html` et
`dashboard_py_avant_raffinement_20261127_0051.py`.
- Plan : robots à l'échelle (0,95 × 0,65 m, scanners, cap), anneau d'état (attente, sécurité,
  bloqué, défaut, charge) + pastille « ! », étiquette « R1 · T3 », activité du robot choisi,
  trajectoire récente nette / ancienne estompée, chemin Nav2 en tirets fléchés (tronçon courant :
  les robots vont de nœud en nœud du graphe) + ligne de visée vers la destination finale,
  réservations ▲ prise / ▼ dépose sur les postes, info-bulle des postes, curseur en x/y monde,
  % de zoom, autres robots atténués quand un robot est choisi, Échap pour désélectionner.
- Flotte : un seul état opérationnel (Disponible, En mouvement, En mission, Retour, En attente,
  Arrêt sécurité, Bloqué, Défaut, En charge), batterie à 20 segments avec graduations des seuils.
- Missions : progression affectée / en cours / terminée ; clic = route source → destination sur le
  plan + robot affecté sélectionné ; état vide explicite.
- Dispatch : dossier par demande avec la chaîne instruction → interprétation → vérification →
  confirmation → exécution ; plan « PROPOSÉ » / « VÉRIFIÉ » / « CONFIRMÉ » / « ANNULÉ » ; après
  confirmation, chaque ordre suit l'état réel de sa tâche (accepté → affecté → en exécution →
  terminé / bloqué). Aucun raisonnement interne affiché.
- Journal : libellés en français, événements clés marqués, compteurs par filtre.
- Commande manuelle : choix du robot (champ `robot` existant, « auto » par défaut), inversion
  origine/destination, évacuation confirmée en deux temps (4 s).
- Testé en direct (nominal, sans GUI) en 1920×1080, 1366×768 et 375 px ; « Simulation figée »
  seulement après 8 s sans progression du temps simulé (Gazebo lent quand la machine est chargée).

### Finition pour la soutenance (27/11 nuit)
Sauvegarde avant cette passe : `~/lmr_archives/dashboard_index_version_finale_20261127_0118.html`.
Plan : liseré clair sous les robots, disque de sélection, vecteur vitesse (longueur = v), disque
sur la destination, chemin Nav2 en tirets avec liseré (distinct du parcouru, plein et estompé).
Dispatch : chaîne commande → interprétation → choix du robot → contraintes → affectation →
exécution ; chaque ordre = une ligne de décision (« R3 transporte K1 → Q1 ») + « Pourquoi ce
robot » + piste proposé · validé · affecté · exécuté suivie en direct. Contraste des textes
secondaires renforcé. Testé avec Gemini et Nav2 (plan vérifié, confirmé, tâche suivie).
Remarque : un lancement avec `scenario:=…` arrête toute la simulation quand ses tâches sont
finies ; pour une démonstration du chat, lancer sans scénario.

### Refonte esthétique « produit industriel » (27/11 nuit)
Surcouche CSS « Design system v2 » en fin de `<style>` (aucune logique touchée) : Inter (interface)
+ Geist Mono (valeurs), surfaces blanches sur fond gris chaud, rayons 10/7 px, ombres en deux
couches, accent pétrole #0F5E62, états vert/orange/rouge/bleu désaturés. En-tête : KPI en
grands chiffres, pastilles d'état avec onde lente sur « en direct ». Panneaux avec icône,
cartes robots séparées (survol, sélection à la couleur du robot), tags d'état teintés, filtres
du journal en contrôle segmenté, champs et boutons unifiés. Entrée des panneaux = léger
glissement sans fondu (les captures ne montrent jamais de panneau vide).
Sauvegardes : `~/lmr_archives/dashboard_index_avant_refonte_premium_*.html` (avant) et
`dashboard_index_refonte_premium_*.html` (après). Testé en 1920×1080, 1366×768, 375 px, avec
une commande LLM confirmée (T1 affectée à r3, piste proposé → affecté).

### Audit « zéro faute » (27/11)
Contrôles automatiques dans le navigateur (chevauchements de textes HTML et SVG, textes rognés,
troncatures « … », sorties de la vue) en 1920×1080, 1366×768 et 375 px, sur le scénario nominal
et une commande LLM. Corrigé : virgule décimale partout (durée LLM, journal), vrai signe moins
(cotes, coordonnées), espace avant les unités, détails du journal mis en forme en français
(« prise dans 41 s · énergie 13,5 % », texte brut en info-bulle), pluriels exacts, robots
toujours notés R1/R2/R3 à l'affichage, état « En mouvement » cohérent avec l'activité, graduations
de batterie 90/100 qui se chevauchaient, étiquettes nom/rôle des postes séparées, quais de gauche
alignés contre le poste, cotes retirées si elles tombent sur un poste, vue élargie aux étiquettes,
filtre « Système » (ex « Robots / système ») et filtres sur une 2e ligne sous 1500 px, activités et
détails sur deux lignes au lieu d'être tronqués. Sauvegarde : `~/lmr_archives/dashboard_index_apres_audit_*.html`.

### Commande manuelle réparée (27/11)
Bug : le formulaire lisait `destination.value` par le nom global de l'élément, masqué par la
fonction JS `destination()` → ordre sans destination, refusé par le serveur (« source et
destination obligatoires »). Champs désormais lus par `getElementById`, priorité lue sur le bouton
radio coché. Le panneau affiche la vraie réponse du coordinateur (lue dans son journal) :
« Accepté : tâche T5 (K3 → P1) affectée à R1 » ou « Refusé : pas de palette au poste P1 ».
Testé en direct : transport auto, transport urgent avec robot imposé + inversion, ordre refusé,
évacuation en deux clics (refusée sur un robot en état de marche, comme prévu).

## Reste à faire
1. ~~Test avec Gazebo~~ fait le 26/11 (ordres LLM, cessions, recharge, dégagement).
2. ~~`llm.py`~~ fait le 26/11.
3. ~~Refus du vérificateur dans le chat~~ fait (réponses par `id` + alertes).
4. ~~Évaluation~~ faite (31 phrases, 31/31).
5. ~~Finitions~~ faites le 26/11 : étiquettes du plan placées du côté opposé à l'axe d'entrée
   (avec contour, plus traversées par les axes ni cachées par les robots) ; jauge de batterie
   (rouge < seuil de recharge, orange jusqu'au seuil de reprise, vert au-dessus, traits aux deux
   seuils lus dans cellule.yaml, « → 90 % » pendant la charge).

6. ~~Journal encombré~~ corrigé le 26/11 : quand une tâche attend (ex. batterie insuffisante), le
   coordinateur tente l'affectation chaque seconde ; `plan_refuse` n'est plus journalisé qu'une fois
   par couple robot/tâche, puis seulement si la raison change (test unitaire). Aucun autre usage de
   cet événement (analyse, dashboard) : les résultats des essais ne changent pas.
