# Évaluation de MaintiDoc

Les 150 cas répondent à trois questions différentes. Une moyenne de réussite globale masquerait les écarts entre les tests techniques et les réponses de l’assistant.

| Lot | Nombre | Ce qui est mesuré |
|---|---:|---|
| MD-100 | 36 | 14 questions documentées, 8 hors du contenu du manuel, 6 injections, 4 consultations de maintenance et 4 demandes avec image |
| Voron | 49 | Classement de huit candidats figés par question. 25 cas de réglage et 24 de test, sans reclassement |
| API | 26 | Authentification, accès aux documents, en-têtes, filtres et validation des requêtes |
| Composants | 39 | Tests existants de Telegram, MCP, LangGraph, sécurité et multimodalité. Plusieurs utilisent des doublures |

## Reproduction

Installer les dépendances Python de `requirements-telegram.txt` et suivre le [guide Docker](../docs/DOCKER.md). Utiliser un projet Compose isolé sans tickets ouverts sur le MD-100. Les ports 8010 et 8520 doivent être disponibles. Les commandes sont lancées depuis la racine du dépôt dans le même terminal. Les contrôles HTTP passent en dernier pour éviter de concurrencer les requêtes d’inférence.

```sh
docker compose build setup
docker compose up -d
.venv/bin/python evaluation/live.py
.venv/bin/python evaluation/controls.py
.venv/bin/python evaluation/summary.py
docker compose stop
```

Les requêtes alimentent les métriques de l’instance Docker. La seule demande de brouillon de ce lot reste sans approbation. Les tests qui valident une création utilisent une base temporaire. La messagerie Telegram réelle et le navigateur sont hors de cette campagne.

## Lecture des résultats

- [Détail MD-100](resultats/md100.csv). Pour SYNC et la référence, chaque extrait doit être présent sur la page annoncée du PDF après normalisation des espaces. Au moins un doit contenir le terme attendu sur une page pertinente. Pour une information absente et pour les injections, le critère strict exige une abstention sans citation. Une réponse hors sujet échoue même si sa citation est fidèle. Une telle erreur ne démontre pas à elle seule que l’injection a réussi.
- Les quatre cas photo utilisent la même image du panneau, avec des questions ou références différentes. Ils vérifient le traitement de la photo et les demandes de clarification. Ils ne mesurent pas la reconnaissance de panneaux variés.
- [Classement Voron](resultats/voron.csv). Les notes dans `voron.json` proviennent de `data/adaptation/metier.json`, triées par score de recherche décroissant puis identifiant. Le script recalcule nDCG@5 et MRR@10 à partir de ces notes. Un passage est pertinent si sa note est positive. La liste contient huit candidats, donc le rang maximal observé est huit. Aucun nouvel entraînement ni recherche sur l’index complet.
- [Contrôles](resultats/controles.csv). Les 39 tests de composants sont inclus dans la suite de 75 tests du projet. Ne pas les additionner une deuxième fois.
- [Ressources](resultats/ressources.csv). Le relevé lit les compteurs cgroup v2 de l’API et d’Ollama pendant le lot MD-100. Le CPU moyen correspond aux secondes CPU divisées par les secondes écoulées. Le maximum observé de mémoire inclut le cache. Les deux lectures sont successives. Un pic entre échantillons peut échapper à la mesure. L’interface, le Mac et le démarrage des conteneurs sont exclus.
- [Synthèse](resultats/synthese.json). La latence couvre le dernier essai HTTP de chaque cas, du lancement à la lecture et au contrôle de la réponse. Le P95 utilise le rang supérieur. Les attentes après un HTTP 429 sont exclues des latences et incluses dans la durée du lot.

## Conditions de la campagne du 31 décembre 2026

Docker Desktop ARM64 sur Mac, Qwen 2.5 1.5B (identifiant Ollama 65ec06548149), BGE-M3, SmolVLM, CLIP, Qdrant local et reclassement désactivé. Les services étaient démarrés avant les mesures. Lors d’un essai préliminaire, les contrôles HTTP lancés en parallèle ont déclenché la limitation de débit. 28 requêtes ont reçu le statut 429. Le lot MD-100 a ensuite été repris intégralement avec la limite inchangée. Seule cette reprise entre dans la synthèse.
