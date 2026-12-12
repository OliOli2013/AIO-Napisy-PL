# AIO Napisy PL

**Polskie napisy na żywo dla Enigma2 z Pythonem 3.** Włącz zagraniczny kanał, otwórz wtyczkę i naciśnij zielony przycisk. Napisy pojawią się u dołu obrazu. Pilot nadal obsługuje telewizję. Oryginalny dźwięk pozostaje bez zmian.

[**Pobierz IPK**](https://github.com/OliOli2013/AIO-Napisy-PL/releases/download/v1.0.0/enigma2-plugin-extensions-aionapisypl_1.0.0_all.ipk) · [**Pobierz DEB**](https://github.com/OliOli2013/AIO-Napisy-PL/releases/download/v1.0.0/enigma2-plugin-extensions-aionapisypl_1.0.0_all.deb) · [Wydania](https://github.com/OliOli2013/AIO-Napisy-PL/releases) · [Sumy SHA-256](packages/SHA256SUMS)

![Panel ustawień wtyczki w HD](docs/panel-hd.png)

[Panel Full HD](docs/panel-fhd.png) · [Ustawienia wyglądu](docs/wyglad.png) · [Przykładowa nakładka](docs/napisy.png)

## Od czego zacząć

| Co nadaje kanał | Ustawienie | Co jest potrzebne |
| --- | --- | --- |
| Napisy w teletekście DVB, np. na stronie 888 | Automatycznie lub Teletekst DVB | Lokalny strumień TV. MyMemory działa bez konta. |
| Ścieżkę tekstową w strumieniu, np. SRT | Napisy tekstowe | FFmpeg i obsługiwana ścieżka. MyMemory działa bez konta. |
| Tylko dźwięk lub napisy obrazkowe DVB | Mowa z kanału | FFmpeg oraz własny klucz Groq albo serwer domowy. |
| Tekst lub mowę, które chcesz przetwarzać we własnej sieci | Serwer domowy | [Instrukcja dla komputera w sieci lokalnej](docs/serwer-domowy.md). |

Jeśli kanał ma polską ścieżkę, najprościej wybrać ją przyciskiem AUDIO. Wtyczka ma polskie menu i tłumaczy wyłącznie na polski. Nie sprawdza położenia widza.

### Instalacja

1. Pobierz **jeden** pakiet pasujący do menedżera pakietów Twojego obrazu. Prześlij go do `/tmp` na tunerze.
2. Użyj lokalnego instalatora w menu odbiornika lub jednej z komend poniżej.
3. Uruchom ponownie interfejs Enigma2 po zakończeniu nagrań. Otwórz **Menu → Wtyczki → AIO Napisy PL** lub użyj menu rozszerzeń.
4. Najpierw sprawdź żółty **Podgląd na TV**. Do tej próby wystarczy sam tuner.

**OPKG / IPK**, np. na OpenATV lub OpenPLi z Pythonem 3

~~~sh
opkg install /tmp/enigma2-plugin-extensions-aionapisypl_1.0.0_all.ipk
~~~

**DPKG / DEB** na obrazach z Pythonem 3 i pakietami Debiana

~~~sh
dpkg -i /tmp/enigma2-plugin-extensions-aionapisypl_1.0.0_all.deb
~~~

Do mowy i ścieżek tekstowych potrzebny jest program `ffmpeg`. Sprawdź **MENU → Diagnostyka**. Jeśli go brakuje, doinstaluj z repozytorium obrazu (np. `opkg install ffmpeg` lub `apt install ffmpeg`). Samo posiadanie bibliotek FFmpeg może nie wystarczyć. Teletekst DVB ma własny dekoder. Połączenia HTTPS wymagają działających certyfikatów CA i prawidłowej daty w tunerze.

### Pierwszy kanał bez klucza

1. Włącz kanał z napisami. W **MENU → Diagnostyka** sprawdź, czy zgłasza stronę teletekstu lub ścieżkę tekstową.
2. Zostaw automatyczny wybór źródła i wybierz **MyMemory**. W razie potrzeby ustaw rzeczywisty język, np. niemiecki. Możesz również podać numer strony teletekstu w zakładce **Usługi**.
3. Wybierz **MENU → Test tłumacza**. Po potwierdzeniu wtyczka wyśle do usługi krótkie zdanie po angielsku. Ten test sprawdza wyłącznie tłumaczenie tekstu.
4. Naciśnij **zielony**, sprawdź wybraną usługę i potwierdź. Po zmianie kanału włącz tłumaczenie ponownie.

[MyMemory](https://mymemory.translated.net/doc/usagelimits.php) podaje limit 5000 znaków dziennie dla anonimowego użytkownika. Przy dialogach limit może skończyć się w trakcie programu. MyMemory przyjmuje wyłącznie tekst.

### Gdy kanał ma tylko mowę

1. Na komputerze utwórz własny [klucz Groq](https://console.groq.com/keys). Dostępność bezpłatnego planu oraz [limity konta](https://console.groq.com/docs/rate-limits) zależą od usługi. Jeśli masz płatny plan, korzystanie może wiązać się z opłatami.
2. Wybierz **MENU → Klucz Groq → Wprowadź nowy klucz**. Możesz też zapisać go jako pojedynczą linię w pliku `/etc/enigma2/aionapisypl.key` o prawach `600` i wybrać **Odczytaj klucz ponownie**. Nie publikuj tego pliku ani zdjęć klucza.
3. W zakładce **Kanał** ustaw **Źródło → Mowa z kanału** i **Tłumacz → Groq**. Jeśli język jest znany, wskaż go ręcznie. Przy kilku ścieżkach możesz wybrać inną bez przełączania dźwięku w telewizorze.
4. Uruchom tłumaczenie zielonym przyciskiem. Żeby zachować te wybory dla stacji, ustaw **Profil kanału → Tylko ten kanał**.

Groq rozpoznaje wypowiedź przez [Whisper Large V3 Turbo](https://console.groq.com/docs/speech-to-text), a następnie tłumaczy tekst przez [GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b). W pakiecie nie ma wspólnego klucza. Możesz usunąć zapisany klucz z menu wtyczki.

![Przykładowe napisy po polsku i opcjonalny oryginał na tle ilustracji](docs/napisy.png)

*Podglądy powstały z układu ekranów wtyczki i danych przykładowych. Krój pisma i odstępy mogą się różnić na odbiorniku.*

## Pilot i wygląd

| Przycisk | Funkcja w panelu |
| --- | --- |
| Zielony | Po potwierdzeniu uruchamia tłumaczenie lub stosuje zmiany podczas oglądania. |
| Czerwony | Zatrzymuje aktywne napisy. Jeśli są wyłączone, zamyka okno. |
| Żółty | Pokazuje przykładowe napisy na telewizorze przez 7,5 s. |
| Niebieski / 1 / 2 / 3 | Kolejna zakładka lub bezpośrednio Kanał, Wygląd, Usługi. |
| Strzałki / OK | Wybór wiersza, zmiana wartości lub lista opcji. |
| MENU / INFO | Usługi lub diagnostyka. Dostępność INFO zależy od mapy pilota. |
| 0 | Sprawdzenie aktualizacji na GitHubie. |
| EXIT | Zapisuje zmiany i wraca do TV. Trwające tłumaczenie działa dalej. |

Otwórz panel ponownie, żeby zatrzymać tłumaczenie czerwonym przyciskiem. W zakładce **Wygląd** ustaw wielkość, kolor, tło, odległość od dołu ekranu, maksymalny czas wyświetlania i korektę czasu. Możesz też dołączyć oryginał nad polskimi napisami. Przy pasku informacyjnym wybierz położenie 11% lub 17%.

## Opóźnienie i ograniczenia

- Najkrótszą drogę zwykle daje tekst nadawcy. Automatyczny wybór sprawdza teletekst DVB, a na IPTV wykrytą ścieżkę tekstową. W pozostałych przypadkach wybiera mowę. Po rozpoczęciu sesji wtyczka nie przełączy się sama na wysyłanie audio.
- W szybkim trybie mowy Groq zbieranie porcji dźwięku trwa zwykle 3,1–3,3 s przy ciągłej wypowiedzi. Na serwerze domowym okno wynosi 1,5–2,3 s. Do tego dochodzi bufor kanału, sieć, rozpoznawanie i tłumaczenie. To parametry podziału, nie pomiar całkowitego opóźnienia. Dodatnia korekta ma sens, gdy tekst wyprzedza obraz.
- W **Diagnostyce** czas odpowiedzi jest liczony od gotowości fragmentu. Przy przeciążeniu starsze fragmenty mogą zostać pominięte. Krótkie wycinki mogą urywać zdania. Muzyka, szum, nakładające się głosy i dialekty utrudniają rozpoznawanie.
- Dla DVB potrzebny jest dostęp do strumienia bieżącej usługi na `127.0.0.1`, domyślnie na porcie `8001`. Wtyczka nie zmienia konfiguracji streamingu. Obsługa teletekstu dotyczy podstawowego alfabetu łacińskiego. Dla innych alfabetów, stron niestandardowych lub napisów obrazkowych wybierz mowę. Wtyczka nie wykonuje OCR.
- IPTV przez HTTP lub HTTPS otwiera dodatkowe połączenie z kanałem. Przy limicie jednego połączenia może to przerwać oglądanie. Nie wszystkie usługi pozwalają na ponowne otwarcie adresu. DRM, zewnętrzne napisy odtwarzacza, lokalne nagrania i aplikacje VOD pozostają poza zakresem. Przy timeshifcie lokalny strumień może być przed aktualnie oglądanym fragmentem.
- Format `all` oznacza kod bez własnego modułu binarnego dla procesora. Zgodność zależy od wersji Python 3, bibliotek systemowych, API Enigma2, streamingu i wydania FFmpeg. Testy automatyczne obejmują symulację odbiornika oraz prawdziwy FFmpeg na przygotowanych strumieniach. Pierwsze wydanie wymaga jeszcze weryfikacji na fizycznych tunerach.

## Dane, prywatność i aktualizacja

Ustawienia oraz profile są w `/etc/enigma2/aionapisypl.json`. Identyfikator profilu powstaje ze skrótu referencji kanału. Profil przechowuje źródło, język, ścieżki, stronę i korektę czasu. Pozostałe opcje są wspólne. [Przykładowa konfiguracja](docs/przyklad.json) nie zawiera klucza.

Przed startem panel pokazuje odbiorcę danych. Przy automatycznym wyborze usługi pierwszeństwo ma zapisany klucz Groq, potem ustawiony serwer domowy, na końcu MyMemory. W trybie tekstowym wysyłany jest tekst, a w trybie mowy także krótkie fragmenty dźwięku. Wtyczka przetwarza je w pamięci, bez zapisu nagrań i historii tłumaczeń na dysku. Własne zasady przetwarzania danych mają zewnętrzne usługi. Adres IPTV jest przekazywany lokalnemu procesowi FFmpeg i może być widoczny na liście procesów tunera.

Zmiana kanału lub przejście w stan czuwania zatrzymuje sesję. Zapytanie już wysłane do dostawcy może się dokończyć, ale jego wynik nie zostanie pokazany na nowej stacji.

**0** lub **MENU → Aktualizacja** odczytuje [update.json](update.json) przez HTTPS. Po potwierdzeniu wtyczka sprawdza SHA-256, wersję, nazwę, architekturę i dozwolone ścieżki, po czym przekazuje plik do OPKG lub DPKG. Restart GUI wymaga osobnego potwierdzenia. Przy trwającym nagraniu wtyczka go nie wykona.

## Budowanie i testy

Na komputerze z Linuksem użyj Pythona 3.10+, FFmpeg, `ar`, `dpkg-deb` i `sha256sum`.

~~~sh
python3 -m unittest discover -s tests -v
python3 tools/build.py
python3 tools/verify.py
python3 tools/verify.py --published
~~~

Opcjonalnie `python3 tools/preview.py` odtwarza podglądy i ikonę z użyciem Pillow i fontu DejaVu Sans. `python3 tools/smoke.py` wysyła testowe powitanie do MyMemory. Przed kolejnym wydaniem zaktualizuj wersję w `src/AIONapisyPL/__init__.py`, opis w `tools/build.py`, odnośniki i `CHANGELOG.md`. Polecenie `python3 tools/build.py --publish` tworzy paczki w `packages` oraz manifest. Zapis zmian w gałęzi `main` z komunikatem zaczynającym się od `Release AIO Napisy PL ` uruchamia weryfikację i publikację wersji przez GitHub Actions.

**Paweł Pawełek / AIO Team**
