# Bilan de validation

## Vérifications exécutées

| Vérification | Résultat |
| --- | --- |
| Suite Pytest | 39 cas réussis, dont les tests du relevé public, du filtrage de liens, de robots.txt et de la distinction entre port France exact et estimé. Exclusions DDR4, formats et capacités incompatibles, validation France, prix en centimes, GTIN, import CSV/Awin compressé et XML Google, dédoublonnage par référence, stock et historique, score et dédoublonnage des alertes, cache HTTP 304, temporisation HTTP 429, vérification des modules d’authentification, profils, favoris et sauvegarde. |
| Compilation du frontend | TypeScript et Vite réussis avec le fichier de verrouillage npm. |
| Chrome sur ordinateur et mobile | L’application a été lancée derrière Uvicorn local. La connexion, le catalogue, les graphiques de marché et d’historique, les profils, les favoris, l’historique des alertes, le téléchargement SQLite et la déconnexion ont été vérifiés à 1440 × 960 et 390 × 844. Les fiches affichées provenaient d’une base temporaire identifiée comme test. |
| SMTP/TLS local | Le client a validé le certificat du serveur de test. Le serveur a accepté et décodé le message MIME texte/HTML avec son identifiant SMTP. La suite Pytest couvre une panne temporaire et la nouvelle tentative. |
| Docker Compose et Fish | Les modèles local et public passent `config -q` avec Docker Compose 5.8.1. Les commandes de démarrage ont été vérifiées par l’analyseur Fish. |

## Premier relevé marchand public

Le 6 décembre 2026 vers 06 h 43 (Europe/Paris), le service utilisateur local a consulté les catégories et des fiches marchandes, sans compte partenaire. Les catégories ont donné 25 offres en stock et 20 références distinctes après regroupement par référence constructeur et GTIN.

| Source publique | Offres relevées en stock |
| --- | ---: |
| Alternate France | 12 avec port standard estimé |
| Cybertek | 6 avec tarif France publié sur la fiche |
| Grosbill | 7 avec tarif France publié sur la fiche |

Sur le même kit Lexar THOR 2 × 16 Go DDR5 6000 CL40, le total publié était de 576,98 € (569,99 € + 6,99 €) et 596,98 € (589,99 € + 6,99 €). [Fiche Grosbill](https://www.grosbill.com/lexar-ld5u16g60c400v-rgd-2x16go-ddr5-6000-cl40-170834) · [Fiche Cybertek](https://www.cybertek.fr/lexar-ld5u16g60c400v-rgd-2x16go-ddr5-6000-cl40-170834)

## Élargissement à huit marchands

Le 6 décembre 2026 vers 06 h 58 (Europe/Paris), cinq sources ont été ajoutées et testées sur le service utilisateur local. Le catalogue comptait alors 98 offres recensées pour 72 références distinctes. Les chiffres ci-dessous correspondent aux fiches effectivement retenues sur les premiers passages, avant la suite de la rotation.

| Ajout | Offres relevées | Candidats trouvés sur les pages consultées |
| --- | ---: | ---: |
| LDLC | 10 | 74 |
| Top Achat | 15 | 73 |
| Materiel.net | 16 | 74 |
| Rue du Commerce | 16 | 101 |
| Caseking | 16 | 101 |

Les autres 25 offres proviennent du premier relevé effectué chez Alternate, Cybertek et Grosbill. Ces 98 relevés incluent des prix hors port et des stocks à confirmer. Les catégories vérifiées sont parcourues par lots. La rotation reprend au prochain candidat du catalogue. Les autres entrées figurent dans le [détail par source](sources.md).

## Notifications de bureau Linux

Le 6 décembre 2026, Chrome a confirmé l’affichage des liens manuels PCPartPicker France et idealo dans l’administration. Une notification lancée depuis le tableau de bord a été acceptée par le service de notifications Linux et enregistrée comme envoyée dans l’historique. Les tests de la file ont vérifié l’envoi d’une offre, l’annulation d’une offre dont le prix a changé, la nouvelle tentative et la conservation des anciens messages SMTP en attente.

## Validation de production restante

- Les autres canaux requièrent une source compatible et un contrôle de leurs données. Les relevés publics couvrent les huit marchands listés et les fiches des sélections aux heures indiquées.
- Passez par **Tester l’e-mail** pour vérifier les identifiants du fournisseur et l’arrivée dans votre boîte. Le contrôle local a utilisé un serveur dédié sans destinataire externe.
- Lancez Compose sur l’hôte cible. Cet environnement ne disposait pas d’un moteur Docker pour démarrer les conteneurs. Pour un déploiement public, vérifiez l’accessibilité des ports, le DNS et le certificat émis pour votre domaine.
