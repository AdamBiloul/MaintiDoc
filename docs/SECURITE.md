# Sécurité de la démonstration locale

## Accès

Le lanceur `scripts/start_demo.py` démarre les services sur `127.0.0.1`. Le champ du jeton reste vide. En mode démo, le serveur Streamlit utilise le compte local quand aucun autre jeton n’est saisi. Toute personne ayant accès à cette interface bénéficie donc des droits de ce compte. Réserver ce mode à un poste individuel de démonstration, sans tunnel ni proxy public.

Pour demander un jeton individuel, lancer Streamlit directement sans définir `MAINTIDOC_LOCAL_DEMO`. Un changement de jeton efface les résultats, les pièces jointes des formulaires et le brouillon de la session. FastAPI vérifie le compte et ses rôles côté serveur. Sur macOS, le dossier d’exécution est réservé au propriétaire. Ne jamais publier `config/users.local.json` ou `data/runtime/`.

## Limites appliquées

| Ressource | Limite choisie pour la démo |
| --- | --- |
| Authentification | 10 échecs en 60 secondes par adresse cliente, puis blocage temporaire des routes protégées |
| Analyses FastAPI | 20 POST par compte en 60 secondes, demandes invalides comprises |
| Corps JSON | 32 Kio pour /ask et 8 Mio pour les autres analyses |
| Photos de l’API | JPEG ou PNG, 5 Mio et 12 millions de pixels, réencodage sans métadonnées |
| Manuels importés | 100 Mio, 1 000 pages, sans mot de passe requis ni pièce jointe intégrée |

Le code HTTP 429 indique le délai de reprise dans l’en-tête `Retry-After`. Les compteurs sont en mémoire et propres à un processus. Plusieurs clients de la même interface locale partagent son adresse. Les appels MCP directs et l’activité PGVector indépendante ne passent pas par les quotas FastAPI.

## Traçabilité et validation

Le modèle documentaire principal sélectionne des identifiants de passages. Il ne reçoit aucun outil de création de ticket. Le client Streamlit demande l’approbation d’un technicien. Le service vérifie le propriétaire, l’équipement et le contenu exact du brouillon. Une approbation inutilisée expire après dix minutes. Rejouer une approbation déjà utilisée rend le même numéro de ticket.

Les événements d’approbation et de création partagent la transaction SQLite de l’action correspondante. Pour consulter le journal local, exécuter depuis la racine du dépôt après une première utilisation du registre.

```sh
sqlite3 -readonly data/runtime/maintenance.sqlite3 'SELECT recorded_at,event,actor,equipment,ticket_id FROM security_events ORDER BY id DESC LIMIT 20'
```

La table des événements ne contient ni jetons, ni descriptions. Les données métier sont conservées séparément dans le même fichier SQLite. Le journal reste modifiable par le propriétaire du poste.

## Vérification et limites

Exécuter `.venv/bin/python -m unittest discover -s tests`. Les tests de création utilisent un registre temporaire.

Avant publication, exécuter `.venv/bin/python scripts/audit_repository.py`. La politique actuelle signale les lots Voron et le PDF pédagogique déjà suivis. Vérifier les autorisations de redistribution avant de décider quels fichiers garder dans Git.

Le filtrage des PDF ne remplace pas une analyse antivirus. L’activité pédagogique PGVector est réservée à une utilisation locale avec des documents de confiance. Avant une ouverture réseau, prévoir des identités individuelles, la rotation des secrets, HTTPS, des quotas partagés, une politique de conservation des journaux et une extraction isolée des fichiers.
