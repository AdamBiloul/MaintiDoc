# Installer MaintiDoc depuis GitHub

Le parcours ci-dessous utilise Python 3.12, Git et la commande `ollama`. Il prépare un nouveau clone avec le [manuel de démonstration MD-100](../examples/manuel_md100_activite.pdf). Prévoir plusieurs gigaoctets pour les modèles et une connexion Internet lors de la première installation.

## 1. Créer un environnement isolé

Depuis le dossier où installer le projet, utiliser un terminal macOS ou Linux.

```sh
git clone https://github.com/AdamBiloul/MaintiDoc.git
cd MaintiDoc
python3.12 -m venv .venv
source .venv/bin/activate
```

Sous Windows PowerShell, exécuter les deux premières commandes, puis utiliser `py -3.12 -m venv .venv` et `.\\.venv\\Scripts\\Activate.ps1`. Les commandes Python suivantes supposent l’environnement activé et le terminal à la racine du dépôt.

```sh
python -m pip install -c constraints-demo.txt -r requirements-telegram.txt
python -m pip check
python -m unittest discover -s tests
python scripts/setup_demo.py
```

Le fichier Telegram inclut les dépendances de l’application. Les contraintes fixent les versions testées de Streamlit et Qdrant. Les tests fonctionnent avant le téléchargement des modèles. Le script de configuration crée le compte technicien et son jeton local en conservant les identités existantes.

## 2. Indexer le manuel fourni

Ces commandes ciblent un clone neuf. Sur une installation existante, l’ingestion définit le corpus actif. Pour conserver plusieurs manuels, rassembler leurs entrées dans un même manifeste avant l’ingestion.

```sh
python -c "from shutil import copyfile; copyfile('examples/manuel_md100_activite.pdf', 'data/raw/manuel_md100_demo.pdf')"
python scripts/download_bge.py
python -m maintidoc.ingest --manifest config/corpus.md100.json
```

Le manifeste fixe la référence MD-100, le rôle technicien et l’empreinte du PDF. Le résultat attendu est un document, trois passages et zéro page sans texte. Pour utiliser ses propres PDF, partir de [corpus.example.json](../config/corpus.example.json), renseigner les droits, la version et les références, puis enregistrer le manifeste local dans `config/corpus.json`. Lancer alors `python -m maintidoc.ingest`.

## 3. Préparer Ollama et démarrer

```sh
python scripts/start_ollama.py
```

Attendre que [la version d’Ollama](http://127.0.0.1:11435/api/version) s’affiche. Le port 11435 correspond à l’instance dédiée au projet. Sous macOS ou Linux, exécuter dans le même terminal :

```sh
export OLLAMA_HOST=127.0.0.1:11435
export MAINTIDOC_LLM=qwen3-vl:4b-instruct
export MAINTIDOC_RERANKER=off
export MAINTIDOC_UI_PORT=8510
ollama pull "$MAINTIDOC_LLM"
python scripts/start_demo.py
```

Sous PowerShell, utiliser ce bloc à la place :

```powershell
$env:OLLAMA_HOST = "127.0.0.1:11435"
$env:MAINTIDOC_LLM = "qwen3-vl:4b-instruct"
$env:MAINTIDOC_RERANKER = "off"
$env:MAINTIDOC_UI_PORT = "8510"
ollama pull $env:MAINTIDOC_LLM
python scripts/start_demo.py
```

Vérifier [la santé de l’API](http://127.0.0.1:8000/health), puis ouvrir [l’interface](http://127.0.0.1:8510). Pour les lancements suivants sur Mac, ouvrir `Lancer_MaintiDoc.command`. Le script Python seul utilise le port 8501 si la variable de port est absente.

## 4. Ajouter les photos et les figures

Avant le premier démarrage de l’API, ou après avoir arrêté celle du projet, exécuter :

```sh
python scripts/download_vision.py
python scripts/download_clip.py
python -m maintidoc.figures
```

Relancer ensuite l’API avec les variables de l’étape 3. SmolVLM décrit l’image et CLIP rapproche les figures des pages. Reconstruire l’index des figures après un changement du corpus. Le reranker est facultatif et se télécharge séparément avec `python scripts/download_reranker.py`.

## Si le démarrage échoue

- **Mauvaise application dans le navigateur** — vérifier que les ports 8000 et 8510 sont disponibles. Le lanceur conserve les services qui répondent déjà.
- **Index Qdrant incompatible** — vérifier la version utilisée lors de sa création. Après sauvegarde et arrêt de l’API, déplacer les anciens répertoires d’index hors de leur emplacement et reconstruire les index à partir du manifeste complet.
- **Modèle absent** — exécuter `ollama list` dans le terminal configuré pour le port 11435. Consulter les journaux locaux dans `data/runtime/`.

Poursuivre avec le [scénario de démonstration](DEMONSTRATION.md) ou la [configuration Telegram](ETAPE_4_TELEGRAM.md). Les comptes, jetons, poids et validations nominatives sont propres à chaque installation.
