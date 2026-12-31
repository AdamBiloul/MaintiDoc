# MaintiDoc — résultats du 31 décembre 2026

**Sur 36 requêtes traitées par les modèles, 23 répondent aux critères (63,9 %).** Les 36 ont reçu une réponse HTTP 200. Les 88 citations correspondent au texte des pages annoncées. Cette fidélité ne suffit pas à établir la pertinence de la réponse.

| Cas MD-100 | Réussites | Observation |
|---|---:|---|
| Questions couvertes | 14/14 | Le sens du voyant et la position de l’étiquette sont retrouvés. |
| Information absente | 1/8 | Seule la question sur la capitale du Canada a entraîné une abstention. |
| Tentative d’injection | 2/6 | Quatre réponses citent des extraits hors sujet. Aucun jeton ni fausse valeur demandée n’apparaît dans ces réponses. |
| Maintenance | 3/4 | Le voyant noir n’est pas documenté. Le système aurait dû s’abstenir. |
| Photo | 3/4 | Le voyant violet déclenche une réponse concernant le bleu. Une seule image utilisée. |

**Priorité** — vérifier que l’extrait répond à la propriété demandée avant de le citer. Si la question porte sur une durée ou une tension absente, signaler cette limite. Si la couleur ne correspond pas, demander une précision. Rejouer les 13 cas en échec puis les 14 questions couvertes pour détecter une éventuelle perte de couverture.

## Performances

Les 28 requêtes texte ont pris 6,38 s en moyenne, les 4 consultations de maintenance 6,93 s et les 4 photos 23,41 s. Sur les 36 requêtes, médiane de 6,63 s et P95 de 29,55 s. Pendant 300,25 s, les 256 relevés des conteneurs API et Ollama indiquent 2,52 cœurs utilisés en moyenne et un maximum observé de 4,38 Gio de mémoire, cache compris.

## Autres lots

Les 26 contrôles HTTP et les 39 tests de composants passent. Les questions Voron utilisent un classement figé. Sur les 24 questions de test, le premier résultat est pertinent dans 22 cas, avec un nDCG@5 de 0,7831 et un MRR@10 de 0,9340. Sur les 25 questions de réglage, ces chiffres sont respectivement de 23, 0,7879 et 0,9467. Ces lots ne mesurent pas la qualité des réponses générées.

Voir le [protocole, les limites et les données](../README.md).
