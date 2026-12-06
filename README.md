# DDR5 Deal Hunter

Bot auto-hébergé de suivi des prix des **kits DDR5 de bureau 2 × 16 Go (32 Go)** avec tableau de bord en français et alertes par e-mail ou notification de bureau Linux. La composition du kit et le format de bureau doivent être explicitement confirmés par les données source.

Les huit sources publiques intégrées relèvent les fiches DDR5 d’Alternate France, Caseking, Cybertek, Grosbill, LDLC, Materiel.net, Rue du Commerce et Top Achat. Elles fonctionnent sans compte marchand. Le catalogue se remplit à la première collecte. L’ensemble est prévu pour un processus Python et un fichier SQLite persistants sur une machine qui reste allumée.

## Démarrer sur son PC sans mot de passe

Sous Linux, installez Python 3.13 ou 3.14 avec `venv`, et Node.js 24 avec npm. Depuis le dossier du projet téléchargé ou cloné, lancez la commande suivante.

```bash
sh lancer-local.sh
```

Le premier lancement installe les dépendances et compile le tableau de bord. Ouvrez ensuite [DDR5 Deal Hunter](http://127.0.0.1:8000). Le tableau de bord et son administration sont accessibles depuis ce PC sans compte GitHub ni mot de passe. Laissez le processus tournant pour continuer la veille. Les données sont enregistrées localement dans `data/`. En cas de port occupé, lancez `HUNTER_PORT=8001 sh lancer-local.sh` et ouvrez le port 8001 dans le navigateur.

Le mode local se lance en accès direct sur la boucle locale. Pour héberger le tableau de bord sur un réseau ou sur Internet, utilisez le [déploiement avec authentification](#déploiement-permanent-sur-un-vps). La recherche Web étendue est alimentée par une veille externe facultative sur chaque installation. Les collecteurs inclus sont décrits dans [la liste des sources](docs/sources.md).

## Application de bureau Linux

Pour ouvrir le tableau de bord dans une fenêtre dédiée, installez le client Qt avec `python3 desktop/install.py` et lancez **DDR5 Deal Hunter** depuis le menu des applications. Le client se connecte au bot local déjà installé. Les dépendances et raccourcis figurent dans [le guide du client Linux](desktop/README.md).

## Démarrage avec Docker Compose

Installez Docker Engine et le plugin Compose. Les commandes ci-dessous sont compatibles avec Fish. Sur CachyOS, installez les paquets Arch avec `sudo pacman -S --needed docker docker-compose` et activez le service avec `sudo systemctl enable --now docker`. Sur Debian ou Ubuntu, installez Docker Engine avec son plugin Compose selon la [documentation Docker](https://docs.docker.com/engine/install/).

Depuis la racine du projet, copiez le modèle et protégez le fichier de configuration.

```fish
cp .env.example .env
chmod 600 .env
docker compose build
docker compose run --rm --no-deps hunter python -m hunter.auth
```

Saisissez un mot de passe administrateur de 16 caractères minimum. Copiez le hachage affiché dans `HUNTER_PASSWORD_HASH` dans `.env`. Conservez le mot de passe dans votre gestionnaire de mots de passe. Le programme utilise un hachage scrypt salé et des sessions de 12 heures.

```fish
docker compose up -d
docker compose ps
docker compose logs -f hunter
```

Ouvrez [http://127.0.0.1:8000](http://127.0.0.1:8000) et identifiez-vous avec l’utilisateur `admin` ou celui configuré. Le service Compose local écoute sur la boucle locale. Réglez les seuils dans **Profils**, puis vérifiez l’état des sources dans **Administration**.

## Lancer la veille des prix publics

1. Dans **Administration**, activez les marchands publics souhaités si une source est en pause. Lancez une analyse manuelle et vérifiez le nombre de kits retenus dans les journaux. Les huit sources publiques sont configurées sur une installation neuve.
2. Le bot consulte les pages de catégorie pour découvrir les kits puis ouvre les fiches retenues. Il applique `robots.txt`, espace ses requêtes, respecte `Retry-After` et garde la destination France métropolitaine. La collecte est horaire par défaut. Les fiches candidates sont visitées à tour de rôle pour couvrir davantage de références. Le stock, le prix et la date du relevé figurent dans **Catalogue**. Un stock dont la fiche a plus d’une heure de cache est présenté comme non confirmé.
3. Le prix livré est marqué **estimé** si le bot l’a obtenu en ajoutant un barème de livraison publié par le marchand. Pour Alternate, c’est le tarif français du colis standard. Les autres frais sont affichés lorsqu’une offre les fournit pour la France. Le montant final est celui du panier marchand. Le tarif allemand de Caseking est affiché hors port et avec la TVA France à confirmer. Les relevés dont le port dépend du panier restent comparables au prix de l’article.
4. Pour une installation native dans une session de bureau Linux, installez `notify-send` et définissez `HUNTER_DESKTOP_NOTIFICATIONS=1` dans `.env`. Lancez le bot sous le même utilisateur que la session graphique, redémarrez-le, puis utilisez **Administration → Tester la notification de bureau**. Pour recevoir les offres par e-mail, configurez `SMTP_HOST`, `SMTP_PORT`, `SMTP_MODE`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` et `SMTP_TO`, puis utilisez **Tester l’e-mail**. Un SMTP configuré devient le canal des nouvelles alertes d’offres. L’historique indique le canal et le résultat de chaque tentative.
5. Pour déclencher une alerte en fonction de votre budget, donnez à un profil un prix maximal livré et ajustez son seuil de score. Un favori accepte un prix cible directement dans la fiche d’un kit.

Les liens vers PCPartPicker France et idealo sont accessibles dans **Administration → Marchands et comparateurs** pour une comparaison manuelle. Les autres adaptateurs prennent en charge les flux CSV, Awin et Google XML lorsque le vendeur les met à disposition avec des conditions compatibles. Voir [l’étude des sources](docs/sources.md).

## Afficher une veille Web externe

Le tableau de bord et le catalogue peuvent afficher les résultats d’une recherche externe ayant vérifié les offres directement chez les vendeurs. Publiez le relevé en lui donnant le même répertoire de données que le bot.

```bash
python -m hunter.web_offers --data-dir /chemin/vers/data < releve.json
```

Le relevé JSON contient une liste `offers` de 12 offres au maximum. Chaque offre contient `name`, `reference`, `merchant`, éventuellement `seller`, un lien `url` HTTPS, `price` et `shipping` en centimes d’euro, puis `generation: "DDR5"`, `form: "UDIMM"` ou `"CUDIMM"`, `modules: 2`, `per_module: 16`, `condition: "new"`, `stock: "in_stock"` et `destination: "FR"`. Utilisez zéro pour un port gratuit vérifié. Omettez `max_total` pour publier sans plafond de prix. Un relevé vide est valide. Chaque publication remplace le relevé précédent, et les offres disparaissent après 90 minutes sans actualisation.

## Déploiement permanent sur un VPS

Un serveur Linux x86-64 ou ARM64 avec Docker, un volume persistant et une connexion Internet suffit. Le même projet convient à un Raspberry Pi sous système 64 bits. Gardez une seule instance sur le répertoire de données SQLite.

Pour un accès privé depuis le téléphone, utilisez votre VPN ou un accès SSH depuis un autre ordinateur. Le tunnel suivant expose localement le port du VPS.

```fish
ssh -N -L 8000:127.0.0.1:8000 utilisateur@serveur
```

Pour une interface accessible sur Internet, créez un sous-domaine public pointant vers le VPS et ouvrez TCP 80/443. Définissez `HUNTER_DOMAIN` et `HUNTER_SECURE_COOKIES=1` dans `.env`. Le proxy Caddy obtient et renouvelle le certificat HTTPS. Conservez le port 8000 en boucle locale et accédez à l’interface via le sous-domaine en HTTPS.

```fish
docker compose -f compose.yaml -f compose.public.yaml up -d --build
docker compose -f compose.yaml -f compose.public.yaml ps
docker compose -f compose.yaml -f compose.public.yaml logs -f caddy hunter
```

Le redémarrage automatique est défini dans Compose. Activez le service Docker au démarrage de la machine, selon votre installation. Vérifiez que le VPS autorise les sorties HTTPS et SMTP. Les erreurs de collecteurs prolongées donnent lieu à un e-mail lorsque le bot et son SMTP peuvent fonctionner. La détection d’un arrêt complet du VPS ou du serveur SMTP demande un moniteur hors de ce VPS.

## Sauvegarde et restauration

La base vit dans le volume nommé `hunter-data`. Une sauvegarde SQLite en ligne est créée chaque jour. Les 14 dernières sauvegardes sont conservées par défaut. **Administration → Sauvegarder et télécharger** produit une sauvegarde à exporter hors du VPS. Les sauvegardes contiennent des données de fonctionnement et des condensats de sessions. Stockez-les avec des droits restreints.

Pour restaurer, placez le fichier choisi dans le projet sous le nom `hunter-restore.sqlite3`, faites d’abord une sauvegarde de la base courante et arrêtez l’application. L’opération remplace la base du volume. La commande contrôle la restauration avant remplacement, puis efface les sessions de connexion de la copie.

```fish
docker compose stop hunter
docker compose run --rm --no-deps -T hunter python -c "import os,sqlite3,sys; p='/data/restore.tmp'; open(p,'wb').write(sys.stdin.buffer.read()); c=sqlite3.connect(p); assert c.execute('PRAGMA integrity_check').fetchone()==('ok',); c.execute('DELETE FROM sessions'); c.commit(); c.close(); [os.unlink(f) for f in ('/data/hunter.sqlite3-wal','/data/hunter.sqlite3-shm') if os.path.exists(f)]; os.replace(p,'/data/hunter.sqlite3')" < hunter-restore.sqlite3
docker compose up -d
```

Si vous changez le mot de passe, terminez les anciennes sessions avec la commande ci-dessous pendant un arrêt du bot. Pour un déploiement public, utilisez à nouveau les deux fichiers Compose au démarrage.

```fish
docker compose stop hunter
docker compose run --rm --no-deps hunter python -c "import sqlite3; c=sqlite3.connect('/data/hunter.sqlite3'); c.execute('DELETE FROM sessions'); c.commit()"
docker compose up -d
```

## Développement natif

Python 3.13 ou 3.14 et Node.js 24 LTS sont adaptés. Sur CachyOS, le Python système peut nécessiter le paquet `python-pip` pour créer un environnement virtuel. Sur Debian et Ubuntu, installez `python3-venv` avec la version de Python utilisée. Ouvrez la racine du projet dans VS Code.

```fish
python3 -m venv .venv
source .venv/bin/activate.fish
python -m pip install -r requirements-dev.txt
npm --prefix web ci
npm --prefix web run build
cp .env.example .env
chmod 600 .env
python -m hunter.auth
```

Après avoir copié le hachage dans `.env` :

```fish
python -m uvicorn hunter.api:app --host 127.0.0.1 --port 8000 --workers 1
```

Le build React est servi par FastAPI. Pour développer l’interface, lancez `npm --prefix web run dev` dans un second terminal et ouvrez l’URL locale de Vite. Les tests s’exécutent avec `python -m pytest`. Ils utilisent des flux fictifs isolés en mémoire et des bases temporaires.

## Méthodes de calcul

- Le total TTC est la somme du prix du kit et de la livraison pour la France métropolitaine. La comparaison et les alertes utilisent ce total, avec la mention estimée si le port est issu d’un barème public. Les codes promotionnels sont signalés sans déduire une remise conditionnelle du prix.
- Les fenêtres sont de 7, 30, 90, 180 et 365 jours. Chaque point est le minimum livré et en stock observé pour une référence, un jour et un état. Les statistiques utilisent les jours observés. La médiane 30 jours employée pour l’économie réelle utilise les jours précédant le jour courant.
- La latence CAS en nanosecondes est `CL × 2000 / MT/s`. La fréquence et la latence contribuent séparément au score, avec une pondération plafonnée.
- Le score combine les écarts de prix comparables et la limite du profil, le stock, la confiance vendeur, le coût de livraison et les caractéristiques. La capacité étant constante, comparer le prix par Go revient à comparer le prix total à la même échelle. Le score indique la confiance, les raisons et les signaux de remise possiblement artificielle ou de prix anormal. Les offres sans total France fiable et les stocks anciens restent hors des alertes de prix livré. Les seuils de marché et d’anomalie se règlent dans Administration.
- Le marché suit les kits neufs 2 × 16 Go. Les variations de période appairent les mêmes références aux deux dates. Les classements groupent les offres par fréquence, CL, format, EXPO/XMP, RGB et couleur. La comparaison des fréquences rapproche les kits dont la latence CAS est identique après arrondi au dixième de nanoseconde dans le même groupe de compatibilité et de finition. L’indice d’une marque est rapporté à la médiane de son groupe. Celui d’un marchand compare chaque prix au minimum constaté pour la même référence.
- Une alerte est dédupliquée par profil, référence et état. La meilleure offre du moment sert de départ. Le bot peut notifier une baisse supplémentaire, un retour en stock déclaré, un code, une vente flash datée, un nouveau record ou un nouveau marchand moins cher. Les seuils et déclencheurs sont modifiables. SMTP est un transport à nouvelle tentative. Un arrêt exactement après l’acceptation SMTP peut causer un second envoi du même identifiant de message.

## Structure et limites

- `hunter/sources/` lit les fiches publiques et les flux configurés et contrôle la DDR5, le format, la composition et les données de livraison. Chaque marchand possède sa configuration, son intervalle et son état.
- `hunter/collect.py` regroupe les références par GTIN/EAN vérifié et marque + MPN, avec un identifiant marchand en repli. Les caractéristiques contradictoires sont journalisées et l’offre est écartée. Deux identifiants déjà rattachés à des produits différents nécessitent une correction de données.
- `hunter/db.py`, `analytics.py`, `alerts.py`, `mail.py` et `service.py` gèrent respectivement la persistance, les statistiques, les déclencheurs, les messages et la planification. SQLite utilise WAL et des sauvegardes cohérentes. Une migration PostgreSQL demande un chantier distinct pour les migrations, les verrous et les sauvegardes.
- `web/` contient le frontend React/TypeScript/Tailwind et les graphiques Recharts. Le service peut afficher la dernière disponibilité communiquée par le marchand. Le contrôle final du prix, du stock et du port reste celui du panier du marchand.
- Le cahier des charges initial citait plusieurs capacités. Tous les seuils et profils de cette version portent sur la seule capacité demandée ensuite, soit 32 Go en 2 × 16 Go.
- Les relevés des sources publiques ont été testés sur les pages marchandes. Les autres canaux dépendent de l’accès indiqué dans l’étude. Pour envoyer vers une boîte réelle, le bot utilise les paramètres SMTP de l’expéditeur. Les parcours techniques vérifiés figurent dans [le bilan de validation](docs/validation.md).
