"""Optional live test. Only a fixed public greeting is sent to MyMemory."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from AIONapisyPL.services import Services

client = Services("memory", "en")
try:
    start = time.monotonic()
    translated = client.translate("Good morning!")
    print("MyMemory EN-PL, %.2f s, %d characters" % (time.monotonic()-start, len(translated)))
    if not any(term in translated.casefold() for term in ("dzień dobry", "dobrego", "dobry", "witam", "cześć")):
        raise SystemExit("Unexpected translation")
    print("Polish greeting verified.")
finally:
    client.close()
