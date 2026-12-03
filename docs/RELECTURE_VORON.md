# Relire le lot de questions Voron

Le lot pilote contient des questions en français rédigées par Qwen à partir des manuels anglais de trois imprimantes 3D. Les PDF viennent des dépôts de Voron Design. Le manifeste `config/corpus.voron.json` indique la révision Git, le lien de téléchargement et l’empreinte SHA-256 de chaque original.

Depuis la racine du projet, ouvrir l’interface de relecture locale :

```sh
.venv/bin/python -m streamlit run ui/annotation.py --server.address 127.0.0.1 --server.port 8512
```

1. Lire la question et vérifier qu’elle identifie le composant sans supposer une panne ou une dimension absente du manuel.
2. Lire les huit extraits. Le sélecteur permet de comparer chacun à sa page PDF, schéma compris. La note porte sur ce que le **texte récupéré** permet de répondre. Une réponse visible seulement sur le dessin appelle une revue multimodale séparée.
3. Attribuer une note de 0 (hors sujet) à 3 (réponse complète). Écarter toute question ambiguë ou sans preuve suffisante parmi les candidats. Les questions écartées devront être remplacées pour atteindre l’effectif requis.
4. Enregistrer la décision sous son nom. Les décisions restent dans la base SQLite locale. L’export JSON contient les questions validées. Le validateur du projet contrôle ensuite le volume, la provenance et les séparations avant entraînement.

Le script `scripts/prepare_voron_review.py` interroge BGE-M3 et Qdrant dans le manuel de l’équipement. Il conserve les huit premiers résultats admissibles, sans forcer la présence de la page à l’origine de la question. Les questions et scores sont figés avant la revue. Un lot déjà créé est conservé.

La répartition par manuel est de 60 questions pour Voron-0 (entraînement), 20 pour Voron-2 (réglage), 20 pour Trident (test). Ces modèles partagent du vocabulaire et des composants. Une évaluation industrielle demandera également des questions de techniciens et des équipements d’autres familles.

## Reproduire la préparation sur un autre poste

Depuis une copie du projet avec les dépendances et modèles locaux installés, télécharger les versions des PDF spécifiées dans le manifeste. Le code suivant vérifie chaque empreinte avant d’écrire un nouveau fichier et conserve tout fichier existant.

```sh
.venv/bin/python - <<'PY'
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

for item in json.loads(Path("config/corpus.voron.json").read_text())["documents"]:
    path = Path(item["path"])
    if path.exists():
        raw = path.read_bytes()
    else:
        with urlopen(item["source_url"], timeout=120) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError(f"Empreinte inattendue pour {path}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
PY
```

Dans un projet vierge, indexer avec `.venv/bin/python -m maintidoc.ingest --manifest config/corpus.voron.json`. Si d’autres documents doivent rester dans l’index actif, réunir leurs entrées et celles du manifeste Voron avant l’ingestion. Démarrer l’instance locale Ollama et lancer `.venv/bin/python scripts/prepare_voron_review.py`. Les questions générées peuvent varier entre exécutions sur des machines différentes. Conserver le fichier JSON préparé pour reproduire une comparaison à candidats identiques.
