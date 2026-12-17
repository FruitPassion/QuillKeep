# Quillkeep

*[English](README.md)*

Un wiki auto-hébergé pour les mondes de jeu de rôle sur table : pages liées, campagnes et séances,
cartes interactives, calendriers sur mesure et notes visibles du seul MJ. Un déploiement sert un
wiki, et tout ce qui le concerne (nom, logo, couleurs, qui peut se connecter) est de la
configuration.

## Pourquoi Quillkeep ?

- **La version auto-hébergée est le produit complet.** Pas d'offre payante ni de fonction réservée
  à une version hébergée : ce que vous installez est ce que tout le monde utilise, sous AGPL.
- **Simple à faire tourner.** Un `docker compose up` et une base SQLite : pas de serveur de base de
  données, pas de moteur de recherche, aucun service extérieur, rien chargé chez des tiers.
- **Votre monde tient dans un dossier.** La base et les fichiers envoyés sont dans un seul dossier
  de données : changer d'hébergeur revient à le copier. Une sauvegarde se télécharge depuis l'admin
  pendant que le wiki tourne, directement sur votre ordinateur, ou se fait chaque jour si vous
  préférez.
- **Pensé pour la table.** Les notes du MJ sont retirées par le serveur, pas seulement masquées dans
  la page, et chaque page, groupe et campagne décide qui la voit. Prochaine étape de la
  [feuille de route](ROADMAP.md) : un wiki qui sait ce que chaque table a découvert, et depuis quand.

![La page d'accueil d'un wiki](docs/images/home.webp)

## Fonctionnalités

- **Pages** en Markdown, en arborescence, avec étiquettes, relations, et liens `[[Titre]]` avec aperçu, rétroliens et mentions sans lien, comme dans Obsidian, un historique pour comparer et restaurer, et des modèles pour les types de pages récurrents
- **Notes du MJ** dans une page, retirées par le serveur pour tous les autres
- **Points de vue et certitude** : un même passage raconté par chaque faction, en onglets, avec le degré de certitude de chaque version
- **Cartes** à partir de vos images, avec des marqueurs reliés aux pages, et chaque lieu montré sur
  sa page
- **Import** d'un coffre Obsidian ou d'un dossier de fichiers Markdown, avec un aperçu avant import
- **Un graphe des connexions** autour de chaque page et pour tout le wiki, filtrable par relation ou période
- **Un calendrier** avec vos mois, jours de semaine, ères et saisons, et une frise zoomable de son histoire
- **Annonces Discord** (optionnel) : nouvelles pages et séances publiées dans le salon de la table
- **Campagnes** et séances qui renvoient vers les pages concernées
- **Visibilité** par page, groupe de navigation et campagne
- **Recherche plein texte**, interface en français et en anglais ; **contenu en plusieurs langues** (optionnel)
- **Neuf thèmes** en clair et en sombre, avec aperçu en direct et polices hébergées chez vous
- **Connexion** par compte local, Discord en option ; inscription ouverte, sur invitation ou fermée
- **Léger** : SQLite, un projet Docker Compose par wiki, rien chargé chez des tiers

| | |
|---|---|
| ![Une carte avec un marqueur ouvert](docs/images/map.webp) | ![Une note visible du seul MJ](docs/images/gm-note.webp) |
| ![Le calendrier](docs/images/calendar.webp) | ![Les réglages avec l'aperçu en direct](docs/images/appearance.webp) |

## Prérequis

Docker avec le plugin Compose, sur un hôte Linux amd64 ou arm64. Un wiki fait tourner trois
conteneurs (application, cache, passerelle), environ 0,7 Go d'images.

| Serveur | Membres qui lisent en même temps | Mémoire utilisée |
|---|---|---|
| 1 vCPU, 1 Go de RAM | jusqu'à ~600 | 0,4 Go (0,6 Go avec 20 000 pages) |
| 2 vCPU, 2 Go de RAM | jusqu'à ~900 | 0,6 Go |
| 4 vCPU, 4 Go de RAM | jusqu'à ~1 800 | 0,8 Go (1,1 Go avec 20 000 pages) |

Un groupe de jeu, ou plusieurs, reste loin sous la première ligne : 1 vCPU et 1 Go suffisent
largement.

- **Les visiteurs non connectés** comptent à peine : la passerelle leur répond depuis son cache
  (20 000 requêtes par seconde sur un vCPU pendant le test).
- **Les membres connectés** sont ce qui compte : leurs pages sont construites pour chacun. Un membre
  ouvre une page toutes les 20 à 60 secondes ; le tableau compte 30 s, et la moitié de ce qui a été
  mesuré, pour un cœur de serveur plus lent que celui de la machine de test.
- **Les pages** coûtent de la mémoire, pas de la vitesse : une page est servie aussi vite dans un
  wiki de 1 000, 5 000 ou 20 000 pages. Au-delà d'environ 10 000 pages, montez `CACHE_MEMORY` à
  `256mb`.
- **Les comptes** qui ne lisent pas ne coûtent rien (essayé avec 10 000).
- **Disque** : la base reste petite (50 Mo pour 5 000 pages et 10 000 comptes pendant le test) ;
  les cartes et les images prennent le plus de place, et la sauvegarde automatique garde 7 copies
  des deux.
- **Construire** l'image sur le serveur demande environ 0,6 Go de mémoire libre : sur un serveur de
  1 Go, prenez l'image publiée (`WIKI_IMAGE`) ou ajoutez du swap.

Comment c'est mesuré : [performance](docs/performance.md#sizing) (en anglais).

## Démarrage rapide

Il faut Docker avec le plugin Compose.

```sh
cp .env.example .env        # facultatif : chaque réglage a une valeur par défaut
docker compose up -d --build
docker compose logs web     # affiche le jeton d'installation
```

Ouvrez <http://localhost:8080/setup/>, saisissez le jeton, créez le compte administrateur et nommez
votre wiki. Pour le remplir avec un monde de démonstration d'une centaine de pages :

```sh
docker compose exec web python manage.py seed_demo
```

## Documentation

La documentation est en anglais : [sommaire](docs/README.md).

- [Installation](docs/installation.md) et [configuration](docs/configuration.md)
- [Écrire des pages](docs/writing-pages.md), [organiser le wiki](docs/organising.md),
  [cartes](docs/maps.md), [calendrier](docs/calendar.md), [campagnes](docs/campaigns.md),
  [apparence](docs/appearance.md)
- [Comptes et accès](docs/accounts.md)
- [Exploitation](docs/operations.md) (reverse proxy, sauvegarde, mise à jour) et
  [performances](docs/performance.md)
- [Journal des changements](CHANGELOG.md) et [feuille de route](ROADMAP.md) (en anglais)

## Comment il est fait

Je conçois Quillkeep, je décide de ce qui y entre et je relis chaque changement, mais l'essentiel du
code est écrit avec Claude Code, un assistant de programmation IA. Le monde de démonstration a été
fait de la même façon, son texte comme sa carte (dessinée en code) : il ne sert qu'à essayer l'outil.

Ce qui garantit le sérieux : plus de mille tests lancés à chaque commit, une
[politique de sécurité](SECURITY.md), l'audit des dépendances, et un vrai wiki de campagne qui
tourne dessus en production.

Il n'y a aucune IA dans le produit : rien n'est généré, rien n'est envoyé ailleurs, et votre monde
reste sur votre serveur.

## Assistance et contributions

- Une question ou une idée : ouvrez une **discussion** sur le dépôt.
- Quelque chose ne marche pas : ouvrez un **ticket** (le formulaire demande la version, affichée sur
  la page *État de l'instance* de l'administration).
- Un problème de sécurité : **n'ouvrez pas de ticket**, voir [SECURITY.md](SECURITY.md).
- Pour contribuer : [CONTRIBUTING.md](CONTRIBUTING.md) et le [code de conduite](CODE_OF_CONDUCT.md).

## Licence

[GNU Affero General Public License v3.0 ou ultérieure](LICENSE). Si vous exploitez une version
modifiée pour des tiers, vous devez leur en offrir le code source : le lien « Propulsé par » du pied
de page renvoie vers l'original, faites-le pointer vers le vôtre (`PROJECT_URL` dans
`app/quillkeep/settings/base.py`). Les composants
tiers sont listés dans [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Copyright (C) 2026 Raphael Boudin.
