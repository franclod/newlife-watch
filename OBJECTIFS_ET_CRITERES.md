# NewLife Watch — Objectifs & Critères de Recherche (Document Vivant)

> **Rôle de ce document** : Référence unique des objectifs, préférences géographiques, types d'entreprises, domaines techniques, exclusions et sources du projet **NewLife Watch**.  
> **Règle de maintenance** : Ce fichier est mis à jour automatiquement à chaque évolution des critères (avec horodatage dans le journal en bas de page). Il ne contient **aucune donnée personnelle (zéro PII)** car le dépôt est public.

---

## 1. Objectif du projet

Trouver un **poste d'ingénieur junior / jeune diplômé (0–2 ans d'expérience)** réellement compatible, techniquement stimulant et bien rémunéré, via une veille quotidienne automatisée (08h30 heure de Paris) avec :
- **Analyse honnête sur description complète** (score technique + probabilité réaliste `chance_pct` vérifiée par IA Gemini, sans réécriture de CV).
- **Web App dédiée** (`https://newlife-watch-1071805340335.us-east1.run.app`) épurée et orientée lecture : navigation unifiée en 5 onglets, tri/recherche/filtre salaire, notation (👍 / 👎 + motifs), et **file de candidatures pour l'agent** (*sélection en 1 clic « Postuler (Agent) », consigne privée par offre, export Markdown du brief et endpoint authentifié `/api/agent-queue`*) pour préparer les candidatures déléguées à l'agent.
- **Passerelle Telegram** pour recevoir les meilleures nouvelles offres du jour avec lien direct vers la Web App.

---

## 2. Périmètre géographique

| Priorité | Zone | Règle appliquée |
|---|---|---|
| **1 — Prioritaire** | **Sud de la France** *(Bordeaux, Toulouse, Montpellier et autour : Occitanie, Nouvelle-Aquitaine, PACA)* | Bonus fort (`+16` sur l'axe Bordeaux / Gironde / Pau / Pays Basque / Toulouse / Occitanie / Montpellier / Hérault / Gard ; `+12` sur Marseille / Aix / Toulon / Nice / Sophia Antipolis / PACA) + passes de recherche régionales dédiées. |
| **2 — Inclus** | **Reste de la France métropolitaine** | Conservé (0 visa), surtout pour de très belles startups/scale-ups deeptech. |
| **3 — Inclus** | **DOM-TOM & Corse (Îles / ZNI)** *(La Réunion, Guadeloupe, Martinique, Guyane, Mayotte, Nouvelle-Calédonie, Polynésie française, Corse)* | Piste dédiée (`islands`, 0 visa). L'Île Maurice n'est pas incluse ici (elle reste couverte côté V.I.E). |
| **4 — Inclus** | **Étranger — V.I.E uniquement** *(Business France)* | Toutes destinations étrangères acceptées (Europe, Asie/Océanie, Amérique du Nord, Afrique/MO, Îles) uniquement sous contrat **V.I.E** (visa géré par Business France). |
| **Exclu** | **Offres étrangères hors V.I.E** *(Europe hors France, UK, US, Canada, CERN/ESA/EASA/EPSO…)* | **Exclues** (`france_only: true` sur la piste France, piste `eu` désactivée). |

---

## 3. Types d'entreprises & rémunération

### Recherché (Prioritaire)
- **Entreprises jeunes et dynamiques** : **startups, PME innovantes et jeunes scale-ups** (`≤ 600` salariés sur WTTJ, bonus taille `+8` à `+14`).
- **Postes bien payés** : extraction automatique des fourchettes salariales (WTTJ, Adzuna, France Travail, JSON-LD) avec bonus supplémentaire dès **≥ 42 k€/an** (`+5`) et **≥ 48 k€/an** (`+8`).
- **Contrats visés** : **CDI**, **CDD**, **V.I.E**.

### Exclu strictement
- **Zéro ESN / sociétés de conseil en ingénierie / sociétés de prestation / cabinets de recrutement & intérim** (`exclude_esn: true` sur toutes les pistes + filtre dans le prompt IA Gemini) : Capgemini, Alten, SII, Akkodis, Expleo, Assystem, Segula, Sopra, CS / CS Group, eXalt, Link Consulting, Ingeliance, Step Up, Elsys Design, Fortil, LR Technologies, B-HIVE, NEXTON, CGI, Accenture, Adecco, DLSI, Externatic, Silkhom, Fed, Harry Hope, etc.
- **Grands groupes traditionnels / structures lourdes** exclus sur la piste France métropolitaine (`exclude_large_corps: true` : Thales, Airbus, Safran, Framatome, Naval Group, MBDA, VINCI, EDF, Amazon, etc.). *(Note : sur les DOM-TOM, les énergéticiens locaux/ZNI restent acceptés car l'écosystème startup y est très réduit).*
- **Stages, PFE, alternances** et **postes Senior / Lead / Staff / Principal / Manager / Architect / ≥ 5 ans d'XP exigés / PhD obligatoire**.

---

## 4. Domaines techniques ciblés

### Cœur de compétences (match le plus fort)
- **Automatique / Commande Moteur / Simulink** : MATLAB/Simulink, Model-Based Design, SCADE, commande vectorielle (FOC), MTPA/MTPV, flux weakening, PID/MPC/LQR/Kalman, lois de commande, GNC / Flight Control, HIL/SIL.
- **Électronique de Puissance & Convertisseurs** : onduleurs, convertisseurs DC-DC / AC-DC, motor drives / eDrive, BMS, chaînes de traction électriques.
- **Énergie, Stockage BESS, Hydrogène & E-Mobilité** : piles à combustible (PEMFC), microgrids, stockage batterie, solaire/photovoltaïque.
- **Systèmes Embarqués, Robotique & Modélisation R&D** : C/C++, Python, RTOS, drones, robotique, mécatronique, modélisation multi-physique (PLECS, PSIM, Modelica, Amesim).

### Domaines visés à découvrir (conservés sans malus)
- **FPGA / VHDL / Verilog**
- **RF / Hyperfréquences / Radar / Guerre électronique / Radio**
- **Automatisme Industriel / Contrôle-Commande PLC & SCADA** *(regroupé dans sa catégorie dédiée `plc_islands`, sans malus)*

### Hors-cible (rejetés)
- Mécanique pure / CAO SolidWorks / thermique / refroidissement / cryogénie / mécanique des fluides pure / turbomachines.
- IA / Deep Learning / Reinforcement Learning + Rust pur sans lien contrôle/puissance.
- Fonctions non techniques (commercial, avant-vente, SAV, conseiller clientèle, finance, RH, marketing, qualité fournisseur, PMO).

---

## 5. Sources actives (sans LinkedIn)

LinkedIn n'est pas utilisé (pas d'API ouverte, blocages anti-bot sur CI, risque CGU). La couverture repose sur des APIs officielles, gratuites et fiables :

1. **V.I.E à l'étranger** : API officielle **Business France** (`mon-vie-via.businessfrance.fr`).
2. **Job boards France & Sud de la France** :
   - **Welcome to the Jungle (WTTJ)** : France entière + passes dédiées Occitanie (Toulouse/Montpellier) et Nouvelle-Aquitaine/PACA (Bordeaux/Pau/Aix/Nice) + passe DOM-TOM/Corse.
   - **Adzuna France (`fr`)** : France entière + passes dédiées Toulouse, Bordeaux, Montpellier.
   - **France Travail API v2** : France métropolitaine + passe `31,33,34` + passe DOM-TOM/Corse (`971,972,973,974,976,2A,2B`) *(nécessite l'abonnement actif **Offres d'emploi v2** sur `francetravail.io`)*.
3. **Sites carrières directs (ATS) de startups / PME / scale-ups FR** *(filtrés `france_only: true`)* :
   - **Sud de la France** : **Ascendance** (Toulouse/Muret · Taleez), **Delair** (Labège/Toulouse · Teamtailor), **Loft Orbital** (Toulouse · Lever), **Exotrail** (Toulouse/Massy · Teamtailor), **The Exploration Company** (Bordeaux · Ashby), **Quantum Surgical** (Montpellier · Teamtailor), **Entech** (Occitanie/FR · Teamtailor), **EasyMile** (Toulouse · via WTTJ).
   - **Autres pépites tech FR** : **Harmattan AI** (Ashby), **Verkor** (Lever), **Alice & Bob** (Lever), **Exotec** (Workable), **Quandela** (Workable), **Inbolt** (Ashby), **Helsing** Paris (Greenhouse), **MaiaSpace** (Recruitee), **Wandercraft** (Teamtailor), **Pasqal** (Teamtailor).
   - **DOM-TOM / ZNI** : **Sunzil** (WeRecruit), **Akuo Energy** (SmartRecruiters, FR/DOM-TOM uniquement).

---

## 6. Journal des mises à jour

- **2026-12-27** — Création du document de référence :
  - Recentré strictement sur **France métropolitaine + DOM-TOM/Corse + V.I.E à l'étranger** (désactivation UE hors V.I.E / Arbeitnow / Adzuna étranger / boards étrangers).
  - Suppression stricte de **toutes les ESN / sociétés de prestation / cabinets de recrutement** et exclusion des grands groupes traditionnels sur la piste France.
  - Priorité aux **entreprises jeunes & dynamiques (startups / PME ≤ 600p)**, au **Sud de la France (Bordeaux, Toulouse, Montpellier et autour)** et aux **postes bien rémunérés**.
  - Ajout des connecteurs directs **Teamtailor** (Delair, Exotrail, Quantum Surgical, Entech, Wandercraft, Pasqal), **Recruitee** (MaiaSpace) et **Taleez** (Ascendance), ainsi que le logo minimaliste NewLife sur la Web App.
- **2026-12-27 (Refonte UI & File de candidatures agent)** :
  - Refonte complète de la Web App selon `impeccable-distill` : 5 onglets unifiés (`Offres`, `Candidatures`, `Favoris`, `Stats & IA`, `Veille`), cartes d'offres allégées à une seule action principale, fiche éditoriale aérée, suppression du code/CSS mort.
  - Préparation des **candidatures déléguées à l'agent** : bouton en 1 clic `Postuler (Agent)` sur chaque offre, espace dédié `Sélection à faire postuler par l'agent` avec consigne privée par offre, bouton `Copier le brief pour l'agent` et API authentifiée `GET /api/agent-queue`.
