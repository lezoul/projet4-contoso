"""
Application Streamlit du simulateur 2022 (projet 4, Contoso).

Une page en deux parties :
  - à gauche, les décisions, réglées directement : produits, charges des magasins, remises et retours ;
  - à droite, le résultat 2022, pour l'entreprise, par canal, par pays ou pour un magasin.

L'application ne calcule rien elle-même : elle transforme les choix en réglages et appelle le moteur
src/simulateur.py, le même que le notebook 14. La prévision 2022 sans décision est celle du modèle retenu au notebook 10 ;
les charges de 2022 sont celles de 2021, gardées telles quelles.

Sur le poste, elle lit les tables complètes de data/. En ligne (Streamlit Community Cloud), data/ n'existe pas :
elle lit le paquet dashboards/donnees/, écrit par python -m src.paquet_app après le notebook 14.

Lancement, depuis la racine du projet :
    streamlit run dashboards/app_simulateur.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:                    # streamlit lance le fichier depuis dashboards/ : on ajoute la racine
    sys.path.insert(0, str(ROOT))

import altair as alt
import pandas as pd
import streamlit as st

from src import config, paquet_app, simulateur
from src.simulateur import reglages

EXERCICE = config.EXERCICE                       # 2021 : dernier exercice connu
ANNEE = EXERCICE + 1                             # 2022 : année simulée
DEPOT = "https://github.com/lezoul/projet4-contoso"
BASE_RETENUE = "Modèle retenu (notebook 10)"   # prévision 2022 sans décision, comme dans le notebook 14
VERT, VERT_FONCE, BRIQUE, GRIS = "#2E5E55", "#17332E", "#B5523B", "#5E6B68"

# Noms des leviers tels qu'affichés
NOMS_LEVIERS = {
    "lancements": "Nouveaux produits lancés",
    "références en magasin": "Rayons élargis (modèle Moscow No.2)",
    "nouveautés en magasin": "Nouveautés mises en avant en magasin",
    "frais généraux maîtrisables": "Frais des magasins",
    "regroupement par pays": "Regroupement par pays",
    "publicité": "Publicité des magasins",
    "remises en magasin": "Remises en magasin",
    "plafond de remise hors magasin": "Remises plafonnées (site et revendeur)",
    "retours": "Retours évités",
}
REMISES = {"Les garder": "maintenues", "Supprimer celles à 20 %": "sans le 20 %", "Les supprimer toutes": "supprimées"}
PRODUITS = ["Ne rien changer", "Lancer plus de nouveautés", "Élargir les rayons des magasins"]

# Valeurs de départ, et scénario complet de la présentation
AUCUNE = {"produits": PRODUITS[0], "nouveautes": 552, "rayons": 270, "mise_en_avant": False, "niveau_2019": False,
          "personnel": 0, "administration": 0, "informatique": 0, "publicite": 0,
          "remises": "Les garder", "plafond": False, "retours": 0}
COMPLET = {**AUCUNE, "produits": PRODUITS[1], "nouveautes": 552, "mise_en_avant": True, "niveau_2019": True,
           "publicite": 10, "remises": "Les supprimer toutes"}


# ---------------------------------------------------------------------------
# Mise en forme à la française
# ---------------------------------------------------------------------------
def m_dollars(valeur, signe=False):
    texte = f"{valeur / 1e6:{'+' if signe else ''},.1f}".replace(",", "\u00a0").replace(".", ",")
    return f"{texte}\u00a0M$"


def dollars(valeur, signe=False):
    return f"{valeur:{'+' if signe else ''},.0f}\u00a0$".replace(",", "\u00a0")


def entier(valeur):
    return f"{valeur:,.0f}".replace(",", "\u00a0")


def md(texte):
    """Le $ ouvre une formule en Markdown : on l'échappe."""
    return texte.replace("$", "\\$")


def court(nom):
    return nom.replace("Contoso ", "").replace(" Store", "")


# ---------------------------------------------------------------------------
# Données : lues une seule fois, puis gardées en cache
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Préparation des données…")
def charger():
    complet = [config.AGREGATS / "ventes_charges_boutique_mois.parquet", config.CLEAN / "fait_charges.parquet",
               config.CLEAN / "fait_ventes_variables.parquet", config.CLEAN_DIMENSIONS / "dim_produit.parquet",
               config.CLEAN_DIMENSIONS / "dim_boutique.parquet", config.SCENARIOS / f"base_canal_{ANNEE}.parquet"]
    if all(c.exists() for c in complet):
        donnees = paquet_app.preparer_complet()
        tableau = paquet_app.bases_completes(donnees)
        bases = {nom: tableau[nom].rename_axis("id_boutique").rename("ca_base") for nom in tableau.columns}
    elif paquet_app.present():
        donnees, bases = paquet_app.charger()
    else:
        return None, None
    # Point de départ : la prévision du modèle retenu au notebook 10, comme dans le notebook 14.
    # Si le notebook 10 n'a pas tourné sur ce poste, on reprend celle du paquet de l'application.
    if BASE_RETENUE not in bases and paquet_app.present():
        bases.update(paquet_app.charger()[1])
    if BASE_RETENUE not in bases:
        raise FileNotFoundError("Prévision du notebook 10 absente : exécuter le notebook 10, puis python -m src.paquet_app.")
    return donnees, bases[BASE_RETENUE]


def jouer(donnees, base, r):
    return simulateur.simuler(donnees, base, r)


def appliquer(valeurs):
    for cle, valeur in valeurs.items():
        st.session_state[cle] = valeur


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Contoso · Simulateur 2022", page_icon="📊", layout="wide")
st.markdown(f"""
<style>
  .block-container {{padding-top: 1.6rem; max-width: 1250px;}}
  div[data-testid="stMetric"] {{background: #EAF2EF; border-radius: 12px; padding: 12px 16px;}}
  div[data-testid="stMetricLabel"] p {{color: {GRIS}; font-size: 0.85rem;}}
  div[data-testid="stMetricValue"] {{color: {VERT_FONCE};}}
  .aide {{color: {GRIS}; font-size: 0.85rem; margin-top: -0.5rem; margin-bottom: 0.6rem;}}
  @media (max-width: 640px) {{ h1 {{font-size: 1.8rem !important;}} }}
</style>""", unsafe_allow_html=True)

donnees, base = charger()
if donnees is None:
    st.error("Données introuvables : exécuter les notebooks 00 à 05c puis 14, ou python -m src.paquet_app.")
    st.stop()
b = donnees["boutiques"]
mag = b.type == "Magasins"
ex = donnees["exercice"]
for cle, valeur in AUCUNE.items():
    st.session_state.setdefault(cle, valeur)


def aide(texte):
    st.markdown(f"<div class='aide'>{texte}</div>", unsafe_allow_html=True)


def prevu_magasins(compte):
    """Montant de l'exercice (charges gardées telles quelles en 2022), pour l'ensemble des magasins."""
    return float(b.loc[mag, f"{compte} {ex}"].sum())


st.title(f"Simulateur {ANNEE}")
st.markdown(md(f"Réglez les décisions : le résultat {ANNEE} se recalcule aussitôt, pour l'entreprise, "
               f"un canal, un pays ou un magasin."))

gauche, droite = st.columns([5, 7], gap="large")

# --- Décisions
with gauche:
    b1, b2 = st.columns(2)
    b1.button("Aucune décision", on_click=appliquer, args=(AUCUNE,), width="stretch")
    b2.button("Scénario de la présentation", on_click=appliquer, args=(COMPLET,), width="stretch", type="primary")

    with st.container(border=True):
        st.markdown("#### Produits")
        st.radio("Comment relancer les ventes ?", PRODUITS, key="produits")
        if st.session_state.produits == PRODUITS[1]:
            st.slider(f"Nouveaux produits lancés par l'entreprise en {ANNEE}", donnees["lances"], 800, step=8, key="nouveautes")
            aide(f"{donnees['lances']} en {EXERCICE}, 552 en 2019. Chaque nouveau produit vend environ "
                 f"{dollars(donnees['ca_par_nouveaute'])} par an, sur le site, chez le revendeur et en magasin.")
        elif st.session_state.produits == PRODUITS[2]:
            st.slider("Produits du catalogue remis en rayon, dans chaque magasin", 0, 900, step=10, key="rayons")
            aide(f"Moscow No.2 vend {entier(donnees['largeur_prototype'])} produits différents, le magasin typique 966. "
                 f"Un produit remis en rayon vend environ {dollars(donnees['valeur_reference'])} par an et par magasin. "
                 f"270, c'est revenir au rayon de 2020.")
        st.toggle("Mettre les nouveautés en avant dans les magasins", key="mise_en_avant")
        aide("En magasin, les nouveautés se vendent 20 % moins bien qu'en ligne ; mieux placées, elles rattrapent cet écart.")

    with st.container(border=True):
        st.markdown("#### Charges des magasins")
        st.toggle("Ramener personnel, administration et informatique au niveau de 2019", key="niveau_2019")
        aide("Magasin par magasin : chacun revient à ce qu'il dépensait en 2019.")
        for cle, compte in [("personnel", "Personnel"), ("administration", "Administration"), ("informatique", "Informatique")]:
            st.slider(f"Baisser : {compte.lower()}", 0, 50, step=1, format="−%d %%", key=cle)
            aide(f"{EXERCICE} : {m_dollars(prevu_magasins(compte))} pour les 54 magasins.")
        st.slider("Baisser : publicité", 0, 50, step=1, format="−%d %%", key="publicite")
        aide(f"Budget publicitaire des magasins en {EXERCICE} : {m_dollars(b.loc[mag, 'publicite'].sum())}.")

    with st.container(border=True):
        st.markdown("#### Remises et retours")
        st.radio("Remises en magasin", list(REMISES), key="remises", horizontal=True)
        aide(f"Elles ont coûté {m_dollars(b.loc[mag, 'montant_remise'].sum())} en {EXERCICE}, sans faire vendre plus.")
        st.checkbox("Plafonner les remises à 10 % sur le site et chez le revendeur", key="plafond")
        st.slider("Retours évités", 0, 100, step=10, format="%d %%", key="retours")
        aide(f"Marge perdue sur les retours en {EXERCICE} : {m_dollars(b.marge_perdue_retours.sum())}.")

# --- Calcul
s = st.session_state
decisions = reglages(
    lancements=s.nouveautes if s.produits == PRODUITS[1] else None,
    references_par_magasin=s.rayons if s.produits == PRODUITS[2] else 0,
    nouveautes_en_magasin=1.0 if s.mise_en_avant else 0.0,
    frais_maitrisables="niveau 2019" if s.niveau_2019 else "fil de l'eau",
    baisse_par_compte={"Personnel": s.personnel / 100, "Administration": s.administration / 100,
                       "Informatique": s.informatique / 100},
    baisse_publicite_magasins=s.publicite / 100,
    remises_magasin=REMISES[s.remises],
    plafond_remise_10_hors_magasin=s.plafond,
    baisse_retours=s.retours / 100)
avec = jouer(donnees, base, decisions)
sans = jouer(donnees, base, reglages())
avec["sans_decision"] = sans.resultat_exploitation_simule.values
avec["gain"] = avec.resultat_exploitation_simule - avec.sans_decision
leviers = [c for c in avec.columns if c.startswith("apport : ")]


def graphique_gain(lignes):
    """Barres : ce que rapporte chaque décision, sur les boutiques données."""
    apports = lignes[leviers].sum()
    apports.index = [NOMS_LEVIERS.get(i.replace("apport : ", ""), i) for i in apports.index]
    apports = apports[apports.abs() > 5e3].sort_values(ascending=False)
    if apports.empty:
        st.info("Aucune décision : réglez les décisions à gauche, ou choisissez « Scénario de la présentation ».")
        return
    t = apports.rename("gain").rename_axis("levier").reset_index()
    t["M"] = t.gain / 1e6
    t["texte"] = t.gain.map(lambda v: m_dollars(v, signe=True) if abs(v) >= 5e4 else dollars(v, signe=True))
    barres = alt.Chart(t).mark_bar(cornerRadiusEnd=4, height=20).encode(
        x=alt.X("M:Q", title=None, axis=alt.Axis(labels=False, ticks=False, grid=False, domain=False)),
        y=alt.Y("levier:N", sort=None, title=None, axis=alt.Axis(labelLimit=280, labelFontSize=13, ticks=False, domain=False)),
        color=alt.condition("datum.M >= 0", alt.value(VERT), alt.value(BRIQUE)),
        tooltip=[alt.Tooltip("levier", title="Décision"), alt.Tooltip("texte", title="Rapporte")])
    etiquettes = barres.mark_text(align="left", dx=6, fontSize=13, color=VERT_FONCE).encode(text="texte")
    st.markdown("**Ce que rapporte chaque décision**")
    st.altair_chart((barres + etiquettes).properties(height=max(110, 36 * len(t))).configure_view(stroke=None),
                    width="stretch")


def chiffres(lignes, libelle_deficit):
    resultat = lignes.resultat_exploitation_simule.sum()
    reference = lignes.sans_decision.sum()
    magasins = lignes[lignes.type == "Magasins"]
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Résultat {ANNEE}", m_dollars(resultat))
    c2.metric("Gain des décisions", m_dollars(resultat - reference, signe=True))
    texte = f"Sans décision : {m_dollars(reference)}"
    if len(magasins):
        perte = int((magasins.resultat_exploitation_simule < 0).sum())
        avant = int((magasins.sans_decision < 0).sum())
        c3.metric(libelle_deficit, f"{perte} sur {len(magasins)}")
        texte += f" et {avant} magasin{'s' if avant > 1 else ''} en perte."
    st.caption(md(texte))


def tableau(t, colonnes_argent):
    st.dataframe(t.assign(**{c: t[c].map(m_dollars) for c in colonnes_argent if c != "Gain"},
                          **({"Gain": t["Gain"].map(lambda v: m_dollars(v, signe=True))} if "Gain" in t else {})),
                 hide_index=True, width="stretch")


# --- Résultats
with droite:
    vue = st.segmented_control("Voir le résultat", ["Entreprise", "Par canal", "Par pays", "Un magasin"],
                               default="Entreprise") or "Entreprise"

    if vue == "Entreprise":
        chiffres(avec, "Magasins en perte")
        graphique_gain(avec)
        perte = avec[(avec.type == "Magasins") & (avec.resultat_exploitation_simule < 0)].sort_values("resultat_exploitation_simule")
        with st.expander(f"Magasins encore en perte : {len(perte)}"):
            st.dataframe(pd.DataFrame({"Magasin": perte.nom_boutique.map(court), "Pays": perte.pays,
                                       f"Résultat {ANNEE}": perte.resultat_exploitation_simule.map(dollars)}),
                         hide_index=True, width="stretch")

    elif vue == "Par canal":
        t = avec.groupby("type").agg(**{f"CA {ANNEE}": ("ca_net_simule", "sum"), "Sans décision": ("sans_decision", "sum"),
                                         f"Résultat {ANNEE}": ("resultat_exploitation_simule", "sum"), "Gain": ("gain", "sum")})
        t = t.reindex(["En ligne", "Revendeur", "Magasins"]).rename_axis("Canal").reset_index()
        tableau(t, [f"CA {ANNEE}", "Sans décision", f"Résultat {ANNEE}", "Gain"])
        canal = st.radio("Détail du canal", ["En ligne", "Revendeur", "Magasins"], index=2, horizontal=True)
        lignes = avec[avec.type == canal]
        chiffres(lignes, "Magasins en perte")
        graphique_gain(lignes)

    elif vue == "Par pays":
        m = avec[avec.type == "Magasins"]
        t = m.groupby("pays").agg(Magasins=("id_boutique", "size"), **{f"CA {ANNEE}": ("ca_net_simule", "sum"),
                                  "Sans décision": ("sans_decision", "sum"), f"Résultat {ANNEE}": ("resultat_exploitation_simule", "sum"),
                                  "Gain": ("gain", "sum")},
                                  **{"En perte": ("resultat_exploitation_simule", lambda v: int((v < 0).sum()))})
        t = t.sort_values(f"Résultat {ANNEE}").rename_axis("Pays").reset_index()
        st.markdown(md(f"**Magasins, par pays** (le site et le revendeur n'ont pas de pays)"))
        tableau(t, [f"CA {ANNEE}", "Sans décision", f"Résultat {ANNEE}", "Gain"])
        pays = st.selectbox("Détail d'un pays", t.Pays.tolist())
        lignes = m[m.pays == pays]
        chiffres(lignes, "Magasins en perte")
        graphique_gain(lignes)

    else:
        m = avec[avec.type == "Magasins"].sort_values("nom_boutique")
        choix = st.selectbox("Magasin", m.nom_boutique.map(court).tolist())
        ligne = m[m.nom_boutique.map(court) == choix]
        x = ligne.iloc[0]
        st.caption(md(f"{x.pays} · CA {EXERCICE} : {m_dollars(x.ca_net)} · résultat {EXERCICE} : {m_dollars(x.resultat_exploitation)}"))
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Résultat {ANNEE}", m_dollars(x.resultat_exploitation_simule))
        c2.metric("Gain des décisions", m_dollars(x.gain, signe=True))
        c3.metric(f"CA {ANNEE}", m_dollars(x.ca_net_simule))
        st.caption(md(f"Sans décision : {m_dollars(x.sans_decision)}."))
        graphique_gain(ligne)

    detail = avec.sort_values("resultat_exploitation_simule")
    export = pd.DataFrame({"Boutique": detail.nom_boutique.map(court), "Canal": detail.type, "Pays": detail.pays,
                           f"CA {ANNEE}": detail.ca_net_simule.round(0), "Résultat sans décision": detail.sans_decision.round(0),
                           f"Résultat {ANNEE}": detail.resultat_exploitation_simule.round(0), "Gain": detail.gain.round(0)})
    st.download_button("Télécharger le détail par boutique (CSV)",
                       export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name=f"simulation_{ANNEE}.csv", mime="text/csv")

    with st.expander("D'où viennent les chiffres"):
        st.markdown(md(f"""
- **Sans décision** : le chiffre d'affaires {ANNEE} prévu par le modèle retenu au notebook 10 (XGBoost), et les charges de {EXERCICE} gardées telles quelles : aucune hausse n'est supposée.
- **Chaque décision** reprend ce qui a été mesuré sur les ventes et les charges réelles de 2019 à {EXERCICE}
  (notebooks 06 à 09 et 11), puis le compte de résultat de chaque boutique est recalculé.
- Code et méthode : [{DEPOT.replace('https://', '')}]({DEPOT})
"""))
