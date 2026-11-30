# 🎬 Wypożyczalnia Video (NoSQL + Chmura)

Aplikacja webowa symulująca działanie wypożyczalni video, oparta na bazie danych NoSQL (**MongoDB**) oraz wdrożona w chmurze z wykorzystaniem konteneryzacji (**Docker**) i automatycznego potoku **CI/CD (GitHub Actions)**.

* **Aplikacja w chmurze (HTTPS):** https://wypozyczalnia-video.onrender.com
* **Repozytorium:** https://github.com/SoKolodziejczyk/wypozyczalnia-video

## Konta testowe
* **Administrator:** `admin` / `admin123`
* **Klient:** `jan` / `haslo123` (możliwa również rejestracja nowych użytkowników)

## Spełnione kryteria (ocena dobra – `db`)
1. **dst – Aplikacja CRUD w chmurze + potok CI/CD:** pełna obsługa CRUD dla filmów, klientów i wypożyczeń, baza MongoDB Atlas oraz automatyczny potok `.github/workflows/deploy.yml` (budowanie obrazu Docker, publikacja do GitHub Container Registry i automatyczne wdrożenie na Render.com).
2. **dst+ – Bezpieczeństwo przesyłania i przechowywania danych:** szyfrowana komunikacja HTTPS (TLS) z aplikacją oraz TLS z bazą MongoDB Atlas, hashowanie haseł algorytmem `bcrypt`, uwierzytelnianie tokenami JWT, brak haseł w kodzie (zmienne środowiskowe i GitHub Secrets).
3. **db – Konteneryzacja Docker / Docker Compose:** plik `Dockerfile` do budowy obrazu produkcyjnego oraz `docker-compose.yml` orkiestrujący aplikację i bazę MongoDB z trwałym woluminem (`mongo_data`) i dedykowaną siecią (`video_net`).

## Funkcjonalności (MNBD – MongoDB)
* 3 kolekcje w MongoDB: `movies`, `users`, `rentals` (dane startowe: 12 filmów, 5 klientów + admin, 4 aktywne wypożyczenia).
* Limit maks. 3 aktywnych wypożyczeń na klienta, czas wypożyczenia: 2 dni.
* **Administrator:** pełny CRUD filmów i klientów, wyszukiwanie i sortowanie filmów oraz wypożyczeń, wypożyczanie filmów klientom, wyłączna obsługa zwrotów.
* **Klient:** rejestracja, przeglądanie i wyszukiwanie filmów, wypożyczanie oraz podgląd własnych wypożyczeń.
* Walidacja i obsługa błędów (blokada duplikatów tytułów, zakaz usuwania wypożyczonego filmu oraz klienta z aktywnymi wypożyczeniami).

## Uruchomienie lokalne (Docker Compose)
```bash
git clone [https://github.com/SoKolodziejczyk/wypozyczalnia-video.git](https://github.com/SoKolodziejczyk/wypozyczalnia-video.git)
cd wypozyczalnia-video
docker compose up --build