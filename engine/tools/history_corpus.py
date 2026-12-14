"""Le corpus du banc d'essai de l'Historique : des conversations et des questions inventées.

Aucune donnée réelle : le dépôt est public. Les longueurs imitent un vrai historique : des
demandes courtes, des réponses le plus souvent brèves, et quelques-unes longues (une dépasse
la coupe de 2 000 caractères de l'index des échanges).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

#: sens : dit autrement ; detail : un détail d'une longue réponse ; mots : les mots exacts ;
#: aucune : aucune conversation n'en parle, rien ne doit sortir.
Genre = Literal["sens", "detail", "mots", "aucune"]


@dataclass(frozen=True, slots=True)
class Echange:
    demande: str
    reponse: str


@dataclass(frozen=True, slots=True)
class Conversation:
    id: str
    titre: str
    echanges: tuple[Echange, ...]


@dataclass(frozen=True, slots=True)
class Question:
    texte: str
    attendue: str | None
    genre: Genre
    #: Pour un détail : un mot du passage utile. S'il arrive au modèle, le détail aussi
    #: (context_bench.py).
    temoin: str | None = None


def conv(ident: str, titre: str, *paires: tuple[str, str]) -> Conversation:
    return Conversation(ident, titre, tuple(Echange(d, r) for d, r in paires))


CONVERSATIONS: tuple[Conversation, ...] = (
    conv(
        "poulet",
        "Poulet rôti au four",
        (
            "comment je fais un poulet rôti ?",
            "Voici une méthode simple pour un poulet d'environ 1,5 kg.\n"
            "- Sors le poulet du réfrigérateur 30 minutes avant, pour une cuisson égale.\n"
            "- Préchauffe le four à 210 °C.\n"
            "- Glisse un peu de beurre sous la peau, sale et poivre dedans et dehors.\n"
            "- Mets dans la cavité une gousse d'ail écrasée, du thym et un demi-citron.\n"
            "- Enfourne pour 1 h 15 environ : compte 50 minutes par kilo.\n"
            "- Arrose avec le jus du plat toutes les 20 minutes, la peau sera dorée.\n"
            "- Pour savoir s'il est cuit, pique la cuisse : le jus doit couler clair.\n"
            "- Laisse-le reposer 10 minutes sous une feuille d'aluminium avant de le "
            "découper : la chair reste juteuse.\n"
            "Tu peux déglacer le plat avec un peu d'eau pour faire une sauce.",
        ),
        (
            "et je peux mettre des légumes avec ?",
            "Oui : des pommes de terre, des carottes et des oignons en morceaux autour du "
            "poulet, dès le début. Ils cuisent dans le jus et prennent son goût.",
        ),
    ),
    conv(
        "gateau",
        "Gâteau au chocolat sans gluten",
        (
            "une recette de gâteau au chocolat sans gluten pour ce soir",
            "Facile, et sans farine :\n"
            "- 200 g de chocolat noir et 150 g de beurre fondus ensemble ;\n"
            "- 4 œufs battus avec 120 g de sucre ;\n"
            "- 50 g de poudre d'amande, ou de fécule de maïs, à la place de la farine.\n"
            "Mélange le tout, verse dans un moule beurré et cuis 25 minutes à 180 °C. Le "
            "cœur doit rester un peu fondant. Vérifie sur l'emballage que ton chocolat ne "
            "contient pas de traces de gluten.",
        ),
    ),
    conv(
        "python",
        "Erreur ModuleNotFoundError dans le venv",
        (
            "j'ai ModuleNotFoundError: No module named 'requests' alors que je l'ai installé",
            "Le paquet est sûrement installé dans un autre Python que celui qui lance ton "
            "script : c'est l'erreur la plus courante.\n"
            "1. Vérifie l'interpréteur : `which python`, puis `python -m pip show requests`.\n"
            "2. Active ton environnement virtuel avant d'installer : "
            "`source .venv/bin/activate`.\n"
            "3. Installe avec `python -m pip install requests` plutôt que `pip install` : "
            "tu es sûr de viser le même Python.\n"
            "4. Dans VS Code, choisis l'interpréteur du venv (Ctrl+Maj+P, « Python: Select "
            "Interpreter »).\n"
            "5. Avec uv, `uv add requests` puis `uv run script.py` règle tout d'un coup.\n"
            "Si l'erreur reste, envoie-moi la sortie de `which python` et de `pip --version`.",
        ),
        (
            "ça marche merci",
            "Parfait ! Pense à ajouter requests à tes dépendances pour la prochaine fois.",
        ),
    ),
    conv(
        "react",
        "useEffect qui tourne en boucle",
        (
            "mon useEffect se relance sans arrêt et ma page freeze",
            "Ton effet se déclenche à chaque rendu, et il provoque lui-même un nouveau "
            "rendu : la boucle est bouclée. Deux causes fréquentes :\n"
            "- l'effet modifie un état qui figure dans ses dépendances (par exemple "
            "`setData` dans un effet qui dépend de `data`) ;\n"
            "- une dépendance est un objet ou une fonction recréé à chaque rendu, donc "
            "toujours « différent ».\n"
            "Solutions :\n"
            "- retire de la liste l'état que l'effet modifie, ou utilise la forme "
            "fonctionnelle `setCount(c => c + 1)` ;\n"
            "- stabilise objets et fonctions avec `useMemo` et `useCallback` ;\n"
            "- si l'effet ne doit tourner qu'une fois, passe un tableau vide `[]`.\n"
            "La règle ESLint `react-hooks/exhaustive-deps` t'aide à repérer ces cas.",
        ),
    ),
    conv(
        "freins",
        "Bruit au freinage",
        (
            "ma voiture fait un bruit de grincement quand je freine",
            "Le plus souvent, ce sont les plaquettes usées : un petit témoin métallique "
            "frotte sur le disque pour te prévenir. Ça peut aussi venir de disques voilés, "
            "ou d'un peu de rouille après la pluie, qui part en quelques freinages. Si le "
            "bruit dure, ou si la pédale vibre, passe vite au garage : avec les freins, on "
            "ne prend pas de risque.",
        ),
        (
            "combien ça coûte de changer les plaquettes ?",
            "En général entre 80 et 150 € pour l'essieu avant, main-d'œuvre comprise, selon "
            "le modèle de la voiture.",
        ),
    ),
    conv(
        "pneus",
        "Pneus hiver et pression",
        (
            "faut-il des pneus hiver pour aller à la montagne ?",
            "Dans beaucoup de départements de montagne, la loi impose du 1er novembre au 31 "
            "mars soit des pneus hiver (marquage 3PMSF, le flocon dans la montagne), soit "
            "des chaînes ou des chaussettes à neige dans le coffre. Les pneus quatre saisons "
            "marqués 3PMSF sont acceptés. Vérifie aussi la pression à froid : elle baisse "
            "quand la température chute.",
        ),
    ),
    conv(
        "sommeil",
        "Mieux dormir le soir",
        (
            "j'arrive pas à dormir, je tourne dans mon lit pendant des heures",
            "C'est épuisant, je comprends. Quelques habitudes qui aident vraiment :\n"
            "- Couche-toi et lève-toi à heures fixes, même le week-end : ton horloge "
            "interne se règle.\n"
            "- Coupe les écrans une heure avant : leur lumière bleue retarde la mélatonine, "
            "l'hormone du sommeil.\n"
            "- Garde la chambre fraîche, autour de 18 °C, sombre et calme.\n"
            "- Pas de café ni de thé après 14 h, et pas de sport intense le soir.\n"
            "- Si tu ne dors toujours pas au bout de 20 minutes, lève-toi, fais quelque "
            "chose de calme dans la pénombre, et retourne au lit quand le sommeil revient.\n"
            "- Essaie la respiration 4-7-8 : inspire 4 secondes, retiens 7, expire 8.\n"
            "Si ça dure plus de trois semaines, parles-en à un médecin.",
        ),
    ),
    conv(
        "dos",
        "Mal de dos au bureau",
        (
            "j'ai mal en bas du dos après une journée assis",
            "Commence par régler ton poste : pieds à plat, genoux à angle droit, bas du dos "
            "soutenu (un petit coussin aide), écran à hauteur des yeux et à un bras de "
            "distance. Lève-toi toutes les 45 minutes pour marcher deux minutes. Le soir, "
            "quelques étirements doux : genoux contre la poitrine, dos rond puis creusé à "
            "quatre pattes. Si la douleur descend dans la jambe, ou si elle dure plus de "
            "quelques jours, consulte.",
        ),
    ),
    conv(
        "lisbonne",
        "3 jours à Lisbonne",
        (
            "je pars 3 jours à Lisbonne, tu me fais un programme ?",
            "Avec plaisir ! Voici un programme tranquille.\n"
            "**Jour 1 : Alfama et Graça**\n"
            "- Monte au château São Jorge le matin, avant la foule.\n"
            "- Vue sur les toits depuis le miradouro de Santa Luzia.\n"
            "- Prends le tram 28 jusqu'à Graça : le trajet est une visite à lui seul.\n"
            "- Le soir, dîner avec du fado dans l'Alfama (réserve).\n"
            "**Jour 2 : Belém**\n"
            "- La tour de Belém et le monastère des Hiéronymites.\n"
            "- Goûte les pastéis de nata à la pâtisserie historique de Belém, celle qui les "
            "a inventés.\n"
            "- Le MAAT, le musée d'art et d'architecture, au bord du Tage.\n"
            "**Jour 3 : Baixa, Chiado, Bairro Alto**\n"
            "- Flâne de la place du Commerce jusqu'au Chiado.\n"
            "- Coucher de soleil au miradouro de São Pedro de Alcântara, puis le Bairro "
            "Alto.\n"
            "Conseils : prends la carte Viva Viagem pour les transports, et de bonnes "
            "chaussures : les pavés glissent et la ville est pleine de collines.",
        ),
        (
            "et pour manger pas cher ?",
            "Va dans les tascas de quartier : le plat du jour (prato do dia) coûte souvent "
            "8 à 10 €. Goûte la bifana, un sandwich au porc, et les sardines grillées en été.",
        ),
    ),
    conv(
        "passeport",
        "Renouveler son passeport",
        (
            "comment je renouvelle mon passeport, ça prend combien de temps ?",
            "Fais d'abord la pré-demande en ligne sur le site de l'ANTS. Prends ensuite "
            "rendez-vous dans une mairie équipée (pas forcément la tienne) avec une photo "
            "d'identité récente, un timbre fiscal, un justificatif de domicile et l'ancien "
            "passeport. Le délai va de deux semaines à deux mois selon la période : avant "
            "l'été, anticipe.",
        ),
    ),
    conv(
        "budget",
        "Faire un budget mensuel",
        (
            "j'arrive jamais à épargner, comment je fais un budget ?",
            "La méthode 50/30/20 est un bon point de départ :\n"
            "- 50 % pour les besoins : loyer, courses, transport, factures ;\n"
            "- 30 % pour les envies : sorties, loisirs, achats plaisir ;\n"
            "- 20 % pour l'épargne.\n"
            "Pour t'y tenir :\n"
            "1. Note toutes tes dépenses pendant un mois, sans rien changer : tu verras où "
            "part l'argent.\n"
            "2. Programme un virement automatique vers ton épargne le jour de la paie : tu "
            "te paies en premier.\n"
            "3. Construis un fonds d'urgence de trois à six mois de dépenses.\n"
            "4. Fais le tri dans tes abonnements : on en oublie souvent un ou deux.",
        ),
        (
            "un livret A ça rapporte combien ?",
            "Son taux est fixé par l'État et revu deux fois par an : regarde le taux du "
            "moment sur le site de ta banque.",
        ),
    ),
    conv(
        "tomates",
        "Feuilles de tomates qui jaunissent",
        (
            "les feuilles de mes tomates jaunissent par le bas",
            "Pour les feuilles du bas, c'est souvent normal : elles vieillissent et la "
            "plante les abandonne. Sinon, plusieurs pistes : un arrosage irrégulier (arrose "
            "au pied, jamais sur le feuillage), un manque d'azote (ajoute un peu de "
            "compost), ou le mildiou si des taches brunes apparaissent : retire alors les "
            "feuilles touchées et paille le sol.",
        ),
    ),
    conv(
        "course",
        "Plan pour courir 10 km",
        (
            "je veux courir un 10 km dans deux mois, je débute",
            "Deux mois, c'est jouable ! Trois sorties par semaine :\n"
            "- Semaines 1 et 2 : alterne 1 minute de course et 1 minute de marche, pendant "
            "30 minutes.\n"
            "- Semaines 3 et 4 : 3 minutes de course, 1 minute de marche.\n"
            "- Semaines 5 et 6 : 20 à 30 minutes en continu, à une allure où tu peux encore "
            "parler.\n"
            "- Semaines 7 et 8 : une sortie longue qui monte jusqu'à 10 km, une séance de "
            "fractionné (6 fois 400 m, avec 2 minutes de récupération) et une sortie facile.\n"
            "Échauffe-toi dix minutes avant, étire-toi doucement après. N'augmente pas ton "
            "volume de plus de 10 % par semaine, et choisis des chaussures adaptées à ta "
            "foulée.",
        ),
    ),
    conv(
        "wifi",
        "Wifi lent dans la chambre",
        (
            "le wifi est super lent dans ma chambre au fond de l'appart",
            "Les murs et la distance affaiblissent le signal. Dans l'ordre :\n"
            "1. Place la box en hauteur, au centre du logement, loin des murs épais et du "
            "micro-ondes.\n"
            "2. Près de la box, utilise la bande 5 GHz, plus rapide ; plus loin, la bande "
            "2,4 GHz porte mieux mais va moins vite.\n"
            "3. Change de canal : en 2,4 GHz, choisis le 1, le 6 ou le 11, les seuls qui ne "
            "se chevauchent pas avec ceux des voisins.\n"
            "4. Ajoute un répéteur à mi-chemin, ou mieux un système mesh, ou des boîtiers "
            "CPL qui font passer la connexion par les prises électriques.\n"
            "5. Mesure le débit avant et après chaque changement, pour savoir ce qui a aidé.",
        ),
    ),
    conv(
        "ubuntu",
        "Disque plein sous Ubuntu",
        (
            "mon disque est plein sur Ubuntu, je fais quoi ?",
            "D'abord, trouve ce qui prend la place : `df -h` pour les disques, puis "
            "`du -sh ~/* | sort -h` pour tes dossiers. Ensuite, les nettoyages sans risque :\n"
            "- le cache des paquets : `sudo apt clean` et `sudo apt autoremove` ;\n"
            "- les journaux système : `sudo journalctl --vacuum-size=200M` ;\n"
            "- les anciennes versions des snaps, que `snap list --all` montre désactivées ;\n"
            "- le dossier `~/.cache` et la corbeille ;\n"
            "- si tu utilises Docker : `docker system prune`.\n"
            "Pour explorer à l'aise, installe ncdu.",
        ),
        (
            "ncdu c'est quoi ?",
            "Un outil en terminal qui affiche la taille de chaque dossier et permet de "
            "naviguer dedans : `sudo apt install ncdu`, puis `ncdu ~`.",
        ),
    ),
    conv(
        "espagnol",
        "Apprendre l'espagnol vite",
        (
            "je veux apprendre l'espagnol avant mon voyage dans 3 mois",
            "Vingt minutes par jour valent mieux que deux heures le dimanche. Apprends "
            "d'abord les 500 mots les plus courants avec des cartes de révision espacée "
            "(Anki, par exemple). Écoute des podcasts pour débutants dans les transports, "
            "regarde des séries en espagnol avec les sous-titres en espagnol, et parle dès "
            "la première semaine, même mal : les échanges linguistiques en ligne sont "
            "gratuits.",
        ),
    ),
    conv(
        "cadeau",
        "Cadeau pour une passionnée de photo",
        (
            "idée cadeau pour l'anniversaire de ma sœur, elle adore la photo",
            "Quelques idées selon ton budget : un livre imprimé avec ses plus belles photos, "
            "un trépied de voyage léger, un objectif fixe 50 mm si tu connais la marque de "
            "son appareil, une journée de stage avec un photographe, ou un appareil "
            "instantané pour s'amuser en soirée.",
        ),
    ),
    conv(
        "ordinateur",
        "Portable pour le montage vidéo",
        (
            "quel ordi portable pour faire du montage vidéo, budget 1200 euros ?",
            "Pour le montage, voici ce qui compte, par ordre d'importance :\n"
            "- le processeur : 8 cœurs récents au moins ;\n"
            "- la mémoire : 32 Go idéalement, 16 Go au minimum ;\n"
            "- le stockage : un SSD de 1 To, les rushes prennent vite de la place ;\n"
            "- la carte graphique : une RTX 4060 accélère le rendu ; une puce Apple de série "
            "M gère aussi très bien la vidéo ;\n"
            "- l'écran : qu'il couvre 100 % du sRGB, pour des couleurs justes.\n"
            "Regarde aussi les tests de ventilation : un portable qui chauffe ralentit "
            "pendant les longs exports.",
        ),
    ),
    conv(
        "lettre",
        "Lettre de motivation pour un stage",
        (
            "aide-moi à écrire une lettre de motivation pour un stage en développement web",
            "Voici une structure en quatre parties, puis un exemple à adapter.\n"
            "**1. L'accroche** : montre que tu connais l'entreprise. Cite un de ses "
            "produits, un article de son blog technique ou une valeur qui te parle.\n"
            "**2. Ce que tu apportes** : deux ou trois projets concrets, avec les "
            "technologies utilisées (React, Node.js, une base de données) et ce que tu as "
            "appris.\n"
            "**3. Pourquoi ce stage** : ce que tu veux apprendre chez eux, et en quoi cela "
            "prépare ton projet professionnel.\n"
            "**4. La conclusion** : propose un entretien, remercie, formule de politesse "
            "simple.\n"
            "Exemple :\n"
            "« Madame, Monsieur,\n"
            "Utilisateur de votre application depuis deux ans, j'ai suivi avec intérêt la "
            "refonte de son interface, présentée sur votre blog technique. Étudiant en "
            "deuxième année de développement web, je souhaite rejoindre votre équipe pour un "
            "stage de deux mois à partir de juin.\n"
            "Au cours de ma formation, j'ai réalisé une application de gestion de tâches en "
            "React, reliée à une API Node.js et à une base PostgreSQL. J'y ai appris à "
            "écrire des tests, à travailler avec Git en équipe et à livrer des "
            "fonctionnalités par petites étapes. J'ai aussi développé le site d'une "
            "association sportive, aujourd'hui utilisé par ses deux cents adhérents pour "
            "s'inscrire aux entraînements et suivre les résultats des compétitions.\n"
            "Rejoindre votre équipe me permettrait de travailler sur un produit utilisé "
            "chaque jour par des milliers de personnes, et d'apprendre auprès de "
            "développeurs expérimentés les bonnes pratiques d'un projet de grande taille : "
            "revue de code, intégration continue, suivi des performances.\n"
            "Curieux et rigoureux, j'aime comprendre le fonctionnement des outils que "
            "j'utilise : je contribue à un petit projet libre de cartographie, où j'ai "
            "corrigé plusieurs bogues d'affichage et ajouté la traduction française de "
            "l'interface. Ces contributions m'ont appris à lire un code écrit par d'autres "
            "et à respecter les règles d'un projet existant.\n"
            "Je serais heureux de vous présenter mes projets lors d'un entretien. Je vous "
            "prie d'agréer, Madame, Monsieur, mes salutations distinguées. »\n"
            "Derniers conseils : une page au maximum, aucune faute (fais-la relire), et "
            "adapte l'accroche à chaque entreprise. Envoie-la en PDF, nommée "
            "Prénom-Nom-lettre.pdf, avec ton CV dans le même courriel.",
        ),
    ),
    conv(
        "chat",
        "Chat qui ne mange plus",
        (
            "mon chat ne mange plus depuis hier",
            "Un chat qui ne mange rien pendant plus de 24 heures, c'est à prendre au "
            "sérieux : son foie peut en souffrir vite. Regarde s'il boit, s'il vomit, s'il "
            "se cache ou semble abattu. Ne change pas sa nourriture brutalement, et appelle "
            "ton vétérinaire aujourd'hui.",
        ),
    ),
    conv(
        "maths",
        "Réviser un examen de maths",
        (
            "comment réviser mon examen de maths de la semaine prochaine ?",
            "Une semaine, c'est suffisant si tu t'organises :\n"
            "- refais les exercices du cours sans regarder la correction ;\n"
            "- prépare une fiche avec toutes les formules et relis-la chaque jour ;\n"
            "- fais au moins deux sujets d'annales en temps limité ;\n"
            "- travaille par blocs de 25 minutes avec 5 minutes de pause ;\n"
            "- explique une méthode à voix haute : tu verras ce qui coince.\n"
            "Et dors bien la veille : la mémoire se consolide pendant le sommeil.",
        ),
    ),
    conv(
        "demenagement",
        "Checklist de déménagement",
        (
            "je déménage le mois prochain, j'oublie quoi ?",
            "Voici une liste dans l'ordre.\n"
            "**Un mois avant**\n"
            "- Envoie ton préavis au propriétaire.\n"
            "- Demande des devis à des déménageurs, ou réserve un utilitaire et des amis.\n"
            "- Récupère des cartons.\n"
            "**Quinze jours avant**\n"
            "- Fais ton changement d'adresse : La Poste, les impôts, la banque, la CAF, ton "
            "assurance, ton employeur.\n"
            "- Résilie ou transfère internet, l'électricité et le gaz.\n"
            "**La dernière semaine**\n"
            "- Emballe pièce par pièce et écris la pièce de destination sur chaque carton.\n"
            "- Garde un sac avec l'essentiel pour la première nuit.\n"
            "**Le jour J**\n"
            "- État des lieux de sortie, relevé des compteurs, remise des clés.\n"
            "**Après**\n"
            "- État des lieux d'entrée, et assurance habitation pour le nouveau logement.",
        ),
    ),
    conv(
        "sauce",
        "Sauce tomate maison",
        (
            "recette de sauce tomate maison pour les pâtes",
            "Fais revenir un oignon et deux gousses d'ail hachés dans l'huile d'olive. "
            "Ajoute 1 kg de tomates bien mûres, pelées et coupées (ou une grande boîte de "
            "tomates concassées), du sel, une pincée de sucre contre l'acidité et quelques "
            "feuilles de basilic. Laisse mijoter 30 à 40 minutes à feu doux, à découvert. "
            "Mixe si tu la veux lisse.",
        ),
    ),
    conv(
        "guitare",
        "Accords barrés à la guitare",
        (
            "j'arrive pas à faire les accords barrés, ça sonne mal",
            "C'est le passage difficile de tout le monde ! Place l'index juste derrière la "
            "frette, sur son côté osseux plutôt que bien à plat, garde le coude près du "
            "corps et le pouce au milieu du manche, derrière. Commence par barrer deux "
            "cordes, puis quatre, puis six. Quelques minutes par jour suffisent : la force "
            "vient en deux ou trois semaines.",
        ),
    ),
    conv(
        "minuteur",
        "Minuteur pour les pâtes",
        ("mets un minuteur de 10 minutes", "C'est parti : minuteur de 10 minutes."),
        ("il reste combien ?", "Il reste 6 minutes."),
        ("merci", "Avec plaisir !"),
    ),
    conv(
        "meteo",
        "Météo de demain",
        (
            "il va faire beau demain ?",
            "Demain : nuageux le matin, éclaircies l'après-midi, 18 °C au plus.",
        ),
    ),
    conv(
        "blague",
        "Une blague",
        (
            "raconte-moi une blague",
            "Pourquoi les plongeurs plongent-ils toujours en arrière ? Parce que sinon, ils "
            "tombent dans le bateau !",
        ),
        ("une autre", "Que dit une imprimante dans l'eau ? J'ai papier !"),
    ),
)


def q(texte: str, attendue: str | None, genre: Genre, temoin: str | None = None) -> Question:
    return Question(texte, attendue, genre, temoin)


QUESTIONS: tuple[Question, ...] = (
    q("la fois où on a parlé de cuire une volaille au four", "poulet", "sens"),
    q("un dessert au cacao pour quelqu'un qui ne digère pas le blé", "gateau", "sens"),
    q("mon script plante, il ne trouve pas une librairie que j'ai ajoutée", "python", "sens"),
    q("un composant qui se met à jour à l'infini et bloque le navigateur", "react", "sens"),
    q("ma bagnole couine quand je ralentis", "freins", "sens"),
    q("équiper l'auto pour rouler sur la neige", "pneus", "sens"),
    q("impossible de trouver le sommeil la nuit", "sommeil", "sens"),
    q("douleurs lombaires à force de rester sur ma chaise", "dos", "sens"),
    q("un week-end dans la capitale du Portugal", "lisbonne", "sens"),
    q("refaire mes papiers pour voyager à l'étranger", "passeport", "sens"),
    q("mettre de l'argent de côté chaque mois", "budget", "sens"),
    q("les plants du potager perdent leur couleur verte", "tomates", "sens"),
    q("se préparer à une course à pied en partant de zéro", "course", "sens"),
    q("internet rame dans la pièce du fond", "wifi", "sens"),
    q("plus de place sur mon PC sous Linux", "ubuntu", "sens"),
    q("parler la langue de Madrid en quelques mois", "espagnol", "sens"),
    q("quoi offrir à ma frangine qui fait des photos", "cadeau", "sens"),
    q("quelle machine acheter pour monter mes films", "ordinateur", "sens"),
    q("rédiger ma candidature pour une entreprise", "lettre", "sens"),
    q("mon matou boude sa gamelle", "chat", "sens"),
    q("bien préparer un contrôle de mathématiques", "maths", "sens"),
    q("ce qu'il faut penser à faire avant de changer de logement", "demenagement", "sens"),
    q("faire moi-même une sauce pour les spaghettis", "sauce", "sens"),
    q("poser l'index sur toutes les cordes du manche", "guitare", "sens"),
    q(
        "combien de temps laisser reposer la viande après le four",
        "poulet",
        "detail",
        "reposer 10 minutes",
    ),
    q("quel canal choisir pour ne pas gêner les voisins", "wifi", "detail", "le 1, le 6 ou le 11"),
    q("réduire la place prise par les journaux du système", "ubuntu", "detail", "journalctl"),
    q("où goûter les petits flans portugais d'origine", "lisbonne", "detail", "pastéis de nata"),
    q("les écrans le soir empêchent-ils de s'endormir ?", "sommeil", "detail", "lumière bleue"),
    q(
        "se verser une part d'épargne dès que le salaire tombe",
        "budget",
        "detail",
        "virement automatique",
    ),
    q("combien de mémoire vive pour du montage", "ordinateur", "detail", "32 Go"),
    q("sous quel nom de fichier envoyer ma lettre", "lettre", "detail", "Prénom-Nom-lettre.pdf"),
    q("une séance de vitesse avec des répétitions courtes", "course", "detail", "6 fois 400 m"),
    q(
        "les relevés de compteurs le jour du départ",
        "demenagement",
        "detail",
        "relevé des compteurs",
    ),
    q("combien coûtent des plaquettes neuves", "freins", "detail", "80 et 150 €"),
    q("à quoi sert ncdu", "ubuntu", "detail", "outil en terminal"),
    q("minuteur", "minuteur", "mots"),
    q("Lisbonne", "lisbonne", "mots"),
    q("pneus hiver", "pneus", "mots"),
    q("accords barrés", "guitare", "mots"),
    q("useEffect", "react", "mots"),
    q("blague", "blague", "mots"),
    q("météo", "meteo", "mots"),
    q("recette du couscous", None, "aucune"),
    q("réparer une fuite sous l'évier", None, "aucune"),
    q("les symptômes de la grippe", None, "aucune"),
    q("planter des rosiers", None, "aucune"),
    q("configurer une imprimante réseau", None, "aucune"),
    q("acheter une trottinette électrique", None, "aucune"),
    q("qui a gagné la coupe du monde 1998", None, "aucune"),
    q("écrire un poème d'amour", None, "aucune"),
    q("faire sa déclaration d'impôts", None, "aucune"),
    q("faire la vidange de la voiture", None, "aucune"),
    q("apprendre le piano", None, "aucune"),
    q("mon chien aboie toute la nuit", None, "aucune"),
    q("installer Windows à côté de Linux", None, "aucune"),
    q("réserver un hôtel à Rome", None, "aucune"),
)
