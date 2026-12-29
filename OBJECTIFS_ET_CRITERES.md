# NewLife Watch — Objectifs & Critères de Recherche (Document Vivant)

> **Rôle de ce document** : Référence unique des objectifs, préférences géographiques, types d'entreprises, domaines techniques, exclusions et sources du projet **NewLife Watch**.  
> **Règle de maintenance** : Ce fichier est mis à jour automatiquement à chaque évolution des critères (avec horodatage dans le journal en bas de page). Il ne contient **aucune donnée personnelle (zéro PII)** car le dépôt est public.

---

## 1. Objectif du projet

Trouver un **poste d'ingénieur junior / jeune diplômé (0–2 ans d'expérience)** réellement compatible, techniquement stimulant et bien rémunéré, via une veille quotidienne automatisée (08h30 heure de Paris) avec :
- **Analyse honnête sur description complète** (score technique + probabilité réaliste `chance_pct` vérifiée par IA Gemini, sans réécriture de CV).
- **Web App dédiée** (`https://newlife-watch-1071805340335.us-east1.run.app`) épurée et orientée lecture : navigation unifiée en 5 onglets, tri/recherche/filtre salaire, notation (👍 / 👎 + motifs), et **file de candidatures déléguées** (*sélection en 1 clic « Candidater », validation CV/lettre directement dans l'app, mode Urgent, et suivi complet*).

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

## 6. Processus de candidature déléguée (`newlife-apply`)

La veille (`newlife-watch`) reste **100 % lucide et honnête** pour évaluer la compatibilité réelle des offres. En revanche, la phase de candidature est séparée et gérée via un **skill personnel privé (`newlife-apply`)** avec stockage privé dans les fichiers du projet Antigravity (**zéro PII / zéro CV dans ce dépôt public**).

- **Curseur d'adaptation (« 90 % honnête / 10 % valorisation ATS »)** :
  - **Invariants stricts** : identité, diplômes/écoles, employeurs réels et dates inchangés ; **zéro norme non pratiquée** (ex. ne pas citer DO-160/DO-254/MIL-STD si non pratiquées) et **zéro outil ou brique hardware non maîtrisée** afin de pouvoir tout justifier sereinement en entretien technique.
  - **Adaptation ciblée (~10 %)** : ajustement du titre, du résumé, de l'ordre des compétences et mise en relief des vraies réalisations avec le vocabulaire ATS maîtrisé de la fiche de poste, accompagné d'un **mémo privé « 10 % & écarts à préparer »** pour l'entretien.
  - **Expérience très récente en période d'essai** : masquée par défaut sur les candidatures startups/deeptech/R&D/V.I.E (évite un signal d'instabilité) et activable en option uniquement sur les offres Énergie / Réseaux / ZNI où elle apporte un avantage concret.
- **Livrables générés par offre** :
  - **CV PDF 1 page A4 strictement ATS-friendly** (généré en FR ou EN selon la langue de l'offre ; photo incluse en français, retirée automatiquement en anglais / V.I.E / international).
  - **Lettre de motivation courte** (250–350 mots, 3–4 paragraphes, style direct sans clichés IA, exportée en PDF assorti + texte copiable).
  - **Archivage systématique** : chaque CV/lettre modifié est nommé explicitement par entreprise/poste et enregistré dans les fichiers privés du projet avec un tableau de suivi reliant chaque offre à son CV exact.
- **Workflow par session 100 % à la demande (sans déclencheur fixe à 18h00)** :
  - **Canal unique** : tout passe directement par la **Web App NewLife** (`https://newlife-jobs.cloud.run`).
  - **Étape 1 (Sélection & Préparation)** : l'utilisateur sélectionne les offres de sa session dans le catalogue, ouvre l'onglet **Agent**, puis clique sur **« Préparer CV & lettres (N) »** (copie un court ordre à coller dans Antigravity). Antigravity génère les CV PDF 1 page A4, lettres de motivation et mémos d'entretien, puis les renvoie dans la Web App au statut `À vérifier` (`review`).
  - **Étape 2 (Vérification & Envoi)** : l'utilisateur relit et valide chaque dossier dans la Web App (`Prêt à postuler` / `approved`), puis clique sur **« Postuler à ces N offres »** (copie l'ordre d'envoi à coller dans Antigravity). Antigravity soumet sur les ATS ouverts sans login/CAPTCHA (Ashby, Lever, Greenhouse, Teamtailor, Recruitee, Taleez, Workable, SmartRecruiters) ; sur les portails protégés par compte/login ou CAPTCHA (WTTJ, Business France V.I.E, France Travail), il bascule l'offre en `Dépôt manuel requis` (`manual_submit`) avec CV et lettre prêts.

---

## 7. Journal des mises à jour

- **2026-12-27** — Création du document de référence :
  - Recentré strictement sur **France métropolitaine + DOM-TOM/Corse + V.I.E à l'étranger** (désactivation UE hors V.I.E / Arbeitnow / Adzuna étranger / boards étrangers).
  - Suppression stricte de **toutes les ESN / sociétés de prestation / cabinets de recrutement** et exclusion des grands groupes traditionnels sur la piste France.
  - Priorité aux **entreprises jeunes & dynamiques (startups / PME ≤ 600p)**, au **Sud de la France (Bordeaux, Toulouse, Montpellier et autour)** et aux **postes bien rémunérés**.
  - Ajout des connecteurs directs **Teamtailor** (Delair, Exotrail, Quantum Surgical, Entech, Wandercraft, Pasqal), **Recruitee** (MaiaSpace) et **Taleez** (Ascendance), ainsi que le logo minimaliste NewLife sur la Web App.
- **2026-12-27 (Refonte UI & File de candidatures agent)** :
  - Refonte complète de la Web App selon `impeccable-distill` : 5 onglets unifiés (`Offres`, `Candidatures`, `Favoris`, `Stats & IA`, `Veille`), cartes d'offres allégées à une seule action principale, fiche éditoriale aérée, suppression du code/CSS mort.
  - Préparation des **candidatures déléguées à l'agent** : bouton en 1 clic `Postuler (Agent)` sur chaque offre, espace dédié `Sélection à faire postuler par l'agent` avec consigne privée par offre, bouton `Copier le brief pour l'agent` et API authentifiée `GET /api/agent-queue`.
- **2026-12-28 (Workflow de candidature `newlife-apply`, 100 % Web App & cadence 18h00 Neon)** :
  - Formalisation du flux de candidature déléguée (séparé de la veille) : génération CV PDF 1 page ATS (FR avec photo / EN sans photo), lettre courte anti-clichés IA, validation en 2 temps dans la Web App avant soumission navigateur sur ATS ouverts, et archivage privé dans les fichiers du projet Antigravity (zéro PII sur GitHub).
  - **Architecture 100 % Web App** : la Web App Cloud Run est l'interface unique de veille, de notation et de validation des candidatures.
  - **Planification quotidienne à 18h00 (`Europe/Paris`)** + **mode Urgent (≤ 15 min, 8h–22h)** via Antigravity (`model_tier: "pro"` / Gemini Neon).
  - **Resserrage du curseur à 90 % honnête / 10 % valorisation ATS** : aucune norme non pratiquée ni outil inventé afin que chaque ligne du CV soit 100 % défendable en entretien technique.
- **2026-12-29 (Nettoyage complet du code hérité)** :
  - Suppression définitive de tous les anciens scripts de notification, de l'ancienne page statique dans `docs/` et des workflows/options associés : seul subsiste le pipeline Web App (`watch.py`, `sources/classifier.py`, `webapp/`).
- **2026-12-29 (Refonte mobile iPhone, `impeccable-distill` par défaut & sessions 100 % à la demande)** :
  - Refonte complète du rendu iPhone (page Agent, Offres, Fiche offre) selon `impeccable-distill` + `impeccable` (zéro cartes imbriquées, aperçu CV A4 mis à l'échelle, champs 16 px anti-zoom iOS, cibles tactiles 40–44 px, safe areas).
  - Activation de `impeccable-distill` par défaut pour toutes les évolutions UI dans `AGENTS.md`.
  - **Suppression du créneau quotidien de 18h00 et du mode Urgent** : passage au mode **sessions 100 % à la demande** (`Sélection` → **Préparer CV & lettres** → `Vérification` → **Postuler**) via ordre copié en 1 clic vers Antigravity.
  - Attribution du domaine personnalisé `https://newlife-jobs.cloud.run`.


