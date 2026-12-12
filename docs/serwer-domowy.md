# Tłumaczenie w domowej sieci

Ten wariant pozwala korzystać z własnego komputera bez klucza Groq i bez limitu znaków MyMemory. Tuner nadal odbiera kanał i wyświetla napisy. Komputer musi być włączony podczas oglądania. Wtyczka wysyła tekst na port 5000. W trybie mowy wysyła również dźwięk na port 8080.

W przykładzie komputer z Linuksem ma prywatny adres `192.168.1.25`. Zastąp go adresem swojej karty sieciowej. Obie usługi działają na tym samym komputerze przez HTTP bez szyfrowania. Używaj ich w zaufanej sieci domowej, ogranicz dostęp w zaporze do tunera i nie przekierowuj portów w routerze.

## 1. Tłumaczenie tekstu

W pierwszym terminalu utwórz oddzielne środowisko dla [LibreTranslate](https://docs.libretranslate.com/guides/installation/).

~~~sh
python3 -m venv ~/aio-libretranslate
~/aio-libretranslate/bin/python -m pip install libretranslate
~/aio-libretranslate/bin/libretranslate --host 192.168.1.25 --port 5000 --load-only en,de,pl
~~~

Pierwsze uruchomienie może długo pobierać modele. Do przykładu dobrano angielski, niemiecki i polski. Zachowaj angielski również dla par wymagających języka pośredniego. Listę dostępnych kierunków znajdziesz pod adresem `http://192.168.1.25:5000/languages`.

Próba z drugiego terminala

~~~sh
curl -fsS http://192.168.1.25:5000/translate \
  -H 'Content-Type: application/json' \
  -d '{"q":"Good morning!","source":"en","target":"pl","format":"text"}'
~~~

W odpowiedzi odszukaj `translatedText`. Jeżeli korzystasz tylko z teletekstu lub ze ścieżek tekstowych, przejdź do punktu 3.

## 2. Rozpoznawanie mowy

Potrzebujesz Git, CMake, kompilatora C++ oraz wielojęzycznego modelu [whisper.cpp](https://github.com/ggml-org/whisper.cpp). Przykładowe uruchomienie [whisper-server](https://github.com/ggml-org/whisper.cpp/tree/master/examples/server) na komputerze

~~~sh
git clone --depth 1 https://github.com/ggml-org/whisper.cpp.git
cd whisper.cpp
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DWHISPER_BUILD_SERVER=ON
cmake --build build --config Release --target whisper-server -j 2
sh models/download-ggml-model.sh base
./build/bin/whisper-server -m models/ggml-base.bin -l auto --host 192.168.1.25 --port 8080
~~~

Wybierz model wielojęzyczny bez końcówki `.en`. Nie włączaj tłumaczenia na angielski w Whisper. Wtyczka przesyła do `/inference` plik WAV 16 kHz, mono, PCM 16 bitów i odczytuje pole `text` z odpowiedzi JSON. W trybie mowy kolejnym etapem jest tłumaczenie na polski przez LibreTranslate.

## 3. Tuner

1. W **AIO Napisy PL → MENU → Serwer domowy** wpisz samo IP komputera.
2. W zakładce **Kanał** wybierz **Tłumacz → Serwer domowy**. Wybór ręczny ma znaczenie, jeżeli na tunerze zapisano także klucz Groq.
3. Uruchom **MENU → Test tłumacza**. Ten test korzysta z portu 5000.
4. Wybierz **Mowa z kanału**, ustaw język i potwierdź zielonym przyciskiem. W tym trybie wymagany jest również port 8080 i FFmpeg na odbiorniku.

Gdy napisy znikają, sprawdź czas odpowiedzi w diagnostyce, dostępność obu usług, wybrany model i obciążenie komputera. Starsze fragmenty są pomijane, aby opóźnienie nie rosło przez cały program. Zmiana modelu na wielojęzyczny `tiny` może przyspieszyć rozpoznawanie kosztem dokładności.

To instrukcja dla usług zewnętrznych. Pakiety wtyczki nie instalują tych programów ani modeli na tunerze.
