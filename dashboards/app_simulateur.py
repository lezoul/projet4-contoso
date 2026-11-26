"""
Application Streamlit du simulateur de scénarios 2022 (projet 4, Contoso).

Une seule page, pensée pour un décideur et lisible sur téléphone :
  1. un scénario en un clic, ou un objectif de résultat à atteindre ;
  2. trois chiffres clés et le graphique « d'où vient le gain » ;
  3. les magasins encore déficitaires ;
  4. en replis : les réglages fins, le détail par canal et par magasin, l'origine des chiffres.

L'application ne calcule rien elle-même : elle transforme les choix en réglages et appelle le moteur
src/simulateur.py, le même que le notebook 14.

Sur le poste, elle lit les tables complètes de data/ (notebooks 00 à 05c, puis 14).
En ligne (Streamlit Community Cloud), data/ n'existe pas : elle lit le paquet dashboards/donnees/,
écrit par python -m src.paquet_app après le notebook 14.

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
VERT, VERT_FONCE, OCRE, BRIQUE, GRIS = "#2E5E55", "#17332E", "#E9A23B", "#B5523B", "#5E6B68"

# Scénarios du notebook 14
SCENARIOS = {
    "Sans décision": {},
    "Prudent": dict(frais_maitrisables="gel", remises_magasin="sans le 20 %"),
    "Charges": dict(frais_maitrisables="niveau 2019", baisse_publicite_magasins=0.10, remises_magasin="supprimées"),
    "Assortiment": dict(lancements=552, nouveautes_en_magasin=1.0),
    "Complet": dict(lancements=552, nouveautes_en_magasin=1.0, frais_maitrisables="niveau 2019",
                    baisse_publicite_magasins=0.10, remises_magasin="supprimées"),
}
# Décisions proposées au mode « objectif », chacune telle que chiffrée dans les notebooks 06 à 09
DECISIONS = [
    ("Relancer 552 nouveautés par an, le rythme de 2019", dict(lancements=552)),
    ("Ramener les frais des magasins au niveau de 2019", dict(frais_maitrisables="niveau 2019")),
    ("Regrouper les bureaux des magasins par pays", dict(regroupement_pays=0.30)),
    ("Baisser la publicité des magasins de 10 %", dict(baisse_publicite_magasins=0.10)),
    ("Supprimer les remises en magasin", dict(remises_magasin="supprimées")),
    ("Mieux placer les nouveautés en magasin", dict(nouveautes_en_magasin=1.0)),
    ("Plafonner la remise à 10 % en ligne et chez le revendeur", dict(plafond_remise_10_hors_magasin=True)),
    ("Éviter la moitié des retours", dict(baisse_retours=0.5)),
]
CHOIX_FRAIS = {"Au fil de l'eau (hausses prolongées)": "fil de l'eau", "Gelés au niveau de 2021": "gel",
               "Ramenés au niveau de 2020": "niveau 2020", "Ramenés au niveau de 2019": "niveau 2019"}
CHOIX_REMISES = {"Maintenues": "maintenues", "Sans les remises à 20 %": "sans le 20 %", "Supprimées": "supprimées"}
STRATEGIES = ["Aucune", "Nouvelles références", "Assortiment du prototype"]


# ---------------------------------------------------------------------------
# Mise en forme à la française
# ---------------------------------------------------------------------------
def m_dollars(valeur, decimales=1, signe=False):
    texte = f"{valeur / 1e6:{'+' if signe else ''},.{decimales}f}".replace(",", " ").replace(".", ",")
    return f"{texte} M$"


def dollars(valeur):
    return f"{valeur:,.0f} $".replace(",", " ")


def entier(valeur):
    return f"{valeur:,.0f}".replace(",", " ")


def md(texte):
    """Texte affiché en Markdown : le $ y ouvre une formule mathématique, on l'échappe."""
    return texte.replace("$", "\\$")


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
        return None, [str(c.relative_to(config.ROOT)) for c in complet if not c.exists()]
    ordre = {nom: b for nom, b in bases.items() if not nom.startswith("Random")}
    ordre[f"{EXERCICE} reconduit"] = simulateur.base_reconduite(donnees)
    ordre.update({nom: b for nom, b in bases.items() if nom.startswith("Random")})
    return {"donnees": donnees, "bases": ordre}, []


def jouer(donnees, base, reglages_):
    r = simulateur.simuler(donnees, base, reglages_)
    mag = r[r.type == "Magasins"]
    return r, {"resultat": simulateur.resultat_entreprise(r), "ca": r.ca_net_simule.sum(),
               "deficitaires": int((mag.resultat_exploitation_simule < 0).sum()), "magasins": len(mag)}


def plan_pour_objectif(donnees, base, hypotheses, objectif):
    """Ajoute à chaque étape la décision qui rapporte le plus, jusqu'à atteindre l'objectif."""
    choisis, etapes = dict(hypotheses), []
    restantes = list(DECISIONS)
    _, courant = jouer(donnees, base, reglages(**choisis))
    while restantes and courant["resultat"] < objectif:
        essais = [(jouer(donnees, base, reglages(**choisis, **kw))[1], libelle, kw) for libelle, kw in restantes]
        meilleur, libelle, kw = max(essais, key=lambda e: e[0]["resultat"])
        if meilleur["resultat"] - courant["resultat"] < 1e5:
            break
        choisis.update(kw)
        etapes.append({"Décision": libelle, "Gain": meilleur["resultat"] - courant["resultat"], "Résultat obtenu": meilleur["resultat"]})
        restantes = [(l, k) for l, k in restantes if l != libelle]
        courant = meilleur
    return choisis, etapes, courant["resultat"] >= objectif


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Contoso · Simulateur 2022", page_icon="📊", layout="centered")
st.markdown(f"""
<style>
  .block-container {{padding-top: 2rem; max-width: 900px;}}
  div[data-testid="stMetric"] {{background: #EAF2EF; border-radius: 12px; padding: 14px 16px;}}
  div[data-testid="stMetricLabel"] p {{color: {GRIS}; font-size: 0.85rem;}}
  div[data-testid="stMetricValue"] {{color: {VERT_FONCE};}}
  @media (max-width: 640px) {{ h1 {{font-size: 1.9rem !important;}} }}
  .sous-titre {{color: {GRIS}; margin-top: -0.6rem; margin-bottom: 1.2rem;}}
</style>""", unsafe_allow_html=True)

st.title(f"Que rapporte chaque décision en {ANNEE} ?")
st.markdown(f"<div class='sous-titre'>Contoso · 56 boutiques · compte de résultat recalculé boutique par boutique "
            f"à partir de l'exercice {EXERCICE}. Choisissez un scénario : tout se recalcule.</div>", unsafe_allow_html=True)

paquet, manquants = charger()
if paquet is None:
    st.error("Données introuvables. Exécuter les notebooks 00 à 05c puis 14, ou python -m src.paquet_app :")
    st.code("\n".join(manquants))
    st.stop()
donnees, BASES = paquet["donnees"], paquet["bases"]
boutiques = donnees["boutiques"]

# --- 1. Choix : un scénario, ou un objectif
mode_objectif = st.toggle("Partir d'un objectif de résultat")
if mode_objectif:
    objectif = st.number_input(f"Résultat d'exploitation visé en {ANNEE} (M$)", min_value=50.0, max_value=300.0,
                               value=150.0, step=5.0) * 1e6
    scenario = None
else:
    scenario = st.segmented_control("Scénario", list(SCENARIOS), default="Complet", label_visibility="collapsed") or "Sans décision"

# Les résultats s'affichent ici ; les réglages fins sont plus bas, dans un repli
zone_resultats = st.container()

d = reglages(**SCENARIOS.get(scenario, {}))
k = lambda nom: f"{nom}|{scenario}"              # une clé par scénario : changer de scénario remet les réglages

with st.expander("Ajuster les décisions", expanded=False):
    if mode_objectif:
        st.info("En mode objectif, les décisions sont choisies automatiquement. Désactivez-le pour régler vous-même.")
    st.markdown("**Assortiment**")
    defaut_strategie = 1 if d["lancements"] and d["lancements"] > donnees["lances"] else 0
    strategie = st.radio("Stratégie d'assortiment", STRATEGIES, index=defaut_strategie, horizontal=True, key=k("strat"),
                         help="Les deux stratégies agissent sur les mêmes rayons : on en choisit une seule.")
    lancements, references = donnees["lances"], 0
    if strategie == "Nouvelles références":
        lancements = st.slider("Nouveautés lancées dans l'année", donnees["lances"], 800,
                               d["lancements"] or 552, step=8, key=k("lanc"),
                               help=f"{donnees['lances']} en {EXERCICE}, 552 en 2019.")
    elif strategie == "Assortiment du prototype":
        ecart_median = int((donnees["largeur_prototype"] - boutiques.loc[boutiques.type == "Magasins", "references_vendues"]).median())
        references = st.slider("Références remises dans chaque magasin", 0, 900, 270, step=10, key=k("refs"),
                               help=f"Environ 270 : retour au nombre de références de 2020. Environ {ecart_median} : "
                                    f"la largeur de {donnees['prototype'].replace('Contoso ', '').replace(' Store', '')} "
                                    f"({entier(donnees['largeur_prototype'])} références).")
    nouveautes_mag = st.slider("Mieux placer les nouveautés en magasin", 0, 100, int(d["nouveautes_en_magasin"] * 100),
                               step=10, format="%d %%", key=k("nouv")) / 100

    st.markdown("**Charges des magasins**")
    inverse_frais = {v: c for c, v in CHOIX_FRAIS.items()}
    frais = CHOIX_FRAIS[st.selectbox("Personnel, administration, informatique", list(CHOIX_FRAIS),
                                     index=list(CHOIX_FRAIS).index(inverse_frais[d["frais_maitrisables"]]), key=k("frais"))]
    regroupement = st.slider("Regrouper les bureaux par pays : économie sur l'administration et l'informatique", 0, 40,
                             int(d["regroupement_pays"] * 100), step=5, format="%d %%", key=k("pays")) / 100
    pub = st.slider("Baisser la publicité des magasins", 0, 50, int(d["baisse_publicite_magasins"] * 100), step=5,
                    format="%d %%", key=k("pub")) / 100

    st.markdown("**Remises et retours**")
    inverse_remises = {v: c for c, v in CHOIX_REMISES.items()}
    remises = CHOIX_REMISES[st.selectbox("Remises en magasin", list(CHOIX_REMISES),
                                         index=list(CHOIX_REMISES).index(inverse_remises[d["remises_magasin"]]), key=k("rem"))]
    plafond = st.checkbox("Plafonner la remise à 10 % en ligne et chez le revendeur", d["plafond_remise_10_hors_magasin"], key=k("plaf"))
    retours = st.slider("Retours évités", 0, 100, int(d["baisse_retours"] * 100), step=10, format="%d %%", key=k("ret")) / 100

    with st.popover("Hypothèses de calcul"):
        nom_base = st.selectbox("Prévision des ventes 2022 sans décision", list(BASES),
                                help="Lissage saisonnier par canal (notebook 14), 2021 reconduit, ou Random Forest (notebook 10).")
        hausse = st.radio("Charges fixes", ["prolongée", "gelée"], horizontal=True,
                          format_func=lambda v: "Hausses de 2021 prolongées" if v == "prolongée" else "Gelées")
        efficacite = st.slider("Ventes d'une nouveauté, par rapport à 2021", 50, 150, 100, step=5, format="%d %%") / 100
        cout = st.number_input("Coût de lancement d'une nouveauté ($)", 0, 400_000, 0, step=10_000)
        reaction = st.slider("Effet de la baisse de publicité sur les ventes des magasins", -10.0, 0.0, 0.0, step=0.5,
                             format="%.1f %%") / 100

hypotheses = dict(hausse_charges=hausse, efficacite_nouveaute=efficacite, cout_par_lancement=cout,
                  reaction_ventes_publicite=reaction)
base = BASES[nom_base]
_, sans_decision = jouer(donnees, base, reglages(**hypotheses))
etapes, atteint = [], True
if mode_objectif:
    choisis, etapes, atteint = plan_pour_objectif(donnees, base, hypotheses, objectif)
    choisis = reglages(**choisis)
else:
    choisis = reglages(**hypotheses, lancements=lancements, references_par_magasin=references,
                       nouveautes_en_magasin=nouveautes_mag, frais_maitrisables=frais, regroupement_pays=regroupement,
                       baisse_publicite_magasins=pub, remises_magasin=remises, plafond_remise_10_hors_magasin=plafond,
                       baisse_retours=retours)
resultat, chiffres = jouer(donnees, base, choisis)
reel = boutiques.resultat_exploitation.sum()

# --- 2. Résultats, affichés en haut de page
with zone_resultats:
    if mode_objectif:
        if etapes:
            plan = pd.DataFrame(etapes)
            plan.index = range(1, len(plan) + 1)
            st.markdown(md(f"**{'Objectif atteint' if atteint else 'Objectif hors de portée'} en {len(plan)} décision"
                           f"{'s' if len(plan) > 1 else ''}**, dans l'ordre de ce qu'elles rapportent :"))
            st.dataframe(plan.assign(Gain=plan.Gain.map(lambda v: m_dollars(v, signe=True)),
                                     **{"Résultat obtenu": plan["Résultat obtenu"].map(m_dollars)}), width="stretch")
            if not atteint:
                st.warning(md(f"Avec toutes les décisions chiffrées, le résultat plafonne à {m_dollars(chiffres['resultat'])}."))
        else:
            st.success(md(f"Sans aucune décision, le résultat est déjà de {m_dollars(sans_decision['resultat'])}."))

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Résultat d'exploitation {ANNEE}", m_dollars(chiffres["resultat"]),
              f"{m_dollars(chiffres['resultat'] - reel, signe=True)} vs {EXERCICE}")
    c2.metric("Gain des décisions", m_dollars(chiffres["resultat"] - sans_decision["resultat"], signe=True),
              f"sans décision : {m_dollars(sans_decision['resultat'])}", delta_color="off")
    c3.metric("Magasins déficitaires", f"{chiffres['deficitaires']} sur {chiffres['magasins']}",
              f"{chiffres['deficitaires'] - sans_decision['deficitaires']:+d} vs sans décision", delta_color="inverse")

    apports = resultat[[c for c in resultat.columns if c.startswith("apport : ")]].sum()
    apports.index = apports.index.str.replace("apport : ", "", regex=False).str.capitalize()
    cout_lanc = resultat.attrs.get("cout_lancements", 0.0)
    if cout_lanc:
        apports["Coût des lancements"] = -cout_lanc
    apports = apports[apports.abs() > 1e5].sort_values(ascending=False)
    if apports.empty:
        st.info("Aucune décision prise : choisissez un scénario ou ajustez les décisions plus bas.")
    else:
        t = apports.rename("gain").rename_axis("levier").reset_index()
        t["M"] = t.gain / 1e6
        t["texte"] = t.gain.map(lambda v: m_dollars(v, signe=True))
        st.markdown(f"**{t.levier.iloc[0]} : le levier qui rapporte le plus**")
        barres = alt.Chart(t).mark_bar(cornerRadiusEnd=4, height=22).encode(
            x=alt.X("M:Q", title=None, axis=alt.Axis(labels=False, ticks=False, grid=False, domain=False)),
            y=alt.Y("levier:N", sort=None, title=None, axis=alt.Axis(labelLimit=260, labelFontSize=13, ticks=False, domain=False)),
            color=alt.condition("datum.M >= 0", alt.value(VERT), alt.value(BRIQUE)),
            tooltip=[alt.Tooltip("levier", title="Levier"), alt.Tooltip("texte", title="Gain")])
        etiquettes = barres.mark_text(align="left", dx=6, fontSize=13, color=VERT_FONCE).encode(text="texte")
        st.altair_chart((barres + etiquettes).properties(height=max(120, 38 * len(t))).configure_view(stroke=None),
                        width="stretch")

    # Prix maximal d'un lancement, quand on relance des nouveautés
    sup = choisis["lancements"] - donnees["lances"] if choisis["lancements"] else 0
    if sup > 0:
        prix_max = resultat["apport : lancements"].sum() / sup
        st.caption(md(f"Une nouveauté supplémentaire reste rentable tant que son lancement coûte moins de "
                      f"**{dollars(prix_max)}**."))
    if choisis["references_par_magasin"] > 0:
        remises_total = resultat.references_remises.sum()
        st.caption(md(f"{entier(remises_total)} références remises dans les magasins, à "
                      f"{dollars(donnees['valeur_reference'])} de ventes par an chacune."))

    deficit = resultat[(resultat.type == "Magasins") & (resultat.resultat_exploitation_simule < 0)]
    st.markdown(f"**Magasins encore déficitaires : {len(deficit)}**")
    if len(deficit):
        liste = deficit.sort_values("resultat_exploitation_simule")[["nom_boutique", "pays", "resultat_exploitation_simule"]]
        st.dataframe(pd.DataFrame({"Magasin": liste.nom_boutique.str.replace("Contoso ", "").str.replace(" Store", ""),
                                   "Pays": liste.pays, f"Résultat {ANNEE}": liste.resultat_exploitation_simule.map(dollars)}),
                     hide_index=True, width="stretch", height=min(38 * len(liste) + 38, 300))
    else:
        st.success("Tous les magasins sont bénéficiaires avec ces décisions.")

# --- 3. Replis : détail et origine des chiffres
with st.expander("Détail par canal et par magasin"):
    resume = simulateur.resumer(resultat).reindex(["En ligne", "Revendeur", "Magasins", "Entreprise"])
    resume_sans = simulateur.resumer(jouer(donnees, base, reglages(**hypotheses))[0]).reindex(resume.index)
    st.dataframe(pd.DataFrame({
        f"CA {ANNEE}": resume.ca_net.map(m_dollars), f"Résultat {ANNEE}": resume.resultat.map(m_dollars),
        "Gain": (resume.resultat - resume_sans.resultat).map(lambda v: m_dollars(v, signe=True)),
        "Déficitaires": resume.deficitaires.astype(int).astype(str) + " sur " + resume.boutiques.astype(int).astype(str),
    }).rename_axis("Canal"), width="stretch")
    detail = resultat.sort_values("resultat_exploitation_simule")
    st.dataframe(pd.DataFrame({
        "Boutique": detail.nom_boutique.str.replace("Contoso ", ""), "Canal": detail.type, "Pays": detail.pays,
        f"CA {EXERCICE}": detail.ca_net.map(dollars), f"CA {ANNEE}": detail.ca_net_simule.map(dollars),
        f"Résultat {EXERCICE}": detail.resultat_exploitation.map(dollars),
        f"Résultat {ANNEE}": detail.resultat_exploitation_simule.map(dollars)}), hide_index=True, width="stretch", height=320)
    st.download_button("Télécharger le détail (CSV)", resultat.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name=f"simulation_{ANNEE}.csv", mime="text/csv")

with st.expander("D'où viennent les chiffres"):
    st.markdown(md(f"""
Chaque décision reprend un mécanisme mesuré sur les ventes et les charges réelles de 2019 à {EXERCICE} :

| Décision | Mesure | Notebook |
|---|---|---|
| Relancer des nouveautés | Une nouveauté vend environ {dollars(donnees['ca_par_nouveaute'])} par an | 06b |
| Assortiment du prototype | Une référence en rayon vend environ {dollars(donnees['valeur_reference'])} par an et par magasin ; cible : la largeur de {donnees['prototype'].replace('Contoso ', '').replace(' Store', '')} | 06b, 11 |
| Charges des magasins | Comptes de personnel, d'administration et d'informatique, année par année | 06 |
| Publicité | Budget publicitaire des magasins | 06 |
| Remises | La remise supprimée reste dans le chiffre d'affaires | 07, 09 |
| Retours | Marge perdue sur les produits retournés | 08 |

La prévision 2022 sans décision vient d'un lissage saisonnier par canal (notebook 14), comparé à un Random Forest
(notebook 10). Le gain du scénario complet reste entre 78 et 80 M$ quelle que soit la prévision utilisée :
**la décision ne dépend pas de la précision de la prévision.**

Code, notebooks et méthode : [{DEPOT.replace('https://', '')}]({DEPOT})
"""))
