# Changements

Format inspiré de « Keep a Changelog ». Le détail de chaque évolution est dans [`docs/journal/`](./docs/journal/README.md).

## Non publié

### Ajouté
- Le Système 1 : de petits décideurs lisent l'empreinte que la mémoire calcule déjà pour chaque message, et répondent en une milliseconde à dix questions du chat (apprendre ? sensible ? chercher dans la bibliothèque ? etc.). Ils sont appris sur des phrases inventées (`laya/`) et livrés avec le moteur (130 Ko). Un message déjà lu récemment n'est plus relu par EmbeddingGemma.
- Les souvenirs « personnels » (santé, argent, adresse, numéros d'identité…) : marqués dans la page Mémoire, où la marque se pose ou se retire à la main, et envoyés au modèle seulement quand la question en parle, jamais d'office avec le profil (sauf épinglés). Un message personnel donne des souvenirs marqués.
- Les souvenirs de quelques jours (« j'ai rendez-vous chez le dentiste jeudi », « j'ai la grippe ») s'effacent seuls : trois jours après le jour dit, ou une semaine après sans date ; jamais un souvenir épinglé. Le Système 1 décide la durée de chaque fait extrait, pas du message entier : dans « je suis végétarien et j'ai rendez-vous jeudi », seul le rendez-vous passe. La date est tenue par le code : le modèle d'extraction reçoit la date du jour et rend le jour dit (AAAA-MM-JJ) ; dans le contexte, le souvenir porte « demain », « dans 2 jours » ou « passé ». La page Mémoire dit quand un souvenir s'efface. La conversation reste dans la bibliothèque. Une date passée depuis plus d'une semaine (« j'ai quitté Lyon en septembre »), c'est de l'histoire : le souvenir reste. Le modèle d'extraction retient les rendez-vous à venir et les numéros de papiers d'identité (marqués personnels), qu'il écartait.
- Quand un message contredit peut-être un souvenir (« embauché chez Free » alors que Jarvis sait « Orange »), Jarvis le demande dans sa réponse (« Tu as quitté Orange ? ») et garde l'ancien souvenir en attendant ; la réponse, même un simple « oui », tranche. Le Système 1 compare le message au souvenir le plus proche : un changement net remplace l'ancien (même si le modèle d'extraction l'oublie), un ajout le garde (même si le modèle voulait le remplacer). Une supposition (« je crois que je suis allergique ») ne devient pas un souvenir, et Jarvis demande de préciser ; un fait général douteux, il le vérifie ou dit ce qu'il en sait.
- Le contexte n'envoie plus au modèle que ce qui sert à la question. Quand la réponse est la même pour tout le monde (« Qui a écrit Les Misérables ? »), rien de ce que Jarvis sait de toi ne part, sauf ce que tu as épinglé. Les anciennes conversations ne sont fouillées que quand la demande y renvoie (« reprends le script d'hier ») : une longue conversation sans rapport n'entre plus dans le contexte. Une question sur toi (« où j'habite ? ») va à la mémoire ; si elle ne trouve rien, la bibliothèque est fouillée en secours. Dans le doute, tout est cherché, comme avant.
- « Oublie que j'habite à Lyon » : Jarvis dit ce qu'il oublie, et l'efface juste après sa réponse ; « oublie ça », il demande quoi. Il faut deux clés : le Système 1 qui y voit une demande d'oubli (ou la demande dite en toutes lettres, « oublie le mac »), et le modèle d'extraction qui nomme les souvenirs visés, parmi ceux qu'on lui montre. Quand rien n'est effacé, Jarvis ne dit pas que c'est fait. « Oublie tout ce que tu sais sur moi » : Jarvis demande de confirmer, et seul un « oui » franc au message suivant efface les faits, préférences, profil et le graphe (pas la carte de la machine ni les impasses) ; toute autre réponse annule.
- Le résumé des conversations : quand tu changes de sujet, demandes un récapitulatif ou finis la séance (le Système 1 le repère), ou quand la conversation dépasse environ 4 000 jetons, Jarvis résume ce qui précède après sa réponse. Le résumé reprend le précédent et part au modèle avec les messages récents : ce qui ne tient plus dans le contexte n'est plus perdu.
- Pour une tâche lourde (architecture, bug rare, preuve, plan sur des semaines), un bouton sous la réponse propose de la refaire avec un modèle plus fort (« Tâche lourde : refaire avec Muse Wonder »). Il propose, tu choisis : jamais de changement tout seul. Le code vérifie qu'un modèle plus fort est configuré, en état de répondre, et autre que celui du chat ; chaque message est jugé seul, donc il repropose quand c'est utile.
- Tes consignes pour Jarvis (« réponds court, une idée à la fois »), en haut de la page Mémoire : envoyées avec chaque message, jamais comparées, oubliées ni réécrites par la mémoire.
- La recherche de l'Historique trouve aussi par le sens : « cuire une volaille au four » retrouve la conversation du poulet rôti, sans ces mots. Chaque phrase des longues réponses a son vecteur, ta demande devant : un détail noyé dans une longue réponse se retrouve. Au banc d'essai (`engine/tools/history_bench.py`, 27 conversations et 57 questions inventées), la bonne conversation est la mieux classée 42 fois sur 43, contre 39 avec un seul vecteur par échange ; avec le seuil de 0,74, la vraie recherche la donne en tête 41 fois sur 43 (`engine/tools/history_check.py`), et 12 recherches sans réponse sur 14 restent vides. Les résultats sont rangés par pertinence, l'aperçu montre le passage trouvé, et « par le sens » signale un résultat qui ne contient pas les mots tapés (`via` dans `GET /v1/conversations?q=`). Par les mots, tous les mots tapés doivent être dans un même message : un seul suffisait. Au démarrage, les longues réponses passées reçoivent leurs phrases, en tâche de fond.
- Depuis Telegram, `/nouveau` (alias `/clear`) fait repartir de zéro au message suivant, sans effacer l'ancienne conversation, et `/historique` propose les dix dernières conversations en boutons (titre, date, app ou Telegram) : un appui reprend celle choisie et rappelle ses derniers messages. Les trois commandes sont dans le menu du bot.

### Modifié
- Un long souvenir est aussi cherché phrase par phrase : un texte qui mêle plusieurs faits est trouvé dès qu'une de ses phrases colle à la question (un profil de 155 mots sortait sous le seuil de pertinence). Un long texte écrit à la main n'est jamais réécrit par Jarvis : il demande, et on le corrige soi-même dans la page Mémoire ; un souvenir court se remplace comme avant.
- Un secret donné en clair (mot de passe, PIN, CVV, IBAN, clé, code de porte…) n'est jamais gardé en mémoire : quand le Système 1 le repère avec assurance, ou qu'un mot comme « mot de passe » l'appuie, même mêlé à un fait, aucun souvenir n'est extrait du message. Un numéro de carte bancaire ou un IBAN est un secret dans tous les cas. Mesuré : les 23 secrets des phrases de test et des vrais messages repérés, 2 fausses alertes au lieu de 6 ; « mon opérateur, c'est Orange » ou un numéro de passeport ne passent plus pour des secrets.
- Jarvis ne demande plus au modèle d'extraire des souvenirs d'un message quand le Système 1 est sûr qu'il n'y a rien à retenir (une question, une tâche, un bavardage) : c'est ce qui le faisait retenir n'importe quoi. Dans le doute, le modèle décide comme avant.
- La mémoire cherche par le sens avec EmbeddingGemma 2 (sa partie texte, en q4, sur la machine) au lieu de multilingual-e5-small, et aussi en « Tout Meta », qui n'utilisait qu'un hachage de mots. Au banc d'essai en français : 18 bonnes réponses sur 21 au lieu de 12 (e5) et 6 (hachage), en 110 ms par question. Au premier démarrage, le modèle est téléchargé (207 Mo), les souvenirs sont revectorisés, puis les anciennes conversations, en tâche de fond.
- Les seuils qui dépendent du modèle de sens (pertinence d'un souvenir, doublon, demande répétée, poids d'une correspondance par les mots) sont mesurés pour EmbeddingGemma 2 et réunis dans `ojarvis.memory.calibration`.
- Le contexte retrouve aussi tes anciennes conversations par une phrase des longues réponses, comme la recherche de l'Historique, et prend son seuil (0,74 au lieu de 0,71). Un échange trouvé par une phrase n'envoie au modèle que ta demande et ce passage, avec la phrase d'avant et celle d'après, au lieu des 600 premiers caractères de l'échange, où le détail manquait souvent. Au banc d'essai (`engine/tools/context_bench.py`, sur le corpus inventé de l'Historique) : la bonne conversation arrive 41 fois sur 43 au lieu de 37, le détail demandé 11 fois sur 12 au lieu de 7, avec 21 % de texte en moins.

### Corrigé
- Le détail « N souvenirs utilisés » sous une réponse, et la proposition d'un modèle plus fort, ne disparaissent plus à la fin de la réponse, quand la conversation se recharge.
- Une question que Jarvis a posée (« Tu as quitté Orange ? », « tout effacer ? ») survit à un redémarrage du moteur : elle est gardée avec la conversation.
- Jarvis ne répond plus « je ne garde pas ton numéro de passeport » quand il le range à part : avant d'écrire, il sait ce que la mémoire fera du message (un secret n'est jamais gardé, une info personnelle est rangée à part).

### Sécurité
- Dépendances mises à jour après de nouvelles alertes : react-router 8.5.4 dans l'interface (déni de service, pollution de prototype) ; filelock 4.5.3, opentelemetry-api 1.45.2 et soupsieve 4.1.5 dans le moteur ; cookie 0.18.4, serde_json 1.0.157 et url 2.5.9 dans la coque Tauri.

## 1.4.0 — 2 novembre 2026

### Ajouté
- L'accueil du premier lancement : tout ce que Jarvis demandera, demandé d'un coup, étape par étape (clés de Meta et de Baseten, profil « Tout Meta », contrôle du PC et accords de GNOME pour l'écran et le pointeur, voix de Meta, extension Chrome, terminal). On peut le passer et le revoir (Réglages › Démarrage).
- Un modèle choisi pour un message (`model` dans `/v1/chat`), essayé avant les autres : c'est la commande « /modele » d'O-jarvis Shell.
- Un élément de page qui porte le même nom qu'un autre (« Commenter » sous chaque post) dit dans quel bloc il est (`zone`) : Jarvis vise le bon.
- L'événement `writing` du chat : le modèle commence un appel d'outil, dont les arguments (un fichier entier, parfois) suivent. O-jarvis Shell s'en sert pour ne plus sembler figé.

### Modifié
- En « Tout Meta », Réglages › Contrôle du PC dit que l'écran est lu en ligne, par Muse Spark, au lieu de proposer un choix sans effet.
- Une réponse peut écrire jusqu'à 262 144 jetons avec Meta et Baseten (4 000 avant) : Meta n'impose que sa fenêtre de 1 048 576 jetons, et l'on ne paie que ce qui est écrit. Les autres fournisseurs gardent leur maximum ; une réponse dite à voix haute, 1 000 jetons.
- Avant sa validation, Jarvis parle d'un plan au conditionnel, jamais d'une action comme faite ; pour une tâche en plusieurs gestes, il propose tout le plan d'un coup, plutôt qu'un plan par geste.
- La brièveté demandée aux réponses ne vaut plus pour les fichiers : une page ou du code écrit par Jarvis est complet et soigné. Un site demandé à Muse Wonder sortait tassé en 4 Ko.

### Corrigé
- `/v1/status` ne compte plus les abonnés internes du moteur dans `stream_clients` : en quittant, O-jarvis Shell disait toujours « L'app utilisait ce moteur », même app fermée.
- Le `.deb` recommande GStreamer (`gstreamer1.0-tools`, `-pipewire`, `-plugins-good`) et `ffmpeg` : sans eux, sur un Ubuntu neuf, le partage d'écran et les extraits filmés échouaient.
- Une demande en anglais reçoit une réponse en anglais : le moteur le dit au modèle (Muse Wonder répondait en français, le reste du contexte l'étant) ; une relance courte (« Continue. ») garde la langue de la demande.

## 1.3.0 — 2 novembre 2026

### Modifié
- O-jarvis Shell, le travail du hackathon Meta (mode shell, Jarvis dans Chrome, clics et partage d'écran, voix et transcription de Meta, profil « Tout Meta », relecteur de code), vit désormais dans son propre dépôt : [octavebahoun/o-jarvis-shell](https://github.com/octavebahoun/o-jarvis-shell). Il se branche sur le moteur par `ojarvis.extension` ; O-jarvis marche sans lui, et le `.deb` embarque les deux.

### Ajouté
- `ojarvis.extension` : le point unique où une extension reçoit les services du moteur et y ajoute ses outils, ses routes et ses voix.
- Réglages : une barre des sections, une seule section affichée à la fois.
- `ojarvis.testing` : le moteur simulé des tests (fixtures pytest, fournisseurs et pièces vocales factices), pour les extensions aussi.

## 1.2.1 — 1er novembre 2026

### Modifié
- Nouveau design du mode shell : un accueil (dossier et branche git, modèles Meta, commandes), l'invite « dossier branche ❯ », « ◆ Jarvis » et son modèle en tête de chaque demande, la réponse en retrait coupée aux mots (gras, code et blocs de code rendus), les plans en cartes avec un badge de niveau, la durée et le coût de chaque demande.

### Sécurité
- Le classement des commandes du mode shell ne prend plus pour des lectures des écritures ou du code lancé : `find -exec`, `ip netns exec`, `sort -o`, `uniq` ou `xxd` vers un fichier, les lanceurs (`setsid`, `flock`, `taskset`, `watch`, `script`…), les programmes du dossier courant, `git switch -f`, `git rm`, `git branch -D` ; une recherche récursive trop profonde pour être vérifiée demande ta validation.
- « Toujours pour cette session » ne s'applique plus à une installation de paquets (`npm install`, `pip install`, `cargo install`…).
- Depuis Telegram ou une automatisation, Jarvis ne lit plus tes onglets de Chrome et n'y agit plus.

## 1.2.0 — 1er novembre 2026

Le travail du Meta Global AI Developer Hackathon (détail dans [`HACKATHON.md`](./HACKATHON.md)).

### Ajouté
- Profil « Tout Meta », par défaut : rien que des modèles de Meta (Muse Spark, Muse Spark Open, Muse Wonder, Muse Voice Transcribe, voix MMS, SAM 3.1), secours compris.
- Mode shell : Jarvis dans le terminal (`o-jarvis-shell`), avec la voix (`/voix`), les plans validés, les mesures avant/après et le partage d'écran (`/partage`).
- Voir Jarvis agir : le navigateur de Jarvis filmé dans l'app, bouton « Arrêter ».
- Clics dans les applications du bureau : SAM 3.1 encadre, Muse Spark choisit et vérifie, le portail de GNOME clique.
- Partage d'écran en direct et extraits filmés, regardés par Muse Spark.
- Jarvis dans Chrome : panneau latéral, lecture de l'onglet, actions validées ou « sans demander » par site, secours visuel avec SAM 3.1, extension branchée en arrière-plan pour le terminal, l'app et la voix.
- Jarvis répond dans la langue de la question ; voix MMS anglaise de Meta.
- Avatar « masque cybernétique » et écran de démarrage qui attend le moteur (merci Dxne-Dev).

### Corrigé
- Un message sans mot (« ok ») ne fait plus échouer la recherche par le sens : Jarvis ne répondait plus du tout.
- L'app, le terminal et le panneau de Chrome se partagent un seul moteur, et rejoignent celui qui tourne quand le leur s'arrête.

## 1.1.0 — 24 octobre 2026

### Ajouté
- Suite de 44 scénarios par niveaux (`engine/tools/scenarios.py`), joués avec le vrai modèle ; résultats dans `docs/scenarios.md`.
- Avec le contrôle du PC, Jarvis ouvre une adresse web dans ton navigateur (une pull request, par exemple), après ta validation. Seules les adresses http et https passent.
- Réglages › Modèles locaux : pour une connexion faible, chaque modèle se télécharge à la main dans le navigateur puis s'importe ; Jarvis reconnaît chaque fichier à son empreinte, même renommé (#43).
- En ligne, l'écran est lu par la vision de DeepSeek (`deepseek-v4-flash-vision-exp`, environ 1 s), avant OpenRouter ; la lecture locale reste le choix par défaut.

### Corrigé
- Un téléchargement de modèle coupé reprend là où il s'était arrêté, avec plusieurs essais, au lieu de repartir de zéro (#43).
- Sur Ubuntu 24.04, la voix démarre : si PortAudio ne voit pas le micro anti-écho ou le micro choisi, Jarvis prend le micro par défaut au lieu de planter. L'erreur de la voix dit aussi sa vraie cause.
- Jarvis ne demande plus « tu confirmes ? » avant de proposer un plan : le plan est la confirmation.
- Un plan annoncé mais jamais proposé est maintenant proposé pour de vrai.
- Les chemins que Jarvis lit commencent par `~/` : plus de confusion, et ton nom d'utilisateur ne part plus vers le modèle.
- Le compte rendu d'un plan est dans la conversation dès que le plan est fini.
- L'identifiant d'une automatisation est donné dès sa création.
- Lister un dossier qui n'existe pas encore n'arrête plus un plan.
- Le compte rendu d'un plan ne met plus en doute ce que Jarvis vient de faire, et il ne s'affiche plus deux fois.
- À chaque tour, Jarvis lit l'état réel des plans de la conversation : il ne nie plus une action faite.
- Lancé depuis le dépôt, le moteur lit le `.env` du dépôt : une clé ajoutée après coup (Groq) arrive au trousseau.
- Sur Telegram, un vocal sans clé Groq dit où l'ajouter ; un refus de capture d'écran dit qu'il vient de GNOME.
- Un outil d'intégration au nom inventé (GitHub, Notion…) est refusé tout de suite, avec la liste des vrais noms, au lieu d'entrer dans un plan qui échoue.

## 1.0.0 — 16 octobre 2026

Première version complète.

### Parler à Jarvis
- Fenêtre avec la sphère animée (6 états), conversation en flux, historique cherchable, markdown.
- Voix : « Hey Jarvis » reconnu en local, transcription Groq (français imposé) avec relais, voix Cartesia ou Piper, interruption en parlant, relance sans mot de réveil, sous-titres ; réponse parlée en moins de 2 s (médiane mesurée).
- Mémoire : faits, préférences et profil visibles et modifiables ; recherche par le sens et par les mots ; moteur de contexte avec budget de jetons.
- Routeur de modèles : DeepSeek, OpenRouter, Ollama, OpenAI, Anthropic ; bascule signalée ; modèle imposé par tâche ; données sensibles en local.

### Jarvis agit
- Outils à schéma strict et trois niveaux de permission appliqués par une seule porte ; plans visibles, validés (double confirmation au niveau 3), exécutés étape par étape.
- Journal des actions immuable, chaîné par SHA-256, vérifié au démarrage.
- Navigateur de Jarvis (Playwright) derrière un proxy de garde ; sessions par domaine, chiffrées, révocables.
- Défenses contre l'injection : contenu extérieur encadré comme donnée, plans signalés, adresses fabriquées validées.

### Jarvis s'organise
- Automatisations (heure locale, changements d'heure testés, ou événement) ; workflows persistés qui reprennent après un arrêt.
- Telegram (texte et vocal), intégrations MCP officielles (GitHub, Notion, Google Agenda), briefing du matin, notifications.

### Jarvis contrôle le PC
- Désactivé par défaut : ouvrir et fermer des applications, ranger des fichiers, « regarde mon écran » (portail Wayland, lu en local par défaut).

### Jarvis s'étend
- Skills écrits par Jarvis, testés en bac à sable, activés après double confirmation.
- Registre MCP officiel : chercher, essayer isolé, installer, désactiver.
- Agents dev, recherche et coach, délégués par un orchestrateur ; mémoire graphe ; suggestions (demandes répétées, projets délaissés) avec score de confiance.

### Release
- Paquets `.deb` et AppImage, moteur Python embarqué (aucune installation de Python nécessaire).
- Démarrage automatique à l'ouverture de session (désactivable), discret dans la barre système.
- Chromium du navigateur de Jarvis téléchargé au premier usage.
- Un démarrage lent (trousseau à déverrouiller, machine chargée) n'est plus un échec : l'app se connecte dès que le moteur est prêt.
- Les bulles d'information disparaissent après 8 s et s'affichent en haut, loin de la zone de saisie.
