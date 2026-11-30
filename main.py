import os
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import bcrypt
import certifi
import jwt
from bson import ObjectId
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pymongo import MongoClient

# --- Konfiguracja ---
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "video_rental")
JWT_SECRET = os.getenv("JWT_SECRET", "dev_secret_change_in_production")
JWT_ALGORITHM = "HS256"
MAX_RENTALS = 3
RENTAL_DAYS = 2

client_kwargs = {"serverSelectionTimeoutMS": 10000}
if MONGO_URI.startswith("mongodb+srv://") or "tls=true" in MONGO_URI.lower():
    client_kwargs["tlsCAFile"] = certifi.where()

mongo_client = MongoClient(MONGO_URI, **client_kwargs)
db = mongo_client[DB_NAME]
movies_col = db["movies"]
users_col = db["users"]
rentals_col = db["rentals"]

app = FastAPI(title="Wypożyczalnia Video - MNBD & Chmura")
security = HTTPBearer()


# --- Pomocnicze funkcje bezpieczeństwa i formatowania ---
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def create_token(user: dict) -> str:
    payload = {
        "sub": str(user["_id"]),
        "username": user["username"],
        "role": user["role"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def parse_oid(oid: str) -> ObjectId:
    if not ObjectId.is_valid(oid):
        raise HTTPException(status_code=400, detail="Nieprawidłowy format ID.")
    return ObjectId(oid)


def fmt_dt(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.strftime("%Y-%m-%d %H:%M")


def serialize_movie(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "title": doc["title"],
        "genre": doc["genre"],
        "director": doc["director"],
        "duration": doc["duration"],
        "rating": doc["rating"],
        "description": doc["description"],
        "actors": doc.get("actors", []),
        "added_at": fmt_dt(doc.get("added_at")),
        "is_available": doc.get("is_available", True),
    }


def serialize_user(doc: dict, active_rentals: int = 0) -> dict:
    return {
        "id": str(doc["_id"]),
        "username": doc["username"],
        "role": doc["role"],
        "first_name": doc["first_name"],
        "last_name": doc["last_name"],
        "address": doc["address"],
        "phone": doc["phone"],
        "registered_at": fmt_dt(doc.get("registered_at")),
        "active_rentals": active_rentals,
    }


def serialize_rental(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "client_id": doc["client_id"],
        "client_name": doc["client_name"],
        "movie_id": doc["movie_id"],
        "movie_title": doc["movie_title"],
        "rental_date": fmt_dt(doc.get("rental_date")),
        "planned_return_date": fmt_dt(doc.get("planned_return_date")),
        "actual_return_date": fmt_dt(doc.get("actual_return_date")),
    }


def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user = users_col.find_one({"_id": ObjectId(payload["sub"])})
        if not user:
            raise HTTPException(status_code=401, detail="Użytkownik nie istnieje.")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sesja wygasła. Zaloguj się ponownie.")
    except Exception:
        raise HTTPException(status_code=401, detail="Nieprawidłowy token autoryzacji.")


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Funkcja dostępna wyłącznie dla administratora.")
    return user


# --- Modele danych (Pydantic) ---
class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=4)
    first_name: str = Field(..., min_length=1)
    last_name: str = Field(..., min_length=1)
    address: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=1)


class ClientUpdateRequest(BaseModel):
    first_name: str = Field(..., min_length=1)
    last_name: str = Field(..., min_length=1)
    address: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=1)
    password: Optional[str] = None


class MovieRequest(BaseModel):
    title: str = Field(..., min_length=1)
    genre: str = Field(..., min_length=1)
    director: str = Field(..., min_length=1)
    duration: int = Field(..., gt=0)
    rating: float = Field(..., ge=1, le=10)
    description: str = Field(..., min_length=1)
    actors: List[str] = Field(default_factory=list)


class RentalRequest(BaseModel):
    movie_id: Optional[str] = None
    movie_title: Optional[str] = None
    client_id: Optional[str] = None
    client_name: Optional[str] = None


# --- Dane startowe (Seed: 12 filmów, 5 klientów + admin, 4 aktywne wypożyczenia) ---
def seed_database():
    if users_col.count_documents({}) > 0:
        return

    now = datetime.now(timezone.utc)

    # 1. Administrator + 5 klientów
    admin_doc = {
        "username": "admin",
        "password_hash": hash_password("admin123"),
        "role": "admin",
        "first_name": "Administrator",
        "last_name": "Systemu",
        "address": "ul. Filmowa 1, Katowice",
        "phone": "500-000-000",
        "registered_at": now - timedelta(days=30),
    }
    users_col.insert_one(admin_doc)

    clients_data = [
        ("jan", "Jan", "Kowalski", "ul. Słoneczna 12, Jaworzno", "501-111-222"),
        ("anna", "Anna", "Nowak", "ul. Lipowa 5, Katowice", "502-222-333"),
        ("piotr", "Piotr", "Wiśniewski", "ul. Krótka 8, Sosnowiec", "503-333-444"),
        ("kasia", "Katarzyna", "Wójcik", "ul. Polna 21, Mysłowice", "504-444-555"),
        ("marek", "Marek", "Zieliński", "ul. Leśna 3, Tychy", "505-555-666"),
    ]
    client_docs = []
    for i, (uname, fn, ln, addr, ph) in enumerate(clients_data):
        doc = {
            "username": uname,
            "password_hash": hash_password("haslo123"),
            "role": "client",
            "first_name": fn,
            "last_name": ln,
            "address": addr,
            "phone": ph,
            "registered_at": now - timedelta(days=20 - i * 2),
        }
        res = users_col.insert_one(doc)
        doc["_id"] = res.inserted_id
        client_docs.append(doc)

    # 2. 12 filmów (minimum 10)
    movies_data = [
        ("Incepcja", "Sci-Fi", "Christopher Nolan", 148, 9.0, "Złodziej wykradający sekrety z podświadomości otrzymuje zadanie zaszczepienia idei.", ["Leonardo DiCaprio", "Joseph Gordon-Levitt", "Elliot Page"]),
        ("Matrix", "Sci-Fi", "Lana i Lilly Wachowski", 136, 9.2, "Haker Neo odkrywa, że rzeczywistość jest symulacją stworzoną przez maszyny.", ["Keanu Reeves", "Laurence Fishburne", "Carrie-Anne Moss"]),
        ("Ojciec chrzestny", "Dramat", "Francis Ford Coppola", 175, 9.5, "Opowieść o nowojorskiej rodzinie mafijnej Corleone.", ["Marlon Brando", "Al Pacino", "James Caan"]),
        ("Pulp Fiction", "Kryminał", "Quentin Tarantino", 154, 8.9, "Przeplatające się historie przestępców z Los Angeles.", ["John Travolta", "Samuel L. Jackson", "Uma Thurman"]),
        ("Skazani na Shawshank", "Dramat", "Frank Darabont", 142, 9.4, "Niesłusznie skazany bankier zaprzyjaźnia się z więźniem i planuje ucieczkę.", ["Tim Robbins", "Morgan Freeman"]),
        ("Interstellar", "Sci-Fi", "Christopher Nolan", 169, 8.8, "Grupa astronautów wyrusza przez tunel czasoprzestrzenny w poszukiwaniu nowego domu dla ludzkości.", ["Matthew McConaughey", "Anne Hathaway", "Jessica Chastain"]),
        ("Gladiator", "Akcja", "Ridley Scott", 155, 8.7, "Rzymski generał zostaje niewolnikiem i walczy na arenie o zemstę.", ["Russell Crowe", "Joaquin Phoenix"]),
        ("Forrest Gump", "Dramat", "Robert Zemeckis", 142, 8.8, "Niezwykła historia życia mężczyzny o wielkim sercu na tle historii USA.", ["Tom Hanks", "Robin Wright"]),
        ("Mroczny Rycerz", "Akcja", "Christopher Nolan", 152, 9.1, "Batman staje do walki z genialnym i nieobliczalnym Jokerem.", ["Christian Bale", "Heath Ledger", "Aaron Eckhart"]),
        ("Shrek", "Animacja", "Andrew Adamson", 90, 8.5, "Zrzędliwy ogr wyrusza na misję uratowania księżniczki Fiony.", ["Mike Myers", "Eddie Murphy", "Cameron Diaz"]),
        ("Władca Pierścieni: Drużyna Pierścienia", "Fantasy", "Peter Jackson", 178, 9.0, "Hobbit Frodo wyrusza w podróż, by zniszczyć Jedyny Pierścień.", ["Elijah Wood", "Ian McKellen", "Viggo Mortensen"]),
        ("Chłopaki nie płaczą", "Komedia", "Olaf Lubaszenko", 96, 8.2, "Młody skrzypek przypadkowo wplątuje się w gangsterskie porachunki.", ["Maciej Stuhr", "Cezary Pazura", "Michał Milowicz"]),
    ]
    movie_docs = []
    for i, (title, genre, director, dur, rating, desc, actors) in enumerate(movies_data):
        doc = {
            "title": title,
            "genre": genre,
            "director": director,
            "duration": dur,
            "rating": rating,
            "description": desc,
            "actors": actors,
            "added_at": now - timedelta(days=15 - i),
            "is_available": True,
        }
        res = movies_col.insert_one(doc)
        doc["_id"] = res.inserted_id
        movie_docs.append(doc)

    # 3. 4 aktywne wypożyczenia + 1 archiwalne (zwrócone)
    active_pairs = [(0, 0), (0, 1), (1, 2), (2, 3)]
    for idx, (c_idx, m_idx) in enumerate(active_pairs):
        c = client_docs[c_idx]
        m = movie_docs[m_idx]
        r_date = now - timedelta(hours=6 * (idx + 1))
        rentals_col.insert_one({
            "client_id": str(c["_id"]),
            "client_name": f"{c['first_name']} {c['last_name']}",
            "movie_id": str(m["_id"]),
            "movie_title": m["title"],
            "rental_date": r_date,
            "planned_return_date": r_date + timedelta(days=RENTAL_DAYS),
            "actual_return_date": None,
        })
        movies_col.update_one({"_id": m["_id"]}, {"$set": {"is_available": False}})

    # Jedno historyczne (zwrócone) wypożyczenie dla przykładu
    c_hist = client_docs[3]
    m_hist = movie_docs[4]
    hist_date = now - timedelta(days=5)
    rentals_col.insert_one({
        "client_id": str(c_hist["_id"]),
        "client_name": f"{c_hist['first_name']} {c_hist['last_name']}",
        "movie_id": str(m_hist["_id"]),
        "movie_title": m_hist["title"],
        "rental_date": hist_date,
        "planned_return_date": hist_date + timedelta(days=RENTAL_DAYS),
        "actual_return_date": hist_date + timedelta(days=1, hours=4),
    })


@app.on_event("startup")
def on_startup():
    seed_database()


# --- Endpointy Autoryzacji ---
@app.post("/api/auth/login")
def login(data: LoginRequest):
    user = users_col.find_one({"username": data.username.strip()})
    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Błędny login lub hasło.")
    active = rentals_col.count_documents({"client_id": str(user["_id"]), "actual_return_date": None})
    return {"token": create_token(user), "user": serialize_user(user, active)}


@app.post("/api/auth/register")
def register(data: RegisterRequest):
    username = data.username.strip()
    if users_col.find_one({"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}}):
        raise HTTPException(status_code=400, detail="Użytkownik o takim loginie już istnieje.")
    doc = {
        "username": username,
        "password_hash": hash_password(data.password),
        "role": "client",
        "first_name": data.first_name.strip(),
        "last_name": data.last_name.strip(),
        "address": data.address.strip(),
        "phone": data.phone.strip(),
        "registered_at": datetime.now(timezone.utc),
    }
    res = users_col.insert_one(doc)
    doc["_id"] = res.inserted_id
    return {"token": create_token(doc), "user": serialize_user(doc, 0)}


@app.get("/api/auth/me")
def get_me(user: dict = Depends(get_current_user)):
    active = rentals_col.count_documents({"client_id": str(user["_id"]), "actual_return_date": None})
    return serialize_user(user, active)


# --- Endpointy Filmów (CRUD + wyszukiwanie i sortowanie) ---
@app.get("/api/movies")
def list_movies(
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="title"),
    order: str = Query(default="asc"),
    only_available: bool = Query(default=False),
    user: dict = Depends(get_current_user),
):
    query = {}
    if only_available:
        query["is_available"] = True
    if search and search.strip():
        regex = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [{"title": regex}, {"genre": regex}]

    allowed_sorts = {"title", "genre", "director", "duration", "rating", "added_at"}
    sort_field = sort_by if sort_by in allowed_sorts else "title"
    sort_dir = -1 if order == "desc" else 1

    docs = movies_col.find(query).sort(sort_field, sort_dir)
    return [serialize_movie(d) for d in docs]


@app.post("/api/movies")
def add_movie(data: MovieRequest, admin: dict = Depends(require_admin)):
    title = data.title.strip()
    if movies_col.find_one({"title": {"$regex": f"^{re.escape(title)}$", "$options": "i"}}):
        raise HTTPException(status_code=400, detail=f"Film o tytule '{title}' już istnieje w bazie.")
    doc = {
        "title": title,
        "genre": data.genre.strip(),
        "director": data.director.strip(),
        "duration": data.duration,
        "rating": data.rating,
        "description": data.description.strip(),
        "actors": [a.strip() for a in data.actors if a.strip()],
        "added_at": datetime.now(timezone.utc),
        "is_available": True,
    }
    res = movies_col.insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_movie(doc)


@app.put("/api/movies/{movie_id}")
def update_movie(movie_id: str, data: MovieRequest, admin: dict = Depends(require_admin)):
    oid = parse_oid(movie_id)
    existing = movies_col.find_one({"_id": oid})
    if not existing:
        raise HTTPException(status_code=404, detail="Nie znaleziono filmu.")

    title = data.title.strip()
    duplicate = movies_col.find_one({
        "title": {"$regex": f"^{re.escape(title)}$", "$options": "i"},
        "_id": {"$ne": oid},
    })
    if duplicate:
        raise HTTPException(status_code=400, detail=f"Inny film o tytule '{title}' już istnieje.")

    update_fields = {
        "title": title,
        "genre": data.genre.strip(),
        "director": data.director.strip(),
        "duration": data.duration,
        "rating": data.rating,
        "description": data.description.strip(),
        "actors": [a.strip() for a in data.actors if a.strip()],
    }
    movies_col.update_one({"_id": oid}, {"$set": update_fields})
    return serialize_movie(movies_col.find_one({"_id": oid}))


@app.delete("/api/movies/{movie_id}")
def delete_movie(movie_id: str, admin: dict = Depends(require_admin)):
    oid = parse_oid(movie_id)
    movie = movies_col.find_one({"_id": oid})
    if not movie:
        raise HTTPException(status_code=404, detail="Nie znaleziono filmu.")

    active = rentals_col.find_one({"movie_id": movie_id, "actual_return_date": None})
    if not movie.get("is_available", True) or active:
        raise HTTPException(status_code=400, detail="Nie można usunąć filmu, który jest aktualnie wypożyczony.")

    movies_col.delete_one({"_id": oid})
    return {"message": "Film został usunięty."}


# --- Endpointy Klientów (CRUD - tylko Admin) ---
@app.get("/api/clients")
def list_clients(admin: dict = Depends(require_admin)):
    docs = users_col.find({"role": "client"}).sort("last_name", 1)
    result = []
    for d in docs:
        active = rentals_col.count_documents({"client_id": str(d["_id"]), "actual_return_date": None})
        result.append(serialize_user(d, active))
    return result


@app.post("/api/clients")
def add_client(data: RegisterRequest, admin: dict = Depends(require_admin)):
    username = data.username.strip()
    if users_col.find_one({"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}}):
        raise HTTPException(status_code=400, detail="Klient o takim loginie już istnieje.")
    doc = {
        "username": username,
        "password_hash": hash_password(data.password),
        "role": "client",
        "first_name": data.first_name.strip(),
        "last_name": data.last_name.strip(),
        "address": data.address.strip(),
        "phone": data.phone.strip(),
        "registered_at": datetime.now(timezone.utc),
    }
    res = users_col.insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_user(doc, 0)


@app.put("/api/clients/{client_id}")
def update_client(client_id: str, data: ClientUpdateRequest, admin: dict = Depends(require_admin)):
    oid = parse_oid(client_id)
    existing = users_col.find_one({"_id": oid, "role": "client"})
    if not existing:
        raise HTTPException(status_code=404, detail="Nie znaleziono klienta.")

    update_fields = {
        "first_name": data.first_name.strip(),
        "last_name": data.last_name.strip(),
        "address": data.address.strip(),
        "phone": data.phone.strip(),
    }
    if data.password and data.password.strip():
        update_fields["password_hash"] = hash_password(data.password.strip())

    users_col.update_one({"_id": oid}, {"$set": update_fields})
    new_full_name = f"{update_fields['first_name']} {update_fields['last_name']}"
    rentals_col.update_many({"client_id": client_id}, {"$set": {"client_name": new_full_name}})

    active = rentals_col.count_documents({"client_id": client_id, "actual_return_date": None})
    return serialize_user(users_col.find_one({"_id": oid}), active)


@app.delete("/api/clients/{client_id}")
def delete_client(client_id: str, admin: dict = Depends(require_admin)):
    oid = parse_oid(client_id)
    client = users_col.find_one({"_id": oid, "role": "client"})
    if not client:
        raise HTTPException(status_code=404, detail="Nie znaleziono klienta.")

    active = rentals_col.count_documents({"client_id": client_id, "actual_return_date": None})
    if active > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Nie można usunąć klienta, ponieważ ma {active} aktywne wypożyczenie(a).",
        )

    users_col.delete_one({"_id": oid})
    return {"message": "Klient został usunięty."}


# --- Endpointy Wypożyczeń i Zwrotów ---
@app.get("/api/rentals")
def list_rentals(
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="rental_date"),
    order: str = Query(default="desc"),
    user: dict = Depends(get_current_user),
):
    query = {}
    if user["role"] != "admin":
        query["client_id"] = str(user["_id"])

    sort_field = sort_by if sort_by in {"client_name", "rental_date"} else "rental_date"
    sort_dir = -1 if order == "desc" else 1

    docs = list(rentals_col.find(query).sort(sort_field, sort_dir))
    serialized = [serialize_rental(d) for d in docs]

    if search and search.strip():
        q = search.strip().lower()
        serialized = [
            r for r in serialized
            if q in r["client_name"].lower()
            or q in r["movie_title"].lower()
            or q in r["movie_id"].lower()
            or (r["rental_date"] and q in r["rental_date"].lower())
        ]
    return serialized


@app.post("/api/rentals")
def rent_movie(data: RentalRequest, user: dict = Depends(get_current_user)):
    # 1. Ustal klienta
    if user["role"] == "admin":
        target_client = None
        if data.client_id and data.client_id.strip():
            target_client = users_col.find_one({"_id": parse_oid(data.client_id.strip()), "role": "client"})
        elif data.client_name and data.client_name.strip():
            parts = data.client_name.strip().split()
            if len(parts) >= 2:
                target_client = users_col.find_one({
                    "role": "client",
                    "first_name": {"$regex": f"^{re.escape(parts[0])}$", "$options": "i"},
                    "last_name": {"$regex": f"^{re.escape(' '.join(parts[1:]))}$", "$options": "i"},
                })
        if not target_client:
            raise HTTPException(status_code=404, detail="Nie znaleziono klienta o podanym ID lub imieniu i nazwisku.")
    else:
        target_client = user

    # 2. Ustal film
    movie = None
    if data.movie_id and data.movie_id.strip():
        movie = movies_col.find_one({"_id": parse_oid(data.movie_id.strip())})
    elif data.movie_title and data.movie_title.strip():
        movie = movies_col.find_one({
            "title": {"$regex": f"^{re.escape(data.movie_title.strip())}$", "$options": "i"}
        })
    if not movie:
        raise HTTPException(status_code=404, detail="Nie znaleziono filmu o podanym ID lub tytule.")

    # 3. Walidacja dostępności i limitu 3 filmów
    if not movie.get("is_available", True):
        raise HTTPException(status_code=400, detail=f"Film '{movie['title']}' jest obecnie wypożyczony.")

    client_id_str = str(target_client["_id"])
    active_count = rentals_col.count_documents({"client_id": client_id_str, "actual_return_date": None})
    if active_count >= MAX_RENTALS:
        raise HTTPException(
            status_code=400,
            detail=f"Klient przekroczył limit wypożyczeń (maksymalnie {MAX_RENTALS} filmy naraz).",
        )

    # 4. Zapis wypożyczenia (+2 dni na zwrot)
    now = datetime.now(timezone.utc)
    rental_doc = {
        "client_id": client_id_str,
        "client_name": f"{target_client['first_name']} {target_client['last_name']}",
        "movie_id": str(movie["_id"]),
        "movie_title": movie["title"],
        "rental_date": now,
        "planned_return_date": now + timedelta(days=RENTAL_DAYS),
        "actual_return_date": None,
    }
    res = rentals_col.insert_one(rental_doc)
    rental_doc["_id"] = res.inserted_id
    movies_col.update_one({"_id": movie["_id"]}, {"$set": {"is_available": False}})
    return serialize_rental(rental_doc)


@app.post("/api/rentals/{rental_id}/return")
def return_movie(rental_id: str, admin: dict = Depends(require_admin)):
    oid = parse_oid(rental_id)
    rental = rentals_col.find_one({"_id": oid})
    if not rental:
        raise HTTPException(status_code=404, detail="Nie znaleziono wypożyczenia.")
    if rental.get("actual_return_date") is not None:
        raise HTTPException(status_code=400, detail="Ten film został już wcześniej zwrócony.")

    now = datetime.now(timezone.utc)
    rentals_col.update_one({"_id": oid}, {"$set": {"actual_return_date": now}})
    movies_col.update_one({"_id": ObjectId(rental["movie_id"])}, {"$set": {"is_available": True}})
    return serialize_rental(rentals_col.find_one({"_id": oid}))


# --- Serwowanie graficznego interfejsu (GUI) ---
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_gui():
    return FileResponse("static/index.html")