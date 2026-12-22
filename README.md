# OpenSmash Ultimate Launcher

Ce launcher ouvre **OpenSmash.exe**, le launcher officiel d'**OpenSmash Ultimate** : Super Smash Bros. Ultimate en
version PC native (une recompilation du jeu Switch, projet
[OpenSmash-Ultimate/OpenSmash-Ultimate](https://github.com/OpenSmash-Ultimate/OpenSmash-Ultimate)).

Depuis la v0.4.0 (novembre 2026), OpenSmash.exe installe le jeu, le met à jour avec chaque version publiée et le
lance. Tout le monde reste ainsi sur la même version, ce que faisait ce launcher jusqu'au kit 4.5.

## Ce qu'il fait à chaque lancement

1. Il trouve ton dossier de jeu, celui qu'il avait installé.
2. Un dossier installé par le kit 4 est une copie git bloquée sur une ancienne version. Il le prépare pour que
   OpenSmash.exe puisse le mettre à jour : son `.git` est renommé `.git-kit4` (gardé) et son installeur devient celui
   de la dernière version. Tes fichiers du jeu, tes builds, ta sauvegarde et tes réglages restent en place.
3. Il met dans ce dossier l'OpenSmash.exe de la dernière version (vérifié avec son `.sha256`), puis il le lance.
   Sans dossier de jeu, OpenSmash.exe va dans tes Téléchargements, et son premier écran installe le jeu.
   Cet OpenSmash.exe est compilé chez toi, avec un onglet de plus : NILSIX TOOLS (voir plus bas). Il faut pour ça le
   SDK .NET 8 (ou plus récent). Si ton PC ne l'a pas, le kit télécharge celui de Microsoft une seule fois, pour lui
   seul : environ 300 Mo à télécharger, 750 Mo sur le disque (dans `%LOCALAPPDATA%\WindowSmash-setup\dotnet`), sans
   droits administrateur. La compilation télécharge aussi environ 100 Mo de paquets (380 Mo dans
   `%USERPROFILE%\.nuget\packages`).

La première fois, OpenSmash propose une mise à jour : accepte-la. Il met le jeu à jour et le recompile (de quelques
minutes à une heure). Ensuite, ouvre ce launcher ou OpenSmash.exe, comme tu préfères.

Nouveau joueur ? Le plus simple est de télécharger directement
[OpenSmash.exe](https://github.com/OpenSmash-Ultimate/OpenSmash-Ultimate/releases/latest/download/OpenSmash.exe) :
voir le [guide d'installation](https://github.com/OpenSmash-Ultimate/OpenSmash-Ultimate/blob/main/docs/INSTALL.md).
Il te faut ton jeu en 13.0.5, ton `prod.keys`, et environ 60 Go libres.

Le double boot (option 8, OpenSmash = ssbu-recomp) n'existe plus : une installation ssbu-recomp reste sur ton disque
et se lance avec ses propres fichiers.

## NILSIX TOOLS : la synchro des mods

L'onglet NILSIX TOOLS se trouve entre COMPETITIVE et PARAMÈTRES. Il est compilé depuis les sources de la version
publiée d'OpenSmash, avec la même version : le jeu ne change pas, et tu restes compatible en ligne avec ceux qui ont
l'OpenSmash.exe normal. Si la compilation échoue (pas d'internet, disque plein), tu gardes l'OpenSmash.exe normal, et
le kit réessaie à son prochain lancement.

Pour jouer en ligne avec des mods, il faut exactement les mêmes des deux côtés. Entre deux personnes qui ont NILSIX
TOOLS, ça se fait sans fichier.

### Les amis : sans fichier à envoyer

1. Dans NILSIX TOOLS, clique sur **SE CONNECTER AVEC DISCORD** : ton navigateur s'ouvre, clique sur Autoriser. Ton
   ami fait pareil de son côté.
2. **AJOUTER UN AMI** : tape son pseudo Discord (son nom d'utilisateur, pas son surnom). Il accepte dans son launcher.
3. **SYNCHRO** lui envoie ta liste de mods : s'il accepte, il a exactement les mêmes mods que toi. **FUSION** ajoute tes
   mods activés aux siens : s'il accepte, le résultat te revient et s'applique tout seul chez toi.

La demande s'affiche en bas à droite de son launcher, sur toutes les pages. S'il est hors ligne, elle l'attend 7 jours.
Rien ne démarre pendant une partie. Les règles et les codes sont ceux des fichiers, décrits plus bas.

Ce que garde le serveur des amis : ton identifiant, ton pseudo et ton nom Discord, tes amis, et les listes de mods en
attente (des noms et des numéros GameBanana, jamais de fichier). Pas d'e-mail, pas de mot de passe, pas de message
Discord : l'autorisation Discord sert une seule fois, à la connexion, et n'est gardée nulle part. N'accepte en ami que
des personnes que tu connais : elles pourront te proposer des mods. **DÉCONNEXION** propose aussi de supprimer ton compte
de ce serveur, avec tes amis et tes demandes.

### Avec un fichier

Le bouton **FICHIERS** (en haut à droite) ouvre l'ancienne page. Elle sert aussi avec quelqu'un qui n'a pas NILSIX
TOOLS :

1. Dans NILSIX TOOLS, clique sur **CRÉER LE FICHIER**. Ses étapes s'affichent dans la barre en bas, comme les tâches
   d'OpenSmash. D'abord, tes mods qui ont une version plus récente sur GameBanana sont mis à jour tout seuls : même
   dossier, même activation, même place dans l'ordre (pas les autres fichiers de leur page : un ajout, une variante
   ou la version d'un autre jeu). Puis `Synchro mods - <ton nom>.bat` est créé dans le dossier `Synchro mods` de ton
   dossier OpenSmash et s'affiche dans l'Explorateur, avec un code (par exemple `8809-8748`). Le journal liste aussi
   les conflits entre tes mods. **VOIR LE FICHIER** le montre à nouveau (le plus récent).
2. Envoie ce fichier à la personne qui joue avec toi. Elle double-clique dessus : son OpenSmash se ferme tout seul,
   puis se rouvre à la fin. Elle n'a pas besoin de ce launcher : OpenSmash suffit. Si Windows bloque un fichier
   téléchargé : « Informations complémentaires », puis « Exécuter quand même ». Si le jeu est lancé, le fichier
   demande de le fermer d'abord (une partie n'est jamais coupée) ; une compilation en cours est attendue 30 secondes.
3. Le fichier installe tes mods depuis GameBanana, aux mêmes versions que les tiens. Il active ceux que tu as activés
   et désactive les autres, dans ton ordre. Il met les mêmes plugins, puis applique les mods. Il fait ensuite ce que
   fait REFRESH PLUGIN dans OpenSmash (les plugins des movesets compilés, puis un démarrage test du jeu) : Jouer ne le
   demande plus. Un `._plugin.nro` (un reste de Mac dans le zip d'un mod, qui bloquait les plugins de tous les mods)
   est renommé `._plugin.nro.mac` ; le code en ligne ne change pas.
4. À la fin, elle doit voir **SYNCHRO OK** et le même code que toi. Sinon, le fichier dit ce qui diffère.

Ses mods que tu n'as pas sont désactivés, jamais supprimés. Un de ses dossiers qui porte le nom d'un de tes mods mais
contient d'autres fichiers est remplacé par le tien si c'est le même mod GameBanana (une autre version), sinon renommé
« (ancien) » et désactivé. Un mod qui ne vient pas de GameBanana ne peut pas être téléchargé : le fichier le signale.

Quand CRÉER LE FICHIER a mis des mods à jour, le code change : renvoie le nouveau fichier à la personne qui joue avec
toi.

### La fusion : les mods des deux

**CRÉER UNE FUSION** ajoute tes mods à ceux de la personne qui joue avec toi, sans désactiver les siens :

1. Clique sur **CRÉER UNE FUSION**. Comme pour CRÉER LE FICHIER, tes mods sont d'abord mis à jour depuis GameBanana.
   `Fusion mods - <ton nom>.bat` est créé dans le dossier `Fusion mods` de ton dossier OpenSmash et s'affiche. Seuls
   tes mods activés en font partie. **VOIR LE FICHIER DE FUSION** le montre à nouveau.
2. Envoie-le. Elle double-clique dessus (son OpenSmash se ferme tout seul). Ses propres mods activés sont mis à jour depuis
   GameBanana, puis tes mods s'ajoutent aux siens. Les siens gardent leur activation, sauf une autre version d'un de
   tes mods : elle est désactivée (gardée) et c'est la tienne qui sert. Les plugins des deux restent, et ceux des
   movesets sont rafraîchis comme pour une synchro.
3. À la fin, elle voit **FUSION OK**, avec la liste des conflits (ceux entre ses mods et les tiens d'abord). Ses mods
   passent après les tiens dans l'ordre, donc ce sont eux qui gagnent un conflit. Un fichier
   `Synchro mods - <son nom>.bat` est créé dans le dossier `Synchro mods` de son dossier OpenSmash et s'affiche
   (OpenSmash ne se rouvre pas : le fichier reste devant).
4. Elle te le renvoie et tu double-cliques dessus (ton OpenSmash se ferme tout seul). Tu reçois ses mods dans le même
   ordre, puis **SYNCHRO OK** et le même code des deux côtés.

Un de ses mods qui ne vient pas de GameBanana doit être copié à la main dans ton dossier `mods` : le fichier le
signale.

### La recherche dans la page MODS

Le launcher compilé avec NILSIX TOOLS ajoute aussi une barre de recherche et un filtre **TOUS / ACTIVÉS / DÉSACTIVÉS**
au-dessus de la liste des mods installés, dans la page MODS :

- La recherche trouve un mod par son nom, sa partie, sa variante, son auteur, sa catégorie ou sa description. Les
  majuscules et les accents ne comptent pas (`ecran` trouve « Écran »). Avec plusieurs mots, il faut tous les mots.
- Un pack (des parties, ou des couleurs au choix) s'affiche en entier dès qu'une de ses parties correspond : son
  interrupteur agit toujours sur tout le pack.
- ACTIVÉS montre les mods dont au moins une partie est activée. DÉSACTIVÉS montre ceux dont au moins une partie est
  désactivée (pour un pack de couleurs, qui n'en active qu'une : quand aucune ne l'est).
- `INSTALLED (3 / 69)` : 3 mods affichés sur 69.
- **Ctrl+F** met le curseur dans la recherche. **Échap** l'efface, puis rend les touches à la page, comme Entrée et
  Flèche bas. Pendant que tu écris, Suppr efface une lettre, jamais un mod.

### MOD ONLY : seulement les persos moddés

Les flèches **<** et **>** à côté du bouton Jouer passent de **JOUER** à **MOD ONLY** puis à **VANILLA**. Le mode
choisi est gardé pour la fois suivante.

MOD ONLY lance le jeu avec tes mods activés, mais l'écran de sélection ne montre que :

- les nouveaux persos (ceux qu'ajoute The CSK Collection, ou un mod qui apporte sa propre liste de persos) ;
- les persos du jeu dont un mod activé change les coups avec un plugin (un moveset, par exemple Sonic Re-Imagined) ;
- Aléatoire.

Un skin seul (sans plugin) ne compte pas, ni le perso dont un nouveau perso prend les slots en plus (Captain Falcon
pour Vegito). Si aucun mod activé n'ajoute de perso ni de moveset, le jeu ne se lance pas et un message le dit.

- Le JOUER ou VANILLA suivant remet tous les persos (la barre APPLYING MODS s'affiche une fois).
- Changer de mods dans le menu du jeu remet tous les persos au redémarrage du jeu. Le raccourci qui lance le jeu
  directement (sans le launcher) garde l'écran du dernier lancement.
- En ligne, MOD ONLY ne joue qu'avec quelqu'un qui est aussi en MOD ONLY, avec les mêmes mods : la liste de mods
  que le jeu échange compte `.characters` en plus. Contre quelqu'un en JOUER, le jeu plantait au début du match
  (kit 5.12) ; depuis 5.13, les deux jeux ne se voient plus comme ayant les mêmes mods. Le code de synchro et les
  fichiers de synchro ne changent pas.

### Les mises à jour

Avec NILSIX TOOLS, ce launcher ne sert qu'à installer : ensuite, ses raccourcis (Bureau, menu Démarrer) ouvrent
directement OpenSmash.exe, qui se met à jour tout seul. Il n'en garde qu'un par dossier : ses autres raccourcis
(« Smash Ultimate (...) ») sont supprimés, et tous quand le dossier a déjà le sien vers OpenSmash.exe (par exemple
« OpenSmash » dans le menu Démarrer).

- Une nouvelle version d'OpenSmash : OpenSmash la propose comme d'habitude. Si tu acceptes, son nouveau launcher est
  compilé chez toi avec l'onglet NILSIX TOOLS (de 30 secondes à quelques minutes), puis OpenSmash redémarre et met le
  jeu à jour.
- Une nouvelle version de NILSIX TOOLS : OpenSmash la cherche à chaque démarrage, en arrière-plan, et la compile
  (environ une minute). Ensuite il se ferme et se relance tout seul avec elle, dès que rien ne serait coupé : pas de
  partie lancée, pas de tâche dans la barre du bas, pas de question ouverte, fenêtre pas réduite. Si tu as lancé une
  partie avant la fin, elle sert au démarrage suivant. L'état s'affiche à droite du journal, dans l'onglet.
- Si la compilation échoue (par exemple quand OpenSmash a changé une partie du code dont l'onglet a besoin), OpenSmash
  prend son launcher normal, sans l'onglet, et les raccourcis redeviennent ceux d'avant. Il retente la compilation à
  chaque lancement, jusqu'à ce que le kit soit corrigé. Le détail est dans
  `%LOCALAPPDATA%\WindowSmash-setup\nilsix-launcher\update.log`.

## Ça ne marche pas ? Le diagnostic

Fais un clic droit sur [Diagnostic OpenSmash.bat](https://github.com/Nilsix/WindowSmashLauncher/raw/main/Diagnostic%20OpenSmash.bat),
puis « Enregistrer le lien sous… », et double-clique sur le fichier. Si tu as ce launcher, il est déjà là :
`%LOCALAPPDATA%\WindowSmashLauncher\Diagnostic OpenSmash.bat`. Si Windows le bloque : « Informations
complémentaires », puis « Exécuter quand même ».

En une minute environ, il écrit `Diagnostic OpenSmash.txt` sur ton Bureau, avec en haut ce qui semble ne pas aller.
Envoie ce fichier à Nilsix.

Il ne change rien. Il lit ton PC (Windows, processeur, RAM, carte graphique, disques), l'état du dossier du jeu,
d'OpenSmash.exe et de NILSIX TOOLS, tes réglages et ta liste de mods. Il vérifie aussi l'accès aux sites dont les mises
à jour ont besoin, et lit la fin des journaux d'OpenSmash et de son dernier rapport. Il ne lit jamais tes clés
(`prod.keys`), les fichiers du jeu, ta connexion au compte ou à Discord, ni les fichiers `.dmp`. Ton nom d'utilisateur
Windows, le nom du PC et les adresses IP publiques sont masqués dans le rapport.

## Pour les développeurs

- `OpenSmash Ultimate Launcher.bat` : l'amorce (Git, clone et mise à jour de ce dépôt, redémarrage, puis le kit).
  `WindowSmash Launcher.bat` et `OpenSmash Launcher.bat` en sont des copies identiques : les anciens launchers se
  mettent à jour depuis le fichier de leur nom (garder les trois identiques).
- `kit/ws_setup.ps1` : le kit 5, qui passe la main à OpenSmash.exe (PowerShell 5.1, UTF-8 avec BOM et CRLF).
- `kit-opensmash/os_setup.ps1` : renvoie vers `kit/ws_setup.ps1` (pour les anciennes amorces OpenSmash).
- `kit/nilsix_launcher.ps1` : compile OpenSmash.exe avec la page NILSIX TOOLS, à partir de l'archive des sources du
  commit de la version publiée (téléchargée sur GitHub). Il ajoute 8 points d'accroche dans `OpenSmash.Launcher` ; si
  l'un d'eux a changé en amont, rien n'est compilé et l'OpenSmash.exe publié est mis à la place. Trois autres
  accrochent la recherche de la page MODS (`BuildModLines`, la ligne INSTALLED, `PaintHeader`) : si l'un d'eux a
  changé, aucun des trois n'est mis, et le launcher est compilé sans la recherche. Cinq autres font MOD ONLY (les
  modes de `CycleLaunchMode`, `LoadLaunchMode`, l'appel de `PrepareModsForLaunch` dans Play, le texte des deux boutons
  Jouer, la largeur de celui de l'en-tête) : même règle, tous ou aucun.
  `%LOCALAPPDATA%\WindowSmash-setup\nilsix-launcher\record.json` évite de recompiler quand rien n'a changé.
  OpenSmash.exe le lance aussi comme script, avec les fichiers du kit téléchargés sur GitHub : à chaque démarrage, et à
  la place de sa propre mise à jour (`nilsix_launcher.ps1 <dossier> [<version> <commit>]` ; code de sortie 0 = déjà
  compilé, 10 = compilé à l'instant, 1 = pas compilé). `Set-NilsixShortcuts` fait ouvrir OpenSmash.exe aux raccourcis
  du .bat et n'en garde qu'un par dossier (il repasse à chaque démarrage réussi) ; `Restore-NilsixShortcuts` les remet
  comme avant, les supprimés compris (`nilsix-launcher\shortcuts.txt` : une ligne par raccourci, `removed` en 6e champ).
- `kit/nilsix/LauncherForm.Nilsix.cs` : la page NILSIX TOOLS, dessinée avec les mêmes fonctions que les autres pages,
  ses mises à jour (la vérification au démarrage, `NilsixReplaceLauncherAsync`) et la recherche de la page MODS
  (`NilsixModsShown` filtre la liste, `PaintNilsixModSearch` dessine le champ et le filtre, `NilsixSearchPlace` y pose
  la zone de texte ou la cache). `NILSIX_KIT_URL` (par exemple
  `file:///D:/WindowSmashLauncher/kit/`) remplace GitHub pour les tests.
- `kit/mods_sync.py` : `make` écrit le fichier .bat, qui contient ce script et la liste des mods. Sur l'autre PC, `sync`
  fait la synchro puis la vérifie (`check` vérifie seulement). Le code est calculé sur la liste de mods que le jeu
  échange en ligne (`runtime/net_relay.c`) ; la vérification compare aussi l'ordre des mods et les plugins (sauf
  `libstage_alts.nro` et `libstage_config.nro`, ceux de HDR : ils restent dans `skyline\plugins` une fois HDR installé, mais Jouer ne
  les lance pas sans HDR). Les étapes
  de `make` vont dans la barre en bas d'OpenSmash (lignes `PROGRESS <0 à 1, ou -1> <texte>`, `SetLoad`).
  `make --fuse` écrit un fichier de fusion (`"mode": "fuse"` dans la liste, mods activés seulement) ; son `sync`
  écrit le fichier de retour. Les fichiers vont dans `<--out>\Synchro mods` ou `<--out>\Fusion mods` (en anglais
  `Mods sync`, `Mods fusion`) ; sans `--out`, dans le dossier OpenSmash (`--tree`). `--show` affiche le fichier écrit
  dans l'Explorateur (le .bat le passe à `sync`). Le .bat ferme OpenSmash comme sa croix (`CloseMainWindow`), et refuse
  si le jeu tourne. Après avoir appliqué les mods, `sync` fait les étapes de `os_mods.py refresh` (`refresh_plugins`)
  quand `skyline.plugin_refresh_reason` en donne une raison. Depuis le kit 6.2, `gb_install` télécharge jusqu'à 8 morceaux à la fois (les serveurs de fichiers de
  GameBanana vont de 0,1 à 9 Mo/s, et un téléchargement coupé reprend où il en était), dézippe pendant ce temps, et garde
  les mods déjà téléchargés dans `dump/mods_sync` si OpenSmash est fermé avant la fin. `--bar` met les étapes de `sync`
  dans la barre du launcher. `modonly` (MOD ONLY, lancé par Play après l'apply)
  réécrit `mods/.characters/ui/param/database/ui_chara_db.prc` : les persos du jeu qui ne sont ni Aléatoire ni le
  combattant d'un moveset passent à `disp_order` -1 et `can_select` faux, comme les lignes cachées du jeu (`disp_order` -1 seul les laissait à l'écran, 5.12-5.13). Les mêmes lignes vont aussi dans `mods/.characters/database/nilsix_modonly.json` (`character_database_entries`, la base JSON de The CSK Collection) : le vrai plugin refait l'écran de sélection à partir des lignes du jeu et ignorait le fichier. Un `ui_chara_db.prcxml` qui ne fait que modifier une ligne du jeu (Diluc : `color_num`) ne compte pas comme un nouveau perso. Il écrit `dump/mods/nilsix_modonly.json`, qui fait refaire l'apply
  au lancement suivant dans un autre mode (`NilsixModOnlyUndo`), et ajoute `.characters` à la liste de
  `dump/mods/applied.json`, d'où `runtime/net_relay.c` tire la liste de mods en ligne (l'apply suivant l'enlève ;
  `make` et `report` l'ignorent). Code de sortie 3 : rien à montrer, la raison affichée.
- `friends-server/` : le serveur des amis (kit 6.0), un Worker Cloudflare et une base D1, sur le plan gratuit. Il
  passe les listes de `mods_sync.py` (`make --out <fichier>.json`) entre deux launchers amis. La connexion Discord (PKCE,
  sans clé secrète) se fait dans `LauncherForm.Nilsix.cs`, retour sur `http://127.0.0.1:47831/callback` ; le serveur
  vérifie le jeton d'accès auprès de Discord et donne au launcher le sien, gardé dans
  `%LOCALAPPDATA%\WindowSmash-setup\nilsix-friends.txt`, chiffré par Windows pour ce compte
  seulement depuis le kit 6.1 (le serveur n'en a que le SHA-256). `checked` (`mods_sync.py`)
  refuse une liste reçue qui sortirait du dossier `mods`. Un point d'accroche de plus (`PaintStatus`) affiche les
  demandes sur toutes les pages. Tests : `test.mjs` ; `NILSIX_FRIENDS_URL` et `NILSIX_FRIENDS_FILE` changent le serveur
  et le fichier du jeton.
- `Diagnostic OpenSmash.bat` : le diagnostic, un script PowerShell entre `#@@BEGIN diag.ps1` et `#@@END diag.ps1`
  (CRLF, en-tête ASCII). `OPENSMASH_DIAG_OUT` change le fichier écrit, `OPENSMASH_DIAG_QUIET=1` n'ouvre pas
  l'Explorateur.
