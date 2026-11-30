"""
Exemple complet et autonome : régler une Random Forest avec Optuna,
en notant chaque essai par une prévision de 6 mois « en chaîne »
(chaque mois prévu sert de mois précédent pour prévoir le suivant).

Données inventées : 5 boutiques, 36 mois de chiffre d'affaires.
Lancer :  python exemple_optuna.py
"""
import numpy as np
import pandas as pd
import optuna
from sklearn.ensemble import RandomForestRegressor

# ---------------------------------------------------------------------------
# 1. Des données : une ligne par boutique et par mois
# ---------------------------------------------------------------------------
rng = np.random.default_rng(0)
lignes = []
for boutique in range(5):
    niveau = rng.uniform(1, 5)                               # taille de la boutique (M$ par mois)
    for mois in range(36):
        saison = 1 + 0.3 * np.sin(2 * np.pi * mois / 12)     # pic chaque année au même moment
        ca = niveau * saison * rng.normal(1, 0.05)           # un peu de bruit
        lignes.append({"boutique": boutique, "mois": mois, "ca": ca})
donnees = pd.DataFrame(lignes)

# Les variables que le modèle voit
donnees["mois_sin"] = np.sin(2 * np.pi * donnees.mois / 12)
donnees["mois_cos"] = np.cos(2 * np.pi * donnees.mois / 12)
donnees["ca_m1"] = donnees.groupby("boutique").ca.shift(1)  # CA du mois précédent
donnees = donnees.dropna()
VARIABLES = ["mois_sin", "mois_cos", "ca_m1"]

apprentissage = donnees[donnees.mois < 30]                   # mois 1 à 29 : on apprend
validation = donnees[donnees.mois >= 30]                     # mois 30 à 35 : on juge (6 mois)


# ---------------------------------------------------------------------------
# 2. La prévision en chaîne sur 6 mois
# ---------------------------------------------------------------------------
def prevoir_6_mois(modele):
    """Prévoit les mois 30 à 35. Au mois 30, « ca_m1 » est le vrai mois 29.
    Ensuite, « ca_m1 » est la prévision du mois d'avant : le modèle ne voit plus aucun vrai chiffre."""
    dernier_connu = apprentissage[apprentissage.mois == 29].set_index("boutique").ca.to_dict()
    previsions = []
    for mois in range(30, 36):
        lignes_du_mois = validation[validation.mois == mois].copy()
        lignes_du_mois["ca_m1"] = lignes_du_mois.boutique.map(dernier_connu)   # le mois précédent
        lignes_du_mois["ca_prevu"] = modele.predict(lignes_du_mois[VARIABLES])
        dernier_connu = lignes_du_mois.set_index("boutique").ca_prevu.to_dict()  # la prévision devient l'historique
        previsions.append(lignes_du_mois)
    return pd.concat(previsions)


def erreur(reel, prevu):
    """Erreur en pourcentage des ventes : somme des écarts ÷ somme des ventes."""
    return np.abs(reel - prevu).sum() / reel.sum()


# ---------------------------------------------------------------------------
# 3. La fonction qu'Optuna appelle à chaque essai
# ---------------------------------------------------------------------------
def objectif(essai):
    # Optuna fournit l'objet « essai ». Chaque suggest_... fait deux choses :
    #   - il renvoie une valeur choisie par Optuna dans la plage donnée ;
    #   - il l'enregistre dans l'essai sous le nom donné (le premier argument).
    n_estimators = essai.suggest_int("n_estimators", 50, 400, step=50)
    max_depth = essai.suggest_int("max_depth", 2, 12)
    min_samples_leaf = essai.suggest_int("min_samples_leaf", 1, 10)

    # C'est NOUS qui mettons chaque valeur dans le bon paramètre de scikit-learn
    modele = RandomForestRegressor(n_estimators=n_estimators, max_depth=max_depth,
                                   min_samples_leaf=min_samples_leaf, random_state=0)
    modele.fit(apprentissage[VARIABLES], apprentissage.ca)

    prevu = prevoir_6_mois(modele)
    return erreur(prevu.ca, prevu.ca_prevu)                  # Optuna ne reçoit que ce nombre


# ---------------------------------------------------------------------------
# 4. L'étude : 30 essais, chacun guidé par tous les précédents
# ---------------------------------------------------------------------------
optuna.logging.set_verbosity(optuna.logging.WARNING)
etude = optuna.create_study(direction="minimize",                       # plus l'erreur est petite, mieux c'est
                            sampler=optuna.samplers.TPESampler(seed=0, n_startup_trials=10))
etude.optimize(objectif, n_trials=30)

# Ce qu'Optuna a gardé en mémoire : pour chaque essai, les valeurs proposées ET le score
memoire = etude.trials_dataframe()[["number", "params_n_estimators", "params_max_depth",
                                    "params_min_samples_leaf", "value"]]
memoire.columns = ["essai", "n_estimators", "max_depth", "min_samples_leaf", "erreur"]
print(memoire.round(4).to_string(index=False))
print("\nMeilleur essai :", etude.best_trial.number, "· hyperparamètres :", etude.best_params,
      f"· erreur : {etude.best_value:.2%}")
