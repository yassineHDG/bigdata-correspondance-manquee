# Application opérateur (#44)

React, Vite et TypeScript. Lecture seule : l'application appelle l'API de lecture ([`api/`](../api/README.md)) et n'écrit jamais dans le lakehouse. Aucun rebooking : « Proposer à l'opérateur » marque une proposition dans le navigateur, pour la session seulement.

## Lancer en local, sans Docker

```powershell
# 1. API de lecture sur les tables d'un run (voir api/README.md)
$env:VOLS_API_DATA_DIR = "<dossier du run ou de l'extrait de rejeu>"
python -m uvicorn api.main:app --port 8000

# 2. Application (Node 20 ou plus)
cd frontend
npm ci
npm run dev        # http://127.0.0.1:5173, /api est relayé vers VOLS_API_URL (défaut http://127.0.0.1:8000)
```

## Tests

```powershell
npm test                      # Vitest : libellés interdits ou obligatoires, bandeau, niveaux, requêtes
npx playwright install chromium firefox
npx playwright test           # bout en bout sur l'API réelle (extrait), axe, tailles de cibles ; l'API doit tourner
```

`VOLS_CAPTURE_DIR` indique où écrire les captures 1280x800. Elles montrent des données de l'extrait et restent hors du dépôt.

## Règles d'interface

- Bandeau permanent « Démonstration - flux rejoué à partir de données historiques, passagers fictifs ».
- Niveau toujours en libellé, icône et couleur : « Risque élevé », « Risque moyen », « Risque faible ». « Faible » ne veut jamais dire « sûr ».
- Le pourcentage est toujours libellé « probabilité estimée ».
- Glisse (version épinglée, `0.5.0`) sert uniquement à la barre d'onglets et au panneau de score. Le texte repose sur une couche pleine.
- Skills : `docs/frontend-skills/`. Checklist CDC §10.6 jointe à chaque PR d'interface.
