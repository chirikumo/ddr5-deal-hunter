# Sources marchandes

Étude au 6 décembre 2026. Huit marchands sont intégrés via leurs pages publiques. Onze entrées de la liste de départ restent documentées avec la raison de leur indisponibilité pour cet usage.

## Relevé public

| Marchand | Couverture et comparaison |
| --- | --- |
| Alternate France | Fiches publiques. Port France estimé par le barème du colis standard s’il manque sur la fiche. [Catalogue](https://www.alternate.fr/Subtabber-WAVE/M%C3%A9moire-vive/DDR5-RAM) · [Livraison](https://www.alternate.fr/AIDE/Options-de-commande) |
| Cybertek | Fiches publiques. Le tarif de la fiche est retenu s’il vise la France. [Catalogue](https://www.cybertek.fr/memoire-pc-2/ddr5) · [Livraison](https://www.cybertek.fr/livraison) |
| Grosbill | Fiches publiques. Le tarif de la fiche est retenu s’il vise la France. [Catalogue](https://www.grosbill.com/memoire-pc-2/ddr5) · [Livraison](https://www.grosbill.com/conditions-de-livraison) |
| LDLC | Fiches publiques. Les frais de port dépendent du panier. Le cache marchand est signalé. [Catalogue](https://www.ldlc.com/informatique/pieces-informatique/memoire-pc/c4703/%2Bfv133-20073.html) · [Frais de port](https://www.ldlc.com/aide/21-frais-de-port/) |
| Materiel.net | Fiches publiques. Le prix récent de l’offre directe peut être repris du catalogue. Le stock provenant d’une fiche ancienne reste non confirmé. [Catalogue](https://www.materiel.net/memoire/l442/%2Bfv133-20073/) |
| Top Achat | Fiches publiques de la rubrique DDR5 de bureau. Frais de port selon panier et mode de livraison. [Catalogue](https://www.topachat.com/pages/produits_cat_est_micro_puis_rubrique_est_wme_ddr5.html) · [Livraison](https://www.topachat.com/p/assistance/avant-ma-commande/livraison) |
| Rue du Commerce | Prix de l’offre principale. Le vendeur tiers est indiqué et son port peut dépendre du panier. [Catalogue](https://www.rueducommerce.fr/r/70161/ram-pc/%2Bfv133-20073/) |
| Caseking | Prix public allemand. Livraison en France proposée, avec frais au poids. La TVA France finale reste à confirmer et le prix allemand n’entre pas dans le classement livré France. [Catalogue](https://www.caseking.de/pc-komponenten/arbeitsspeicher/ddr5) · [Tarifs de livraison](https://www.caseking.de/cp/versandkosten/cp_000014.html) |

Le bot parcourt les premières pages de catégories et visite jusqu’à seize fiches par marchand et par cycle. Une rotation persistante couvre les candidats après les premières positions. **Administration** indique le nombre de candidats et de fiches contrôlées. La collecte est horaire par défaut. Le catalogue ne considère une offre récente que durant deux intervalles après sa dernière vérification. La rotation peut donc laisser une référence temporairement sans offre récente.

Les requêtes sont espacées d’au moins deux secondes par site, sous réserve d’une limite plus stricte dans `robots.txt`. Un refus d’accès ou une limitation déclenche un report. Le bot lit les prix en euros et vérifie la composition 2 × 16 Go ainsi que le format de bureau. Un stock provenant d’une fiche en cache depuis plus d’une heure est marqué non confirmé et exclu des alertes. Pour LDLC et Materiel.net, le prix d’une vente directe peut être relevé dans un catalogue de moins d’une heure et la fiche en cache sert alors à identifier le kit. Dans ce cas, les frais de port de la fiche sont écartés lorsqu’elle a plus d’une heure. En l’absence de ce relevé récent, une fiche en cache depuis plus de 36 heures est écartée. Les prix hors port restent visibles dans le catalogue et exclus des comparaisons livrées. Le panier détermine le montant final.

## Autres sources demandées

| Source demandée | État du canal public |
| --- | --- |
| PcComponentes France | Une fiche publique a répondu HTTP 403 au collecteur. Le catalogue Awin passe par un compte partenaire. [FAQ PcComponentes](https://help.pccomponentes.fr/hc/fr/articles/21239066648221-FAQ-Programme-d-affiliation) |
| Cdiscount | Les pages ont renvoyé un contrôle anti-robots au collecteur, sans données d’offre utilisables. Octopia est l’interface des vendeurs. [API marketplace](https://marketplace.cdiscount.com/api/) |
| Proshop | Le site allemand annonce des livraisons à des adresses en Allemagne. Les autres boutiques Proshop livrent dans le pays de chacune. [Service client Proshop](https://www.proshop.de/customer-service-center.htm) |
| Memory PC | Les pages examinées présentent des PC configurés et des kits assemblés. Il reste à identifier un catalogue public de barrettes vendues séparément. [FAQ Memory PC](https://www.memorypc.fr/foire-aux-questions) |
| Amazon France, Allemagne, Espagne et Italie | Les conditions publiques Amazon soumettent les alertes et le suivi de prix à un accord et imposent des limites d’usage des données. [Marchés Creators API](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/locale-reference) · [Conditions Amazon Partenaires](https://partenaires.amazon.fr/help/operating/policies) |
| idealo | Les conditions générales (§ 10.2) interdisent la consultation automatisée. Le comparateur propose ses propres alertes sur des produits sélectionnés, avec un prix cible. [Conditions idealo](https://www.idealo.fr/legal/mentions-legales-conditions-generales) · [Guide des alertes](https://www.idealo.fr/mag/e-commerce/creer-alerte-prix-acheter-prix-ideal) |
| PCPartPicker France | L’accès automatisé à la version française a reçu un HTTP 403. Les règles robots françaises excluent certains agents et chemins, dont `/api/` et `/search/`. Le tableau de bord propose un lien pour consulter les mémoires manuellement. [Règles robots](https://fr.pcpartpicker.com/robots.txt) · [Mémoires](https://fr.pcpartpicker.com/products/memory/) |
| Dealabs | La recherche est exclue par les règles robots. Une publication communautaire reste une piste dont le prix, le stock et le port doivent être confirmés chez le vendeur. [Règles robots](https://www.dealabs.com/robots.txt) · [Fonctionnement Dealabs](https://help.dealabs.com/help/comment-fonctionne-dealabs) |
| Geizhals | Le comparateur allemand indique que les frais des autres pays doivent être vérifiés chez le vendeur. Les chemins de redirection vers les marchands sont exclus des robots. Aucune intégration de prix France comparable n’a été validée. [Prix et frais Geizhals](https://geizhals.de/?deals=1) · [Règles robots](https://geizhals.de/robots.txt) |

Les formats de flux CSV, Awin et Google XML restent disponibles pour un utilisateur qui dispose déjà d’un accès compatible avec l’historique des prix et les alertes.

## CSV canonique

Le flux est lu via HTTPS, en UTF-8, avec ou sans BOM ou compression gzip. CSV à virgule, point-virgule, tabulation ou barre verticale. Les quatre colonnes minimales sont `id,title,price,url`. Le titre et/ou les champs techniques doivent établir la génération DDR5, le format de bureau et le nombre/capacité des modules. Les liens produit et image utilisent HTTPS.

| Champs | Signification |
| --- | --- |
| `id,title,url,price,image,brand,category` | Identifiant stable de l’offre, intitulé, lien direct, prix hors port, image, marque, catégorie technique |
| `generation,form,capacity,modules,per_module` | DDR5, UDIMM/DIMM/CUDIMM, capacité totale, nombre de modules, Go par module |
| `mpn,gtin` | Référence constructeur et GTIN avec chiffre de contrôle |
| `speed,cl,expo,xmp,rgb,color,height,voltage` | MT/s, CAS, booléens explicites pour EXPO, XMP 3.0 et RGB, couleur, hauteur mm, tension V |
| `currency,destination_fr,vat_fr_included,shipping_fr` | EUR, livraison métropolitaine confirmée, TVA France incluse, port standard France TTC (zéro si gratuit) |
| `condition,stock,seller,seller_score,warranty` | État, disponibilité, vendeur, score fiable 0–100, garantie en mois |
| `reference,coupon,flash,promo_end` | Prix de référence, code promotionnel, indicateur de vente flash, échéance ISO 8601 avec fuseau |

Les booléens acceptent `true/false`, `yes/no`, `oui/non` ou `1/0`. Une livraison France non confirmée exclut la ligne. L’absence de mention RGB ou EXPO laisse la valeur inconnue. Les états d’offre canoniques sont `new`, `refurbished`, `used`. Le stock immédiat repose sur un champ explicite et un flux déclaré `stock_authoritative`. Le flux peut fournir une colonne de mise à jour par offre en ISO 8601 horodaté, à indiquer dans `date_field`. Les fiches trop anciennes sont ignorées selon `max_feed_age_hours`.

Configurez `direct_sales = true` uniquement pour un flux réservé aux ventes propres du marchand. Ces ventes reçoivent un score de fiabilité de 95/100. Pour un vendeur identifié, fournissez `seller_score` lorsqu’il provient d’une évaluation fiable, ou déclarez les vendeurs connus dans `seller_scores`. Un vendeur inconnu ne satisfait pas le seuil par défaut de 80/100. Les historiques comparables utilisent ce seuil fixe.

Le format Google Shopping XML accepte les offres RSS/Atom, les zones de livraison nationales explicites `FR` et les promotions datées. Fournissez également la TVA France et les autres attestations spécifiques au flux. Le format Google JSON de l’API Awin n’est pas pris en charge.

## Exemple de configuration d’un partenaire

Exemple de structure uniquement. Les noms de colonnes ci-dessous sont fictifs et devront correspondre aux véritables garanties du flux de l’éditeur.

```toml
[[source]]
id = "ma_source"
name = "Ma source"
adapter = "csv"
interval = 3600
destination_fr = true
vat_fr_included = true
direct_sales = true
stock_authoritative = true
currency = "EUR"
full_feed = true
date_field = "updated_iso"
max_feed_age_hours = 48

[source.columns]
id = "catalog_id"
title = "libelle"
url = "product_https"
price = "prix_ttc_fr"
shipping_fr = "port_fr_metropole"
form = "format_ram"
stock = "availability"
condition = "etat"
mpn = "ref_fabricant"
gtin = "ean13"
```

Ajoutez `FEED_MA_SOURCE_URL` à `.env`. Pour un jeton Bearer, utilisez `FEED_MA_SOURCE_TOKEN`. Les URL de flux et les jetons ne figurent pas dans l’interface ni dans les journaux d’erreur. Quand l’accès dépend d’une clé dans l’URL, conservez celle-ci dans `.env`. Changez `adapter` pour `awin` ou `google` selon le format. La table `source.columns` prime sur le mappage Awin intégré. Ne mappez `delivery_cost` sur `shipping_fr` que si l’annonceur confirme la destination, le montant TTC et l’absence de majoration non communiquée.

Utilisez `full_feed = true` uniquement pour un catalogue complet, afin que l’absence d’une référence retire l’offre active. Un flux partiel expire les offres non actualisées à l’échéance de fraîcheur. Le planificateur réutilise ETag et Last-Modified, effectue au plus un téléchargement simultané par hôte, applique un délai progressif et respecte Retry-After. Les redirections HTTP ne sont pas suivies. Fournissez l’URL HTTPS finale indiquée par le partenaire.

Pour un nouveau format, ajoutez un adaptateur qui produit les champs canoniques puis passe chaque ligne à `normalize()`. Le stockage, le score, les profils et les alertes restent partagés. Les tests d’intégration de flux peuvent utiliser `httpx.MockTransport` et un domaine `.example.test`.

Documentation Awin de référence. [Créer un flux](https://help.awin.com/developers/docs/downloading-feeds-using-create-a-feed) · [Lister les flux accessibles](https://help.awin.com/developers/docs/downloading-a-list-of-your-product-feeds) · [Colonnes Awin](https://help.awin.com/developers/docs/hosting-feeds).
