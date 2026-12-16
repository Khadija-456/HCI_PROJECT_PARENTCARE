# ML Insights - what was added and how to explain it

Open the family app -> sidebar -> **ML Insights**. Models train automatically on first open (~20 s) or run `python -m ml.train`.

| Part | Model | Why it is "real ML" | Result (held-out) |
|---|---|---|---|
| Missed-dose risk | Logistic Regression chosen over Random Forest and Gradient Boosting | Time-based split + TimeSeriesSplit CV, compared on AUC / F1 / Brier, permutation importance, per-dose "why" | AUC 0.86, F1 0.79 |
| Routine anomaly detection | Isolation Forest (unsupervised) | Learns a normal day from 4 signals, flags drift with no labels | caught 9/9 decline days, 1 false alarm in 33 |
| Mood from messages | TF-IDF char n-grams + Logistic Regression | Our own offline Urdu / Roman Urdu / English classifier | 69% on unseen sentences (chance 20%) |

## Points to say out loud
1. **Data leakage avoided on purpose**: the risk model is tested on the *future* days only; the mood model is tested on phrases removed from training. (A first version scored 100% on mood: that was leakage, which is why the split was changed.)
2. **Data is simulated** (no real patient data exists). The scores show the pipeline works, not clinical accuracy. The same code retrains on `med_log` / `checkins` from real use.
3. **The simpler model won** because the simulated ground truth is near-logistic; it is also the most explainable.
4. It flags patterns for the family. It never diagnoses and never changes medicine.

## Live demo moves (60 seconds)
* *Missed-dose risk* tab: drag the what-if sliders to "Sunday night, missed previous dose, low mood" and watch risk jump; read the drivers.
* *Routine anomalies*: toggle the simulated decline; red dots appear before any dose is actually missed.
* *Mood*: type `bachon ki bohat yaad aa rahi hai aur akela hoon` -> lonely.

## Files
`ml/synth.py` data simulators - `ml/train.py` pipeline - `ml/engine.py` predictions from the database - `ml/page.py` Streamlit page - `tests_ml/` tests
