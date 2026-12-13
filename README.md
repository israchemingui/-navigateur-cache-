# Navigateur Cache — navigateur personnalisé avec proxy-cache HTTP

Navigateur personnalisé dont toutes les requêtes passent par un **serveur proxy-cache écrit en Python**.
Un panneau affiche en direct chaque requête avec sa **méthode HTTP**, son **code de réponse** et son **statut de cache**.
Un **client HTTP intégré** et un **serveur de test** permettent de démontrer toutes les méthodes
(GET, HEAD, POST, PUT, PATCH, DELETE, OPTIONS, TRACE, CONNECT) et toutes les classes de réponses (2xx, 3xx, 4xx, 5xx).

## Équipe

| Nom | Prénom | Groupe de TD |
|-----|--------|--------------|
| NOM1 | Prénom1 | TD ? |
| NOM2 | Prénom2 | TD ? |

> Les mêmes informations sont dans `projet.json` (affichées dans l'onglet **À propos** de l'application).

## Environnement technique

| | |
|---|---|
| **Langages** | Python 3.8+ (serveur), JavaScript ES2020, HTML5, CSS3 (interface) |
| **Bibliothèques** | Bibliothèque standard Python uniquement : `http.server` (ThreadingHTTPServer), `urllib.request`, `socket` / `select` (tunnel HTTPS CONNECT), `threading`, `gzip` / `zlib`, `json`, `re`, `hashlib`, `email.utils` · API Web natives : `fetch`, DOM, `postMessage` |
| **Frameworks** | Aucun — aucune dépendance externe à installer |
| **Outils** | VS Code, Git & GitHub, Microsoft Edge / Google Chrome (fenêtre en mode application), curl |

## Dépôt GitHub

https://github.com/israchemingui/-navigateur-cache-

## Installation et configuration

1. Installer **Python 3.8 ou plus récent** : https://www.python.org/downloads/
   (sous Windows, cocher « Add Python to PATH »). Vérifier : `python --version`.
2. Récupérer le projet :
   ```
   git clone https://github.com/israchemingui/-navigateur-cache-.git
   cd -navigateur-cache-
   ```
3. Aucune bibliothèque à installer (`pip` n'est pas nécessaire).
4. (Optionnel) Renseigner les membres, le groupe de TD et le lien GitHub dans `projet.json`.

## Exécution

```
python server.py            # ou double-clic sur lancer.bat (Windows)
```
La fenêtre s'ouvre automatiquement (Edge/Chrome en mode application), sinon aller sur http://127.0.0.1:8765/.

> Le port par défaut est **8765**. S'il est déjà pris (ex. Oracle Database occupe souvent le 8080), le serveur choisit automatiquement le port libre suivant et l'affiche dans le terminal.

Options : `--port 8765`, `--ttl 120` (TTL par défaut en s), `--max-mb 100` (taille du cache), `--no-open`.
Arrêt : `Ctrl+C` dans le terminal.

Accès direct à un onglet : `http://127.0.0.1:8765/#client`, `#ref`, `#cache`, `#stats`, `#about`,
et `#runall` (lance tous les scénarios de démonstration).

## Interfaces et fonctionnalités

| Onglet | Rôle |
|---|---|
| **Navigateur** (zone de gauche) | Barre d'adresse, précédent/suivant, recharger, recharger sans cache, recherche DuckDuckGo. Chaque page est chargée à travers le cache. |
| **Requêtes** | Journal en direct : n°, heure, méthode, code d'état, statut cache, URL, taille, durée. Filtres par texte, méthode, statut de cache et classe de réponse (1xx…5xx, échec). Clic = détail (explication de la méthode et du code, entrée du cache, en-têtes). |
| **Client HTTP** | Construire et envoyer n'importe quelle requête (méthode, URL, en-têtes, corps) ; affiche code + signification, en-têtes et corps de la réponse. 38 scénarios prêts à l'emploi + bouton **Tout tester**. |
| **Codes & méthodes** | Référentiel de toutes les méthodes (sûre, idempotente, corps) et de tous les codes d'état 1xx–5xx, avec le nombre de fois où chacun a été observé et un bouton **Tester**. |
| **Cache** | Contenu du cache : état frais/périmé, taille, âge, durée restante, hits ; suppression d'une entrée ou vidage. |
| **Stats** | Taux de succès du cache, octets économisés, répartition par statut de cache, par classe de réponse et par méthode ; réglage du TTL et de la taille max. |
| **Pages de test** (`/__test/…` ouvertes dans le navigateur) | Chaque page affiche l'échange complet : à gauche la **requête** (ligne de requête, en-têtes, corps), à droite la **réponse** (ligne de statut colorée, explication du code, en-têtes, corps JSON coloré). Barre de navigation entre les pages de test, formulaire pour envoyer GET/HEAD/POST/PUT/PATCH/DELETE/OPTIONS avec 26 scénarios et historique des échanges. Page **Connexion** (`/__test/auth`) : compte **admin / admin123**, par formulaire ou par la fenêtre du navigateur. |
| **À propos** | Équipe, groupe de TD, environnement technique, lien GitHub, installation. |

### Méthodes et réponses démontrées (serveur de test `/__test/`)

| Requête | Réponse |
|---|---|
| `GET /__test/items` | 200 OK (liste + ETag) |
| `GET` avec `If-None-Match` valide | 304 Not Modified |
| `HEAD /__test/items` | 200, en-têtes seulement |
| `POST /__test/items` (JSON) | 201 Created + Location |
| `POST` doublon / sans `nom` / JSON invalide / mauvais Content-Type | 409 / 422 / 400 / 415 |
| `PUT /__test/items/2` · `PUT /__test/items/10` | 200 OK (remplacé) · 201 Created |
| `PATCH /__test/items/1` · avec `If-Match` faux | 200 OK · 412 Precondition Failed |
| `DELETE /__test/items/3` · à nouveau | 204 No Content · 404 Not Found |
| `DELETE /__test/items` | 405 Method Not Allowed + Allow |
| `OPTIONS /__test/items` | 204 + Allow |
| `TRACE /__test/echo` | 200, écho de la requête |
| `POST /__test/reset` | 205 Reset Content |
| `GET /__test/auth` (authentification HTTP Basic, compte **admin / admin123**) | 401 Unauthorized sans identifiants ou avec de mauvais identifiants, 200 OK avec les bons |
| `ANY /__test/status/<code>` | n'importe quel code de 200 à 599 (301/302/307 avec Location, 401 avec WWW-Authenticate, 429/503 avec Retry-After…) |
| `GET /__test/cache?max-age=N` | réponse cachable : MISS → HIT → REVALIDATED (304) |
| Hôte inexistant | échec réseau (ERROR), 502 Bad Gateway en mode proxy |

## Fonctionnement du cache
- Clé = URL, éviction **LRU** quand la taille max est atteinte.
- Durée de fraîcheur : `Cache-Control: max-age / s-maxage`, sinon `Expires`, sinon heuristique `Last-Modified`, sinon TTL par défaut.
- `no-store` / `private` → non stocké (BYPASS) ; `no-cache` → stocké mais toujours revalidé.
- Seuls GET/HEAD sont mis en cache ; POST, PUT, PATCH, DELETE… passent toujours au serveur (BYPASS).
- Entrée périmée → requête conditionnelle (`If-None-Match` / `If-Modified-Since`) ; réponse 304 → REVALIDATED.
- Serveur injoignable → copie périmée servie (STALE).

## Proxy pour un autre navigateur (optionnel)
Configurer le proxy HTTP `127.0.0.1:8765` : les requêtes `http://` (toutes méthodes) sont mises en cache si possible et apparaissent
dans le panneau ; les requêtes `https://` passent dans un tunnel chiffré via **CONNECT** (TUNNEL, impossible à mettre en cache).

## API
`GET /__api/log?since=N`, `GET /__api/cache`, `GET /__api/cache/entry?url=`, `GET /__api/stats`, `GET /__api/http-ref`,
`GET /__api/projet`, `POST /__api/send` (client HTTP), `POST /__api/cache/clear`, `POST /__api/cache/delete?url=`,
`POST /__api/log/clear`, `POST /__api/config?ttl=&max_mb=`.

## Structure
```
server.py        serveur proxy-cache, API JSON, serveur de test
http_ref.py      référentiel des méthodes et codes d'état HTTP
projet.json      informations de l'équipe (nom, groupe TD, GitHub)
lancer.bat       lancement par double-clic (Windows)
static/          interface : index.html, app.js, style.css
```
