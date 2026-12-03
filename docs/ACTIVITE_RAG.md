# Activité I · RAG multimodal agentique

Depuis la racine du dépôt, ouvrir Docker Desktop, puis lancer :

```sh
.venv/bin/python -m pip install -r requirements-activite.txt
./scripts/lancer_activite.sh
```

Le lanceur utilise PostgreSQL 16 avec PGVector sur le port local 55432, Ollama sur 11435 et Streamlit sur 8511. Il crée le mot de passe local dans le répertoire Git ignoré data/runtime. Le volume Docker conserve les passages entre deux lancements. La démonstration utilise les poids locaux BGE-M3, SmolVLM et CLIP du projet. Pour une nouvelle installation, voir les scripts download_bge.py, download_vision.py et download_clip.py. Installer le modèle Ollama dans l’instance du projet avec `OLLAMA_HOST=127.0.0.1:11435 ollama pull qwen3-vl:4b-instruct` après son démarrage. MAINTIDOC_LLM permet de choisir un autre modèle Ollama local.

## Démonstration

Ouvrir http://127.0.0.1:8511. Le manuel du banc fictif MD-100 est présélectionné. Cliquer sur **Indexer le manuel** lors de la première utilisation. Un autre PDF peut être chargé depuis la même interface. Ouvrir les extraits sous la réponse et comparer leur page au PDF source.

| Question | Réponse attendue d'après le manuel |
|---|---|
| Où se trouve la référence du banc ? | Sur l’étiquette latérale droite (page 1). |
| Que signifie le voyant bleu SYNC ? | Le journal de simulation est en cours de synchronisation (page 2 et tableau page 3). |
| Que signifie un voyant orange ? | Information absente du manuel. |

## Du PDF à la réponse

Un lecteur LlamaIndex utilise PyMuPDF pour lire chaque page, détecter les tableaux et récupérer les images matricielles. SmolVLM décrit les images. SentenceSplitter découpe les documents LlamaIndex. PGVector conserve le texte source, la page, le type de contenu, l’empreinte du PDF et le vecteur BGE-M3 de 1024 dimensions. Les figures portent également un vecteur CLIP ViT-B/32 de 512 dimensions. La recherche par question utilise BGE-M3 sur les passages, les tableaux sérialisés et les descriptions. Une réindexation remplace les passages du même PDF en une transaction.

La chaîne LangChain demande à Qwen de choisir une recherche textuelle, tabulaire ou visuelle. Elle récupère les extraits du PDF sélectionné et ajoute du texte de la page documentaire à la recherche spécialisée. Qwen reçoit ces extraits et les deux derniers échanges. L’application vérifie que les identifiants cités figurent dans les résultats et affiche les extraits associés. La présence d’une citation ne garantit pas à elle seule la justesse de l’interprétation.

Les images vectorielles sans objet matriciel et les tableaux non détectés peuvent échapper à l’extraction spécialisée. Les scans dépendent de la description visuelle, sans OCR dédié dans ce parcours. Une couleur ou une observation du modèle visuel exige une confirmation par la légende ou le texte du manuel. Cette interface locale pour un seul utilisateur couvre la première activité. L’historique MCP et les tickets relèvent de l’étape 3.
