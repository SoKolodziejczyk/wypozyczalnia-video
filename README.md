# 🎬 Wypożyczalnia Video (NoSQL + Chmura – Mikrousługi)

Aplikacja webowa symulująca działanie wypożyczalni video, oparta na bazie danych NoSQL (**MongoDB**) oraz wdrożona w chmurze w architekturze **mikrousług** z wykorzystaniem konteneryzacji (**Docker / Docker Compose**) i automatycznego potoku **CI/CD (GitHub Actions)**.

* **Aplikacja w chmurze – Frontend (HTTPS):** https://wypozyczalnia-video-1.onrender.com
* **Backend REST API (HTTPS):** https://wypozyczalnia-video.onrender.com
* **Repozytorium:** https://github.com/SoKolodziejczyk/wypozyczalnia-video

## Konta testowe
* **Administrator:** `admin` / `admin123`
* **Klient:** `jan` / `haslo123` (możliwa również rejestracja nowych użytkowników)

## Spełnione kryteria (PwCO – ocena dobra plus `db+` / 4.5)
1. **dst – Aplikacja CRUD w chmurze + potok CI/CD:** pełna obsługa CRUD dla filmów, klientów i wypożyczeń, baza danych w chmurze **MongoDB Atlas (DBaaS)** oraz automatyczny potok `.github/workflows/deploy.yml` (budowanie obrazów Docker, publikacja do GitHub Container Registry i automatyczne wdrożenie obu usług na Render.com).
2. **dst+ – Bezpieczeństwo przesyłania i przechowywania danych:** szyfrowana komunikacja **HTTPS (TLS)** dla obu usług oraz szyfrowane połączenie **TLS** z MongoDB Atlas, hashowanie haseł algorytmem `bcrypt`, uwierzytelnianie tokenami **JWT**, brak haseł w kodzie (zmienne środowiskowe na Renderze i **GitHub Secrets**).
3. **db – Konteneryzacja Docker / Docker Compose:** osobne pliki `Dockerfile` dla usług (`frontend/Dockerfile`, `backend/Dockerfile`) oraz `docker-compose.yml` orkiestrujący środowisko lokalne z trwałym woluminem (`mongo_data`) i dedykowaną siecią (`video_net`).
4. **db+ – Architektura mikrousług:** aplikacja rozdzielona na dwie niezależne, komunikujące się ze sobą usługi kontenerowe wdrożone w chmurze Render.com:
   * **Frontend (`nginx:alpine`)** – serwuje interfejs użytkownika i działa jako *Reverse Proxy*, kierując zapytania `/api/*` do kontenera backendowego,
   * **Backend (`python:3.11-slim` + FastAPI)** – obsługuje logikę biznesową, autoryzację JWT i komunikację z bazą MongoDB Atlas.

## Uruchomienie lokalne (Docker Compose)
```bash
git clone [https://github.com/SoKolodziejczyk/wypozyczalnia-video.git](https://github.com/SoKolodziejczyk/wypozyczalnia-video.git)
cd wypozyczalnia-video
docker compose up --build