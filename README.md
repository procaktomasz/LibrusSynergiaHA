# 🎓 Librus APIX Integration for Home Assistant

Integracja Home Assistant z systemem Librus Synergia, umożliwiająca monitorowanie ocen, wiadomości, frekwencji i innych danych szkolnych. 
W najnowszej wersji wprowadziliśmy także wsparcie dla **Sztucznej Inteligencji** do analizy i podsumowywania wyników!

## ✨ Funkcje i Nowości (v3.0)

- 🤖 **Tygodniowe i Dzienne Podsumowanie AI (NOWOŚĆ)** - generowanie inteligentnych raportów z postępów oraz zwięzłych podsumowań wiadomości (dla rodzica i ucznia).
- 🧠 **Adaptacyjne odświeżanie i Cache (NOWOŚĆ)** - inteligentne odpytywanie Librusa (rzadziej w nocy) i odporność na awarie dziennika.
- 🎮 **Nauka i To-Do (NOWOŚĆ)** - interaktywna lista "Przygotowanie do lekcji" przypominająca o sprawdzianach (gamifikacja).
- 📬 **Pobieranie treści wiadomości (NOWOŚĆ)** - nowa usługa `get_message` i pełna kontrola nad statusem "przeczytane".
- 🚨 **Uwagi o zachowaniu (NOWOŚĆ)** - nowy czujnik monitorujący uwagi pozytywne i negatywne.
- ⚡ **Zdarzenia / Events (NOWOŚĆ)** - automatyzacje oparte na eventach (np. `librus_apix_nowa_ocena`).
- 📊 **Monitoring ocen** - wszystkie oceny ze wszystkich przedmiotów
- 📈 **Statystyki** - średnie ocen, liczba ocen, trend
- 📅 **Kalendarze** - wbudowany plan lekcji (z obsługą zastępstw!) i terminarz w HA
- ✅ **Zadania domowe** - wsparcie dla systemowych list To-Do
- 📢 **Ogłoszenia** - odczyt szkolnej tablicy ogłoszeń
- 👨‍🎓 **Frekwencja** - monitorowanie spóźnień i nieobecności

> 🚀 **Kreator Dashboardu Online:** Możesz wygenerować spersonalizowany panel dla dowolnej liczby uczniów bez uruchamiania skryptów, bezpośrednio w przeglądarce:  
> 👉 **[Otwórz Kreator Dashboardu Online](https://procaktomasz.github.io/LibrusSynergiaHA/)**

---

## 📦 Instalacja

### Opcja 1: HACS (Zalecana)

Kliknij poniższy przycisk, aby automatycznie dodać repozytorium do HACS z właściwą kategorią:

[![Otwórz w HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=procaktomasz&repository=LibrusSynergiaHA&category=integration)

Lub ręcznie:

1. Otwórz HACS w Home Assistant
2. Kliknij trzy kropki (⋮) w prawym górnym rogu
3. Wybierz **"Custom repositories"**
4. W polu URL wpisz dokładnie: `https://github.com/procaktomasz/LibrusSynergiaHA`  
   ⚠️ **Bez `.git` na końcu!**
5. W polu **Category** wybierz: **`Integration`**  
   ⚠️ **NIE wybieraj "AppDaemon", "Plugin" ani żadnej innej opcji!**
6. Kliknij **ADD**
7. Znajdź **"Librus Synergia HA"** na liście i zainstaluj
8. Restartuj Home Assistant

> **Uwaga:** Błąd *"is not a valid app repository"* pojawia się, gdy w kroku 5 zostanie wybrana nieprawidłowa kategoria (np. "AppDaemon"). Upewnij się, że wybrano **Integration**.

### Opcja 2: Instalacja manualna

1. Skopiuj folder `custom_components/librus_apix` do `config/custom_components/`
2. Restartuj Home Assistant
3. Idź do Konfiguracja > Integracje > Dodaj integrację
4. Wyszukaj "Librus APIX"

---

## ⚙️ Konfiguracja

1. W Home Assistant: **Ustawienia** > **Urządzenia oraz usługi** > **Dodaj integrację**
2. Wyszukaj **"Librus APIX"**  
3. Podaj swoje dane logowania do Librus Synergia.
4. Kliknij **"Zatwierdź"**

> **Konta bez dostępu do dziennika (np. przedszkolne):** jeśli Librus pokazuje dla konta „Brak dostępu” do części modułów, integracja pomija je i pobiera tylko dostępne dane (np. wiadomości). Gdy konto nie ma dostępu ani do dziennika, ani do wiadomości, kreator dodawania integracji wyświetli komunikat zamiast tworzyć pusty wpis.

### Opcje integracji i Asystent AI
Po zainstalowaniu integracji możesz dostosować jej działanie klikając **"Konfiguruj"** na karcie integracji:
* **Krok 1 (Ustawienia ogólne):** Liczba pobieranych wiadomości, włączenie pobierania pełnej treści oraz liczba dni wyprzedzenia dla przypomnień o sprawdzianach (moduł To-Do) oraz częstotliwość odpytywania Librusa: osobno w dni robocze 7:00–16:00 (domyślnie co 15 min, zakres 15–240) i w pozostałym czasie (domyślnie co 120 min, zakres 30–720). Większe wartości to mniej zapytań do Librusa. Opcja „Pokazuj oceny niewliczane do średniej” (domyślnie wyłączona) pokazuje oceny oznaczone w Librusie jako niewliczane (np. poprawione) z oznaczeniem `*` – bez niej są ukryte, jak w aplikacji mobilnej Librusa.
* **Krok 2 (Asystent AI):** Włączenie generowania raportów, wybór agenta konwersacyjnego HA (np. OpenAI, Google Gemini, Ollama) oraz pełna personalizacja promptów.

---

## 🚀 Sensory i Encje

Integracja tworzy następujące sensory i encje:

| Sensor / Przycisk | Opis | Wartość |
|---|---|---|
| `sensor.librus_[uczen]` | Informacje o uczniu (klasa, wychowawca, szkoła) | imię i nazwisko |
| `sensor.librus_[uczen]_szczesliwy_numerek` | Szczęśliwy numerek dnia | numer |
| `sensor.librus_[uczen]_oceny` | Wszystkie oceny bieżącego semestru (liczbowe, punktowe/procentowe i opisowe – także z nowego schematu z obszarami oceniania); przy ocenach punktowych/procentowych zawiera pełną treść | liczba ocen |
| `sensor.librus_[uczen]_srednia_ocen` | **Globalna średnia** ze wszystkich przedmiotów (oceny 1–6, bez ocen niewliczanych do średniej) | float (wykres 📈) |
| `sensor.librus_[uczen]_wiadomosci` | Ostatnie wiadomości (domyślnie 10, konfigurowalne) | liczba nieprzeczytanych |
| `sensor.librus_[uczen]_uwagi` | (NOWOŚĆ) Uwagi o zachowaniu (pozytywne, negatywne, neutralne) | liczba uwag |
| `sensor.librus_[uczen]_zachowanie` | (NOWOŚĆ v3.0.1) Punkty i oceny z zachowania (startowe, suma okres 1 i 2, oceny przewidywane i roczne oraz szczegółowe wpisy punktowe) | punkty zachowania lub ocena |
| `sensor.librus_[uczen]_<przedmiot>` | Oceny z danego przedmiotu (np. `sensor.librus_matematyka`) | lista ocen: "4, 3+, 5" |
| `sensor.librus_[uczen]_srednia_<przedmiot>` | **Średnia** z danego przedmiotu (oceny 1–6; przy samych wynikach procentowych – średnia z procentów, dodatkowo atrybut `srednia_procent`) | float (wykres 📈) |
| `sensor.librus_[uczen]_plan_lekcji` | Plan lekcji na pełne 7 dni z rozbiciem na dni tygodnia i zastępstwa | - |
| `sensor.librus_[uczen]_frekwencja` | Lista nieobecności i spóźnień, rozbicie na usprawiedliwione / nieusprawiedliwione / zwolnienia oraz **frekwencja w %** | liczba nieobecności |
| `sensor.librus_[uczen]_tematy_lekcji` | **Tematy zrealizowanych lekcji** z ostatnich 7 dni wraz z wpisem frekwencji i zastępcami | liczba lekcji dzisiaj |
| `sensor.librus_[uczen]_terminarz` | Nadchodzące wpisy terminarza (sprawdziany, kartkówki, wydarzenia) | liczba wpisów |
| `sensor.librus_[uczen]_zadania_od_nauczycieli` | Zadania od nauczycieli (moduł widoczny na koncie ucznia, na koncie rodzica zwykle pusty): przedmiot, temat, treść, termin, czy przeczytane / zrobione, liczba plików; lista tylko z terminem z ostatnich 21 dni i przyszłym | zadania do zrobienia (termin od dziś) |
| `sensor.librus_[uczen]_ogloszenia` | Najnowsze ogłoszenia ze szkolnej tablicy | liczba ogłoszeń |
| `sensor.librus_[uczen]_podsumowanie_ai_rodzic` | (NOWOŚĆ) Raport tygodniowy AI dla rodzica | skrót do 250 znaków (pełny raport w atrybucie `pełny_tekst`) |
| `sensor.librus_[uczen]_podsumowanie_ai_uczen` | (NOWOŚĆ) Raport motywujący AI dla ucznia | skrót do 250 znaków (pełny raport w atrybucie `pełny_tekst`) |
| `sensor.librus_[uczen]_podsumowanie_wiadomosci_ai_rodzic` | (NOWOŚĆ) Dzienne podsumowanie wiadomości dla rodzica | skrót (pełny raport w atrybucie `pełny_tekst`) |
| `sensor.librus_[uczen]_podsumowanie_wiadomosci_ai_uczen` | (NOWOŚĆ) Dzienne podsumowanie wiadomości dla ucznia | skrót (pełny raport w atrybucie `pełny_tekst`) |
| `calendar.*_calendar_timetable` | Wbudowany kalendarz lekcji ucznia | wydarzenia |
| `calendar.*_calendar_schedule` | Wbudowany kalendarz sprawdzianów i wydarzeń | wydarzenia |
| `todo.*_todo_zadania_domowe_to_do` | Systemowa lista zadań domowych z terminami oddania | lista zadań |
| `todo.*_todo_przygotowanie_do_lekcji_to_do` | (NOWOŚĆ) Systemowa lista przygotowań do sprawdzianów | przypomnienia |
| `binary_sensor.*_nauka_odrobiona` | (NOWOŚĆ) Czujnik informujący, czy uczeń odrobił naukę | ON / OFF |
| `button.*_generuj_podsumowanie_ai` | (NOWOŚĆ) Przycisk generujący raport tygodniowy AI | - |
| `button.*_generuj_podsumowanie_wiadomosci_ai` | (NOWOŚĆ) Przycisk generujący raport z wiadomości AI | - |
| `button.*_odswiez_dane` | Przycisk ręcznego wymuszenia odświeżenia danych | - |

Sensory średnich mają `state_class: measurement` — HA automatycznie rysuje dla nich wykres historyczny po kliknięciu w encję.

### 📚 Moduł Nauki i Zadań (To-Do)

Integracja dostarcza interaktywne listy zadań (To-Do) połączone z kalendarzem Librusa, pozwalające na tworzenie automatyzacji opartych na gamifikacji (np. blokada konsoli, dopóki sprawdziany nie zostaną "odklikane").

1. **Zadania domowe (`todo.librus_[uczen]_zadania_domowe_to_do`)** – Automatycznie synchronizowana, podglądowa lista bieżących zadań nadanych przez nauczycieli w systemie. (Z powodu ograniczeń API Librusa, jest tylko do odczytu).
2. **Przygotowanie do lekcji (`todo.librus_[uczen]_przygotowanie_do_lekcji_to_do`)** – *[NOWOŚĆ]* Interaktywna lista wyzwań. Integracja automatycznie generuje i dodaje przypomnienia o nauce do każdego zbliżającego się w Terminarzu sprawdzianu, kartkówki czy klasówki. W Opcjach integracji sam ustalasz, na ile dni przed sprawdzianem przypomnienie ma trafić na listę. Uczeń może samodzielnie wykreślić ten punkt jako zrobiony bezpośrednio w interfejsie HA (stan zapisuje się na stałe).

🎮 **Wskazówka:** Do dyspozycji masz ukrytą encję `binary_sensor.librus_[uczen]_nauka_odrobiona`. Przyjmuje ona stan `WŁĄCZONY (on)` tylko wtedy, gdy na interaktywnej liście przygotowań do lekcji nie zalegają żadne nieodkliknięte sprawdziany z nadchodzących dni. 
To najprostsza metoda na stworzenie w Home Assistant warunku blokującego dostęp do sprzętu rozrywkowego!

---

## 🤖 Moduł Asystenta AI

Wraz z wersją 3.0.0 integracja została wyposażona w potężne funkcje automatycznego podsumowywania ocen, frekwencji oraz wiadomości przez Sztuczną Inteligencję (wymaga podpięcia asystenta AI, np. OpenAI, Google Gemini lub lokalnego modelu do Home Assistanta).

Generowane są dwa rodzaje raportów:
1. **Tygodniowe Podsumowanie Postępów:** Osobne podsumowanie dla rodzica oraz motywujący raport bezpośrednio dla ucznia.
2. **Dzienne Podsumowanie Wiadomości:** Analiza nowych komunikatów ze szkoły, zadań i ważnych terminów.

> **Wskazówka dot. sensorów AI:** Stan sensora (`state`) zawiera zwięzły skrót (do 250 znaków) przygotowany specjalnie pod powiadomienia push na telefon. Kompletny, wielolinijkowy raport sformatowany w Markdown znajduje się w atrybucie `pełny_tekst` i najlepiej wyświetlać go na karcie Markdown w Lovelace.

### 📝 Niestandardowe Prompty AI i Tagi

Integracja pozwala na zdefiniowanie własnych instrukcji (promptów) w opcjach konfiguracji (Krok 2: Ustawienia AI). Możesz w nich użyć następujących zmiennych (tagów), które zostaną automatycznie podmienione na aktualne dane z Twojego dziennika Librus:

#### Dostępne znaczniki w Podsumowaniu Tygodnia:
* `{dzisiejsza_data}` – Bieżąca data (RRRR-MM-DD)
* `{imie}` – Imię ucznia
* `{oceny}` – Tekstowa lista ocen zdobytych w ostatnich 7 dniach (obsługuje `{oceny:DNI}`, np. `{oceny:14}`)
* `{frekwencja}` – Procent frekwencji z ostatnich 7 dni (obsługuje `{frekwencja:DNI}`, np. `{frekwencja:14}`)
* `{nieobecnosci}` – Wyszczególnione spóźnienia i nieobecności z ostatnich 7 dni z datami i przedmiotami (obsługuje `{nieobecnosci:DNI}`)
* `{frekwencja_semestr}` – Ogólny procent obecności ucznia w całym bieżącym semestrze
* `{sprawdziany}` – Zapowiedziane sprawdziany i kartkówki z terminarza na najbliższe 7 dni (obsługuje `{sprawdziany:DNI}`)
* `{zadania}` – Zadania domowe z modułu zadań na najbliższe 7 dni (obsługuje `{zadania:DNI}`)
* `{uwagi}` – Pozytywne i negatywne uwagi od nauczycieli z ostatnich 7 dni (obsługuje `{uwagi:DNI}`)
* `{plan_jutro}` – Plan najbliższego dnia z lekcjami po dzisiejszym (w piątek – poniedziałek), z godzinami, salami i oznaczeniami odwołanych lekcji, zastępstw i zajęć dodatkowych

#### Dostępne znaczniki w Podsumowaniu Wiadomości:
* `{dzisiejsza_data}` – Aktualna data (w formacie `RRRR-MM-DD`), ułatwiająca modelowi analizę aktualności i filtrowanie starszych wiadomości
* `{imie}` – Imię ucznia
* `{wiadomosci}` – Zestawienie statusu skrzynki, wiadomości nieodczytanych oraz odczytanych z pobraną treścią; wiadomość, na którą rodzic już odpowiedział (temat w folderze „Wysłane”), ma dopisek „Status: ODPOWIEDZIANO przez rodzica”, żeby AI nie przypominało o sprawie już załatwionej
* Wszystkie znaczniki z Podsumowania Tygodnia (np. `{plan_jutro}`, `{sprawdziany}`, `{zadania}`) – pozwalają w wieczornym podsumowaniu połączyć wiadomości z planem i zadaniami na następny dzień

---

## 🧩 Gotowy panel

Nie chcesz składać kart samodzielnie? W katalogu [`examples/dashboard`](examples/dashboard) jest gotowy panel „Szkoła” (strona główna + podwidok każdego ucznia) do wklejenia w edytorze kodu źródłowego panelu, oraz generator dla dowolnej liczby uczniów.

> 🚀 **Kreator Dashboardu Online:** Możesz wygenerować spersonalizowany panel dla dowolnej liczby uczniów bez uruchamiania skryptów, bezpośrednio w przeglądarce:  
> 👉 **[Otwórz Kreator Dashboardu Online](https://procaktomasz.github.io/LibrusSynergiaHA/)**

---

## 📊 Przykładowe karty Lovelace

> **WAŻNE:** Pamiętaj, aby we wszystkich poniższych nazwach zmienić `imie_nazwisko` na poprawne dane z Twoich encji!

### NOWOŚĆ: Karta Tygodniowego Podsumowania AI
```yaml
type: custom:stack-in-card
cards:
  - type: custom:mushroom-title-card
    title: 🤖 Podsumowanie Tygodnia (AI)
    subtitle: Co słychać w szkole?
  - type: markdown
    content: >
      {% set profil = 'imie_nazwisko' %}
      {% set encja = 'sensor.librus_' ~ profil ~ '_podsumowanie_ai_rodzic' %}
      {% set raport = state_attr(encja, 'pełny_tekst') %}
      
      {% if raport %}
        {{ raport }}
      {% else %}
        Asystent AI jeszcze nie wygenerował raportu. Naciśnij przycisk poniżej!
      {% endif %}
  - type: button
    tap_action:
      action: toggle
    entity: button.librus_imie_nazwisko_generuj_podsumowanie_ai
    name: Generuj nowe podsumowanie
    icon: mdi:robot-excited
```

### NOWOŚĆ: Karta Dziennego Streszczenia Wiadomości AI
```yaml
type: custom:stack-in-card
cards:
  - type: custom:mushroom-title-card
    title: 📬 Streszczenie Wiadomości (AI)
    subtitle: Najważniejsze komunikaty i terminy
  - type: markdown
    content: >
      {% set profil = 'imie_nazwisko' %}
      {% set encja = 'sensor.librus_' ~ profil ~ '_podsumowanie_wiadomosci_ai_rodzic' %}
      {% set raport = state_attr(encja, 'pełny_tekst') %}
      
      {% if raport %}
        {{ raport }}
      {% else %}
        Brak nowego podsumowania. Naciśnij przycisk, aby przeanalizować skrzynkę!
      {% endif %}
  - type: button
    tap_action:
      action: toggle
    entity: button.librus_imie_nazwisko_generuj_podsumowanie_wiadomosci_ai
    name: Przeanalizuj wiadomości
    icon: mdi:message-processing
```

### NOWOŚĆ: Karta Uwag o Zachowaniu
```yaml
type: markdown
title: 🚨 Uwagi o Zachowaniu
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja = 'sensor.librus_' ~ profil ~ '_uwagi' %}
  {% set uwagi = state_attr(encja, 'lista_uwag') %}

  {% if uwagi == none %}
  ⚠️ Błąd: Nie znaleziono encji.
  {% elif uwagi | length > 0 %}
  {% for u in uwagi %}
  **{{ u.data }}** ({{ u.nauczyciel }}) 
  > {% if u.typ == 'Positive' %}🟢{% elif u.typ == 'Negative' %}🔴{% else %}⚪{% endif %} **{{ u.kategoria }}**
  > {{ u.tresc | replace('\n', ' ') }}
  
  {% endfor %}
  {% else %}
  ✅ Dziecko jest aniołem - brak uwag w dzienniku!
  {% endif %}
```

### Karta ocen i średnich
```yaml
type: entities
title: "📚 Oceny Librus"
entities:
  - entity: sensor.librus_imie_nazwisko_srednia_ocen
    name: "Globalna średnia"
  - entity: sensor.librus_imie_nazwisko_oceny
    name: "Liczba ocen"
  - entity: sensor.librus_imie_nazwisko_szczesliwy_numerek
    name: "Szczęśliwy numerek"
```

### Dynamiczna karta wszystkich ocen (Markdown)

Ta karta automatycznie wylistuje wszystkie przedmioty, pokaże ich średnie oraz ciąg wystawionych ocen, naśladując wygląd tabeli prosto ze strony Librusa.

```yaml
type: markdown
title: "Oceny"
content: |
  {% set profil = 'imie_nazwisko' %}
  
  {% set encja_oceny = 'sensor.librus_' ~ profil ~ '_oceny' %}
  {% set encja_srednia = 'sensor.librus_' ~ profil ~ '_srednia_ocen' %}
  
  | Przedmiot | Wszystkie Oceny | Średnia |
  | :--- | :--- | :---: |
  {%- set przedmioty = state_attr(encja_oceny, 'oceny_wg_przedmiotu') %}
  {%- set srednie = state_attr(encja_srednia, 'srednie_wg_przedmiotow') %}
  {%- if przedmioty %}
    {%- for nazwa, oceny in przedmioty.items() %}
  | **{{ nazwa }}** | {% for o in oceny %}{{ o.ocena }}{% if not loop.last %}, {% endif %}{% endfor %} | **{{ srednie.get(nazwa, '-') if srednie else '-' }}** |
    {%- endfor %}
  {%- else %}
  | Brak danych dla wpisanego profilu | - | - |
  {%- endif %}
```

> **Wskazówka:** Domyślnie Home Assistant dopasowuje szerokość tabel w kartach Markdown do ich zawartości tekstu. Aby zmusić tabelę do zajęcia pełnej szerokości, użyj popularnego dodatku **card-mod**:
> ```yaml
> card_mod:
>   style:
>     ha-markdown $: |
>       table { width: 100% !important; }
> ```

### Karta wiadomości (Markdown - Dynamiczna)

Ta karta automatycznie dostosowuje się do ilości wiadomości i nie wyświetla pustych wierszy!

```yaml
type: markdown
title: 📬 Wiadomości Librus
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja = 'sensor.librus_' ~ profil ~ '_wiadomosci' %}
  {% set msgs = state_attr(encja, 'wiadomosci') %}

  {% if msgs == none %}
  ⚠️ **Błąd:** Nie znaleziono encji `{{ encja }}`.
  {% else %}
  {% set nieprzeczytane = state_attr(encja, 'liczba_nieprzeczytanych') | default(0) %}
  **Status:** {% if nieprzeczytane > 0 %}🔴 {{ nieprzeczytane }} nieprzeczytanych{% else %}⚫ Wszystkie przeczytane{% endif %}

  ***
  {% if msgs %}
  {% for m in msgs %}
  {% if m.temat != 'Brak' %}
  **{{ m.data }}** | {{ m.nadawca }}
  > {% if m.nieprzeczytana %}🔴{% else %}⚫{% endif %} **{{ m.temat }}** {% if m.ma_zalacznik %}📎{% endif %}

  <br>
  {% endif %}
  {% endfor %}
  {% endif %}
  {% endif %}
```

### Karta wiadomości (Markdown - Pełna treść)

> **WAŻNE:** Aby poniższa karta działała poprawnie, musisz włączyć opcję *"Pobieraj pełną treść wiadomości"* w ustawieniach integracji.

```yaml
type: markdown
title: ✉️ Wiadomości Librus (Z treścią)
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja = 'sensor.librus_' ~ profil ~ '_wiadomosci' %}
  {% set msgs = state_attr(encja, 'wiadomosci') %}

  {% if msgs == none %}
  ❌ **Błąd:** Nie znaleziono encji `{{ encja }}`.
  {% else %}
  {% set nieprzeczytane = state_attr(encja, 'liczba_nieprzeczytanych') | default(0) %}
  **Status:** {% if nieprzeczytane > 0 %}🔴 {{ nieprzeczytane }} nieprzeczytanych{% else %}🟢 Wszystkie przeczytane{% endif %}

  ***
  {% if msgs %}
  {% for m in msgs %}
  {% if m.temat != 'Brak' %}
  **{{ m.data }}** | {{ m.nadawca }}
  > {% if m.nieprzeczytana %}🔴{% else %}⚫{% endif %} **{{ m.temat }}** {% if m.ma_zalacznik %}📎{% endif %}
  > 
  > {{ m.tresc | default('Brak pobranej treści') }}

  <br>
  {% endif %}
  {% endfor %}
  {% endif %}
  {% endif %}
```

### Karta terminarza (wszystkie zdarzenia)

```yaml
type: markdown
title: 📅 Terminarz
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja = 'sensor.librus_' ~ profil ~ '_terminarz' %}
  {% set zdarzenia = state_attr(encja, 'zdarzenia') %}

  {% if zdarzenia == none %}
  ⚠️ **Błąd:** Nie znaleziono encji `{{ encja }}`.
  {% elif zdarzenia | length > 0 %}
  | Data | Dzień | Typ | Przedmiot | Opis |
  |------|-------|-----|-----------|------|
  {% for z in zdarzenia %} | **{{ z.data }}** | {{ z.tydzien }} | {{ z.tytul }} | {{ z.przedmiot }} | {{ z.szczegoly.get('Opis', '') | replace('\n', '<br>') if z.szczegoly.get('Opis', 'unknown') != 'unknown' else '' }} |
  {% endfor %}
  {% else %} 
  Brak nadchodzących zdarzeń. 
  {% endif %}
```

### Karta sprawdzianów i klasówek (bez dni wolnych)

```yaml
type: markdown
title: 📝 Sprawdziany i klasówki
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja = 'sensor.librus_' ~ profil ~ '_terminarz' %}
  {% set zdarzenia = state_attr(encja, 'zdarzenia') %}

  {% if zdarzenia == none %}
  ⚠️ **Błąd:** Nie znaleziono encji `{{ encja }}`.
  {% else %}
  {% set typy_testow = ['Sprawdzian', 'Kartkówka', 'Klasówka', 'Praca klasowa'] %}
  {% set sprawdziany = zdarzenia | selectattr('tytul', 'in', typy_testow) | list %} 

  {% if sprawdziany | length > 0 %}
  | Data | Dzień | Typ | Przedmiot | Opis |
  |------|-------|-----|-----------|------|
  {% for z in sprawdziany %} | **{{ z.data }}** | {{ z.tydzien }} | {{ z.tytul }} | {{ z.przedmiot }} | {{ z.szczegoly.get('Opis', '') | replace('\n', '<br>') if z.szczegoly.get('Opis', 'unknown') != 'unknown' else '' }} |
  {% endfor %}
  {% else %} 
  Brak nadchodzących sprawdzianów. 
  {% endif %}
  {% endif %}
```

### Karta natywnego Kalendarza (Home Assistant)

Zamiast budować tabele markdown dla planu lekcji i sprawdzianów, możesz użyć systemowej karty kalendarza!
```yaml
type: calendar
title: 📅 Szkoła - Plan i Terminarz
entities:
  - calendar.librus_imie_nazwisko_plan_lekcji_kalendarz
  - calendar.librus_imie_nazwisko_terminarz_kalendarz
initial_view: dayGridMonth
```

### Karta Zadań Domowych (To-Do List)

Wyświetl natywną listę kontrolną prac domowych prosto z Librusa!
```yaml
type: todo-list
entity: todo.librus_imie_nazwisko_zadania_domowe_to_do
title: ✅ Prace domowe
```

### Karta ogłoszeń szkolnych (Markdown)

```yaml
type: markdown
title: 📢 Szkolne Aktualności
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja_ogl = 'sensor.librus_' ~ profil ~ '_ogloszenia' %}
  {% set ogl = state_attr(encja_ogl, 'lista_ogloszen') %}

  {% if ogl == none %}
  ⚠️ **Błąd:** Nie znaleziono encji.
  {% else %}
  {% if ogl | length > 0 %}
  {% for o in ogl %}
  - **{{ o.data }} ({{ o.nadawca }})**: {{ o.tytul }} - {{ o.opis }}
  {% endfor %}
  {% else %}
  Brak nowych ogłoszeń.
  {% endif %}
  {% endif %}
```

### Karta statystyk frekwencji (Markdown)

```yaml
type: markdown
title: 📊 Statystyki Frekwencji
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja_frek = 'sensor.librus_' ~ profil ~ '_frekwencja' %}

  {% if states(encja_frek) in ['unavailable', 'unknown'] %}
  ⚠️ **Błąd:** Nie znaleziono encji.
  {% else %}
  - **Frekwencja w semestrze:** {{ state_attr(encja_frek, 'frekwencja_procent') | default('-', true) }}%
  - **Spóźnienia:** {{ state_attr(encja_frek, 'liczba_spoznien') | default(0) }}
  - **Nieobecności:** {{ state_attr(encja_frek, 'liczba_nieobecnosci') | default(0) }}
    (nieusprawiedliwione: {{ state_attr(encja_frek, 'liczba_nieusprawiedliwionych') | default(0) }},
    usprawiedliwione: {{ state_attr(encja_frek, 'liczba_usprawiedliwionych') | default(0) }})
  {% endif %}
```

### Karta tematów lekcji (Markdown)

```yaml
type: markdown
title: 📖 Tematy lekcji
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set lekcje = state_attr('sensor.librus_' ~ profil ~ '_tematy_lekcji', 'lekcje') %}
  {% if lekcje == none %}
  ⚠️ **Błąd:** Nie znaleziono encji.
  {% else %}
  {% for dzien, lista in lekcje | groupby('data') | reverse %}
  #### {{ dzien }}
  {% for l in lista %}
  `{{ l.numer }}` **{{ l.przedmiot }}**{{ ' 🔄 ' ~ l.zastepca if l.zastepstwo }}{{ ' ❗' ~ l.obecnosc if l.obecnosc in ['nb', 'u', 'sp'] }} – {{ l.temat | replace('\n', ' ') }}<br>
  {% endfor %}
  {% else %}
  Brak zrealizowanych lekcji w ostatnich 7 dniach.
  {% endfor %}
  {% endif %}
```

### Karta pełnego Planu Lekcji (7 dni) na własnym szablonie Markdown

> **WAŻNE:** Zastępstwa są automatycznie oznaczane w tabeli czytelną strzałką (np. `stara lekcja ➔ nowa lekcja`).

```yaml
type: markdown
title: 📚 Plan Lekcji na cały tydzień
content: |
  {% set profil = 'imie_nazwisko' %}
  {% set encja = 'sensor.librus_' ~ profil ~ '_plan_lekcji' %}
  {% set dni = state_attr(encja, 'kolejne_7_dni') %}
  
  {% if dni == none %}
  ⚠️ **Błąd:** Nie znaleziono encji.
  {% else %}
  {% for dzien in dni %}
  {% set lekcje = dzien.lekcje %}
  {% if lekcje | length > 0 %}
  ### {{ dzien.dzien_tygodnia }} ({{ dzien.data }}) - Zajęcia od {{ lekcje[0].godzina_od }} do {{ lekcje[-1].godzina_do }}
  | Godz. | Przedmiot | Nauczyciel i Sala |
  |---|---|---|
  {% for l in lekcje %} | {{ l.godzina_od }}-{{ l.godzina_do }} | {% if l.get('odwolana') %}~~{{ l.przedmiot }}~~{% elif l.get('zastepstwo') %}**<font color="#3366cc">{{ l.przedmiot }}</font>**{% elif l.get('zdarzenie') == 'Sprawdzian' %}**<font color="#cc0000ff">{{ l.przedmiot }}</font>**{% elif l.get('zdarzenie') == 'Kartkówka' %}**<font color="#cc9600ff">{{ l.przedmiot }}</font>**{% else %}**{{ l.przedmiot }}**{% endif %} | {{ l.nauczyciel_i_sala }} |
  {% endfor %}
  {% else %}
  ### {{ dzien.dzien_tygodnia }} ({{ dzien.data }})
  *Brak lekcji*
  {% endif %}
  {% endfor %}
  {% endif %}
```

### Wykres średniej z przedmiotu (Gauge)

```yaml
type: gauge
entity: sensor.librus_imie_nazwisko_srednia_matematyka
name: "Matematyka - średnia"
min: 1
max: 6
severity:
  green: 4.5
  yellow: 3
  red: 0
```

---

## ⚡ Automatyzacje i Powiadomienia

Zamiast ręcznie wymuszać harmonogramy w kodzie integracji, zachęcamy do tworzenia elastycznych automatyzacji Home Assistant.

### 🤖 1. Automatyzacje Asystenta AI

Kiedy zechcesz otrzymać raport (lub gdy przyjdzie nowa wiadomość), automatyzacja symuluje wciśnięcie przycisku, a gdy tekst raportu będzie gotowy – wysyła go na Twój telefon wraz z bezpośrednim odnośnikiem do dashboardu.

#### Piątkowy Raport na Telefon (Podsumowanie tygodnia)

```yaml
alias: "Librus: Piątkowy Raport AI"
description: "Generuje raport ocen w piątek o 17:00 i wysyła push, gdy będzie gotowy"
mode: single
trigger:
  - platform: time
    at: "17:00:00"
condition:
  - condition: time
    weekday:
      - fri
action:
  - service: button.press
    target:
      entity_id: button.librus_twoje_imie_generuj_podsumowanie_ai
  - wait_for_trigger:
      - platform: state
        entity_id: sensor.librus_twoje_imie_podsumowanie_ai_rodzic
    timeout: "00:02:00"
    continue_on_timeout: false
  - service: notify.mobile_app_twoj_telefon
    data:
      title: "🤖 Librus AI - Raport Tygodniowy"
      message: "{{ states('sensor.librus_twoje_imie_podsumowanie_ai_rodzic') }}"
      data:
        clickAction: "/szkola-librus/"
        url: "/szkola-librus/"
```

#### Streszczenie Nowych Wiadomości (Reagowanie na bieżąco)

```yaml
alias: "Librus: Streszczenie Nowych Wiadomości AI"
description: "Wykrywa nową wiadomość, analizuje ją przez AI i wysyła push na telefon"
mode: single
trigger:
  - platform: state
    entity_id: sensor.librus_twoje_imie_wiadomosci
condition:
  - condition: template
    value_template: "{{ trigger.to_state.state | int > trigger.from_state.state | int }}"
action:
  - service: button.press
    target:
      entity_id: button.librus_twoje_imie_generuj_podsumowanie_wiadomosci_ai
  - wait_for_trigger:
      - platform: state
        entity_id: sensor.librus_twoje_imie_podsumowanie_wiadomosci_ai_rodzic
    timeout: "00:02:00"
    continue_on_timeout: false
  - service: notify.mobile_app_twoj_telefon
    data:
      title: "📬 Librus AI - Masz nową wiadomość!"
      message: "{{ states('sensor.librus_twoje_imie_podsumowanie_wiadomosci_ai_rodzic') }}"
      data:
        clickAction: "/szkola-librus/"
        url: "/szkola-librus/"
```

---

### 🔔 2. Zdarzenia (Events) i Powiadomienia w czasie rzeczywistym

Integracja od wersji 3.0 wysyła automatyczne zdarzenia Home Assistant (Events), kiedy wykryje nowości w dzienniku (nowa ocena, wiadomość, uwaga, nieobecność, zadanie domowe lub wydarzenie w terminarzu). Zdarzenia wysyłane są bez duplikatów przy każdym cyklu odświeżania danych.

> **Test bez czekania:** Idź do **Narzędzia deweloperskie → Zdarzenia**, wpisz typ zdarzenia (np. `librus_apix_nowa_ocena`), uzupełnij przykładowe dane zdarzenia w formacie YAML/JSON i kliknij **Wyślij zdarzenie**.

#### 📝 Powiadomienie o nowej ocenie
Zdarzenie: `librus_apix_nowa_ocena`  
Dostępne dane: `uczen`, `przedmiot`, `ocena`, `data`, `kategoria`, `nauczyciel`, `opis`

```yaml
automation:
  - alias: "Librus - Nowa Ocena"
    trigger:
      - platform: event
        event_type: librus_apix_nowa_ocena
    action:
      - service: notify.notify
        data:
          title: "🎓 {{ trigger.event.data.uczen }} - nowa ocena {{ trigger.event.data.ocena }}"
          message: >-
            {{ trigger.event.data.przedmiot }}
            Ocena: {{ trigger.event.data.ocena }}
            Kategoria: {{ trigger.event.data.kategoria }}
            Nauczyciel: {{ trigger.event.data.nauczyciel }}
```

#### 📬 Powiadomienie o nowej wiadomości
Zdarzenie: `librus_apix_nowa_wiadomosc`  
Dostępne dane: `uczen` (Imię i Nazwisko z profilu), `nadawca`, `temat`, `data`, `ma_zalacznik`

```yaml
automation:
  - alias: "Librus - Nowa Wiadomość"
    trigger:
      - platform: event
        event_type: librus_apix_nowa_wiadomosc
    action:
      - service: notify.mobile_app_NAZWA_TWOJEGO_TELEFONU
        data:
          title: "📬 {{ trigger.event.data.uczen }}: nowa wiadomość"
          message: >-
            Od: {{ trigger.event.data.nadawca }}
            Temat: {{ trigger.event.data.temat }}
```

#### ⚠️ Powiadomienie o nowej uwadze
Zdarzenie: `librus_apix_nowa_uwaga`  
Dostępne dane: `uczen`, `data`, `rodzaj` (`pozytywna` / `negatywna` / `neutralna`), `kategoria`, `nauczyciel`, `tresc`

```yaml
automation:
  - alias: "Librus - Nowa Uwaga"
    trigger:
      - platform: event
        event_type: librus_apix_nowa_uwaga
    action:
      - service: notify.mobile_app_NAZWA_TWOJEGO_TELEFONU
        data:
          title: >-
            {{ {'pozytywna': '👍', 'negatywna': '⚠️'}.get(trigger.event.data.rodzaj, 'ℹ️') }}
            {{ trigger.event.data.uczen }} - uwaga {{ trigger.event.data.rodzaj }}
          message: "{{ trigger.event.data.tresc }} ({{ trigger.event.data.nauczyciel }})"
```

#### 🚸 Powiadomienie o nieobecności lub spóźnieniu
Zdarzenie: `librus_apix_nowa_nieobecnosc`  
Dostępne dane: `uczen`, `data`, `dzien_tygodnia`, `numer` (lekcji), `przedmiot`, `nauczyciel`, `rodzaj` (np. `nb`, `sp`, `u`, `zw`), `opis` (np. "nieobecność")

```yaml
automation:
  - alias: "Librus - Nieobecność lub Spóźnienie"
    trigger:
      - platform: event
        event_type: librus_apix_nowa_nieobecnosc
    action:
      - service: notify.mobile_app_NAZWA_TWOJEGO_TELEFONU
        data:
          title: "🚸 {{ trigger.event.data.uczen }}: {{ trigger.event.data.opis or trigger.event.data.rodzaj }}"
          message: >-
            {{ trigger.event.data.dzien_tygodnia }} {{ trigger.event.data.data }},
            lekcja {{ trigger.event.data.numer }}: {{ trigger.event.data.przedmiot }}
```

#### 📚 Powiadomienie o nowym zadaniu domowym
Zdarzenie: `librus_apix_nowe_zadanie`  
Dostępne dane: `uczen`, `przedmiot`, `kategoria`, `termin`, `nauczyciel`

```yaml
automation:
  - alias: "Librus - Nowe Zadanie Domowe"
    trigger:
      - platform: event
        event_type: librus_apix_nowe_zadanie
    action:
      - service: notify.mobile_app_NAZWA_TWOJEGO_TELEFONU
        data:
          title: "📚 {{ trigger.event.data.uczen }}: nowe zadanie"
          message: "{{ trigger.event.data.przedmiot }} ({{ trigger.event.data.kategoria }}), termin: {{ trigger.event.data.termin }}"
```

#### 🧑‍🏫 Powiadomienie o nowym zadaniu od nauczyciela
Zdarzenie: `librus_apix_nowe_zadanie_od_nauczyciela` (konto ucznia; po aktualizacji integracji pierwsze pobranie tylko zapamiętuje stan, bez powiadomień o starszych zadaniach)  
Dostępne dane: `uczen`, `przedmiot`, `temat`, `kategoria`, `termin`, `nauczyciel`, `pliki`

```yaml
automation:
  - alias: "Librus - Zadanie od nauczyciela"
    trigger:
      - platform: event
        event_type: librus_apix_nowe_zadanie_od_nauczyciela
    action:
      - service: notify.mobile_app_NAZWA_TWOJEGO_TELEFONU
        data:
          title: "🧑‍🏫 {{ trigger.event.data.uczen }}: {{ trigger.event.data.temat }}"
          message: "{{ trigger.event.data.przedmiot }}, termin {{ trigger.event.data.termin }}"
```

#### 📅 Powiadomienie o nowym wpisie w terminarzu (sprawdzian / wydarzenie)
Zdarzenie: `librus_apix_nowe_zdarzenie`  
Dostępne dane: `uczen`, `data`, `tytul`, `przedmiot`, `godzina`, `rodzaj` (`sprawdzian`, `kartkowka`, `zastepstwo`, `przesuniecie`, `odwolanie`, `nieobecnosc_nauczyciela`, `dzien_wolny`, `wydarzenie`), `sprawdzian` (`true` dla sprawdzianu, kartkówki lub klasówki), `numer_lekcji`, `nauczyciel`, `opis` (zakres materiału), `href`  
Powiadomienie tylko o sprawdzianach: dodaj warunek `{{ trigger.event.data.sprawdzian }}`.

```yaml
automation:
  - alias: "Librus - Nowe Wydarzenie w Terminarzu"
    trigger:
      - platform: event
        event_type: librus_apix_nowe_zdarzenie
    action:
      - service: notify.mobile_app_NAZWA_TWOJEGO_TELEFONU
        data:
          title: "📅 {{ trigger.event.data.uczen }}: {{ trigger.event.data.tytul }}"
          message: "{{ trigger.event.data.przedmiot }} na dzień {{ trigger.event.data.data }} {{ trigger.event.data.godzina }}"
```

---

### ⏱️ 3. Zaawansowane: Własny harmonogram odpytywania Librusa

Domyślnie integracja odświeża się adaptacyjnie (co 15 minut w godzinach szkolnych, co 2 godziny w pozostałym czasie; oba interwały zmienisz w opcjach integracji), ale nadal możesz wyłączyć wewnętrzny system i wymusić odpytywanie z własnych automatyzacji HA. Wyłącz "Włącz odpytywanie w poszukiwaniu aktualizacji" w opcjach integracji, a następnie dodaj:

```yaml
alias: "Librus - Dynamiczne Odpytywanie"
description: "Odpytuje API Librusa co 1 godzinę, tylko w dni robocze od 8 do 20."
mode: single
trigger:
  - platform: time_pattern
    hours: "/1"
    minutes: "0"
condition:
  - condition: time
    after: "08:00:00"
    before: "20:00:00"
    weekday:
      - mon
      - tue
      - wed
      - thu
      - fri
action:
  - service: homeassistant.update_entity
    target:
      entity_id: sensor.librus_twoje_dane_ogloszenia
```

---

## 🛠️ Usługa: Pobieranie pełnej treści wiadomości (`librus_apix.get_message`)

Integracja udostępnia dedykowaną usługę `librus_apix.get_message` pozwalającą na pobranie pełnej treści pojedynczej wiadomości z Librusa na żądanie.

* **Parametry usługi:**
  * `url` (wymagany) – odnośnik (`href`) wiadomości z atrybutu `wiadomosci` sensora `sensor.librus_[uczen]_wiadomosci`.
  * `entity_id` (opcjonalny) – sensor wiadomości ucznia; przy kilku kontach wskazuje, z którego pobrać wiadomość.
* **Przykład (skrypt lub automatyzacja):**
  ```yaml
  - action: librus_apix.get_message
    data:
      entity_id: sensor.librus_[uczen]_wiadomosci
      url: "{{ state_attr('sensor.librus_[uczen]_wiadomosci', 'wiadomosci')[0].href }}"
    response_variable: wynik
  ```
* **Działanie:** Pobiera treść wiadomości i emituje zdarzenie `librus_apix_message_read` z polami `url` oraz `content`.
* *Uwaga:* Pobranie wiadomości za pomocą tej usługi oznacza ją jako przeczytaną w portalu Librus Synergia.

### Załączniki wiadomości (`librus_apix.download_attachment`)

Odpowiedź `get_message` zawiera listę `attachments` (pola `id`, `nazwa`, `id_wiadomosci`). Usługa `librus_apix.download_attachment` zapisuje wybrany załącznik w katalogu na dysku Home Assistanta, np. żeby dołączyć go do e-maila.

* **Parametry:** `message_id` i `attachment_id` (z listy `attachments`), `directory` (katalog docelowy), opcjonalnie `entity_id` (sensor wiadomości ucznia przy kilku kontach).
* **Wymaganie:** katalog musi być dozwolony w `configuration.yaml`:
  ```yaml
  homeassistant:
    allowlist_external_dirs:
      - /media/librus
  ```
* **Odpowiedź:** `path`, `name`, `size` (przy błędzie `path: null` i `error`).
* **Nazwa pliku:** istniejący plik nie jest nadpisywany. Gdy w katalogu jest już inny plik o tej nazwie, nowy dostaje dopisek `_1`, `_2` itd. Ponowne pobranie tego samego załącznika nie tworzy kopii.
* **Przykład:**
  ```yaml
  - action: librus_apix.get_message
    data:
      url: "{{ state_attr('sensor.librus_[uczen]_wiadomosci', 'wiadomosci')[0].href }}"
    response_variable: wiadomosc
  - repeat:
      for_each: "{{ wiadomosc.attachments }}"
      sequence:
        - action: librus_apix.download_attachment
          data:
            message_id: "{{ repeat.item.id_wiadomosci }}"
            attachment_id: "{{ repeat.item.id }}"
            directory: /media/librus
          response_variable: plik
  ```

---

## ⚙️ Optymalizacja i Bezpieczeństwo

### ⚠️ Ważne: Optymalizacja bazy danych (Recorder) i ostrzeżenie 32 KB

Sensory integracji przechowują obszerne struktury danych (pełne plany lekcji, historię ocen ze wszystkich przedmiotów czy pełne raporty AI). Jeśli sensory nie zostaną wykluczone z zapisu historii, w logach Home Assistanta może pojawić się ostrzeżenie:

> `Rejestrator: homeassistant.components.recorder.db_schema`  
> `Event data for call_service exceed maximum size of 32768 bytes. This can cause database performance issues; Event data will not be stored`

Ostrzeżenie to oznacza, że rozmiar atrybutów encji przekracza maksymalny rozmiar pojedynczego wpisu bazy danych HA (32 KB). Aby zapobiec nadmiernemu rozrostowi bazy danych i wyeliminować ten komunikat, dodaj poniższe wykluczenia do pliku `configuration.yaml`:

```yaml
recorder:
  exclude:
    entity_globs:
      - sensor.librus_*_plan_lekcji
      - sensor.librus_*_wiadomosci
      - sensor.librus_*_terminarz
      - sensor.librus_*_zadania
      - sensor.librus_*_ogloszenia
      - sensor.librus_*_oceny
      - sensor.librus_*_tematy_lekcji
      - sensor.librus_*_frekwencja
      - sensor.librus_*_uwagi
      - sensor.librus_*_podsumowanie_ai_*
      - sensor.librus_*_podsumowanie_wiadomosci_ai_*
```
*(Po zapisaniu pliku należy zrestartować Home Assistant).*

### 📝 Logi

Aby włączyć szczegółowe logi, dodaj do `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.librus_apix: debug
```

### ⚠️ Bezpieczeństwo

- **Nie udostępniaj swoich danych logowania!**  
- Dane są przechowywane lokalnie w Home Assistant.
- Komunikacja z Librus odbywa się przez oficjalny portal i bezpieczne API.

### 🐛 Zgłaszanie błędów
Jeśli znajdziesz błąd, włącz logi debug, skopiuj wpisy z błędem i utwórz issue na GitHubie. Przy problemach z ocenami pomocny jest też atrybut `oceny` czujnika danego przedmiotu (**Narzędzia deweloperskie → Stany**) – usuń z niego dane, których nie chcesz udostępniać.

---

## 📄 Licencja
MIT License - patrz [LICENSE](LICENSE)

---

## 📝 Historia Zmian

### v3.0.13
- 📝 **Szczegóły w zdarzeniu nowego wpisu terminarza**: Zdarzenie `librus_apix_nowe_zdarzenie` zawiera teraz pola `rodzaj`, `sprawdzian`, `numer_lekcji`, `nauczyciel`, `opis` i `href`. Automatyzacja może powiadamiać tylko o sprawdzianach i kartkówkach (warunek `{{ trigger.event.data.sprawdzian }}`), pomijając dni wolne i nieobecności nauczycieli. Dotychczasowe pola są bez zmian.

### v3.0.12
- 📎 **Załączniki wiadomości (PR #70 – dzięki @morbiasz)**: Usługa `get_message` zwraca listę załączników (`attachments`), a nowa usługa `librus_apix.download_attachment` zapisuje wybrany załącznik w katalogu na dysku Home Assistanta (np. do wysłania e-mailem). Katalog musi być dodany do `allowlist_external_dirs`. Istniejące pliki nie są nadpisywane.

### v3.0.11
- ✏️ **Poprawione oceny poza średnią**: Gdy ocena została poprawiona (w Librusie para w nawiasie, np. `[1 4+]`), ocena pierwotna nie liczy się już do średniej, nawet jeśli ma „Licz do średniej: tak”. Domyślnie jest ukryta, a przy włączonej opcji „Pokazuj oceny niewliczane do średniej” widoczna z oznaczeniem `*` (np. `1*, 4+`).

### v3.0.10
- 🤖 **Plan na jutro w podsumowaniach AI (PR #67 – dzięki @nakatomi845)**: Nowy znacznik `{plan_jutro}` z planem najbliższego dnia szkolnego (godziny, sale, odwołania, zastępstwa). Podsumowanie wiadomości obsługuje teraz wszystkie znaczniki z podsumowania tygodnia, np. `{sprawdziany}` i `{zadania}`.
- ✅ **Wiadomości z odpowiedzią rodzica (PR #68 – dzięki @nakatomi845)**: Przy włączonym podsumowaniu AI integracja sprawdza folder „Wysłane” i oznacza wiadomości, na które rodzic już odpowiedział, żeby AI nie przypominało o sprawach załatwionych.
- 👤 **Nieobecni nauczyciele w generatorze panelu**: Karta „Zastępstwa i odwołane” pokazuje nazwisko nieobecnego nauczyciela i godziny nieobecności zamiast samego „Nieobecność:”. Kto ma już kartę na panelu, może ją wygenerować ponownie w kreatorze.

### v3.0.9
- 🧮 **Średnie zgodne z Librusem (Issue #65)**: Gdy szkoła pokazuje średnie, czujniki średnich przedmiotów biorą je wprost z Librusa. Gdy ich nie pokazuje, średnia jest liczona jako ważona, bez ocen „0” i ocen z wagą 0, z uwzględnieniem ocen typu „+5” i „-5” (klasy 1–3). Nowy atrybut `zrodlo_sredniej` (`librus` albo `wyliczona`) pokazuje, skąd pochodzi wartość.
- 🕘 **Terminarz z godzinami (Issue #64, #60)**: Wpisy z godzinami (np. spotkania online, nieobecności nauczycieli) mają poprawną godzinę początku w `godzina` i nowe pole `godzina_do` zamiast fałszywego numeru lekcji, przez który wydarzenie mogło trafić do niewłaściwej lekcji w planie. Przycisk „Dołącz” nie jest już przedmiotem, a adres spotkania online jest w nowym polu `link`.
- 🧑‍🏫 **Zadania od nauczycieli (PR #66 – dzięki @morbiasz)**: Nowy czujnik `sensor.librus_[uczen]_zadania_od_nauczycieli` i zdarzenie `librus_apix_nowe_zadanie_od_nauczyciela` z zadaniami, które nauczyciele wysyłają na konto ucznia (temat, treść, termin, pliki). Na koncie rodzica czujnik jest pusty.

### v3.0.8
- 🔀 **Przesunięte lekcje w planie (Issue #59, PR #61 – dzięki @gacek78)**: Gdy lekcje zamieniają się miejscami, plan pokazuje lekcję przeniesioną na daną godzinę, a nie przekreśloną, i nie oznacza jej jako odwołanej. Lekcja przeniesiona w inne miejsce bez zastępstwa pozostaje odwołana.
- ✉️ **Akcja `get_message` z automatyzacji (Issue #63)**: Atrybut `wiadomosci` zawiera teraz odnośnik `href` każdej wiadomości, a akcja przyjmuje też numer wiadomości podany przez szablon jako liczbę.

### v3.0.7
- 👩‍🏫 **Nazwiska dwuczłonowe w zastępstwach (Issue #62)**: Przy zastępstwie lub zmianie w planie lekcji nauczyciel z nazwiskiem z łącznikiem (np. „Węgrzyn-Woźniak”) nie jest już rozdzielany – druga część nazwiska nie trafia do sali. Sala zapisana jako „s. 12” nie jest też pokazywana jako zmiana sali, gdy się nie zmieniła.

### v3.0.6
- ✏️ **Naprawa znikających ocen po aktualizacji do 3.0.5 (Issue #55, #58)**: W części szkół Librus oznacza wszystkie oceny z przedmiotu jako „Licz do średniej: nie”, przez co wersja 3.0.5 je ukrywała. Flaga jest teraz brana pod uwagę tylko w przedmiocie, w którym przynajmniej jedna ocena ma „Licz do średniej: tak”. W pozostałych przedmiotach wszystkie oceny są widoczne i liczone do średniej, tak jak przed 3.0.5.
- 📅 **Czytelniejszy terminarz (Issue #53, PR #54 – dzięki @morbiasz)**: Szczegóły wydarzeń nie zawierają już „Nauczyciel: unknown”, a zastępstwa mają w atrybucie `przedmiot` nazwę przedmiotu zamiast powtórzonego tytułu.

### v3.0.5
- 🧮 **Poprawne średnie przy wynikach procentowych (Issue #52)**: Wyniki procentowe i punktowe (np. `68`, `95%`, `85/100`) nie są już mieszane z ocenami w skali 1–6 – jeśli przedmiot ma oceny 1–6, średnia liczona jest tylko z nich. Przedmioty z samymi wynikami procentowymi zachowują średnią z procentów, jak dotąd. Nowy atrybut `srednia_procent` pokazuje średnią z wyników procentowych przedmiotu.
- ✏️ **Oceny niewliczane do średniej (np. poprawione)**: Oceny oznaczone w Librusie jako „Licz do średniej: nie” nie wpływają już na średnie i – tak jak w aplikacji mobilnej Librusa – są domyślnie ukryte. Nowa opcja **„Pokazuj oceny niewliczane do średniej”** pokazuje je z oznaczeniem `*` (np. `2-, 2*, 4`). Zmiana opcji działa od razu, bez ponownego pobierania danych z Librusa.
- 🏷️ **Nowe atrybuty ocen**: `liczona` (czy ocena liczy się do średniej), `waga` oraz `poprawa_oceny` (np. `2 (Poprawa)` przy ocenie poprawiającej). Zdarzenie `librus_apix_nowa_ocena` zawiera pole `liczona`.

### v3.0.4
- 👶 **Konta bez dostępu do dziennika (Issue #48)**: Konta, dla których Librus pokazuje stronę „Brak dostępu” (np. konta przedszkolne), nie powodują już ponownego logowania przy każdym odświeżeniu. Niedostępne moduły są pomijane przez dobę (jedno ostrzeżenie w logu na moduł), a dostępne – np. wiadomości – pobierane dalej. Przy dodawaniu konta, które nie ma dostępu ani do dziennika, ani do wiadomości, kreator wyświetla odpowiedni komunikat.
- 📝 **Oceny opisowe w nowym schemacie Librusa (Issue #50)**: Obsługa ocen opisowych z obszarami oceniania („Bieżące oceny opisowe”), które Librus doczytuje z API. Oceny pojawiają się przy przedmiotach, a obszar oceniania jest ich kategorią. Wymaga biblioteki `librus-apix` 1.6.0 (instalowana automatycznie).
- 🧮 **Naprawa dublowania ocen punktowych (Issue #49)**: Biblioteka `librus-apix` odczytuje teraz także oceny z sekcji „Oceny punktowe”, przez co każda taka ocena pojawiała się dwukrotnie (np. `100, 99, 100, 99`). Integracja rozpoznaje tę samą ocenę (przedmiot, data, wartość) i zostawia jeden wpis – wersję punktową ze skalą i procentem, dzięki czemu średnia dla ocen w innej skali (np. 0–20) liczy się poprawnie.
- 🎯 **Dokładniejsza fuzja terminarza z planem lekcji**: Sprawdzian z przedmiotu, którego uczeń nie ma na danej lekcji (np. sprawdzian innej grupy), nie tworzy już w planie dodatkowej lekcji o tym samym numerze. Zakres lekcji (np. „3-4”) w terminarzu nie jest nadpisywany, a ponowne scalenie planu z pamięci podręcznej nie dubluje wpisów i usuwa zdarzenia skasowane z terminarza.
- 📦 **Wymagana biblioteka `librus-apix` >= 1.6.0.**

### v3.0.3
- 📅 **Prawidłowy stan „on” w kalendarzach (PR #47, Issue #46)**: Poprawiono właściwość `event` w encjach `plan_lekcji_kalendarz` oraz `terminarz_kalendarz` – encje kalendarza prawidłowo przyjmują stan `on` podczas trwania bieżących lekcji lub sprawdzianów (dzięki **@morbiasz** i **@PePeLLee**).
- 🎯 **Inteligentne dopasowanie sprawdzianów do planu**: Wyeliminowano błędne przypisywanie sprawdzianu do innej lekcji w przypadku pomyłki nauczyciela w numerze lekcji w Librusie – sprawdziany i kartkówki mają nadrzędny priorytet dopasowania po przedmiocie i nauczycielu.
- ⏱️ **Korekta numeru lekcji i godzin w terminarzu**: Przy skorygowaniu przypisania sprawdzianu, encja `terminarz` automatycznie aktualizuje `numer_lekcji` i godzinę, zapewniając spójność kart na dashboardzie i kalendarza.

### v3.0.2
- 👶 **Izolacja ciasteczek i tokenów wielu kont (PR #45)**: Naprawiono współdzielenie słoika ciasteczek w `librus-apix 1.5.3`. U rodziców z kilkoma uczniami w jednej instancji HA uwagi, frekwencja oraz zajęcia dodatkowe nie przeskakują już pomiędzy kontami dzieci (dzięki **@morbiasz**).
- 🛡️ **Dostępność encji podczas problemów z logowaniem**: W przypadku chwilowej awarii portalu Librus lub błędu autoryzacji encje nie przechodzą w stan niedostępny (`unavailable`), lecz zachowują ostatnie znane dane na dashboardach na czas trwania awarii.
- ⚡ **Automatyczne odświeżenie po aktualizacji**: Plik metadanych cache zapisuje wersję integracji. Po aktualizacji do nowej wersji dane ze szkoły są pobierane od razu przy starcie, bez czekania na upływ interwału odpytywania.
- 🧹 **Czyste logi podczas awarii**: Pierwsze nieudane logowanie generuje pojedyncze ostrzeżenie w logu, kolejne próby w trakcie tej samej awarii nie spamują logów, a powrót połączenia jest sygnalizowany wpisem informacyjnym.

### v3.0.1
- 🌟 **Sensor Zachowania (Issue #40)**: Dodano dedykowaną encję `sensor.librus_[uczen]_zachowanie` odczytującą punktację zachowania (punkty startowe, suma dla okresu 1 i 2), oceny przewidywane i śródroczne/roczne oraz szczegółową historię wpisów punktowych z kategoriami, nauczycielami i komentarzami.
- 🐛 **Poprawka planu lekcji (Issue #42)**: Naprawiono błąd wcięcia w fuzji planu lekcji – odległe zdarzenia z terminarza nie nadpisują już lekcji z bieżącego tygodnia (dzięki **@morbiasz**).
- ⚙️ **Konfigurowalny interwał odpytywania (PR #44)**: Możliwość dostosowania częstotliwości odpytywania Librusa w opcjach integracji: osobno dla godzin szkolnych (7:00–16:00) oraz pozostałych godzin i weekendów (dzięki **@morbiasz**).
- 🛡️ **Ochrona przed blokadą konta (Backoff)**: Wprowadzono wykładniczy mechanizm opóźniania ponownych prób logowania (od 5 min do 2 h) przy błędnym haśle oraz bramę jednokrotnego logowania w koordynatorze, zapobiegając lawinie nieudanych zapytań i blokadom konta.
- ⚡ **Szybki start i ochrona nośników (SD)**: Rozdzielono pamięć podręczną na dane i metadane ze znacznikiem czasu. Przy szybkim restarcie HA świeży cache jest wykorzystywany od razu bez zapytań do Librusa. Duży plik stanu zapisywany jest na dysk wyłącznie przy faktycznej zmianie danych.
- 🧹 **Czyste logi i eliminacja ostrzeżeń HA**: Wdrożono `_unrecorded_attributes` dla obszernych list atrybutów (eliminuje ostrzeżenia Recordera o przekroczeniu 16 KB i chroni bazę danych), asynchroniczne `async_fire` dla zdarzeń, statyczną strefę czasową w kalendarzu oraz zwięzłe logowanie błędów sieciowych z pełnym zrzutem stosu wyłącznie w trybie `DEBUG`.

### v3.0.0
- 🤖 **Moduł Asystenta AI**: Automatyczne generowanie personalizowanych podsumowań tygodnia i dziennych wiadomości (z profilami dla rodzica i ucznia).
- 📅 **Integracja Terminarza i Sprawdzianów**: Tagi `{sprawdziany}` i `{zadania}` w promptach AI pozwalają asystentowi analizować nadchodzące testy i prace klasowe.
- ⏱️ **Parametryczne Prompty AI**: Możliwość definiowania własnych zakresów dni (np. `{oceny:14}`, `{sprawdziany:10}`, `{frekwencja:14}`, `{nieobecnosci:14}`).
- ⚡ **Optymalizacja połączeń HTTP i Keep-Alive**: Wielokrotne ponowne wykorzystanie sesji TCP/TLS, deduplikacja zapytań ocen i zrealizowanych lekcji oraz natychmiastowy start integracji z pamięci podręcznej.
- 📅 **Usprawnienia planu lekcji**: Precyzyjne dopasowanie sprawdzianów i zastępstw do lekcji (eliminacja sztucznych lekcji `??:??`) oraz czyszczenie planu w dni wolne.
- 🌐 **Kreator Dashboardu Online**: Dedykowany generator kart Lovelace w przeglądarce pod adresem [procaktomasz.github.io/LibrusSynergiaHA](https://procaktomasz.github.io/LibrusSynergiaHA/).
- 📱 **Optymalizacja Powiadomień i Dashboardu**: Stan sensora AI ograniczony do 250 znaków, kompletny raport w atrybucie `pełny_tekst`.
- ⚙️ **Wieloetapowa Konfiguracja**: Nowy kreator opcji w HA z podpowiedziami tagów AI.
- 🐛 **Poprawka braku ocen (Issue #39)**: Wykluczenie wadliwej biblioteki `soupsieve 3.0`.
- 🧠 **Adaptacyjny Cache**: Zapobiega problemom z `500 Internal Server Error` od Librusa.
- 🎮 **Lista Wyzwań i Nauki (To-Do)**: Wspiera gamifikację i czujnik binarny "Nauka Odrobiona".
- 🚨 **Czujnik Uwag**: Śledzi punktację i uwagi o zachowaniu.
- 📬 **Wiadomości**: Nowa usługa `get_message` i pełna kontrola odczytywanych wiadomości ze skrzynki.
- ⚡ **Zdarzenia (Events)**: Szybki system powiadomień bez skomplikowanych szablonów.
- 💾 **Optymalizacja bazy Recorder**: Dokumentacja i zalecenia wykluczeń encji o dużych atrybutach przed limitem 32 KB.

### v2.3.1 (Hotfix)
- 🐛 **Poprawka stabilności**: Usunięcie przestarzałego `aiohttp` z `manifest.json` (zapobiega to wywalaniu się walidacji HASSfest).
- 🐛 **Zgodność z nowym HA**: Naprawa błędu `RestoreSensor is not defined` pojawiającego się podczas uruchamiania integracji.

### v2.3.0
*Ogromne podziękowania dla społeczności (w szczególności dla **@morbiasz**) za pomoc w rozwoju integracji! Ta wersja wprowadza długo wyczekiwane poprawki:*
- **Oceny Punktowe (0-100)**: Integracja radzi sobie wreszcie z poprawnym odczytywaniem i wyświetlaniem ocen w punktach/procentach (Rozwiązuje Issue #22).
- **Sensor Uwag**: Nowy sensor zbierający uwagi ucznia (POZ, NEG, NEU).
- **Gotowy Dashboard**: Udostępniono gotowe rozwiązanie panelu "Szkoła" do skopiowania na pulpit HA (folder `examples`).
- **Naprawa Wiadomości**: Zlikwidowano sztywny limit wiadomości - integracja pobiera zdefiniowaną w opcjach ilość (Rozwiązuje Issue #28).

---
*Pełna historia starszych zmian (v2.2.x i wstecz) znajduje się w zakładce [Releases na naszym GitHubie](https://github.com/procaktomasz/LibrusSynergiaHA/releases).*

---

## 👨‍💻 Autorzy i podziękowania

Ten projekt to niezależna gałąź oryginalnej integracji, której twórcą jest **[LukMaverick](https://github.com/LukMaverick/LibrusSynergiaHA)**. Pragnę gorąco podziękować pierwotnemu autorowi za stworzenie solidnego fundamentu integracji!

Projekt w warstwie komunikacyjnej korzysta z biblioteki [librus-apix](https://github.com/RustySnek/librus-apix) autorstwa RustySnek. Wersja 3.0 przygotowana przez społeczność HA!

Specjalne podziękowania dla **KB**, **@km4lin**, **@Yauhenda**, **@jarecki**, **@sgurgul**, **@ebabaj**, **@Lucaspog** oraz **@morbiasz** za gigantyczny wkład w rozwój, zrzuty kodu, poprawki oraz świetne pomysły, bez których ta integracja by dzisiaj nie istniała!

---

**⭐ Jeśli podoba Ci się projekt, zostaw gwiazdkę na GitHub!**
