# AIO Napisy PL 2.0.0 — AIO Local

Polskie napisy na żywo dla Enigma2 / Python 3 z teletekstu DVB, ścieżek tekstowych IPTV i mowy. Od wersji 2.0.0 tłumaczenie odbywa się w lokalnej sieci, bez Groq, MyMemory, kluczy API oraz limitów publicznych usług. Potrzebny jest komputer z silnikiem AIO Local albo wcześniej skonfigurowana para lokalnych usług Whisper + LibreTranslate. Modele pobierasz raz; później nie potrzebujesz internetu do samego tłumaczenia.

[IPK](https://github.com/OliOli2013/AIO-Napisy-PL/releases/download/v2.0.0/enigma2-plugin-extensions-aionapisypl_2.0.0_all.ipk) · [DEB](https://github.com/OliOli2013/AIO-Napisy-PL/releases/download/v2.0.0/enigma2-plugin-extensions-aionapisypl_2.0.0_all.deb) · [Wydania](https://github.com/OliOli2013/AIO-Napisy-PL/releases) · [SHA-256](packages/SHA256SUMS)

![Panel ustawień HD](docs/panel-hd.png)

## Uruchomienie

1. Na komputerze przygotuj [silnik AIO Local](docs/serwer-domowy.md). Na starszym komputerze wypróbuj model `base` lub `tiny`. Model `small` może poprawić jakość kosztem szybkości.
2. Prześlij odpowiedni pakiet IPK lub DEB do tunera. Zainstaluj lokalnie, np. `opkg install /tmp/enigma2-plugin-extensions-aionapisypl_2.0.0_all.ipk` lub `dpkg -i /tmp/enigma2-plugin-extensions-aionapisypl_2.0.0_all.deb`. Po zakończeniu nagrań zrestartuj GUI.
3. Wtyczka → MENU → Serwer domowy: wpisz prywatny adres IPv4 komputera. Domyślna usługa AIO Local używa portu 8765. Wybierz Silnik lokalny → Sprawdź gotowość, a następnie Test tłumacza.
4. Włącz zagraniczny kanał, ustaw źródło Automatycznie, wybierz język (lub automatyczny), naciśnij zielony przycisk i potwierdź.
5. Żółty pokazuje podgląd wyglądu; czerwony zatrzymuje napisy. MENU → Diagnostyka pokazuje źródło, wykryty język, liczbę fragmentów i czas odpowiedzi.

Do przechwytywania mowy i ścieżek tekstowych wymagany jest program `ffmpeg` na tunerze. Własny dekoder teletekstu nie wymaga FFmpeg. Instalacja automatyczna zależy od systemu odbiornika.

![Ustawienia silnika lokalnego](docs/uslugi.png)
![Przykładowa nakładka](docs/napisy.png)

Grafiki są podglądami wygenerowanymi z układu ekranów wtyczki oraz przykładowego tła, nie zdjęciami z fizycznego tunera.

## Zmiany w 2.0.0

- Jedno żądanie LAN rozpoznaje wypowiedź i od razu tłumaczy ją na polski: faster-whisper (CPU INT8) + Argos Translate.
- Rozpoznawanie języka mowy i lokalne wykrywanie języka tekstu. Modele tłumaczeń doinstalowywane według potrzeb; dostępne języki w teście gotowości.
- Zachowane teletekst, tekst, profile stacji, oryginał na ekranie, wielkość i kolor, korekta czasu, kolejka ograniczona do świeżych fragmentów i aktualizacja z pilota.
- Ograniczony dostęp do serwera: prywatny IPv4, jawna lista odbiorników, limit wielkości żądania, jedna operacja ML jednocześnie, bez dziennika dialogu i audio.
- Dawne ustawienia Groq/MyMemory przechodzą na AIO Local. Stary klucz nie jest wykorzystywany ani przesyłany; można usunąć go z menu Silnik lokalny.

## Ograniczenia

Wtyczka nie tłumaczy obrazu ani napisów bitmapowych bez dźwięku. Gdy kanał ma polskie audio, wybierz je w menu AUDIO. Ścieżka IPTV otwiera dodatkowe połączenie z kanałem. Zmiana stacji zatrzymuje tłumaczenie. Nie wszystkie języki są dostępne w Argos; modele pośrednie przez angielski mogą pogorszyć tłumaczenie. Nie gwarantujemy synchronizacji co do klatki: czas zależy od długości segmentu, komputera i języka. Zbyt stare wyniki są pomijane. Testy automatyczne obejmują API LAN, symulowane rozpoznanie mowy, odbiornik testowy i lokalne strumienie FFmpeg; działanie na konkretnym tunerze i realne modele wymagają próby użytkownika.

Autor: Paweł Pawełek / AIO Team.
