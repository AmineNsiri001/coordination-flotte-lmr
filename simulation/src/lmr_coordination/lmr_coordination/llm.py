"""Coordinateur LLM : phrase de l'opérateur -> plan d'ordres JSON vérifié, par Gemini (secours : Ollama).

    planifier(message, etat, cellule, verifier) -> dict (voir plus bas)

  - message  : phrase de l'opérateur, éventuellement plusieurs demandes (« apporte K1 au poste 1
               et ramène la palette du poste 3 au quai 2 ») ;
  - etat     : dernier /coordination/etat (robots, tâches, palettes par poste) ;
  - cellule  : postes, nœuds (positions), robots ;
  - verifier : fonction(ordres) -> [{'ok', 'raisons'}, ...] ou None ; contrôle À BLANC du plan par
               le vérificateur du coordinateur (message « verifier_plan », rien n'est créé).

Le LLM découpe la demande en ordres et choisit le robot de chaque transport. Si le vérificateur
refuse un ordre, ses raisons sont renvoyées au LLM, qui corrige le plan (MAX_CORRECTIONS fois au
plus). Le plan vérifié est ensuite montré à l'opérateur, qui le confirme avant envoi : le LLM ne
publie jamais rien lui-même et ne commande jamais les moteurs.

Format des ordres = celui de /coordination/ordres :
    {"type": "transport", "source": "K2", "destination": "Q1", "priorite": "urgente", "robot": "r3"}
    {"type": "evacuer", "robot": "r2"}

Clé Gemini : variable d'environnement GEMINI_API_KEY, sinon fichier ~/.config/lmr/gemini_api_key.
Modèle : variable LMR_GEMINI_MODELE (sinon on essaie MODELES_GEMINI dans l'ordre).
Secours hors ligne : Ollama sur http://localhost:11434 (modèle LMR_OLLAMA_MODELE, défaut qwen2.5:3b).
Bibliothèque standard uniquement (urllib), aucune dépendance à installer.
"""
import json
import math
import os
import time
import urllib.error
import urllib.request

# Vérifié le 26/11/2026 avec la clé du projet : la série 2.5 n'est plus servie aux nouvelles clés
# (HTTP 404) ; les « flash » complets (3.5 à 3.8) sont souvent saturés (HTTP 503) ou ne répondent
# pas avant le délai. Évaluation sur 31 phrases (scripts/evaluer_llm.py) : 3.1-flash-lite 1,9 s
# par décision en moyenne (29/31 sous 5 s, 30/31 correctes, la 31e = délai dépassé, juste en
# reprise), 3.5-flash-lite 4,2 s (20/31 sous 5 s, 31/31 correctes). Aucun jeton de « réflexion »
# dans les deux cas. 3.1-flash-lite d'abord, les autres en secours.
MODELES_GEMINI = ('gemini-3.1-flash-lite', 'gemini-3.5-flash-lite', 'gemini-flash-lite-latest', 'gemini-3.8-flash')
URL_GEMINI = 'https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent'
URL_OLLAMA = 'http://localhost:11434/api/chat'
FICHIER_CLE = os.path.expanduser('~/.config/lmr/gemini_api_key')
DELAI = 7             # s par modèle : au-delà, on passe au modèle suivant
MAX_CORRECTIONS = 2   # nouvelles demandes au LLM après un refus du vérificateur

# Sortie imposée au modèle (sous-ensemble OpenAPI accepté par Gemini)
SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'texte': {'type': 'STRING'},
        'ordres': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'action': {'type': 'STRING', 'enum': ['transport', 'evacuer']},
                    'source': {'type': 'STRING'},
                    'destination': {'type': 'STRING'},
                    'priorite': {'type': 'STRING', 'enum': ['normale', 'urgente']},
                    'robot': {'type': 'STRING'},
                },
                # tout est obligatoire (chaîne vide si sans objet) : sinon les modèles « lite »
                # oublient parfois un champ
                'required': ['action', 'source', 'destination', 'priorite', 'robot'],
            },
        },
    },
    'required': ['texte', 'ordres'],
}


def cle_gemini():
    cle = os.environ.get('GEMINI_API_KEY', '').strip()
    if not cle and os.path.isfile(FICHIER_CLE):
        with open(FICHIER_CLE) as f:
            cle = f.read().strip()
    return cle


def situation(etat, cellule):
    """État de la cellule en texte, avec la distance (à vol d'oiseau) de chaque robot à chaque poste."""
    if not etat:
        return 'État de la cellule inconnu (coordinateur pas encore démarré).'
    noeuds = cellule.get('noeuds', {})
    palettes = ', '.join(p for p, occ in etat.get('postes', {}).items() if occ) or 'aucune'
    lignes = []
    for n, r in sorted(etat.get('robots', {}).items()):
        dist = ' '.join(f'{p}={math.hypot(r["x"] - noeuds[p]["x"], r["y"] - noeuds[p]["y"]):.1f}'
                        for p in cellule['postes'] if p in noeuds)
        lignes.append(f'  {n} : statut {r["statut"]} (état {r["etat"]}), batterie {r["soc"]:.0f} %, '
                      f'{"chargé" if r["charge"] else "à vide"}, tâche {r["tache"] or "aucune"} ; '
                      f'distances aux postes (m) : {dist}')
    actives = [t for t in etat.get('taches', []) if t['etat'] in ('attente', 'affectee', 'en_cours')]
    taches = '\n'.join(f'  {t["id"]} : {t["source"]} -> {t["destination"]} ({t["priorite"]}, '
                       f'{t["etat"]}, robot {t["robot"] or "pas encore choisi"})' for t in actives) or '  aucune'
    return (f'Palettes présentes sur : {palettes}\nRobots :\n' + '\n'.join(lignes) +
            f'\nTâches en cours :\n{taches}')


def consigne(etat, cellule):
    postes = '\n'.join(f'  {p} : {s["nom"]} (rôle {s["role"]})' for p, s in cellule['postes'].items())
    robots = ', '.join(cellule['robots'])
    return f"""Tu es le coordinateur d'une flotte de robots mobiles latents (type Hikrobot Q3-600) qui
transportent des palettes de 600 kg entre les postes d'une cellule de production.
Tu traduis la demande de l'opérateur (en français, parfois familière) en un PLAN : une liste
d'ordres pour la flotte, avec le robot qui exécute chaque transport. Un vérificateur contrôle
ton plan, puis l'opérateur le confirme avant envoi. Tu ne commandes jamais les moteurs :
chaque robot se déplace seul (Nav2) et la règle de priorité règle les croisements.

Postes (code : nom) :
{postes}
Robots : {robots}

Ordres possibles :
  - transport : déplacer la palette du poste `source` vers le poste `destination` (codes
    ci-dessus), `priorite` = normale ou urgente (urgente seulement si l'opérateur l'exprime :
    urgent, vite, en priorité...), `robot` = le robot qui le fait ;
  - evacuer : retirer de la cellule le robot `robot`, SEULEMENT s'il est en panne ou coincé.

Règles :
  - découpe la demande : un ordre par transport demandé, dans l'ordre où ils doivent se faire
    (si une palette doit d'abord libérer un poste, ce transport vient en premier) ;
  - choix du robot : un robot libre (statut libre ou retour), le plus proche du poste source,
    avec assez de batterie ; jamais un robot en panne, coincé, hors service ou en recharge
    (vers_borne, attente_borne, charge) ; si aucun robot n'est libre, choisis quand même un
    robot occupé en état de marche (celui dont la tâche finira le plus tôt) : la tâche l'attendra
    et il la fera ensuite ; ne refuse JAMAIS un transport parce que les robots sont occupés ;
  - n'invente jamais un poste ou un robot ; si la demande est ambiguë (« le stock » alors qu'il
    y en a trois), impossible ou hors sujet, ou si c'est une simple question, renvoie une liste
    d'ordres VIDE et explique ou demande de préciser dans `texte` ;
  - pas de transport depuis un poste sans palette, ni vers un poste occupé (sauf si sa palette
    part dans un ordre précédent du plan) ; une palette déjà demandée par une tâche en cours ne
    peut pas être redemandée ;
  - remplis tous les champs de chaque ordre : chaîne vide pour ceux qui ne servent pas
    (priorite = normale pour une évacuation) ;
  - `texte` : une à trois phrases en français pour l'opérateur : le plan proposé (qui fait
    quoi), présenté comme une proposition à confirmer ; ou la réponse à sa question ; ou la
    raison du refus.

Situation actuelle :
{situation(etat, cellule)}"""


def poster(url, corps, entetes):
    req = urllib.request.Request(url, data=json.dumps(corps).encode(),
                                 headers={'Content-Type': 'application/json', **entetes})
    with urllib.request.urlopen(req, timeout=DELAI) as r:
        return json.load(r)


def appel_gemini(contenus, systeme):
    cle = cle_gemini()
    if not cle:
        raise RuntimeError('clé Gemini absente')
    corps = {
        'systemInstruction': {'parts': [{'text': systeme}]},
        'contents': [{'role': role, 'parts': [{'text': texte}]} for role, texte in contenus],
        'generationConfig': {'temperature': 0, 'responseMimeType': 'application/json',
                             'responseSchema': SCHEMA},
    }
    modeles = [os.environ['LMR_GEMINI_MODELE']] if os.environ.get('LMR_GEMINI_MODELE') else MODELES_GEMINI
    erreurs = []
    for m in modeles:
        try:
            d = poster(URL_GEMINI.format(m), corps, {'x-goog-api-key': cle})
            return json.loads(d['candidates'][0]['content']['parts'][0]['text']), m
        except urllib.error.HTTPError as e:   # 429 quota, 503 surcharge, 404 modèle retiré...
            erreurs.append(f'{m} : HTTP {e.code}')
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError) as e:
            erreurs.append(f'{m} : {type(e).__name__}')
    raise RuntimeError('; '.join(erreurs))


def appel_ollama(contenus, systeme):
    modele = os.environ.get('LMR_OLLAMA_MODELE', 'qwen2.5:3b')
    schema = json.loads(json.dumps(SCHEMA).lower())  # JSON Schema : types en minuscules (tout le reste l'est déjà)
    messages = [{'role': 'system', 'content': systeme}] + \
        [{'role': 'assistant' if role == 'model' else 'user', 'content': texte} for role, texte in contenus]
    corps = {'model': modele, 'stream': False, 'format': schema, 'options': {'temperature': 0},
             'messages': messages}
    d = poster(URL_OLLAMA, corps, {})
    return json.loads(d['message']['content']), f'ollama/{modele}'


def appel(contenus, systeme):
    """Un appel au LLM : (réponse JSON, modèle, durée en s). Gemini, sinon Ollama."""
    t0 = time.monotonic()
    try:
        r, m = appel_gemini(contenus, systeme)
    except RuntimeError as e_gemini:
        try:
            r, m = appel_ollama(contenus, systeme)
        except Exception as e_ollama:  # noqa: BLE001
            raise RuntimeError(f'Gemini : {e_gemini} ; Ollama : {type(e_ollama).__name__}') from None
    return r, m, time.monotonic() - t0


def vers_ordre(o, cellule):
    """Un ordre du modèle -> (ordre au format /coordination/ordres, None) ou (None, problème)."""
    if o.get('action') == 'transport':
        s, d = str(o.get('source', '')).upper(), str(o.get('destination', '')).upper()
        if s not in cellule['postes'] or d not in cellule['postes'] or s == d:
            return None, f'poste inconnu ou identique ({s or "?"} -> {d or "?"})'
        ordre = {'type': 'transport', 'source': s, 'destination': d,
                 'priorite': o.get('priorite') if o.get('priorite') in ('normale', 'urgente') else 'normale'}
        rob = str(o.get('robot', '')).lower()
        if rob:
            if rob not in cellule['robots']:
                return None, f'robot inconnu ({rob})'
            ordre['robot'] = rob
        return ordre, None
    if o.get('action') == 'evacuer':
        rob = str(o.get('robot', '')).lower()
        if rob not in cellule['robots']:
            return None, f'robot inconnu ({rob or "?"})'
        return {'type': 'evacuer', 'robot': rob}, None
    return None, f'action inconnue ({o.get("action")})'


def decrire(ordre):
    """Ordre en texte court ; accepte aussi un ordre brut du modèle (champ « action »)."""
    if 'type' not in ordre:
        ordre = {'type': ordre.get('action'), **ordre}
    if ordre['type'] == 'evacuer':
        return f'évacuer {ordre.get("robot") or "?"}'
    return (f'{ordre.get("source") or "?"} -> {ordre.get("destination") or "?"} ({ordre.get("priorite", "normale")}'
            + (f', {ordre["robot"]}' if ordre.get('robot') else '') + ')')


def planifier(message, etat, cellule, verifier=None):
    """Plan vérifié pour la phrase de l'opérateur.

    Retour : {'texte', 'ordres' (acceptés par le vérificateur, à confirmer), 'refuses' ([{ordre,
    raisons}] après la dernière correction), 'verifie' (bool : le vérificateur a répondu),
    'modele', 'appels' ([{essai, modele, duree_s, ordres, refus}]), 'duree_s' (décision complète)}.
    """
    t0 = time.monotonic()
    base = {'ordres': [], 'refuses': [], 'verifie': False, 'modele': None, 'appels': []}
    message = (message or '').strip()
    if not message:
        return {**base, 'texte': 'Écrivez une demande, par ex. « amène la palette du stock 2 au quai 1 ».',
                'duree_s': 0.0}
    systeme = consigne(etat, cellule)
    contenus = [('user', message)]
    appels = []
    for essai in range(MAX_CORRECTIONS + 1):
        try:
            r, modele, duree = appel(contenus, systeme)
        except RuntimeError as e:
            if appels:   # une correction a échoué : on garde le dernier plan
                break
            return {**base, 'texte': f'LLM indisponible ({e}). Utilisez le formulaire « Ordre manuel ».',
                    'duree_s': round(time.monotonic() - t0, 2)}
        ordres, refuses = [], []
        for o in r.get('ordres') or []:
            ordre, probleme = vers_ordre(o, cellule)
            if ordre:
                ordres.append(ordre)
            else:
                refuses.append({'ordre': o, 'raisons': [probleme]})
        texte = r.get('texte') or ''
        verifie = False
        if ordres and verifier is not None:
            resultats = verifier(ordres)
            if resultats is not None:
                verifie = True
                gardes = []
                for ordre, res in zip(ordres, resultats):
                    if res['ok']:
                        gardes.append(ordre)
                    else:
                        refuses.append({'ordre': ordre, 'raisons': res['raisons']})
                ordres = gardes
        appels.append({'essai': essai + 1, 'modele': modele, 'duree_s': round(duree, 2),
                       'ordres': len(ordres) + len(refuses), 'refus': len(refuses)})
        if not refuses or essai == MAX_CORRECTIONS:
            break
        # le vérificateur (ou le contrôle de forme) a refusé : ses raisons sont renvoyées au LLM
        bilan = '\n'.join(f'  - {decrire(x["ordre"])} : REFUSÉ ({"; ".join(x["raisons"])})' for x in refuses)
        bilan += ''.join(f'\n  - {decrire(o)} : accepté' for o in ordres)
        contenus += [('model', json.dumps(r, ensure_ascii=False)),
                     ('user', 'Le vérificateur a contrôlé ton plan (rien n\'a encore été envoyé) :\n'
                              f'{bilan}\nCorrige le plan : renvoie le plan COMPLET corrigé (ordres acceptés '
                              'compris), par exemple avec un autre robot (un robot occupé convient : la tâche '
                              'l\'attendra) ; si un ordre est vraiment impossible, '
                              'retire-le et explique pourquoi dans `texte`.')]
    if refuses:
        texte += ' Non retenu : ' + ' ; '.join(f'{decrire(x["ordre"])} ({"; ".join(x["raisons"])})'
                                               for x in refuses)
    return {'texte': texte.strip(), 'ordres': ordres, 'refuses': refuses, 'verifie': verifie,
            'modele': modele, 'appels': appels, 'duree_s': round(time.monotonic() - t0, 2)}
