# AIO Local – bezpłatny silnik napisów na komputerze

Silnik rozpoznaje fragmenty audio przez [faster-whisper](https://github.com/SYSTRAN/faster-whisper), a tłumaczy przez [Argos Translate](https://github.com/argosopentech/argos-translate). Używa modeli lokalnych. Po pobraniu zależności oraz modeli nie jest wymagany klucz ani publiczna usługa. Komputer musi być uruchomiony podczas oglądania. Internet jest potrzebny podczas instalacji i aktualizacji. Koszt energii elektrycznej pozostaje.

## Instalacja (Linux, Python 3.11 lub 3.12)

Na komputerze (nie tunerze), w katalogu repozytorium:

```bash
git clone https://github.com/OliOli2013/AIO-Napisy-PL.git
cd AIO-Napisy-PL
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -r server/requirements.txt
python server/aio_local.py --prepare --model base --languages en,de,fr,it,es,uk,ru,cs,sk
```

Na Debianie/Ubuntu zainstaluj w razie potrzeby pakiet venv odpowiedni do wersji Pythona. Na Windowsie z Pythonem 3.11/3.12 64-bit użyj `py -3.11 -m venv .venv`, następnie `.venv\Scripts\python.exe -m pip install -r server/requirements.txt` i tego interpretera w pozostałych poleceniach. Dostępność bibliotek natywnych zależy od systemu i architektury. Wymaga komputera zgodnego z CTranslate2, a starsze CPU mogą nie nadążać.

Domyślnie modele mowy trafiają do `~/.aio-napisy-pl/models`, a Argos używa własnego katalogu pakietów. Model tiny jest najszybszy, base stanowi punkt startowy, small i medium zwiększają zapotrzebowanie na zasoby. Model wybierasz tak samo przy przygotowaniu i uruchomieniu. W przypadku wolnego komputera zacznij od en,de oraz tiny.

## Bezpieczne uruchomienie

Zastąp oba przykładowe adresy rzeczywistymi adresami komputera i tunera:

```bash
python server/aio_local.py --model base --bind 192.168.1.25 --allow-client 192.168.1.50
```

Możesz powtórzyć opcję `--allow-client` dla kolejnego odbiornika. Bez parametrów serwer nasłuchuje tylko na 127.0.0.1. Nie przekierowuj portu 8765 w routerze, nie wystawiaj serwera do internetu. W zaporze ogranicz port do IP tunera. LAN HTTP nie jest szyfrowane, dlatego używaj tylko zaufanej sieci domowej. Serwer nie przechowuje dialogów ani audio. Model mowy i tłumaczenie używają tylko plików lokalnych, z wymuszonym trybem Argos OPENNMT i bez dodatkowego modelu dzielenia zdań.

Test z komputera: `curl http://192.168.1.25:8765/health` z dozwolonego IP lub `curl http://127.0.0.1:8765/health` gdy serwer nasłuchuje na loopback. Na tunerze użyj zakładki MENU / Silnik lokalny / Sprawdź gotowość. Jeśli brakuje języka, zatrzymaj silnik, ponów `--prepare` dla dodatkowego kodu i uruchom ponownie. Nie każdy kierunek tłumaczenia ma dostępny model; czasem używana jest ścieżka przez angielski. Automatyczna detekcja krótkiego tekstu może się mylić; ręczny wybór jest dokładniejszy.

## Starsze serwery

Użytkownicy posiadający wcześniej lokalne whisper.cpp (8080) i LibreTranslate (5000) mogą wybrać opcję **Whisper + LibreTranslate**. Uruchom obie usługi w zaufanej sieci lokalnej bez publicznego proxy; w tym trybie wtyczka wywołuje je osobno. Nowy AIO Local jest preferowany.
