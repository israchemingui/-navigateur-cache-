"""Référentiel des méthodes et codes d'état HTTP (affiché dans l'onglet « Codes & méthodes »)."""

METHODS = [
    # nom, sûre, idempotente, corps de requête, cachable, description
    ("GET", True, True, False, True, "Récupère une ressource. Ne doit pas modifier l'état du serveur."),
    ("HEAD", True, True, False, True, "Comme GET mais sans le corps de la réponse : seulement les en-têtes."),
    ("POST", False, False, True, False, "Envoie des données pour créer une ressource ou déclencher un traitement."),
    ("PUT", False, True, True, False, "Remplace entièrement la ressource ciblée (ou la crée si elle n'existe pas)."),
    ("PATCH", False, False, True, False, "Modifie partiellement une ressource existante."),
    ("DELETE", False, True, False, False, "Supprime la ressource ciblée."),
    ("OPTIONS", True, True, False, False, "Demande les méthodes autorisées sur la ressource (en-tête Allow, CORS)."),
    ("TRACE", True, True, False, False, "Le serveur renvoie la requête reçue telle quelle (diagnostic)."),
    ("CONNECT", False, False, False, False, "Ouvre un tunnel TCP via le proxy (utilisé pour HTTPS)."),
]

STATUSES = [
    (100, "Continue", "Le client peut envoyer le corps de la requête."),
    (101, "Switching Protocols", "Le serveur change de protocole (ex. WebSocket)."),
    (102, "Processing", "Requête reçue, traitement en cours (WebDAV)."),
    (103, "Early Hints", "Indices préliminaires (préchargement) avant la réponse finale."),
    (200, "OK", "Succès : la réponse contient la ressource demandée."),
    (201, "Created", "Ressource créée ; l'en-tête Location indique son adresse."),
    (202, "Accepted", "Requête acceptée mais traitement pas encore terminé."),
    (203, "Non-Authoritative Information", "Succès, mais contenu modifié par un proxy."),
    (204, "No Content", "Succès sans corps de réponse (ex. après DELETE)."),
    (205, "Reset Content", "Succès ; le client doit réinitialiser le formulaire / la vue."),
    (206, "Partial Content", "Seule une partie de la ressource est renvoyée (requête Range)."),
    (207, "Multi-Status", "Plusieurs statuts pour plusieurs ressources (WebDAV)."),
    (208, "Already Reported", "Membres déjà listés dans une réponse précédente (WebDAV)."),
    (226, "IM Used", "Réponse résultant de manipulations d'instance (delta encoding)."),
    (300, "Multiple Choices", "Plusieurs représentations possibles de la ressource."),
    (301, "Moved Permanently", "La ressource a déménagé définitivement (voir Location)."),
    (302, "Found", "Redirection temporaire (voir Location)."),
    (303, "See Other", "Aller voir une autre URL avec GET (souvent après un POST)."),
    (304, "Not Modified", "Le cache du client est encore valide (réponse à If-None-Match / If-Modified-Since)."),
    (305, "Use Proxy", "Obsolète : la ressource doit être accédée via un proxy."),
    (307, "Temporary Redirect", "Redirection temporaire en conservant la méthode et le corps."),
    (308, "Permanent Redirect", "Redirection définitive en conservant la méthode et le corps."),
    (400, "Bad Request", "Requête mal formée (ex. JSON invalide)."),
    (401, "Unauthorized", "Authentification requise (en-tête WWW-Authenticate)."),
    (402, "Payment Required", "Réservé pour un usage futur (paiement)."),
    (403, "Forbidden", "Le serveur refuse l'accès, même authentifié."),
    (404, "Not Found", "La ressource demandée n'existe pas."),
    (405, "Method Not Allowed", "Méthode non autorisée sur cette ressource (voir Allow)."),
    (406, "Not Acceptable", "Aucune représentation ne correspond aux en-têtes Accept."),
    (407, "Proxy Authentication Required", "Authentification auprès du proxy requise."),
    (408, "Request Timeout", "Le client a mis trop de temps à envoyer sa requête."),
    (409, "Conflict", "Conflit avec l'état actuel de la ressource."),
    (410, "Gone", "La ressource a été supprimée définitivement."),
    (411, "Length Required", "L'en-tête Content-Length est obligatoire."),
    (412, "Precondition Failed", "Une précondition (If-Match…) n'est pas remplie."),
    (413, "Content Too Large", "Corps de requête trop volumineux."),
    (414, "URI Too Long", "L'URL est trop longue."),
    (415, "Unsupported Media Type", "Format du corps (Content-Type) non supporté."),
    (416, "Range Not Satisfiable", "La plage demandée (Range) est invalide."),
    (417, "Expectation Failed", "L'en-tête Expect ne peut pas être satisfait."),
    (418, "I'm a teapot", "Code humoristique (RFC 2324) : le serveur est une théière."),
    (421, "Misdirected Request", "Requête envoyée à un serveur qui ne peut pas y répondre."),
    (422, "Unprocessable Content", "Syntaxe correcte mais données invalides (champ manquant…)."),
    (423, "Locked", "Ressource verrouillée (WebDAV)."),
    (424, "Failed Dependency", "Échec d'une requête dont celle-ci dépendait (WebDAV)."),
    (425, "Too Early", "Le serveur refuse une requête qui pourrait être rejouée."),
    (426, "Upgrade Required", "Le client doit changer de protocole (voir Upgrade)."),
    (428, "Precondition Required", "Le serveur exige une requête conditionnelle."),
    (429, "Too Many Requests", "Trop de requêtes : limite de débit atteinte (voir Retry-After)."),
    (431, "Request Header Fields Too Large", "En-têtes de requête trop volumineux."),
    (451, "Unavailable For Legal Reasons", "Ressource indisponible pour raisons légales."),
    (500, "Internal Server Error", "Erreur inattendue côté serveur."),
    (501, "Not Implemented", "Fonctionnalité / méthode non implémentée par le serveur."),
    (502, "Bad Gateway", "Le proxy a reçu une réponse invalide du serveur en amont."),
    (503, "Service Unavailable", "Serveur surchargé ou en maintenance (voir Retry-After)."),
    (504, "Gateway Timeout", "Le serveur en amont n'a pas répondu à temps."),
    (505, "HTTP Version Not Supported", "Version HTTP non supportée."),
    (506, "Variant Also Negotiates", "Erreur de configuration de la négociation de contenu."),
    (507, "Insufficient Storage", "Espace de stockage insuffisant (WebDAV)."),
    (508, "Loop Detected", "Boucle infinie détectée (WebDAV)."),
    (510, "Not Extended", "Extensions supplémentaires requises."),
    (511, "Network Authentication Required", "Authentification réseau requise (portail captif)."),
]

CLASSES = {
    "1xx": "Information",
    "2xx": "Succès",
    "3xx": "Redirection",
    "4xx": "Erreur du client",
    "5xx": "Erreur du serveur",
}

REASONS = {code: phrase for code, phrase, _ in STATUSES}


def as_json():
    return {
        "methods": [dict(name=n, safe=s, idempotent=i, body=b, cacheable=c, desc=d)
                    for n, s, i, b, c, d in METHODS],
        "statuses": [dict(code=c, phrase=p, desc=d) for c, p, d in STATUSES],
        "classes": CLASSES,
    }
