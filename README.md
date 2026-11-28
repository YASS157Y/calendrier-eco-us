# Calendrier économique US → iPhone

Publications économiques américaines importantes, publiées sous forme de calendriers auxquels l'iPhone s'abonne.

| Calendrier | Contenu | Alertes |
|---|---|---|
| `ics/macro-us-impact-fort.ics` | CPI, NFP, PCE core, PIB, décision de la Fed | 1 h et 30 min avant (Fed : 5 h, 2 h et 30 min) |
| `ics/macro-us-impact-moyen.ics` | PPI, JOLTS, inscriptions hebdo au chômage | 30 min avant |
| `ics/fed-discours-decisions.ics` | Discours du président de la Fed, discours FOMC à impact élevé | 30 min avant |

Astuce : chaque publication contient le mot-clé **#ECO** (titre et note) : tape `#eco` dans la recherche de l'agenda pour toutes les afficher.

## Fonctionnement
- **GitHub Actions** (`.github/workflows/calendrier.yml`) lit le flux Forex Factory chaque dimanche à 12:33 UTC (13:33 Paris l'hiver, 14:33 l'été) (puis chaque matin de semaine), filtre les indicateurs, convertit les heures de New York vers Paris date par date (changements d'heure gérés) et republie les fichiers.
- **Claude** (tâche du dimanche à 15:03, heure de Paris) vérifie le résultat, ajoute le « contexte de la semaine » dans `data/context.json`, régénère avec `python scripts/build_calendars.py --offline` et signale tout échec.
- Les notes « comment le lire » de chaque indicateur sont dans `notes/`.

Données : Forex Factory (flux public). Aucune donnée personnelle dans ce dépôt.
