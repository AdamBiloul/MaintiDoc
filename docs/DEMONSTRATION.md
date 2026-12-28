# Démonstration MaintiDoc en cinq minutes

**Objectif** — Montrer comment un technicien passe d’une question sur le MD-100 à une décision de maintenance qu’il peut vérifier dans le manuel.

Avant la séance, terminer [l’installation](INSTALLATION_DEPUIS_GITHUB.md), ouvrir [MaintiDoc](http://127.0.0.1:8510) et le [manuel MD-100](../examples/manuel_md100_activite.pdf) à la page 2. Pour le volet photo, préparer une capture du panneau de cette page. Pour Telegram, [associer le compte](ETAPE_4_TELEGRAM.md) avant le partage d’écran et masquer le Terminal.

## Déroulé

| Temps | Action | Point à montrer |
| --- | --- | --- |
| 0:00–0:45 | Ouvrir **Documentation** et filtrer sur MD-100. | Identifier la version du manuel et le banc fictif. |
| 0:45–1:45 | Dans **Maintenance**, saisir « Que signifie le voyant bleu SYNC ? » et cliquer sur **Analyser et consulter l’historique**. | Comparer la réponse à la page 2. Le journal de simulation est en cours de synchronisation. |
| 1:45–2:30 | Demander « Que signifie le voyant violet du MD-100 ? ». | Montrer que l’assistant signale l’absence d’information vérifiable. |
| 2:30–3:30 | Joindre la capture du panneau avec la légende « Que signifie le voyant bleu SYNC visible sur cette photo ? ». Utiliser Telegram ou **Joindre une photo** dans Maintenance. | Vérifier la référence et la page citée. La question nomme déjà le voyant, ce test mesure le parcours avec photo. |
| 3:30–4:40 | Dans **Maintenance**, cocher la proposition de ticket et demander « Le voyant bleu SYNC reste allumé depuis 30 minutes. Que dit le manuel ? ». | Lire l’historique et les tickets ouverts. Le manuel explique le voyant sans fixer de durée normale. En présence d’un ticket similaire, l’examiner avant toute création. |
| 4:40–5:00 | Montrer le brouillon ou le ticket déjà ouvert et conclure. | La décision appartient au technicien. La démonstration peut se terminer avant le bouton de création. |

Si un exercice exige une création, utiliser une base de démonstration dédiée. Relire le titre et la description, cliquer une seule fois sur **Approuver ce contenu et créer le ticket**, puis **Consulter le journal** pour vérifier le numéro enregistré.

## Parcours d’une demande de maintenance

```mermaid
sequenceDiagram
    actor T as Technicien
    participant U as Streamlit
    participant A as FastAPI et LangGraph
    participant R as Recherche documentaire
    participant M as Serveur MCP
    T->>U: Question et photo facultative
    U->>A: Demande authentifiée
    A->>R: Question et manuels autorisés
    R-->>A: Extraits vérifiés ou abstention
    A->>M: Consulter interventions et tickets
    M-->>A: Historique et tickets ouverts
    A-->>U: Résultat et état de la demande
    U-->>T: Afficher les sources et les tickets
    opt Création justifiée après relecture
        T->>U: Approuver le brouillon affiché
        U->>M: Transmettre le contenu approuvé et le jeton
        M-->>U: Numéro du ticket
        U-->>T: Confirmation
    end
```

**Si Telegram est indisponible**, reprendre la même question dans Maintenance. Si les modèles photo sont absents, conserver le parcours texte et ouvrir la page 2 du PDF pour vérifier la source.

**Pour expliquer le choix du modèle**, présenter les [résultats Voron](RELECTURE_VORON.md). Le test porte sur 24 questions réservées. Le réglage de la tête de classement n’a pas amélioré les deux métriques mesurées.
