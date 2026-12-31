# MaintiDoc

MaintiDoc aide un technicien à retrouver une information dans les manuels auxquels il a accès. Il accepte une question et une photo facultative, cite le PDF et la page, puis affiche les interventions et tickets du banc de démonstration MD-100. Le technicien décide de créer un ticket après relecture.

**[Installer depuis GitHub](docs/INSTALLATION_DEPUIS_GITHUB.md) · [Docker Compose](docs/DOCKER.md) · [Faire la démonstration](docs/DEMONSTRATION.md) · [Connecter Telegram](docs/ETAPE_4_TELEGRAM.md)**

## Essayer le prototype

Le [manuel fourni](examples/manuel_md100_activite.pdf) décrit un équipement fictif. Après l’installation, ouvrir [MaintiDoc](http://127.0.0.1:8510), puis **Maintenance**. Poser la question « Que signifie le voyant bleu SYNC ? ». La page 2 indique que la synchronisation du journal de simulation est en cours.

| Interface | Usage |
| --- | --- |
| Documentation | Filtrer la bibliothèque, poser une question et consulter les pages citées. |
| Maintenance | Joindre une photo, vérifier l’historique du MD-100 et approuver un ticket. |
| [Performances IA](http://127.0.0.1:8510/Performances) | Suivre les volumes, la latence et les résultats du compte connecté. |
| Telegram | Interroger le bot en privé et préparer un ticket avec `/brouillon`, puis valider son contenu avec `/approve CODE`. |
| [API FastAPI](http://127.0.0.1:8000/docs) | Examiner les requêtes et réponses de l’API locale. |

## Architecture du prototype

```mermaid
flowchart LR
    PDF["PDF autorisés"] --> BGE["Passages · BGE-M3"]
    PDF --> CLIP["Figures · CLIP"]
    BGE --> Q[(Qdrant local)]
    CLIP --> Q
    UI["Streamlit"] --> API["FastAPI · droits d’accès"]
    TG["Telegram"] --> API
    API --> G["LangGraph · Maintenance"]
    API --> R["LangChain · recherche documentaire"]
    G --> R
    R <--> Q
    R --> L["Ollama · choix des extraits"]
    L --> V["Vérification des citations"]
    G --> M["MCP · historique et tickets"]
    UI -->|Approbation explicite| M
    M --> DB[(SQLite)]
```

Le serveur filtre les documents selon les droits de l’utilisateur. Une photo peut modifier le classement des pages. SmolVLM produit une observation indicative et la question du technicien reste intacte. Le serveur vérifie que les extraits cités figurent dans les passages récupérés. Une citation exacte peut encore être hors sujet. Le technicien peut ouvrir la page originale pour contrôler son contexte.

Les modèles et les index fonctionnent en local. Les messages et photos envoyés au bot transitent par Telegram. Le prototype ne pilote aucun équipement. Consulter les [règles d’accès et de journalisation](docs/SECURITE.md).

## Suivre les performances

Dans **Performances IA**, sélectionner les dernières 24 heures, 7 jours ou 30 jours et le canal souhaité. Envoyer une question via Telegram ou Streamlit avec le même compte MaintiDoc. La page interroge `GET /metrics` toutes les 10 secondes. Le canal est déclaré par le client et les requêtes directes sont classées sous API.

Le temps moyen couvre le traitement côté API, hors erreurs techniques. Les taux de réponses sourcées et d’abstention portent sur les questions documentaires traitées, y compris les demandes de clarification dans les abstentions. Les recherches de figures comptent dans le volume. Les requêtes invalides ou interdites sont exclues. Le taux de réponses sourcées ne mesure pas leur exactitude.

Les mesures commencent au démarrage de l’API mise à jour. Le registre local `data/runtime/metrics.sqlite3` contient l’empreinte du compte, l’heure, la durée, le canal, la route, le format, le statut HTTP et le type de résultat. Les événements de plus de 30 jours sont purgés à la prochaine écriture. La comparaison Voron utilise les moyennes du test du 28 décembre enregistrées dans `ui/voron_metrics.json`.

## Évaluation du classement

Sur 120 questions Voron, la relecture humaine en a retenu 113, soit 904 paires question-passage. Sur les 24 questions de test, la recherche sans reclassement obtient un nDCG@5 de **0,7831**, contre **0,7647** pour chacun des deux rerankers. Le lanceur de démonstration conserve donc le reclassement désactivé. Ces résultats portent sur les candidats figés du corpus Voron. [Protocole et résultats détaillés](docs/RELECTURE_VORON.md)

## Ressources

- [Activité pédagogique avec LlamaIndex et PGVector](docs/ACTIVITE_RAG.md) — parcours distinct du prototype Qdrant.
- [Traitement des photos et recherche de figures](docs/ETAPE_2.md)
- [Bilans historiques de la V1](docs/ETAPE_1_BILAN.md) et [de la V2](docs/ETAPE_2_BILAN.md)
- [Exercices PowerShell des premières séances](docs/EXERCICES.md)
