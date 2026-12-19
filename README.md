# demo-studio

Vidéos de démo **rejouables** pour n'importe quelle application web et pour des slides : un scénario YAML versionné, une voix de synthèse locale, un navigateur piloté, un MP4 à la fin. Quand l'application change, on relance, la vidéo se régénère.

```
scénario.yaml ──► voix (Kokoro, local) ──► navigateur piloté au rythme des phrases ──► MP4 + SRT
                     │ durée + enveloppe audio      │ curseur, surlignage, sous-titres, avatar
                     └──────────── lip-sync de l'avatar calé sur le vrai signal ┘
```

Tout est gratuit, open source et tourne hors ligne une fois installé. Rien ne part dans le cloud.

## Installation (une fois)

Prérequis : Python 3.10+, ffmpeg dans le PATH, Edge ou Chrome installé.

```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python demo.py models                                   # ~350 Mo : modèle Kokoro + voix
```

Derrière un proxy d'entreprise :

- **pip** : passe par ton miroir PyPI (`pip install -i https://<miroir>/simple -r requirements.txt`).
- **Modèle Kokoro** : dépose les deux fichiers (`kokoro-v1.0.onnx`, `voices-v1.0.bin`) dans ton dépôt d'artefacts, puis `python demo.py models --mirror https://<artefacts>/kokoro`.
- **Navigateur** : rien à télécharger avec `browser: {channel: msedge}` (ou `chrome`). La capture utilise le screencast de Chromium/Edge, pas le binaire vidéo de Playwright.

## Les 4 commandes

| Commande | Ce qu'elle fait |
|---|---|
| `python demo.py login demo.yaml` | Ouvre le navigateur, tu te connectes au SSO, la session est gardée dans `.auth/state.json` |
| `python demo.py record demo.yaml --start /catalog` | Tu navigues dans l'application, chaque clic, saisie ou changement de page devient une étape. **Alt+clic** = surligner sans cliquer |
| `python demo.py voice demo.yaml` | Génère seulement la voix, pour vérifier la prononciation (`out/demo-voix.wav`) |
| `python demo.py render demo.yaml` | Produit `out/demo.mp4` et `out/demo.srt`. `--headed` pour regarder le rendu en direct |

Flux type : `login` → `record` → tu écris les phrases (`say`) dans le YAML → `voice` → `render`.

## Le scénario

```yaml
title: Découvrir le catalogue
config:
  base_url: https://app.example.com
  browser: {channel: msedge}
  voice: {engine: kokoro, voice: ff_siwis, speed: 1.0}
  notice: Voix de synthèse
steps:
  - slide: slides/intro.html            # ou une image : slides/archi.png
    say: Bienvenue…
  - goto: /catalog
    say: Voici le catalogue…
  - fill: {selector: 'input[placeholder="Filtrer"]', text: checkout}
    say: Je cherche ce qui touche au tunnel de commande.
  - highlight: '[data-testid="about-card"]'
    say: Ici, la fiche d'identité.
  - click: text="CI/CD"
    say: Et l'état des derniers pipelines.
    pause: 1.2                          # silence après la phrase (défaut 0,5 s)
```

Actions : `goto`, `slide`, `click`, `fill`, `press` (`{selector, key}`), `hover`, `highlight`, `scroll` (pixels), `wait` (secondes). Une action au plus par étape. L'action démarre 0,4 s après le début de la phrase (`action_at`), et l'étape dure le temps de la phrase.

Options utiles dans `config` : `viewport`, `avatar` (true/false), `avatar_size`, `subtitles`, `notice`, `pause`, `action_at`, `hold` (durée minimale d'affichage après une action, 0,8 s), `timeout`, `output`.

Autres voix : `{engine: piper, model: voix/fr_FR-xxx.onnx}` ou `{engine: espeak, voice: fr}` (robotique, pour tester).

## Ton propre avatar

L'avatar par défaut est un personnage générique. Pour utiliser le tien : `avatar_svg: mon-avatar.svg` dans `config` (chemin relatif au scénario), ou `avatar: false` pour aucun avatar.

Pour que la bouche et les yeux bougent, le SVG doit reprendre les ids de `demostudio/avatar.svg` : `headG` (tête), `lidL`/`lidR` et `lashL`/`lashR` (paupières), `mF`, `mClip`, `mT`, `mTo`, `mL`, `mU`, `dL`, `dR` (bouche). Le plus simple : copier l'avatar par défaut et redessiner le reste. Sans ces ids, l'avatar s'affiche quand même, immobile. Les ids sont préfixés automatiquement pour ne pas entrer en conflit avec la page.

## Essayer sur la maquette

```bash
cd examples/mock-app && python -m http.server 8765 &
cd .. && python ../demo.py render catalogue.yaml
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest            # ~40 s, sans modèle de voix ni application réelle
python -m pytest -m "not browser"   # seulement les tests rapides, sans navigateur
```

Ce que couvre la suite (39 tests) :

- **Scénario** : validation des étapes, fusion de la config, construction et inversion des URL, aller-retour YAML.
- **Voix** : enveloppe de lip-sync, cache (une phrase n'est synthétisée qu'une fois, puis régénérée si la voix change), messages d'erreur. Une voix factice remplace Kokoro.
- **Montage** : le son démarre au bon instant (à 20 ms près), dimensions paires pour H.264, sous-titres SRT.
- **Incrustation** : aucune erreur JS, clics non captés, bouche qui suit l'audio puis revient au repos, sous-titres en texte brut, curseur conservé et phrase rétablie après un rechargement de page.
- **Enregistreur** : navigation complète, Alt+clic sans effet sur la page, sélecteurs uniques, Entrée enregistrée une seule fois, mots de passe jamais enregistrés.
- **Rendu de bout en bout** sur la maquette : MP4 et SRT cohérents, cadre de surlignage présent à l'image, erreur claire avec le numéro d'étape si un sélecteur ne trouve rien, slides en image.

La CI GitHub Actions (`.github/workflows/tests.yml`) lance la suite à chaque push.

## Points de vigilance

- **`.auth/state.json` contient ta session SSO** : ne jamais le committer (déjà dans `.gitignore`), le régénérer avec `login` quand il expire.
- **Les vidéos montrent ton application** : traite-les avec la même confidentialité que l'application elle-même.
- **Mention « voix de synthèse »** affichée en bas à gauche : garde-la, par transparence.
- **Sélecteurs** : l'enregistreur préfère `data-testid`, puis le texte visible, puis `aria-label`, puis un chemin CSS. Un chemin CSS casse au premier changement d'interface : remplace-le à la main par un sélecteur stable.
- **Nouvel onglet** : la capture suit un seul onglet. Un lien qui ouvre un nouvel onglet n'apparaîtra pas : utilise `goto` vers son URL.
- **Champs mot de passe** : jamais enregistrés.

## Licences

- Code : MIT (voir `LICENSE`).
- Kokoro-82M : Apache 2.0. kokoro-onnx : MIT.
- Voix `ff_siwis` : issue de la base SIWIS (Idiap), CC BY 4.0. Créditer « Voix : SIWIS French Speech Synthesis Database, Idiap » en fin de vidéo ou dans la description.
- Playwright : Apache 2.0. ffmpeg : LGPL/GPL selon la compilation, utilisé en outil externe.
