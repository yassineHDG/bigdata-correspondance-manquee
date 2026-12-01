# Cahier des charges — J’ai raté ma correspondance

Extraction textuelle des 22 pages du [PDF de référence](CAHIER_DES_CHARGES.pdf).

## Page 1

````text
P R O J E T   P R O C E S S U S   D E C I S I O N N E L   B I G   D ATA  -   T R I N O M E   -  A  D O N N E R  A  C O D E X   /   C L A U D E
C O D E
J'ai rate ma correspondance
Predire le risque, alerter a temps,
recommander le rebooking

Cahier des charges complet pour construire une plateforme decisionnelle de bout en bout :
ingestion, lakehouse Delta Lake, Spark SQL, modele Spark MLlib, orchestration Airflow, suivi
MLflow, dashboards Superset et Grafana, et application web de demonstration.


  Architecture Lambda        Kafka + Spark        Delta Lake Bronze / Silver / Gold      Spark MLlib - GBT        Airflow + MLflow

  Superset + Grafana        Equipe de 3       GitHub obligatoire



 Element                                     Decision arretee dans ce document - ne pas la changer sans accord de l'equipe

 Probleme                                    Un passager en correspondance courte rate son second vol quand le premier arrive en
                                             retard. Le systeme predit ce risque assez tot pour qu'une equipe operations puisse
                                             agir.

 Sortie du systeme                           Un score de risque par correspondance, une alerte temps reel, et une
                                             recommandation de rebooking affichee a un operateur. Le systeme ne rebooke
                                             jamais tout seul.

 Donnees                                     Historique public des vols US DOT / BTS + meteo METAR. Perimetre reduit des le
                                             depart (voir section 4). Flux temps reel = rejeu de l'historique dans Kafka.

 Equipe                                      3 personnes. Personnes A et B : carte graphique NVIDIA. Personne C : sans carte
                                             graphique. 2 personnes sur Codex (ChatGPT Work), 1 personne sur Claude Code.

 Niveau vise                                 Intermediaire - avance. Le sujet doit etre presentable sur un CV : vrai volume, vrai
                                             probleme de fuite de donnees, vraie architecture Lambda.
````

## Page 2

````text
Mode d'emploi pour l'agent IA (Codex ou Claude Code) - a lire en premier

   Tu es l'assistant de developpement, pas le chef de projet. Ce document est ta seule source de verite. Lis-le
   entierement avant d'ecrire du code. Travaille phase par phase (section 11), dans l'ordre. Ne commence jamais le
   modele ML avant que le label de correspondance et le jeu de donnees Silver soient valides par l'equipe. A chaque
   etape : propose un petit changement, ecris ou mets a jour les tests, execute-les, montre le resultat, puis attends la
   validation humaine avant de passer a l'etape suivante. N'invente jamais de donnees, de colonnes, de metriques ou
   de resultats. Si une information manque, dis-le et pose la question au lieu de la fabriquer.



   Regle d'or du projet : un modele qui affiche 97 % d'accuracy en predisant « jamais ratee » ne sert a rien, et un
   modele parfait parce qu'il a vu le futur est une fraude methodologique. La section 5 liste les 9 complications
   connues du sujet et, pour chacune, la regle a appliquer et le test qui prouve qu'elle est respectee. Ces regles
   priment sur toute suggestion contraire de l'agent.


Document a joindre tel quel au depot Git, a la racine :       CAHIER_DES_CHARGES.md            (version Markdown) en plus de ce PDF. Les
sections 8, 9 et 10 contiennent les regles GitHub, les regles d'usage des agents IA et les skills frontend obligatoires.


Cahier des charges - Correspondance manquee                                                                            Big Data decisionnel - EMSI
````

## Page 3

````text
1. Probleme metier et perimetre tranche

1.1 Le probleme, tel que les passagers le vivent
Les correspondances courtes (45 a 60 minutes) ratent en cascade : le premier vol prend du retard, le passager arrive
apres la fermeture de l'embarquement du second, puis il fait la queue au comptoir pendant que les dernieres places des
vols suivants partent. Sur les billets separes, la compagnie ne doit rien au passager. Le cout est reel : nuit d'hotel,
nouveau billet, journee perdue.

L'utilisateur du systeme n'est donc pas le passager. C'est une equipe operations (compagnie ou aeroport) qui veut
voir, en temps reel, quelles correspondances sont en danger dans les prochaines heures, avec un niveau de risque
fiable, pour contacter le passager ou preparer une alternative avant l'atterrissage du premier vol.

1.2 Questions auxquelles le systeme doit repondre
 1. Pour une correspondance donnee, quelle est la probabilite qu'elle soit ratee, calculee uniquement avec l'information
    disponible au moment de la decision ?
 2. Quels aeroports, quelles routes et quelles tranches horaires concentrent le risque ?
 3. Quand le risque depasse un seuil, quel vol alternatif plus tard dans la journee, sur la meme route, peut etre
    recommande a l'operateur ?

1.3 Perimetre - ce qui est dedans, ce qui est dehors

 Dans le perimetre (a construire)                                           Hors perimetre (a assumer dans le rapport)

 Prediction du risque de correspondance ratee (classification               Rebooking automatique et transactionnel
 binaire Spark MLlib)

 Reconstruction des correspondances a partir des vols (section              Disponibilite reelle des sieges : inconnue, jamais inventee
 5, complication 1)

 Alertes temps reel et dashboards metier                                    Donnees passagers reelles : aucune. Passagers synthetises
                                                                            pour la demo uniquement

 Recommandation d'alternatives : liste de vols posterieurs sur la           Regles commerciales des compagnies (protection,
 meme route, tries par heure, presentee comme suggestion a                  indemnisation) : mentionnees, pas codees
 l'operateur

 Architecture Lambda complete, medaillon Bronze / Silver /                  Flux temps reel reel d'une compagnie : remplace par un rejeu
 Gold                                                                       Kafka documente (complication 7)

1.4 Indicateurs de decision vises

    Taux de correspondances a risque eleve par aeroport et par jour.
    Precision et rappel du modele au seuil choisi, et cout metier associe (faux positifs = alertes inutiles, faux negatifs =
    passagers abandonnes).
    Delai entre l'emission de l'alerte et l'heure prevue d'arrivee du vol entrant.
    Nombre d'alternatives proposees par correspondance a risque.


Cahier des charges - Correspondance manquee                                                                           Big Data decisionnel - EMSI
````

## Page 4

````text
2. Exigences imposees par le cahier des charges Big Data d'origine


Ce projet repond au cahier des charges « Processus Decisionnel BigData ». Chaque volet ci-dessous est obligatoire et
doit etre demontrable pendant la soutenance.

 Volet impose                         Choix pour ce projet                                     Preuve attendue

 Ingestion en flux                    Kafka : un producteur rejoue les vols                    Topic Kafka visible, messages consommes en
                                      historiques comme un flux d'evenements                   direct pendant la demo
                                      horodates. Kafka Connect autorise en
                                      complement.

 Lakehouse et qualite                 Delta Lake en 3 couches (Bronze, Silver,                 Tables Delta interrogeables, rapport de qualite
                                      Gold). Controles Great Expectations a l'entree           genere
                                      de Silver.

 Analytics                            Cube analytique en Spark SQL sur Gold :                  Requetes SQL versionnees dans le depot
                                      retards et risques par aeroport, route,
                                      compagnie, heure.

 Machine Learning                     Au moins un modele Spark MLlib (GBT                      Pipeline ML versionne, metriques honnetes
                                      Classifier) avec feature engineering metier              (section 6)
                                      documente.

 MLOps                                DAG Airflow orchestrant toute la chaine ; suivi          DAG visible dans Airflow, runs compares dans
                                      des experiences et des modeles dans MLflow.              MLflow

 Restitution                          Dashboard metier Superset + monitoring                   3 ecrans montres en demo live
                                      temps reel Grafana + application web de
                                      demonstration (section 10).

 Gouvernance                          Catalogue de metadonnees simple                          Dictionnaire de donnees + chapitre RGPD du
                                      (dictionnaire de donnees dans le depot),                 rapport
                                      securite, conformite RGPD (section 12).

Criteres de validation du sujet a respecter
    Donnees reelles ou realistes, d'un volume qui justifie un traitement distribue : oui, historique US DOT a l'echelle de
    millions de vols, perimetre reduit de facon justifiee (section 4).
    Une dimension batch et une dimension temps reel : oui, c'est la definition meme de l'architecture Lambda choisie.
    Un cas ML exploitable avec Spark MLlib : oui, classification binaire desequilibree.
    Faisabilite en local avec Docker Compose : oui, a condition de respecter les limites de la section 4 et la repartition
    materielle de la section 7.
    Sujet distinct des autres groupes, valide avant developpement : la fiche de proposition d'une page est la phase 0
    (section 11).


   Instruction a l'agent : cree des le depart un fichier             docs/conformite-cdc.md             qui mappe chaque exigence ci-
   dessus vers le fichier, le service ou l'ecran qui la realise. Mets-le a jour a chaque phase. C'est ce fichier que
   l'equipe utilisera pour preparer la soutenance.



Cahier des charges - Correspondance manquee                                                                             Big Data decisionnel - EMSI
````

## Page 5

````text
3. Architecture Lambda - choix, schema et reconciliation

3.1 Pourquoi Lambda, et pas Kappa
L'historique est massif et deja clos (des annees de vols US DOT) : il faut un chemin batch pour l'explorer, calculer les
agregats de reference et entrainer le modele. En parallele, l'alerte n'a de valeur que si elle arrive pendant que le vol
entrant est encore en l'air : il faut un chemin temps reel a faible latence. Deux besoins, deux vitesses, donc Lambda.
Kappa obligerait a tout rejouer en flux, y compris l'entrainement, sans benefice metier ici.

Le prix de Lambda est connu et assume : la logique metier existe en deux implementations (batch et streaming) et les
deux doivent produire exactement les memes features. C'est la complication 5, traitee comme un risque central, pas
comme un detail.

3.2 Schema de flux (a reproduire dans le rapport)


   SOURCES                          BATCH (chemin historique)
   US DOT / BTS (CSV)  ---------->  Spark batch ----+
   METAR meteo (API / fichiers) -->  Nettoyage       |
                                                      v
                                            DELTA LAKE - MEDAILLON
                                            Bronze : brut, horodate
                                            Silver : nettoye, type,
                                                     controles Great Expectations
                                            Gold   : cube analytique,
                                                     features ML, indicateurs
                                                      ^
   STREAMING (chemin temps reel)                      |
   Producteur Kafka (rejeu) --> Topic vols            |
     --> Spark Structured Streaming ------------------+
     --> Scoring MLlib en flux --> Topic alertes

   ORCHESTRATION : Airflow (DAG batch + controles + entrainement)
   SUIVI ML      : MLflow (experiences, parametres, metriques, modele)
   RESTITUTION   : Spark SQL / Superset (metier) - Grafana (temps reel)
                   Application web React (demo operateur, section 10)
                   API legere de lecture sur Gold (FastAPI ou equivalent)


3.3 Les trois couches du medaillon - contrat de donnees

 Couche              Contenu                                                     Regles

 Bronze              Vols bruts tels que recus (fichiers et messages             Ajouter  ingested_at      et source    a chaque ligne.
                     Kafka), meteo brute. Aucune perte.                          Jamais de modification apres ecriture.

 Silver              Vols nettoyes, dedoupliques, types (horaires en UTC         Controles Great Expectations obligatoires a l'entree.
                     + heure locale conservee), jointure meteo,                  Toute ligne rejetee est comptee et journalisee, jamais
                     correspondances reconstruites avec leur label.              supprimee en silence.

 Gold                Tables metier : agregats par aeroport / route / heure,      Batch et streaming ecrivent dans les memes tables
                     table de features ML, table des scores et des alertes.      Gold avec le meme schema. C'est le point de
                                                                                 reconciliation Lambda.

3.4 Regle de reconciliation (non negociable)

Les features partagees (retard moyen par route, taux de retard par aeroport et par heure, congestion) sont definies une
seule fois, dans un module commun importe par le code batch et par le code streaming :                    src/common/features.py         .
Aucune formule de feature ne doit exister en deux copies. Un test automatise compare, sur un echantillon fige, les
features produites par les deux chemins : ecart zero attendu.


Cahier des charges - Correspondance manquee                                                                    Big Data decisionnel - EMSI
````

## Page 6

````text
4. Donnees, sources et perimetre de depart


 Source                           Nature et acces                                       Usage

 Vols US DOT / BTS                Historique public des vols interieurs                 Source principale batch + source du rejeu Kafka.
                                  americains : compagnie, aeroports, horaires           Environ 7 millions de vols par annee complete avant
                                  prevus et reels, retards, annulations.                reduction de perimetre.
                                  Telechargement par fichiers mensuels.

 Meteo METAR                      Observations meteo horaires par aeroport              Jointure par aeroport et par heure avec les vols.
                                  (vent, visibilite, precipitations, orages).           Feature meteo au moment prevu du depart et de
                                  Archives publiques ou API ouverte.                    l'arrivee.

 Referentiel aeroports            Liste des aeroports, fuseaux horaires,                Conversion UTC / heure locale, temps minimum de
                                  coordonnees.                                          correspondance (MCT) par aeroport.

 Passagers de demo                Donnees entierement synthetisees par un               Uniquement pour afficher des correspondances
                                  script du depot                                       nommees pendant la demo. Pseudonymisees,
                                  ( scripts/generate_passengers.py               ).     jamais reelles, signalees comme fictives a l'ecran et
                                                                                        dans le rapport.

4.1 Reduction de perimetre obligatoire des le depart

   Ne jamais tenter de charger l'historique complet sur un laptop. Perimetre de depart impose : une seule annee, 3 a
   5 compagnies, 10 a 15 aeroports majeurs de correspondance (hubs). Le perimetre exact est choisi en phase
   1, ecrit dans    config/perimeter.yaml           , versionne dans Git, et justifie dans le rapport (volume avant / apres, temps
   de traitement mesures). Elargir le perimetre est autorise seulement apres une chaine complete qui tourne de bout
   en bout sur le petit perimetre.

4.2 Contraintes machine

    Tout tourne en local avec Docker Compose : Kafka, Spark, Delta Lake, Airflow, MLflow, Superset, Grafana, base de
    l'API et frontend. Un seul       docker-compose.yml          a la racine, avec des profils pour ne demarrer que les services
    utiles a la tache en cours.
    Configurer explicitement la memoire Spark (driver et executors) pour des laptops : pas de valeurs par defaut
    pensees pour un cluster.
    Les gros fichiers de donnees ne vont jamais dans Git (section 8) : ils vivent dans                    data/    (ignore par Git) et sont
    reconstruits par les scripts de telechargement et de generation.
    La carte graphique NVIDIA ne sert pas a Spark MLlib, qui calcule sur CPU. Son role reel est precise en section 7 :
    ne jamais promettre une acceleration GPU du pipeline Spark.


Cahier des charges - Correspondance manquee                                                                           Big Data decisionnel - EMSI
````

## Page 7

````text
5. Les 9 complications du sujet - et ce que l'agent doit faire pour chacune


Chaque complication suit le meme format : le piege, la regle a appliquer, et le test qui prouve qu'elle est respectee.
L'agent ne peut pas declarer une phase terminee si le test correspondant n'existe pas et ne passe pas.


    1     Le label « correspondance ratee » n'existe pas dans les donnees

  Les donnees US DOT decrivent des vols un par un, jamais des itineraires de passagers. Il n'y a aucune colonne «
  correspondance ratee ». Sans label, pas de ML : tout le projet repose sur cette reconstruction.

  Regle : reconstruire les correspondances dans Silver. Une correspondance = un vol entrant et un vol sortant du
  meme aeroport, le meme jour, avec une escale prevue comprise entre le temps minimum de correspondance
  (MCT) de l'aeroport et un maximum de 4 heures. Le label vaut 1 si l'arrivee reelle du vol entrant laisse moins que le
  MCT avant le depart reel du vol sortant (ou si le vol sortant est annule / parti avant l'arrivee effective), 0 sinon. La
  definition exacte, avec ses cas limites (vol entrant annule, changement de jour, fuseaux), est ecrite dans
   docs/definition-correspondance.md                 avant tout code ML, et relue par les 3 membres.

  Test : un jeu de vols jouets ecrit a la main (10 cas couvrant chaque cas limite) produit exactement les labels
  attendus.



    2     La fuite de donnees - le piege numero 1 du projet

  Si le modele recoit le retard reel d'arrivee du vol entrant, il « predit » parfaitement, parce qu'en production, au
  moment de decider, ce retard n'est pas encore connu. Le modele devient inutilisable et les metriques mensongeres.

  Regle : chaque feature porte un horodatage de disponibilite. Au moment de prediction choisi (par defaut : au
  decollage prevu du vol entrant, parametre dans la config), seules les informations deja connues a cet instant sont
  autorisees : horaires prevus, retard deja constate au depart, historique de la route et de l'aeroport, meteo prevue ou
  observee avant l'instant de decision, etat de la rotation de l'avion avant ce vol. La liste blanche et la liste noire des
  colonnes sont ecrites dans         docs/features-autorisees.md             . Sont notamment interdits : retard reel a l'arrivee,
  heure reelle d'arrivee, retard du vol sortant, toute colonne derivee de l'issue de la correspondance.

  Test : un test automatise verifie que le pipeline de features ne lit aucune colonne de la liste noire. Toute nouvelle
  feature ajoutee sans mise a jour du document est refusee en revue de code.



    3     Le desequilibre extreme des classes

  La plupart des vols arrivent a l'heure. Les correspondances ratees sont rares (quelques pourcents). Un modele
  trivial qui predit toujours « reussie » affiche une accuracy flatteuse et ne detecte rien.

  Regle : l'accuracy est interdite comme metrique principale. Metriques imposees : PR-AUC (aire sous la courbe
  precision-rappel), precision et rappel au seuil choisi, matrice de confusion, et rappel a precision fixee. Gerer le
  desequilibre par ponderation des classes dans le GBT (parametre de poids) avant tout reechantillonnage. Le seuil
  de decision est choisi sur l'ensemble de validation en explicitant le compromis metier, puis fige avant le test final.

  Test : le rapport MLflow contient PR-AUC, precision, rappel et matrice de confusion. Un modele « toujours negatif »
  est evalue comme baseline et affiche dans le rapport pour montrer l'ecart.




Cahier des charges - Correspondance manquee                                                                          Big Data decisionnel - EMSI
````

## Page 8

````text
  4    Les retards se propagent en cascade - jointures et fuseaux horaires

Un retard a presque toujours une cause en amont : l'avion precedent arrive tard, l'aeroport est congestionne, la
meteo se degrade. Ignorer la cascade, c'est perdre le signal le plus predictif. Mais chaque jointure est un piege :
heures locales contre UTC, changements d'heure d'ete, meteo horaire a aligner sur le bon aeroport et la bonne
heure.

Regle : reconstruire la rotation des avions par numero de queue (               tail number      ) : pour chaque vol, le retard
d'arrivee du vol precedent du meme avion est une feature autorisee (connue avant le depart). Joindre la meteo
METAR par aeroport et par heure, en UTC uniquement. Toutes les conversions de fuseaux passent par le
referentiel aeroports, jamais par des decalages codes en dur. Toute heure stockee en Silver existe en double : UTC
(reference) et heure locale (affichage).

Test : controles Great Expectations sur les jointures (taux de vols sans meteo associee affiche et explique) + un
test unitaire sur un vol traversant un changement d'heure d'ete.



  5    Lambda = la meme logique ecrite deux fois

Le chemin batch et le chemin streaming calculent les memes features et les memes agregats. S'ils divergent, le
modele entraine en batch se comporte differemment en production, sans aucun message d'erreur.

Regle : voir section 3.4. Module commun unique              src/common/features.py            et src/common/schemas.py          , importe
par les deux chemins. Interdiction de recopier une formule. Les deux chemins ecrivent dans les memes tables
Gold, avec le meme schema versionne.

Test : test de parite batch / streaming sur un echantillon fige, execute dans le DAG Airflow et avant chaque demo.
Ecart attendu : zero sur les features, ecart explique et documente sur les agregats si un evenement arrive en
retard.



  6    Le volume depasse la machine

Environ 7 millions de vols par an, des dizaines de gigaoctets avec la meteo et les rotations. Sur un laptop en
Docker, tout charger d'un coup sature la RAM et rend chaque iteration interminable.

Regle : perimetre reduit impose (section 4.1), partitionnement Delta par annee / mois / aeroport, lecture en
colonnes (ne jamais charger toutes les colonnes), memoire Spark bornee dans la config, et echantillons de
developpement (      config/dev_sample        ) pour iterer vite. Chaque script affiche le volume lu et le temps d'execution.

Test : la chaine complete tourne sur le perimetre reduit sur les 3 machines de l'equipe, y compris celle sans carte
graphique (section 7). Temps mesures consignes dans le README.
````

## Page 9

````text
    7     Le « temps reel » est un rejeu - et il faut l'assumer

  Il n'existe pas de flux gratuit de statuts de vols en direct. Le temps reel du projet est une simulation : l'historique est
  rejoue dans Kafka comme s'il se deroulait maintenant.

  Regle : le producteur Kafka rejoue les evenements dans l'ordre chronologique, avec leur horodatage d'origine
  conserve dans le message, un facteur d'acceleration configurable, et une option de rejeu a vitesse reelle pour la
  demo. Spark Structured Streaming gere explicitement les evenements en retard avec des watermarks documentes.
  Le mot « simulation par rejeu » apparait honnetement dans le README, le rapport et la soutenance. Ne jamais
  presenter le rejeu comme un flux reel.

  Test : redemarrer le consommateur en cours de rejeu ne perd ni ne duplique les alertes (checkpointing Streaming
  actif et demontre).




Cahier des charges - Correspondance manquee                                                                          Big Data decisionnel - EMSI
````

## Page 10

````text
  8    Le rebooking n'est pas une prediction

Predire le risque ne donne ni les places disponibles, ni le droit du passager a etre reproche. Un systeme qui «
rebooke » tout seul serait faux : les donnees de disponibilite n'existent pas dans les sources.

Regle : le systeme recommande, il n'execute pas. Pour une correspondance a risque eleve, il propose la liste des
vols posterieurs le meme jour sur la meme route (origine vers destination finale), tries par heure de depart, en
affichant clairement « disponibilite non verifiee ». L'ecran operateur distingue visuellement le score (calcule) de la
suggestion (a valider par un humain). Les correspondances sur billets separes sont signalees comme « non
protegees » dans l'interface de demo.

Test : revue d'interface : aucun bouton ne promet une action que le systeme ne fait pas (pas de bouton « Rebooker
» ; le bouton s'appelle « Proposer a l'operateur »).



  9    RGPD : le point faible naturel du sujet

Les donnees US DOT sont deja anonymisees : il n'y a presque aucune donnee personnelle. C'est un confort
technique, mais le volet gouvernance du cahier des charges d'origine doit quand meme etre traite serieusement,
pas laisse vide.

Regle : traiter la gouvernance en trois parties ecrites dans le rapport. (1) Donnees reelles utilisees : publiques et
anonymisees, aucune donnee personnelle, durees de conservation du lakehouse definies. (2) Donnees
synthetisees pour la demo : passagers fictifs generes par script, pseudonymises, jamais melanges aux donnees
reelles, signales comme fictifs. (3) Si le systeme etait reel : quelles donnees personnelles il traiterait (identite, PNR,
contact), avec minimisation, base legale, droits des passagers et acces restreint - en reflexion argumentee, pas en
code. Securite de base : aucun secret dans Git, variables d'environnement, acces aux interfaces proteges par mot
de passe.

Test : le chapitre gouvernance du rapport couvre les 3 parties, et un scan du depot ne trouve aucun secret ni
aucune donnee personnelle reelle.
````

## Page 11

````text
6. Modele ML - specification


 Element                                      Specification imposee

 Algorithme                                   GBT Classifier de Spark MLlib en pipeline (imputation, encodage, VectorAssembler,
                                              modele). Random Forest MLlib autorise comme modele de comparaison dans MLflow.

 Cible                                        Label de correspondance ratee reconstruit en Silver (complication 1). Probabilite calibree
                                              affichee, pas seulement la classe.

 Decoupage                                    Split temporel obligatoire : entrainement sur les mois les plus anciens, validation sur le
                                              mois suivant, test sur les mois les plus recents. Split aleatoire interdit (il fuit le futur dans
                                              l'entrainement).

 Features                                     Uniquement la liste blanche de        docs/features-autorisees.md                 (complication 2) :
                                              horaires prevus, marge de correspondance (escale prevue moins MCT), retard au depart
                                              deja constate, retard du vol precedent du meme avion, historiques par route / aeroport /
                                              heure, meteo, jour de semaine, compagnie, distances.

 Metriques                                    PR-AUC, precision, rappel, F1 au seuil choisi, matrice de confusion. Accuracy affichee
                                              seulement a cote de la baseline « toujours negatif », pour montrer ses limites.

 Suivi                                        Chaque run dans MLflow : parametres, perimetre de donnees, version du code (hash du
                                              commit Git), metriques, seuil. Le modele retenu est enregistre dans le Model Registry de
                                              MLflow.

 Scoring temps reel                           Le meme pipeline, charge depuis MLflow, applique par le job Structured Streaming. Aucune
                                              reimplementation du preprocessing en streaming.



Cahier des charges - Correspondance manquee                                                                                   Big Data decisionnel - EMSI
````

## Page 12

````text
7. Repartition du travail - 3 personnes, 2 machines avec GPU, 1 sans


La repartition suit les trois roles imposes par le cahier des charges d'origine, ajustes au materiel reel de l'equipe.
Principe : les taches qui exigent de longues executions locales repetees vont aux deux machines les plus puissantes ;
la troisieme personne porte des taches decisives mais legeres en calcul, et ne doit jamais etre bloquee par sa machine.

   Verite technique a dire des le depart : Spark et Spark MLlib calculent sur CPU. La carte graphique NVIDIA
   n'accelere pas le pipeline impose. Elle est utile a la Personne B pour des explorations hors pipeline (notebooks
   d'analyse, prototypes rapides, comparaison facultative avec un modele GPU) et elle signale surtout des machines
   globalement plus puissantes (CPU / RAM) pour faire tourner Docker Compose complet et les gros jobs Spark.
   Personne ne doit annoncer en soutenance que « le GPU entraine le modele Spark » : c'est faux.



 Personne                    Role principal                                Responsabilites concretes                     Outil IA et materiel

 A                           Data Engineering                              Docker Compose et infrastructure              Codex (ChatGPT Work)
 Ingestion, lakehouse                                                      locale ; telechargement et rejeu              Machine avec GPU
 et qualite                                                                Kafka (producteur, topics,                    NVIDIA : fait tourner la
                                                                           checkpoints) ; tables Delta Bronze et         stack complete et les
                                                                           Silver ; jointure meteo et                    rejeux longs.
                                                                           conversions de fuseaux ; controles
                                                                           Great Expectations ; reconstruction
                                                                           des correspondances et du label
                                                                           (complication 1, avec B) ; tests de
                                                                           parite batch / streaming cote
                                                                           ingestion.

 B                           Data Science / ML                             Cube Spark SQL sur Gold ; module              Codex (ChatGPT Work)
 Analytics et Machine                                                      commun de features                            Machine avec GPU
 Learning                                                                  ( src/common/      , avec A) ; liste          NVIDIA : iterations ML
                                                                           blanche anti-fuite (complication 2) ;         locales, notebooks
                                                                           entrainement GBT MLlib, split                 d'exploration,
                                                                           temporel, gestion du desequilibre             entrainements repetes.
                                                                           (complications 2 et 3) ; experiences
                                                                           MLflow et choix du seuil ; scoring en
                                                                           streaming (avec A) ; chapitre
                                                                           resultats ML du rapport.

 C                           MLOps, restitution et produit                 DAG Airflow de toute la chaine ;              Claude Code
 Orchestration,                                                            dashboards Superset (metier) et               Machine sans GPU :
 visualisation et                                                          Grafana (temps reel) ; application            taches CPU legeres.
 gouvernance                                                               web React de demonstration et API             Airflow, Superset,
                                                                           de lecture sur Gold (section 10) ;            Grafana et le frontend
                                                                           dictionnaire de donnees et                    tournent en local sans
                                                                           catalogue ; chapitre RGPD et                  calcul lourd ; les gros jobs
                                                                           gouvernance (complication 9) ;                Spark sont lances chez A
                                                                           README, documentation, support                ou B, C consomme leurs
                                                                           de soutenance ; administration du             sorties Gold.
                                                                           depot GitHub (regles de branche,
                                                                           modeles de PR, tableau de bord du
                                                                           projet).
````

## Page 13

````text
Regles de fonctionnement de l'equipe

    Zones de propriete, pas de silos : chaque personne est responsable de sa zone, mais tout le code est relu par
    une autre personne (section 8). A et B co-signent la definition du label ; B et C co-signent les ecrans ; A et C co-
    signent le DAG final.
    La personne C n'attend jamais les machines des autres : elle developpe contre un petit jeu Gold fige
    ( data/sample-gold/        , quelques milliers de lignes versionnees) fourni par A et B des la phase 2. Les dashboards et
    le frontend doivent tourner avec ce seul echantillon.
    Point d'equipe court, 3 fois par semaine : chacun dit ce qui est merge, ce qui est bloque, et la prochaine PR. Les
    blocages materiels (RAM, temps de job) sont traites comme des problemes de perimetre, pas d'endurance : on
    reduit le perimetre avant d'allonger les nuits.
    Fiche de contribution individuelle : elle se remplit au fil de l'eau a partir de l'historique Git (commits, PR, revues),
    pas de memoire la derniere semaine. C la tient a jour dans                docs/contributions.md          .



Cahier des charges - Correspondance manquee                                                                          Big Data decisionnel - EMSI
````

## Page 14

````text
8. Workflow GitHub - apprendre la collaboration sur ce projet


GitHub n'est pas un simple hebergement du code : c'est un livrable d'apprentissage du projet. L'historique doit montrer
une vraie collaboration : branches, commits propres, Pull Requests relues et discussions. Un depot avec 3 commits «
final » la veille de la soutenance est un echec de ce volet, meme si le code marche.

8.1 Organisation du depot

    Un seul depot GitHub prive pour le trinome, les 3 membres collaborateurs. Nom suggere :                   flight-missed-
    connection-bigdata       .
    Branche    main   protegee : aucun push direct, fusion uniquement par Pull Request avec au moins 1 approbation
    d'un autre membre, et conversations resolues avant fusion.
    Pas de branche      develop    permanente : le projet suit un GitHub Flow simple - des branches de fonctionnalite
    courtes (2 a 3 jours maximum) qui partent de         main    et y reviennent par PR. Une branche qui vit une semaine est un
    signal d'alerte a discuter en point d'equipe.
    Fusion en Squash and merge : l'historique de           main   reste lisible, un commit propre par fonctionnalite.

8.2 Nommage des branches


  feat/kafka-replay-producer        feat/ml-gbt-training
  feat/delta-silver-flights         feat/airflow-main-dag
  fix/timezone-dst-conversion       fix/gold-parity-test
  docs/definition-correspondance    docs/rapport-gouvernance
  chore/docker-compose-profiles     refactor/common-features


Format :   type/description-courte-en-minuscules              . Une branche = un sujet. On ne melange jamais une
fonctionnalite, un correctif et de la documentation dans la meme branche.

8.3 Commits - Conventional Commits


  feat(kafka): add replay producer with speed factor
  feat(silver): rebuild connections and missed label
  fix(features): exclude arrival delay from feature set
  test(label): cover cancelled inbound flight case
  docs(rgpd): write governance chapter outline
  chore(compose): bound spark driver memory to 2g


    Message en anglais, a l'imperatif, qui dit quoi et, dans le corps du commit si besoin, pourquoi. Interdits : « update
    », « fix », « final », « code ».
    Petits commits frequents : un commit = un pas verifiable. Committer des qu'un test passe, pas a la fin de la journee.
    Jamais de donnees, de fichiers Delta, de modeles entraines ni de secrets dans Git. Le                .gitignore      (cree en phase
    0) exclut  data/   , *.parquet    , mlruns/   , .env  , les checkpoints et les artefacts Docker. Les secrets vivent dans un
    .env    local, documente par un      .env.example      sans valeurs.


Cahier des charges - Correspondance manquee                                                                   Big Data decisionnel - EMSI
````

## Page 15

````text
8.4 Pull Requests - le coeur de l'apprentissage

    Chaque PR utilise le modele du depot (         .github/pull_request_template.md              , cree en phase 0) : ce que ca
    change, pourquoi, comment ca a ete teste, captures d'ecran pour tout changement d'interface, et la complication
    concernee (section 5) quand il y en a une.
    Petites PR : visees a moins de 400 lignes modifiees. Une PR geante ne sera pas vraiment relue, donc pas vraiment
    validee.
    Revue croisee imposee : A relit B, B relit C, C relit A, en rotation. Le relecteur execute la branche ou lit au minimum
    les tests, pose des questions dans les commentaires de PR, et approuve explicitement. « LGTM » sans lecture ne
    compte pas comme une revue.
    L'auteur repond a chaque commentaire, pousse les correctifs sur la meme branche, puis demande une nouvelle
    revue. On ne fusionne jamais sa propre PR sans approbation.
    Les desaccords se tranchent dans la PR, par ecrit : c'est cette trace que le jury peut lire.

8.5 Issues et tableau de bord
    Chaque tache des phases (section 11) devient une Issue GitHub avec un responsable, une etiquette (                        ingestion    ,
     ml , mlops   , frontend    , docs  , bug  ) et la phase en jalon (Milestone).
    Un tableau GitHub Projects en 3 colonnes : A faire / En cours / Termine. Une carte par issue, deplacee par son
    responsable. Le tableau doit refleter la realite au moment de la soutenance.
    Un bug decouvert pendant une revue ou une demo devient une issue avant d'etre corrige : jamais de correctif
    invisible.

8.6 Le cycle de travail quotidien, pas a pas


  1. git switch main ; git pull                 # partir d'un main a jour
  2. git switch -c feat/mon-sujet                # une branche par sujet
  3. coder par petits pas, tester a chaque pas
  4. git add -p ; git commit -m "feat(scope): ..."   # commits propres
  5. git push -u origin feat/mon-sujet
  6. ouvrir la PR avec le modele, lier l'issue ("Closes #12")
  7. revue par un autre membre, correctifs, approbation
  8. Squash and merge, supprimer la branche
  9. git switch main ; git pull                  # et recommencer


8.7 Conflits et hygiene
    Conflit de fusion : il se resout par l'auteur de la branche, en discutant avec l'auteur du code en conflit - jamais en
    ecrasant le travail de l'autre sans lui parler. Les fichiers a haut risque de conflit (        src/common/     ,  docker-
    compose.yml     ) sont annonces en point d'equipe avant modification.
    Synchroniser sa branche avec         main    au moins une fois par jour (     git merge main       ou rebase pour les plus a l'aise)
    pour garder les conflits petits.
    Tags de jalons :    v0.1-poc    , v0.5-chaine-complete         , v1.0-soutenance        poses sur    main   a la fin des phases
    correspondantes. Releases GitHub pour la version de soutenance.
    Le README est la page d'accueil du projet : probleme, architecture (schema), installation en une commande,
    lancement de la demo, perimetre de donnees, avertissement honnete sur le rejeu (complication 7) et repartition des
    roles.


Cahier des charges - Correspondance manquee                                                                      Big Data decisionnel - EMSI
````

## Page 16

````text
9. Travailler avec Codex et Claude Code dans le meme depot


Deux membres utilisent Codex (ChatGPT Work), le troisieme utilise Claude Code. Les deux agents travaillent sur le
meme depot et doivent suivre exactement les memes regles, sinon le projet diverge en deux styles et deux logiques.

 Regle commune                          Application concrete

 Fichiers d'instructions partages        AGENTS.md      a la racine contient les regles du projet pour Codex : lire ce cahier des charges,
                                        phases, interdictions (sections 5 et 6), conventions Git et skills frontend.      CLAUDE.md      contient
                                        le meme contenu pour Claude Code : il renvoie explicitement a           AGENTS.md      et a ce cahier des
                                        charges comme source unique, pour eviter deux verites. Toute regle nouvelle est ajoutee aux
                                        deux fichiers dans la meme PR.

 Petites taches bornees                 On demande a l'agent une tache d'une PR maximum : « implemente le producteur de rejeu
                                        avec facteur de vitesse et ses tests », jamais « construis tout le projet ». L'agent propose un
                                        plan, l'humain valide, l'agent code, l'humain relit le diff en entier avant de committer.

 L'humain reste l'auteur                Chaque membre doit pouvoir expliquer en soutenance chaque ligne mergee sous son nom. Si
                                        l'agent produit un code que le membre ne comprend pas, le code n'est pas merge : on
                                        demande a l'agent de l'expliquer ou de le simplifier.

 Jamais de secret via l'agent           Aucun mot de passe, aucune cle, aucun          .env   reel n'est colle dans une conversation avec un
                                        agent ni commite. Les agents travaillent avec       .env.example      .

 Verification systematique              L'agent execute les tests et montre la sortie reelle. Un resultat annonce sans execution (« ca
                                        devrait marcher ») n'est pas accepte. Les metriques ML citees viennent d'un run MLflow,
                                        jamais d'un texte genere.

 Git reste manuel et conscient          Les agents peuvent proposer des messages de commit au format de la section 8, mais la
                                        creation de branche, l'ouverture de PR et la fusion sont faites (ou au minimum validees une a
                                        une) par l'humain. Objectif : apprendre Git, pas le deleguer.

Prompt de demarrage a donner a chaque agent, au debut du projet


  Lis CAHIER_DES_CHARGES.pdf et AGENTS.md en entier avant de coder.
  Resume-moi en 10 lignes : le probleme, l'architecture Lambda,
  la definition du label, et les 3 complications qui concernent
  ma zone (voir repartition section 7). Attends ma validation.
  Ensuite, propose le plan de la phase en cours uniquement,
  en petites taches correspondant chacune a une future PR.
  Regles permanentes : split temporel, aucune feature de la liste
  noire, metriques PR-AUC / precision / rappel (jamais l'accuracy
  seule), module commun batch / streaming, aucun secret dans Git.



   Repartition des agents : Personne A - Codex, Personne B - Codex, Personne C - Claude Code. Si un agent n'est
   pas disponible un jour donne, le membre travaille sans lui plutot que de changer d'agent en cours de zone : la
   coherence du code prime.



Cahier des charges - Correspondance manquee                                                                           Big Data decisionnel - EMSI
````

## Page 17

````text
10. Frontend - application operateur et skills Codex obligatoires

10.1 Ce que le frontend doit montrer
En plus de Superset (analyse metier) et Grafana (monitoring temps reel), le projet livre une application web operateur
: l'ecran qu'une equipe operations regarderait pendant une journee de trafic. Elle lit les donnees Gold via une petite API
de lecture (FastAPI ou equivalent) - elle n'ecrit jamais dans le lakehouse.

    Vue « Correspondances en danger » : liste en temps reel des correspondances scorees, triee par risque
    decroissant : vol entrant, vol sortant, aeroport, marge restante estimee, score affiche en pourcentage, niveau (eleve
    / moyen / faible) jamais code par la seule couleur.
    Vue detail d'une correspondance : horaires prevus et connus a l'instant de decision, facteurs principaux du score
    (marge, retard du vol precedent, meteo, historique de la route), et suggestions d'alternatives (complication 8 : vols
    posterieurs meme route, mention « disponibilite non verifiee »).
    Vue aeroport : carte ou liste des hubs du perimetre, taux de risque du jour, retards moyens, alertes en cours.
    Transparence : bandeau permanent « Demonstration - flux rejoue a partir de donnees historiques, passagers fictifs
    » (complications 7 et 9).

Stack imposee pour le frontend : React + Vite + TypeScript. Ce choix n'est pas un caprice : le skill Glisse (ci-dessous)
est React uniquement. Le frontend vit dans            frontend/     , possede par la Personne C, avec revues de A ou B.

10.2 Les 3 skills a installer dans Codex (et a invoquer)

 Skill                            Installation                                 Role dans ce projet

  $ui-design-laws                 Dossier   ui-design-laws        dans         Regles d'interface et d'animation verifiables : critere
                                   ~/.agents/skills/         (tous             d'acceptation de tout ecran.
                                  projets) puis redemarrer Codex,
                                  verifier avec  /skills

  $glisse-liquid-                 Dossier   glisse-liquid-glass                Effet Liquid Glass Glisse sur quelques surfaces focales
 glass                            dans   ~/.agents/skills/                     React uniquement (barre de navigation, panneau de score).

  $anti-ai-slop                   Dossier   anti-ai-slop       dans            Audit anti « site genere par IA » avant chaque livraison
                                   ~/.agents/skills/                           d'ecran : le plancher de 16 regles doit passer.


Pour la Personne C sous Claude Code : les memes 3 fichiers             SKILL.md     sont copies dans le depot sous      docs/frontend-
skills/    et lus comme specification. Les regles sont identiques, seul l'outil d'invocation change. Les fichiers sources des skills
sont fournis avec ce cahier des charges (ZIP des 3 skills deja livre a l'equipe).
````

## Page 18

````text
10.3 Skill 1 - $ui-design-laws : regles a appliquer

    Animations inferieures a 300 ms, micro-interactions 100-200 ms, jamais d'easing                          linear    (ease-out a l'entree,
    ease-in a la sortie), mouvements en legere courbe.
    Feedback visible en moins de 400 ms pour chaque interaction (seuil de Doherty) : skeleton, etat de chargement ou
    mise a jour optimiste - jamais un ecran gele pendant un appel API.
    Zones cliquables d'au moins 44 x 44 px (loi de Fitts), actions principales grandes et proches, actions rares
    eloignees.
    Au plus 7 elements par groupe et 5 choix principaux par ecran (lois de Miller et Hick) : la liste des alertes est
    groupee par aeroport et par niveau, avec divulgation progressive du detail.
    Un seul point focal par etat, pas deux animations concurrentes ; les actions frequentes (changer de vue, defiler)
    animent au minimum.
    Contraste texte WCAG AA (4,5:1) minimum ; le niveau de risque n'est jamais porte par la couleur seule : toujours
    couleur + libelle + icone.
    Patterns standards (loi de Jakob) : navigation en haut, recherche, cartes, onglets - ne pas reinventer une interaction
    resolue.


Cahier des charges - Correspondance manquee                                                                           Big Data decisionnel - EMSI
````

## Page 19

````text
10.4 Skill 2 - $glisse-liquid-glass : regles a appliquer

    Installation :  npm install glisse         , version epinglee dans       package.json      . Composants verifies dans la
    documentation officielle avant usage (         Button   , Switch    , Slider   , TabBar    , Glass   , menu, recherche, controle
    segmente) - ne jamais inventer un composant ou une prop.
    La refraction ne fonctionne pleinement que sous Chrome / Edge ; sous Safari et Firefox, les memes composants
    retombent en verre depoli (flou, sans refraction). L'interface doit rester belle et lisible en verre depoli : ne jamais faire
    reposer la lisibilite sur l'effet de refraction.
    Usage parcimonieux : le verre coute cher a rendre. L'appliquer a quelques surfaces focales seulement (barre
    d'onglets, panneau de score principal), jamais a chaque carte de la liste d'alertes. Tester la fluidite du defilement
    apres ajout.
    Commencer par un seul ecran, verifier Chrome + Firefox, puis etendre. Texte sur verre : contraste WCAG AA
    conserve, couche solide derriere le texte si le fond est charge.
    Accessibilite conservee : vrais boutons,          aria-label      sur les controles icone seuls, focus visible, utilisable au clavier.
    Rappel du skill : Glisse est en version jeune (v0.5.0). Si un composant casse le build ou degrade la lisibilite, on le
    retire et on garde un verre depoli en CSS pur - la demo prime sur l'effet.

10.5 Skill 3 - $anti-ai-slop : le plancher a respecter
    Couleurs et polices uniquement via des tokens declares (               :root   ) ; aucun degrade violet vers bleu, ni comme fond
    ni comme histoire de couleur principale : une couleur dominante + une couleur signal + des neutres.
    Jamais de carte dans une carte, jamais trois cartes identiques en rangee, jamais d'etiquette en capitales espacees
    au-dessus de chaque titre, jamais un mot en italique ou en couleur dans un titre.
    Aucune preuve inventee : aucun chiffre, aucun temoignage, aucun logo fabrique. Tous les chiffres affiches
    viennent de l'API Gold reelle ; si une donnee manque, l'emplacement reste vide ou indique « donnee indisponible ».
    Premier ecran utile sans defiler a 1280x800 : le titre, la situation du trafic et l'action principale sont visibles
    immediatement. Environ 80 mots par ecran : la densite vient des donnees reelles, pas du texte de remplissage.
    Mouvement restraint : jamais         transition: all       , animer    transform     et  opacity     uniquement, repli     prefers-
    reduced-motion        obligatoire, contenu visible sans JavaScript pour les textes essentiels.
    Aucune fausse interactivite : chaque bouton fait quelque chose de reel (filtrer, ouvrir le detail, proposer a l'operateur)
    ; aucun formulaire qui dit « merci » sans rien envoyer.
    Audit avant livraison : passer la checklist des « tells » du skill (degrade violet-bleu, 3 cartes identiques, texte gris sur
    fond colore, hero generique...) - zero tell restant pour merger une PR frontend.

10.6 Checklist frontend a joindre a chaque PR d'interface


  [ ] $ui-design-laws : animations <= 300 ms, pas de linear,
      zones >= 44 px, feedback < 400 ms, contraste >= 4,5:1
  [ ] $glisse-liquid-glass : Chrome (refraction) + Firefox
      (verre depoli) verifies, defilement fluide, version epinglee
  [ ] $anti-ai-slop : plancher 16 regles OK, zero tell,
      aucun chiffre invente, tout vient de l'API
  [ ] Risque jamais porte par la couleur seule
  [ ] Bandeau « demonstration / donnees rejouees » visible
  [ ] Capture d'ecran jointe a la PR



Cahier des charges - Correspondance manquee                                                                         Big Data decisionnel - EMSI
````

## Page 20

````text
11. Structure du depot, phases et Definition of Done

11.1 Arborescence imposee du depot


  flight-missed-connection-bigdata/
    README.md                  CAHIER_DES_CHARGES.pdf
    AGENTS.md                  CLAUDE.md
    docker-compose.yml         .env.example        .gitignore
    config/        perimeter.yaml, spark.yaml, thresholds.yaml
    docs/          definition-correspondance.md, features-autorisees.md,
                   conformite-cdc.md, contributions.md, frontend-skills/
    data/          (ignore par Git - reconstruit par les scripts)
    scripts/       download_data.py, generate_passengers.py
    src/
      common/      features.py, schemas.py        <- batch ET streaming
      ingestion/   kafka_replay_producer.py, connectors/
      lakehouse/   bronze.py, silver.py, gold.py, quality/ (Great Expectations)
      analytics/   cube_queries.sql
      ml/          train.py, evaluate.py, scoring_streaming.py
      orchestration/  dags/ (Airflow)
    api/           lecture Gold pour le frontend (FastAPI)
    frontend/      application React + Vite + TypeScript
    tests/         test_label.py, test_no_leakage.py, test_parity.py,
                   test_timezone.py
    .github/       pull_request_template.md


11.2 Phases - dans cet ordre, sans sauter d'etape

 Phase              Contenu                                                             Sortie verifiable

 0 - Validation     Fiche de proposition d'une page (titre, probleme, sources,          Sujet valide ; depot pret ; tag v0.1-poc     a la fin
                    Lambda justifie, question predictive, RGPD, roles, stack)           de la phase 2
                    remise pour validation du sujet. Depot GitHub cree :
                    protection de  main   , .gitignore     , modele de PR, issues
                    et tableau Projects.

 1 - Donnees        Telechargement US DOT + METAR, choix du perimetre                   Bronze interrogeable ; volumes avant / apres
                    dans   config/perimeter.yaml         , Bronze brut horodate,        reduction documentes
                    premiers controles de volume.

 2 - Silver et      Nettoyage, fuseaux horaires, jointure meteo, reconstruction         Silver valide ; docs/definition-
 label              des correspondances, label, Great Expectations, tests des           correspondance.md         signe par les 3 ; taux de
                    complications 1 et 4.                                               labels positifs mesure

 3 - Batch et       Module commun de features, cube Spark SQL,                          Modele enregistre dans MLflow avec PR-AUC,
 ML                 entrainement GBT avec split temporel, MLflow, seuil choisi          precision, rappel et baseline
                    et justifie, tests des complications 2 et 3.

 4 -                Producteur de rejeu Kafka, Structured Streaming, scoring            Alerte visible en direct pendant un rejeu ; tag
 Streaming          en flux avec le modele MLflow, alertes, test de parite              v0.5-chaine-complete
                    (complication 5), checkpoints (complication 7).

 5 -                DAG Airflow complet, Superset, Grafana, API de lecture,             Demo de bout en bout repetee une fois en entier,
 Restitution        application React avec les 3 skills frontend (section 10).          chronometree

 6 - Rapport        Rapport technique de 15 a 20 pages, support de                      Release GitHub    v1.0-soutenance        ; depot fige
                    soutenance de 10 a 15 diapositives, fiche de contribution
                    individuelle, repetition de la demo.
````

## Page 21

````text
11.3 Definition of Done - valable pour chaque tache

    Le code est sur une branche, merge par PR relue et approuvee par un autre membre (section 8).
    Les tests concernes existent, passent, et leur sortie reelle est visible dans la PR ou le run d'orchestration.
    La documentation touchee est a jour (dictionnaire de donnees,                docs/conformite-cdc.md          , README si l'installation
    change).
    Aucune donnee, aucun secret, aucun artefact lourd n'est entre dans Git.
    Le membre responsable peut expliquer le changement sans l'agent IA.


Cahier des charges - Correspondance manquee                                                                        Big Data decisionnel - EMSI
````

## Page 22

````text
12. Livrables, gouvernance et checklist finale de l'agent

12.1 Livrables finaux imposes
 1. Depot Git complet : README,          docker-compose.yml       , scripts de telechargement et de generation des donnees,
    historique montrant la collaboration (branches, PR, revues).
 2. Rapport technique de 15 a 20 pages : problematique, architecture Lambda et sa justification avec schema, choix
    techniques, resultats ML honnetes (metriques de la section 6, baseline incluse), gouvernance et RGPD
    (complication 9), limites - dont le rejeu simule et l'absence de donnees de disponibilite des sieges.
 3. Support de soutenance de 10 a 15 diapositives : probleme vecu, architecture, les 9 complications presentees
    comme des decisions d'ingenierie, resultats, demo, limites.
 4. Demonstration en direct de la chaine complete : lancement du rejeu Kafka, ingestion, scoring en flux, alerte,
    dashboards Superset et Grafana, ecran operateur React.
 5. Fiche de contribution individuelle : qui a fait quoi, appuyee sur l'historique GitHub (PR et revues de chacun).

12.2 Gouvernance et securite - minimum a implementer
    Dictionnaire de donnees dans        docs/   : chaque table Bronze / Silver / Gold, chaque colonne importante, sa
    definition, sa source et son horodatage de disponibilite (lie a la complication 2).
    Catalogue simple : le dictionnaire + les rapports Great Expectations + les descriptions MLflow font office de
    catalogue de metadonnees pour ce projet.
    Secrets uniquement en variables d'environnement ; acces aux interfaces locales (Airflow, MLflow, Grafana,
    Superset) proteges par mot de passe, meme en local.
    Durees de conservation annoncees pour chaque couche du lakehouse ; donnees synthetisees de demo separees et
    etiquetees.

12.3 Checklist finale - l'agent la parcourt avant de declarer le projet termine


  [ ] Complication 1 : label reconstruit, documente, teste (cas limites)
  [ ] Complication 2 : liste blanche / liste noire respectees,
      test anti-fuite vert, split temporel (jamais aleatoire)
  [ ] Complication 3 : PR-AUC, precision, rappel, matrice de
      confusion et baseline « toujours negatif » dans MLflow
  [ ] Complication 4 : rotations par avion reconstruites,
      meteo jointe en UTC, test heure d'ete vert
  [ ] Complication 5 : module commun unique, test de parite
      batch / streaming a ecart zero sur les features
  [ ] Complication 6 : perimetre reduit documente, chaine
      complete executee sur les 3 machines
  [ ] Complication 7 : rejeu Kafka honnetement documente,
      watermarks et checkpointing demontres
  [ ] Complication 8 : recommandation seulement, aucun faux
      bouton de rebooking, « disponibilite non verifiee » affiche
  [ ] Complication 9 : chapitre RGPD en 3 parties, aucun secret
      ni donnee personnelle reelle dans le depot
  [ ] GitHub : main protegee, PR relues pour chaque merge,
      issues et tableau a jour, tags poses, README complet
  [ ] Frontend : checklist section 10.6 verte sur chaque ecran
  [ ] Demo complete repetee une fois, de Kafka au dashboard



   Derniere instruction a l'agent : si un point de cette checklist ne peut pas etre coche honnetement, dis lequel,
   pourquoi, et ce qu'il faudrait pour le cocher. Ne coche jamais une case a la place de l'equipe. La qualite de ce
   projet se joue sur l'honnetete des metriques et des limites, autant que sur le code.


Fin du cahier des charges. Document de reference du trinome - a conserver a la racine du depot pendant toute la duree du projet.


Cahier des charges - Correspondance manquee                                                                   Big Data decisionnel - EMSI
````
