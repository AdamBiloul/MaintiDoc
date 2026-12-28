# Étape 4 · Client Telegram

Le bot de démonstration accepte une question écrite ou une image PNG ou JPEG de 5 Mo maximum, envoyée en photo ou en fichier, avec légende dans une conversation privée liée à un identifiant Telegram autorisé. FastAPI exécute le parcours LangGraph. La réponse contient les références documentaires, les interventions et les tickets ouverts. Le technicien prépare et approuve les tickets depuis la page Maintenance de Streamlit.

## Associer un téléphone pour une démo locale

Démarrer MaintiDoc sur le Mac et installer les dépendances Telegram. Dans la conversation avec [BotFather](https://t.me/BotFather), envoyer `/newbot` et suivre ses indications. Utiliser un bot réservé à cette démo.

Depuis le dossier du projet, lancer la commande suivante dans un terminal privé.

```zsh
.venv/bin/python -m maintidoc.telegram_bot --local
```

Coller le jeton BotFather dans la saisie masquée du terminal. Le bot utilise le compte technicien de démonstration du Mac. Envoyer la commande `/start` accompagnée du code affiché à ce bot en privé dans les cinq minutes. Garder ce code confidentiel. Le premier compte qui le présente reçoit les droits de consultation pour cette session. En cas d’expiration, envoyer /start en privé pour faire apparaître un nouveau code dans le Terminal. Arrêter avec Ctrl+C pour mettre fin à l’association.

Les descriptions visuelles brutes ne sont pas affichées sur Telegram car le modèle peut mal identifier le panneau. Vérifier les conclusions dans les sources citées.

## Lancer le bot avec un compte prédéfini

Démarrer l’API et Ollama selon les instructions du dépôt. L’API doit répondre sur la boucle locale, au port 8000. Créer un bot de démonstration auprès de BotFather et relever l’identifiant numérique du compte Telegram autorisé. Associer à ce compte un jeton API MaintiDoc d’un technicien habilité.

Dans le terminal zsh du projet, installer les dépendances et saisir les jetons à l’invite pour les garder hors de l’historique des commandes.

```zsh
.venv/bin/python -m pip install -r requirements-telegram.txt
read -rs 'MAINTIDOC_TELEGRAM_TOKEN?Jeton BotFather > '
echo
read -r 'MAINTIDOC_TELEGRAM_USER_ID?Identifiant numérique du compte Telegram > '
read -rs 'MAINTIDOC_API_TOKEN?Jeton API MaintiDoc > '
echo
export MAINTIDOC_TELEGRAM_TOKEN MAINTIDOC_TELEGRAM_USER_ID MAINTIDOC_API_TOKEN
.venv/bin/python -m maintidoc.telegram_bot
```

Le bot reçoit les messages par interrogation sortante de Telegram. L’API reste locale et le processus lit uniquement les nouveaux messages après le démarrage. Utiliser des photos du banc de démonstration, puisque les images et réponses échangées via le bot transitent par Telegram.

## Vérifier le parcours

Dans la conversation privée, envoyer `/start`, puis « Que signifie le voyant bleu SYNC ? ». Pour vérifier le parcours photo, joindre la photo du panneau avec la même question en légende. Si l’image est déjà envoyée, sélectionner **Répondre** sur son propre message image et saisir la question. Le bot utilise la pièce jointe de ce message uniquement. La réponse doit citer la page du manuel et afficher les interventions ainsi que les tickets ouverts. Les tests automatisés simulent Telegram et FastAPI, avec un contrôle du refus des groupes et des autres comptes.

## Préparer un ticket depuis Telegram

Envoyer `/brouillon Le voyant bleu SYNC reste allumé. Que dit le manuel ?` en message privé ou en légende de photo. Si un ticket est ouvert, le bot affiche son numéro et invite à vérifier son contenu. Sinon, il présente une proposition sans créer de ticket.

Le brouillon reste dans la conversation. Pour poursuivre, recopier la question dans **Maintenance** sur Streamlit, cocher **Proposer un ticket après consultation des tickets ouverts** et relancer la recherche avec la photo éventuelle. Relire le nouveau résultat avant de décider de la création. Cette nouvelle consultation tient compte des changements intervenus depuis la demande Telegram.

## Questions de suivi

Dans la conversation privée associée, poser « Que signifie le voyant bleu ? », puis « Et s’il reste allumé pendant 30 minutes ? ». Le bot reprend le sujet pour les relances courantes en français. Il regroupe les extraits par page, montre la dernière intervention et signale les tickets ouverts. Pour le MD-100, la page 2 explique la synchronisation sans préciser sa durée normale.

Le bot reconnaît aussi les relances numérotées, comme « 3 Est-ce normal ? ». La question principale et la dernière précision utile (500 caractères maximum chacune) servent de contexte en mémoire vive pendant 15 minutes après la dernière réponse. Une nouvelle question autonome remplace le sujet. Envoyer `/reset` pour l’effacer. Une nouvelle session ou `/start` réinitialise aussi ce contexte. Si une relance est ambiguë, préciser le composant. Les photos nécessitent toujours une pièce jointe ou une réponse directe à l’image. Chaque demande de brouillon exige sa propre commande `/brouillon`.
