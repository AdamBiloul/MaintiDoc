# MaintiDoc avec Docker Compose

Ce déploiement local installe le manuel MD-100 inclus dans Git. Les autres PDF du Mac, les comptes, les tickets et les index existants restent séparés. Prévoir Docker Compose v2 récent ou ultérieur, une connexion Internet au premier lancement, environ 8 Go de RAM disponibles pour Docker et 20 Go libres sur disque.

## Installation depuis la racine du dépôt

```sh
docker compose --profile telegram config -q
docker compose build setup
docker compose up -d
docker compose ps -a
```

Le premier démarrage télécharge plusieurs Go de modèles. Dans un autre terminal, suivre la progression avec `docker compose logs -f setup llm`. Les deux tâches se terminent normalement avec le code 0. Si le réseau se coupe, relancer `docker compose up -d`.

- **setup** crée l’identité locale, installe BGE-M3, SmolVLM et CLIP, puis indexe le manuel et ses figures. Les révisions sont fixées dans les scripts de téléchargement.
- **ollama** sert le modèle Qwen 2.5 1.5B installé par **llm**. Le tag Ollama peut évoluer. Vérifier l’identifiant avec `docker compose exec ollama ollama list`.
- **api** expose [FastAPI](http://127.0.0.1:8010/docs). Un seul processus utilise les index Qdrant embarqués. Le reclassement est désactivé comme dans la démo locale.
- **web** sert [Streamlit](http://127.0.0.1:8520). Les clients démarrent le serveur MCP local à la demande via stdio. Les services partagent les tickets et les métriques dans le volume de données.

## Accès et vérification

Dans un terminal privé, récupérer le jeton de ce déploiement avec `docker compose exec -T web cat data/runtime/demo-token.txt`. Sur macOS, ajouter ` | pbcopy` pour le copier sans l’afficher. Le coller dans **Session locale**. Garder ce jeton hors des captures et du dépôt.

```sh
docker compose exec -T web python scripts/check_docker.py
```

Ce contrôle effectue une recherche réelle, comptabilisée dans les métriques. Il vérifie le refus des accès anonymes, la citation de la page 2 et la consultation MCP sans créer de ticket.

## Telegram facultatif

Arrêter toute autre instance utilisant le même bot. Depuis un terminal interactif, lancer `docker compose run --rm --no-deps telegram` une fois l’API prête. Coller le jeton BotFather dans la saisie masquée, puis envoyer au bot en privé la ligne d’association affichée. Suivre le [guide Telegram](ETAPE_4_TELEGRAM.md). Ctrl+C arrête cette session.

## Arrêt et reprise

`docker compose down` conserve les volumes. Relancer avec `docker compose up -d`. Après une mise à jour du code, refaire la construction. Les index existants sont réutilisés. Ne pas ajouter `-v` à la commande d’arrêt pour conserver les identités, données et modèles.
