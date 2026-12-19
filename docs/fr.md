# Facturation électronique · Réception des factures fournisseurs

Une équipe française contrôle les factures avant transmission à l’ERP du groupe. Le siège peut consulter les mêmes pièces en anglais. La langue d’affichage ne modifie ni les données ni la devise.

## Parcours de démonstration

1. Lancez `python3 app.py serve --seed`, ouvrez [le poste de contrôle](http://127.0.0.1:8090) et sélectionnez **FR**.
2. Sur AP-101, vérifiez les deux lignes, les frais de 10 € et la remise de 5 €. Les bases de TVA sont de 110 € et 75 €. Le montant TTC atteint 214,50 €.
3. Filtrez sur **En attente**. Pour AP-102, le contrôle financier est concluant. La réception reste partielle. Aucun transfert ne doit partir.
4. Sur AP-103, repérez l’écart d’un centime. Sur AP-106, les lignes de l’avoir sont absentes. Une donnée absente ne vaut pas zéro.
5. Sélectionnez FR-109 et ouvrez le détail des empreintes. Deux fichiers XML ont été conservés. Aucun choix automatique n’a été effectué.
6. Sur FR-110, le numéro de facture existe déjà sous une autre référence documentaire. Le second transfert est bloqué.

Un accusé de réception simulé ne confirme ni la comptabilisation ni le paiement. Les données sont fictives. Les contrôles arithmétiques ne constituent pas une validation réglementaire française.

[Architecture et contrôles](design.md) · [Retour à la présentation](../README.md)
