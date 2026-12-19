# Facturation électronique européenne · Intégration ERP

Les équipes fournisseurs européennes partagent les mêmes contrôles financiers. La France sert de cas de référence pour le transfert simulé vers l’ERP du groupe. Le siège peut consulter les mêmes pièces en anglais. La langue d’affichage ne modifie ni les données ni la devise.

## Traitement par le middleware

Le [module Python](../middleware/orchestration.py) conserve les fichiers XML, contrôle les montants et prépare les messages à transmettre. Les documents bloqués restent consultables. La commande de transfert peut être relancée indépendamment du poste de contrôle.

```sh
python3 -m middleware --db data/fr.sqlite import samples/intake.json
python3 -m middleware --db data/fr.sqlite dispatch
python3 -m workbench --db data/fr.sqlite
```

## Parcours de démonstration

1. Ouvrez [le poste de contrôle](http://127.0.0.1:8090) et sélectionnez **FR**.
2. Choisissez la France. Sur AP-101, vérifiez les deux lignes, les frais de 10 € et la remise de 5 €. Les bases de TVA sont de 110 € et 75 €. Le montant TTC atteint 214,50 €.
3. Filtrez sur **En attente**. Pour AP-102, le contrôle financier est concluant. La réception reste partielle. Aucun transfert ne doit partir.
4. Sur AP-103, repérez l’écart d’un centime. Sur AP-106, les lignes de l’avoir sont absentes. Une donnée absente ne vaut pas zéro.
5. Sélectionnez FR-109 et ouvrez le détail des empreintes. Deux fichiers XML ont été conservés. Aucun choix automatique n’a été effectué.
6. Sur FR-110, le numéro de facture existe déjà sous une autre référence documentaire. Le second transfert est bloqué.

7. Choisissez ensuite l’Allemagne, les Pays-Bas ou la Belgique. Les contrôles communs réussissent, mais le profil reste en mode aperçu. Aucun message ERP ne part. Passez en anglais et vérifiez que le pays sélectionné reste le même.

Un accusé de réception simulé ne confirme ni la comptabilisation ni le paiement. Les données sont fictives. Les contrôles arithmétiques ne constituent pas une validation réglementaire nationale.

[Architecture et contrôles](design.md) · [Retour à la présentation](../README.md)
