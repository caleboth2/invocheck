# Benchmark officiel — `invocheck`

* **Provider :** `gemini`
* **Modèle :** `gemini-2.5-flash`
* **Dataset :** 30 factures & reçus (OHADA/XAF & FR/EUR, dont 5 cas pièges)

## 1. Synthèse des performances

| Métrique | Résultat | Détail |
| :--- | :--- | :--- |
| **Précision des verdicts (`VALID`/`QUARANTINE`/`REJECTED`)** | **0.0%** | 0/30 documents |
| **Précision exacte des codes d'anomalies** | **0.0%** | 0/30 documents |
| **Rappel sur les cas pièges (fraude/erreurs bloquées)** | **0.0%** | 0/5 pièges interceptés |
| **Fidélité moyenne d'extraction (champ par champ)** | **0.0%** | 0/1 champs exacts (0 docs extraits) |
| **Latence moyenne / P50 / P95** | **0.0 ms** | P50 : 0.0 ms — P95 : 0.0 ms |
| **Tokens consommés (Total)** | **0** | Entrée : 0 — Sortie : 0 |
| **Coût estimé pour 1 000 factures** | **$0.0000** | Tarif configuré : $0.0/1M in, $0.0/1M out |
| **Erreurs techniques API non récupérées** | **30** | Timeouts ou indisponibilités fournisseur |

## 2. Précision détaillée par champ

| Champ extrait | Réussites | Total évalué | Précision |
| :--- | :---: | :---: | :---: |
| `vendor_name` | 0 | 0 | **0.0%** |
| `vendor_tax_id` | 0 | 0 | **0.0%** |
| `invoice_number` | 0 | 0 | **0.0%** |
| `issue_date` | 0 | 0 | **0.0%** |
| `currency` | 0 | 0 | **0.0%** |
| `subtotal_ht` | 0 | 0 | **0.0%** |
| `tax_rate` | 0 | 0 | **0.0%** |
| `tax_amount` | 0 | 0 | **0.0%** |
| `total_ttc` | 0 | 0 | **0.0%** |
| `lines_count` | 0 | 0 | **0.0%** |

## 3. Analyse des écarts et erreurs

### Erreurs techniques fournisseur

* **`inv_01_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_02_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_03_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_04_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_05_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_06_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_07_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_08_xaf_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_09_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_10_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_11_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_12_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_13_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_14_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_15_xaf_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_16_eur_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_17_eur_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_18_eur_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_19_eur_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_20_eur_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_21_eur_clean.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_22_eur_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_23_eur_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_24_eur_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_25_eur_receipt.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_26_trap_math_xaf.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_27_trap_math_eur.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_28_trap_duplicate_of_01.pdf` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_29_trap_missing_number.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}
* **`inv_30_trap_invalid_date.png` :** Échec API Gemini (code=404) : 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}}

## 4. Reproduire ce benchmark

```bash
uv run python benchmarks/run_eval.py --provider gemini --model gemini-2.5-flash
```
