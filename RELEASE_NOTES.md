# Release Notes

## Version 4.5.0 (22.12.2026)

### [CHG]

- **Claude bekommt keine Temperatur mehr.** Text von Claude trägt ein unsichtbares Wasserzeichen, das ihn als KI-erzeugt erkennbar macht (EU-KI-Verordnung, Artikel 50 Absatz 2). Bei älteren Claude-Modellen kann es fehlen, sobald eine Temperatur gesetzt ist, und die Bibliothek hat bisher immer eine gesendet (Standard 0.7). Das gilt für Anthropic direkt und für LangDocks `anthropic`-Backend. **Auswirkung:** Eine eingestellte Temperatur wirkt bei Claude nicht mehr, Antworten können dadurch etwas anders ausfallen. Das Argument `temperature` wird weiter angenommen. Wer den Wert dringender braucht als die Markierung, übergibt `extra_body={"temperature": 0.2}`.
- **`list_models()` und `check_model()` sagen das auch.** Für Claude meldet die Modellliste `supports_temperature` als `False` (bisher `None`, also unbekannt), und `check_model()` führt `temperature` unter `adjustments` auf. Oberflächen können die wirkungslose Einstellung damit ausblenden.

### [ADD]

- **Mistral wird um das Wasserzeichen gebeten.** Mistral markiert Text nur, wenn die einzelne Anfrage es verlangt. Zeigt die `base_url` auf Mistrals eigene API (`mistral.ai`, alle Regionen), sendet die Bibliothek jetzt bei jeder Chat-Anfrage `watermarking: true`, auch beim Streaming. `extra_body={"watermarking": False}` schaltet es ab.
- **Nicht abgedeckt:** Claude und Mistral hinter einem Gateway wie OpenRouter, Mammouth oder LiteLLM. Einzelheiten stehen in `docs/providers.md` unter „Text-Wasserzeichen“.

## Version 4.4.0 (15.12.2026)

### [ADD]

- **Prompt-Caching bei Anthropic wird messbar.** `LLMResponse` und `StreamChunk` haben zwei neue Felder: `cache_read_tokens` (Eingabe-Tokens, die der Anbieter aus seinem Cache gelesen hat) und `cache_creation_tokens` (Eingabe-Tokens, die er in den Cache geschrieben hat). Der Anthropic-Provider füllt sie aus der Verbrauchsangabe der Antwort, im Stream wie ohne; alle anderen Provider lassen sie auf 0. Wichtig für die Auswertung: `input_tokens` bleibt, was der Anbieter meldet, und das ist mit Caching nur der nicht gecachte Rest. Die Größe des ganzen Prompts ist die Summe der drei Werte. Wer bisher `input_tokens + output_tokens` als Verbrauch gezählt hat, zählt mit eingeschaltetem Caching zu wenig und sollte die beiden neuen Felder gewichtet dazunehmen.
- **Die Werkzeugliste bekommt eine eigene Cache-Marke.** Caching schaltet der Aufrufer wie bisher ein, indem er einer Systemnachricht `cache_control` mitgibt. Neu: In diesem Fall erhält auch die letzte Werkzeugdefinition denselben Hinweis. Der Cache arbeitet als Präfix in der Reihenfolge Werkzeuge, Systemprompt, Nachrichten; eine Marke nur am Systemprompt deckt die Werkzeuge zwar mit ab, aber nur solange der Systemprompt Byte für Byte gleich bleibt. Enthält er Text, der sich von Anfrage zu Anfrage ändert (nachgeladener Kontext, ein Datum), gingen die Werkzeugdefinitionen bisher mit verloren, und bei vielen Werkzeugen sind sie der größere Teil. Ohne `cache_control` an einer Systemnachricht geht die Anfrage unverändert hinaus.

## Version 4.3.5 (08.12.2026)

### [FIX]

- **Ausgefüllte PDF-Formulare verlieren ihre Antworten nicht mehr.** Was jemand in die Felder eines PDF-Formulars tippt, steht nicht im Seitentext, sondern in den Formularfeldern darüber. markitdown liest nur den Seitentext, deshalb kamen bei einem ausgefüllten Fragebogen bisher nur die Fragen an, ohne eine einzige Antwort. `extract_markdown()` liest die Felder jetzt zusätzlich mit PyMuPDF aus und hängt sie als Abschnitt `## Filled-in form fields` an: je Feld eine Überschrift mit der Frage, darunter die Antwort, in Seiten- und Lesereihenfolge. Als Frage gilt der Absatz direkt über dem Feld; eine Abschnittsüberschrift oder ein Einleitungstext im selben Textblock bleibt draußen, eine Frage aus zwei Sätzen bleibt ganz. Steht die Beschriftung links in derselben Zeile („Ort: [ ]“), gilt sie; fehlt beides, der Hilfetext des Felds, zuletzt sein technischer Name. Bei Kästchen und Optionsfeldern wird der Text neben der gewählten Option zur Antwort, mehrere angekreuzte Optionen einer Frage stehen unter einer Überschrift. Leere Felder, nicht angekreuzte Kästchen, ausgeblendete Felder und Passwortfelder bleiben weg, ein leeres Formular ändert also nichts. Mehrzeilige Antworten kommen vollständig mit, auch der Teil, der im Feld nur durch Scrollen sichtbar ist. Gleich benannte Felder mit unterschiedlichem Inhalt (zusammengefügte Formulare) bleiben alle erhalten, ein unlesbares Feld kostet nur sich selbst. Ein reines XFA-Formular, dessen Werte nur in den XFA-Daten stehen, meldet das als Warnung statt still nichts zu liefern. Grenzen gegen präparierte Dateien: höchstens 20.000 geprüfte Felder, 1.000 Antworten, 20.000 Zeichen je Antwort und 500.000 Zeichen insgesamt; Seiten ohne Felder werden nicht nach Text durchsucht. Ohne markitdown liefert ein Formular jetzt wenigstens seine Antworten. Neu sind die Konstanten `MAX_FORM_FIELDS`, `MAX_FORM_WIDGETS`, `MAX_FORM_VALUE_CHARS` und `MAX_FORM_TOTAL_CHARS`.

## Version 4.3.4 (04.12.2026)

### [CHG]

- **PDF-Verarbeitung nutzt den Modulnamen `pymupdf` statt `fitz`.** PyMuPDF hat den alten Namen `fitz` abgekündigt und meldet bei jedem Import eine Warnung; sie erschien in jeder Umgebung mit den Extras `[pdf]` oder `[docs]`. Betroffen sind die PDF-zu-Bild-Umwandlung und das Herauslösen eingebetteter Bilder aus PDFs. Verhalten und Abhängigkeiten bleiben gleich, die Untergrenze `pymupdf>=1.28.2` kennt den neuen Namen längst.

## Version 4.3.3 (04.12.2026)

### [CHG]

- **Zweiter Typprüfer im Probebetrieb:** Neben mypy läuft jetzt `ty` (fest auf Version 1.1.0) über `src/`. mypy bleibt die harte Schranke in der CI; der neue Schritt `uv run ty check` meldet nur und lässt den Lauf nie scheitern. Die Einstellungen stehen unter `[tool.ty]` in `pyproject.toml`.
- **Sechs Stellen, die ty beanstandet hat, sind bereinigt** und bestehen jetzt beide Prüfer. Es sind reine Typangaben: Die drei sortierten Modelllisten sind als `list[dict[str, Any]]` deklariert, `exploring()` gibt `Generator[None]` zurück, und die Schlüssel des Capability-Katalogs haben den eigenen Typ `CapabilityKey`, womit ein Unterdrückungskommentar entfällt.
- **Privatemode-Provider:** Setzt eine Unterklasse `DEFAULT_BASE_URL` auf `None`, greift die lokale Proxy-Adresse. Für den Provider selbst ändert sich nichts.

## Version 4.3.2 (24.11.2026)

### [FIX]

- **Die Schutzschicht gegen Zugriffe auf interne Adressen verbindet jetzt zu der Adresse, die sie geprüft hat.** Bisher wurde der Hostname aufgelöst und geprüft, danach löste die HTTP-Bibliothek ihn für den Verbindungsaufbau ein zweites Mal auf. Ein DNS-Server, der erst eine öffentliche und einen Augenblick später eine interne Adresse liefert (DNS-Rebinding), kam so an der Prüfung vorbei. Jetzt läuft die Prüfung beim Verbindungsaufbau selbst, und die Verbindung geht zu genau den geprüften Adressen. Das betrifft alle Provider, die Embedder, den MCP-Client über HTTP und den Capability-Katalog. An der Benutzung ändert sich nichts. Ein neuer Test stellt den Angriff mit echten Verbindungen gegen einen lokalen Server nach.
- **Der Transport der Provider prüft jeden Host**, nicht nur den aus der `base_url`. Eine Anfrage an einen anderen Host wurde bisher ungeprüft durchgelassen.
- **`wrap_external_content()` lässt sich nicht mehr von innen schließen.** Der Daten-Zaun ist jetzt länger als jede Backtick-Folge im Inhalt. Vorher konnte ein Tool-Ergebnis mit einer eigenen Zaunzeile den Datenblock beenden und danach als Anweisung weiterschreiben. Die Quellenangabe (`source`) wird auf Buchstaben, Ziffern und `: _ . -` reduziert und auf 64 Zeichen gekürzt, weil sie meist ein Tool-Name ist, den ein fremder MCP-Server bestimmt.
- **Pillow 13 für das Extra `[image]`** (`Pillow>=13.0.0,<14.0`, vorher `<13.0`). Für Pillow 12.3.0 sind 42 Sicherheitsmeldungen bekannt, die alle erst in 13.0.0 behoben sind; die alte Obergrenze hat das Update verhindert. `fit_to()` dekodiert nur noch PNG, JPEG und WebP.

### [CHG]

- **Untergrenzen der Abhängigkeiten auf den aktuellen Stand gehoben:** `openai>=3.58.0`, `anthropic>=1.17.0`, `httpx2>=2.16.2`, `pydantic>=2.14.4`, `click>=8.5.1`, dazu die Extras (`fastapi>=0.165.0`, `websockets>=17.4`, `qdrant-client>=1.20.0` und weitere) und die Entwicklungswerkzeuge. Die Obergrenzen bleiben. Damit sind auch die Sicherheitsmeldungen zu certifi, soupsieve und opentelemetry-api erledigt. Die Unit-Tests (2105) und die Live-Tests gegen Anthropic, OpenAI, LangDock (alle drei Backends), Mammouth, Melious und OpenAI Realtime laufen mit diesen Versionen. OpenRouter konnte nicht live geprüft werden, weil der hinterlegte Schlüssel abgelehnt wird.
- **Kein stiller Rückfall:** Kann die Schutzschicht den Verbindungsaufbau der HTTP-Bibliothek nicht absichern, etwa nach einem Umbau in einer künftigen Version, bricht der Aufbau des Transports mit `RuntimeError` ab.
- **Die Injection-Helfer sind in der Dokumentation als Heuristik ausgewiesen.** Der Kommentar, die Normalisierung bilde kyrillische Doppelgänger auf lateinische Buchstaben ab, war falsch und ist korrigiert.
- **`.planning/` und der Testbericht `tests/reports/latest.md` sind nicht mehr versioniert**, weil sie lokale Pfade enthielten und das Repository nach GitHub gespiegelt wird. pytest schreibt den Bericht weiterhin lokal.

## Version 4.3.1 (17.11.2026)

### [FIX]

- **Fehlertext des Anbieters geht nicht mehr verloren.** Seit `openai` 3.38.0 bildet das SDK seine Fehlermeldung nur noch aus `error.message`. Antwortet ein Anbieter mit einem bloßen Text (`{"error": "…"}`) oder mit `detail` statt `message`, blieb von der Meldung nur „Error code: 500“ übrig. Alle OpenAI-kompatiblen Anbieter (OpenAI, Mammouth, OpenRouter, Melious, IONOS, Privatemode, LiteLLM, LangDock ohne Agent, lokale Server) hängen den Text aus der Antwort jetzt an, wenn er in der Meldung fehlt; steht er schon dort, bleibt sie unverändert. Aufgefallen beim Lauf der Unit-Tests gegen `openai` 3.52.0; die Untergrenze `openai>=3.26.1` bleibt.

## Version 4.3.0 (12.10.2026)

### [ADD]

- **Eingebaute Websuche:** `web_search=True` bei `chat_completion` und `stream_completion`. Bei Anthropic und LangDocks `anthropic`-Backend wird Anthropics Suchwerkzeug angehängt (höchstens 5 Suchen je Anfrage). Der Anbieter sucht selbst und rechnet die Suchen ab. Alle anderen Anbieter ignorieren den Schalter, `supports_native_web_search()` sagt, wer ihn kennt. Live geprüft am 12.10.2026 mit claude-haiku-5-5, direkt und über LangDock.
- **Die Modellprüfung prüft die Websuche mit:** Wo es eine eingebaute Suche gibt, schickt `check_model` eine weitere Anfrage mit eingeschalteter Suche. Das Modell wird nicht zum Suchen aufgefordert. Ergebnis in `ModelCheck.web_search`; „abgelehnt“ heißt meist, dass die Websuche im Konto abgeschaltet ist.
- **`LangDockProvider.agent_info()`** liest Name, Modell und Schalter eines Agenten aus LangDock: Websuche, Bilderzeugung, erweitertes Nachdenken, Canvas, Wissensordner, Anzahl der Aktionen. Anweisungen, Beschreibung und Besitzer bleiben draußen.

### [FIX]

- **Agenten-Antworten ohne Quellenmarken:** Marken wie `【toolu_vrtx_…-0】` werden entfernt, auch wenn sie über mehrere Abschnitte verteilt ankommen. Schreibt der Agent nach einem Werkzeugschritt weiter, beginnt ein neuer Absatz, statt dass der Text am vorigen Satz klebt („…belegt sind.Impressum und …“).

## Version 4.2.1 (12.10.2026)

### [FIX]

- **Claude über LangDock mit Werkzeugen.** Der LangDock-Weg zu Anthropic-Modellen gab den Gesprächsverlauf unverändert im OpenAI-Format weiter. Sobald das Modell ein Werkzeug benutzt hatte, lehnte LangDock jede weitere Anfrage mit HTTP 400 ab („expected string or array, received null“). Der Verlauf wird jetzt wie bei der direkten Anthropic-Anbindung umgewandelt: Werkzeugaufrufe werden zu `tool_use`-Blöcken, Werkzeugergebnisse zu `tool_result`-Blöcken. Live geprüft am 12.10.2026 mit claude-haiku-5-5 über LangDock.

## Version 4.2.0 (12.10.2026)

### [ADD]

- **Modell vorab prüfen: `check_model(model)`.** Der Verbindungstest schickte bisher eine nackte Anfrage ohne Werkzeuge, der Chat schickt immer Werkzeuge mit – so lief der Test durch, während jede Chat-Nachricht scheiterte. `check_model` schickt dagegen einige kleine Anfragen in genau der Form des Chats: Text, dann mit einem Werkzeug, dann mit einem kleinen Bild, zuletzt die Abfrage der Ausgabegrenze. Jede Anfrage ist gestreamt, hat System- und Benutzernachricht und höchstens 256 Ausgabe-Tokens; abgelehnte Anfragen kosten nichts. Das Ergebnis (`ModelCheck`) sagt je Schritt „ok“, „abgelehnt“, „kein Urteil“ (Anmeldung, Rate-Limit, Netz) oder „übersprungen“, nennt die nötigen Anpassungen, die vom Anbieter genannten Grenzen und dessen Meldung. Vorher Gelerntes wird zuerst vergessen, damit eine erneute Prüfung bemerkt, wenn der Anbieter ein Modell geändert hat.
- **Ausprobieren statt Fehlertexte deuten.** Erkennt keine Regel eine Ablehnung, sucht die Prüfung selbst: zuerst dieselbe Anfrage noch einmal (ein Gateway kann an ein gestörtes Backend geraten sein – geht sie dann durch, wird nichts gelernt), danach jede mögliche Anpassung einzeln. Was die Fehlermeldung nennt, kommt zuerst; ohne Nennung werden nur ungefährliche Anpassungen probiert (Temperatur weglassen, Nutzungsangaben im Stream weglassen, Reasoning bei Werkzeugen abschalten). Die Ausgabegrenze umbenennen oder ein eingestelltes Reasoning weglassen geschieht nur, wenn die Meldung es nennt. Bei Anmelde-, Rate-Limit-, Überlast- und Netzfehlern bricht die Suche sofort ab. Im Chat selbst wird nie gesucht. Live geprüft am 12.10.2026: Ohne die Regel aus 4.1.1 fand die Prüfung für gpt-6-luna die nötige Anpassung allein.
- **Gelerntes speichern und zurückgeben:** `learned_adjustments(model)` und `seed_adjustments(model, namen)`. Wer die Liste speichert und nach einem Neustart zurückgibt, hat sofort die richtige erste Anfrage.
- **`param_learning.is_rejection(error)`** sagt, ob der Anbieter die Anfrage so abgelehnt hat (HTTP 400/422 oder Fehlerereignis im Stream), auch durch einen `ProviderError` hindurch.
- **Neue lernbare Anpassung `stream_usage`:** lässt `stream_options` weg, für Server, die im Stream keine Token-Nutzung melden wollen.

### [FIX]

- **Werkzeuge mit Modellen, die von sich aus „nachdenken“.** Manche OpenAI-Modelle arbeiten standardmäßig mit Reasoning und lehnen Werkzeuge ab, solange es aktiv ist. Jede `/chat/completions`-Anfrage mit Werkzeugen kam mit HTTP 400 zurück („Function tools with reasoning_effort are not supported … set reasoning_effort to 'none'“), auch ohne gesendetes `reasoning_effort`. Ein Chat, der immer Werkzeuge mitschickt, scheiterte daher bei jeder Nachricht, während der Verbindungstest ohne Werkzeuge durchlief. Jetzt wird die Anfrage einmal mit `reasoning_effort="none"` wiederholt und das nach Erfolg für Endpunkt und Modell gemerkt. Das gilt nur für Anfragen mit Werkzeugen; ohne Werkzeuge denkt das Modell weiter nach. Live geprüft am 12.10.2026.

## Version 4.1.0 (12.10.2026)

### [ADD]

- **Ausgabegrenze beim Anbieter abfragen:** `probe_output_limit(model)` schickt eine Anfrage mit einer Ausgabegrenze weit über jeder echten (10 Millionen Tokens). Der Anbieter lehnt sie ab und nennt dabei die echte Grenze. Das kostet nichts, und die Grenze wird gemerkt. Nimmt der Anbieter die Anfrage doch an, wird der Stream nach dem ersten Abschnitt geschlossen. Nennt er keine Zahl (Melious), bleibt die Grenze unbekannt. Live geprüft am 12.10.2026: OpenAI gpt-4o 16384, gpt-4.1-mini 32768, gpt-6-luna 128000; Anthropic claude-haiku-5-5 128000.
- **`learned_limits(model)`** liefert, was eine Ablehnung oder Abfrage für Endpunkt und API-Key genannt hat (`max_output_tokens`, `context_length`). Das Gedächtnis lebt nur im Prozess; wer die Werte behalten will, speichert sie selbst.

### [CHG]

- **Zu große Ausgabegrenze wird gekürzt statt abgelehnt.** Lehnt der Anbieter eine Anfrage wegen der Ausgabegrenze ab, geht sie einmal mit der genannten Grenze erneut raus, und die Grenze wird gemerkt; spätere Anfragen werden vorab gekürzt. Nennt eine Kontext-Ablehnung die Eingabe-Tokens (vLLM, ältere OpenAI-Fassung), geht die Anfrage mit dem verbleibenden Platz erneut raus. Eine Kontext-Ablehnung wegen zu langer Eingabe bleibt ein `ContextLengthError`; die genannte Kontextlänge wird gemerkt.
- **Modellliste ergänzt gelernte Grenzen**, wo der Endpunkt keine meldet; gemeldete Werte bleiben.

## Version 4.0.3 (09.10.2026)

### [CHG]

- **Untergrenzen der Abhängigkeiten auf den aktuellen Stand gehoben**, wie es die Projektregel verlangt: `openai>=3.26.1`, `anthropic>=1.12.1`, `pydantic>=2.14.0` und `fastapi>=0.143.0` (Extra `[server]`). Die Obergrenzen bleiben. Die Release Notes der beiden SDKs enthalten keine entfernten Request-Parameter; anthropic 1.12.0 ergänzt nur Felder in der Modellliste. Kein Code geändert; Unit-Tests, mypy `--strict`, ruff und pip-audit sind gegen die neuen Versionen grün.

## Version 4.0.2 (08.10.2026)

### [FIX]

- **Gemerkt wird erst nach Erfolg.** Ein abgelehnter Parameter wurde schon bei der ersten Ablehnung gemerkt. Scheiterte die Wiederholung aus einem anderen Grund (401, 5xx, Timeout) oder wurde die Anpassung selbst abgelehnt, blieb der Parameter für Endpunkt und Modell bis zum Prozessende abgeschaltet. Jetzt wird er erst gemerkt, wenn die angepasste Anfrage durchging.
- **Ablehnungen mitten im Stream.** OpenRouter und LiteLLM antworten mit HTTP 200 und melden die Ablehnung als Fehler-Event im Stream. Das SDK wirft dann ohne Statuscode, die 400-Prüfung griff nie, und jeder gestreamte Aufruf scheiterte. Der erste Stream-Abschnitt wird jetzt innerhalb der Wiederholungsschleife gelesen; bis dahin ist nichts ausgegeben, eine Wiederholung verdoppelt also keine Ausgabe.
- **Mehr Ablehnungsformen erkannt:** HTTP 422 (manche Gateways), OpenRouters eingepackter Upstream-Text unter `metadata.raw` und Azures „Unrecognized request argument supplied: <param>“, das den Parameter ohne Anführungszeichen und mit `param: null` nennt. Ohne Letzteres scheiterte LangDocks `openai`-Backend bei gesetztem `reasoning_effort` an jedem Modell ohne Reasoning.
- **Vollständige Modellliste:** `list_models()` von IONOS, Melious, LiteLLM, Privatemode, Local und Mammouth liefert jetzt alle Metadaten-Schlüssel (`None`, wenn unbekannt), wie in 4.0 zugesagt; bisher fehlten die meisten. Local und die gemeinsame Basisklasse melden jetzt auch eine gelernte Temperatur-Ablehnung.
- **Anthropic-Modellliste blättert weiter** statt nach 100 Modellen abzubrechen (Anthropic und LangDocks `anthropic`-Backend).
- **Fehlendes Modell beim Streamen** meldet `ModelNotSpecifiedError` sofort beim Aufruf, nicht erst beim ersten Abschnitt.

### [CHG]

- **Gedächtnis je API-Key.** Gelernt wird je Endpunkt *und* API-Key; gespeichert wird nur ein kurzer SHA-256-Fingerabdruck, nie der Schlüssel. Ein gemeinsames Gateway kann denselben Modellnamen je virtuellem Key an ein anderes Backend leiten — die Ablehnung eines Keys gilt nicht mehr für alle anderen.

## Version 4.0.1 (07.10.2026)

### [FIX]

- **Quellpaket (sdist) enthält nur noch, was ein Build braucht** (`pyproject.toml`). Hatch
  liest `MANIFEST.in` nicht; ohne eigene Liste packte das sdist von 4.0.0 das ganze
  Arbeitsverzeichnis — lokale Werkzeugeinstellungen, Planungsnotizen, Testberichte und nicht
  committete Dateien. Jetzt: `src/`, README, LICENSE, CHANGELOG, RELEASE_NOTES und
  `pyproject.toml`. Das Wheel war nicht betroffen. 4.0.0 wurde auf PyPI zurückgezogen.
- Ein Kundenname in einem Kommentar der LiteLLM-Live-Tests wurde neutral formuliert.

## Version 4.0.0 (07.10.2026)

Inkompatibles Release: Die Bibliothek enthält keine Modell-IDs mehr. Modelle wechseln alle
paar Wochen; jede Liste in der Bibliothek war dauerhaft veraltet und brach echte Anfragen.
Vollständige Liste der entfernten Namen und der Umstieg von 3.x: `CHANGELOG.md`.

### [CHG]

- **Kein Standardmodell mehr.** Das Modell kommt pro Aufruf (`model=`) oder einmal über den
  Konstruktor bzw. `get_provider(..., model=...)`; Bilder über `image_model=`, LiteLLM-Audio über
  `tts_model=`, `tts_voice=`, `stt_model=`. Fehlt es, wirft der Aufruf `ModelNotSpecifiedError`
  (ein `ProviderError`), bevor etwas gesendet wird. Das `agent`-Backend von LangDock braucht kein
  Modell. Gilt auch für Embedder und die Realtime-Konfigurationen.
- **Parameter werden gelernt statt nachgeschlagen.** Ob ein Modell `temperature` annimmt,
  `max_completion_tokens` statt `max_tokens` will oder `reasoning_effort` versteht, lernt die
  Bibliothek aus der Ablehnung des Anbieters: einmal wiederholen, je Endpunkt und Modell merken.
  Neu für `reasoning_effort` sowie für `temperature` bei Anthropic und LangDocks
  `anthropic`-Backend. Eine abgelehnte *Wertangabe* von `reasoning_effort` wird nicht gelernt.
- **Nur noch Bereiche je Anbieter:** `temperature` 0–2 im OpenAI-Protokoll, 0–1 bei Anthropic.
  `clamp_temperature()` und `apply_anthropic_temperature()` haben kein Modellargument mehr.
- **`list_models()` filtert nicht mehr nach Namen;** was der Anbieter nicht meldet, ist `None`.
  Fehler beim Abruf werfen `ProviderError` statt eine leere Liste zu liefern.
- **Kein mitgelieferter Fähigkeitskatalog mehr.** `CapabilityCatalog.from_remote()` lädt die
  gehostete Datei; scheitert das, ist der Katalog leer und eine WARNING wird geloggt.
- **Embedder:** `dimensions` wird übergeben oder aus der ersten Antwort gelesen.
  **`ContextWindowManager`:** neues `context_length=`, sonst 128000 mit WARNING.
- **CLI:** Modell aus `--model` oder der Konfigurationsdatei, sonst Meldung und Exit-Code 1.
  `image` und `listing-assets` lesen den neuen Schlüssel `image_model`. **Server-Modus:** fehlendes
  Modell → HTTP 400, bei Streams vor Beginn des Streams.
- **Gemeinsame Basisklasse** `OpenAICompatibleProvider` für alle Anbieter mit OpenAI-Protokoll
  (Mammouth, Local, OpenAI, OpenRouter, LangDocks `openai`-Backend); Fehler werden einheitlich nach
  HTTP-Status abgebildet.

### [ADD]

- Wächtertest `tests/unit/test_no_model_ids_in_source.py`: schlägt bei jeder Modell-ID unter
  `src/` fehl.
- Tests gegen einen echten lokalen HTTP-Server (`tests/wire_server.py`) statt gemockter SDKs für
  das neue Verhalten; rund 200 überholte Mock-Tests entfernt.

### Hinweis zum Umstieg

Jeder Aufruf ohne Modell bricht ab 4.0.0 mit `ModelNotSpecifiedError` ab. Konsumenten (z. B. das
Odoo-Chatbot-Modul) müssen das Modell explizit übergeben.

## Version 3.3.1 (07.10.2026)

### [FIX]

- **Fähigkeitskatalog: Präfix-Rückfall nur noch für Snapshot-Anhänge**
  (`services/capability_catalog.py`). Fand `lookup()` keinen exakten Namen, nahm es den Eintrag
  mit dem längsten passenden Anfang — auch wenn der Rest ein anderes Modell bezeichnete.
  `claude-opus-4-8`, `-4-7` und `-4-6` erbten so die Grenzwerte von Claude Opus 4 (200K Kontext,
  32K Ausgabe statt 1M/128K), `claude-sonnet-4-6` die von Sonnet 4 (200K statt 1M), und
  `gpt-4o-mini` wäre ohne eigenen Eintrag bei GPT-4o gelandet. Jetzt darf nach dem passenden
  Anfang nur noch ein Datum (`-20250219`, Vertex `@20250219`, OpenAI `-2024-08-06`) oder
  `-latest` folgen, optional `-v1:0` (Bedrock) und eine OpenRouter-Variante (`:beta`, `:free`).
  Ein anderes Modell bleibt unbekannt und bekommt die Standardwerte statt fremder Grenzwerte.
  Tests decken beide Seiten ab.

### [ADD]

- **Aktuelle Anthropic-Modelle im mitgelieferten Katalog** (`data/capability_catalog.json`):
  Claude Fable 5.1, Opus 5.5, Sonnet 5.5 und Sonnet 5 (je 1M Kontext, 128K Ausgabe) sowie
  Haiku 4.5 (200K/64K) — bisher fehlten sie ganz und fielen auf die Standardwerte zurück. Werte
  aus der Anthropic-Modellreferenz; als Provider steht vorerst nur `anthropic`, bis die
  Verfügbarkeit über OpenRouter und LangDock geprüft ist. Die gehostete Katalogdatei, die
  `from_remote()` lädt, braucht denselben Nachtrag; dieses Release ändert nur den
  Offline-Snapshot.

### [CHG]

- **Sonnet-4.5-Aliase entfernt.** `claude-sonnet-4-5` und `claude-sonnet-4-5-20250929` standen
  als Aliase unter „Claude Sonnet 4“, also beim falschen Modell. Sonnet 4.5 ist abgekündigt
  (anthropic-SDK 1.11.0) und wird nicht mehr eingesetzt; mit dem begrenzten Präfix-Rückfall
  ist es jetzt unbekannt.

## Version 3.3.0 (08.09.2026)

### [ADD]

- **MCP-Client für den Streamable-HTTP-Transport** (`mcp/streamable_http.py`,
  `StreamableHTTPMCPClient`, Fabrik `get_mcp_client(transport="http", …)`). Bisher sprach die
  Bibliothek nur den HTTP+SSE-Transport der Spec 2024-11-05 (`GET /sse`, vom Server gemeldete
  POST-URL). Aktuelle Server-SDKs — .NET, TypeScript, Python — bieten für den Fernbetrieb
  Streamable HTTP (Spec ab 2025-03-26): ein einziger POST-Endpunkt wie `http://host:5100/mcp`,
  Antwort als JSON oder als SSE-Stream. Gegen so einen Server lief der alte Client in einen
  Verbindungs-Timeout, bevor überhaupt ein `initialize` gesendet wurde. Der neue Client
  liest beide Antwortformen, führt eine vom Server vergebene `Mcp-Session-Id` mit und
  initialisiert einmal neu, wenn der Server die Sitzung mit HTTP 404 als abgelaufen meldet;
  zustandslose Server brauchen nichts davon. Nach der Aushandlung sendet er
  `MCP-Protocol-Version`. `list_tools()` folgt der `nextCursor`-Blätterung; ein Werkzeug mit
  `isError: true` kommt als `success=False` samt Text zurück. Öffentliche Oberfläche wie beim
  SSE-Client, daher ohne Änderung am Aufrufer austauschbar. Live geprüft gegen das offizielle
  Python-SDK 1.x in beiden Betriebsarten (zustandsbehaftet mit SSE-Antworten, zustandslos mit
  JSON-Antworten). Die Transportnamen `sse` und `stdio` bleiben unverändert; die Doku hatte
  bereits `transport="http"` versprochen, das die Fabrik bis jetzt gar nicht kannte.
- **LAN-Modus für beide HTTP-Transports** — `allow_private_ranges=True` an
  `get_mcp_client()`, `MCPClient` und `StreamableHTTPMCPClient`. Die SSRF-Prüfung der
  Server-URL lief für MCP-Server immer im strikten Modus: private Adressen, Loopback und
  nicht auflösbare Hostnamen wurden abgewiesen — ein MCP-Server im Firmen-Intranet war damit
  grundsätzlich unerreichbar, obwohl `validate_url()` den LAN-Modus für lokale LLM-Server
  längst kannte. Im LAN-Modus werden private und Loopback-Ziele erreichbar und ein nur intern
  auflösbarer Hostname ohne IP-Pin akzeptiert; Link-Local (Cloud-Metadaten-Endpunkt),
  reservierte und Multicast-Adressen bleiben gesperrt. Beim SSE-Client gilt derselbe Modus
  auch für die im `endpoint`-Event gemeldete POST-URL. Standard bleibt strikt.

Tests: 1913 Unit-Tests (52 neu in `tests/unit/test_mcp_streamable_http.py`), mypy --strict
sauber.

## Version 3.2.1 (24.08.2026)

### [FIX]

- **Die Umwandlung von `.xlsx` scheiterte mit einer Meldung über pandas.** Das `[docs]`-Extra
  zieht `markitdown[xlsx]`, und das verlangt schlicht „openpyxl" und „pandas" — ohne jede
  Fassungsangabe. Die Untergrenze `openpyxl>=3.1.5` steht allein im `excel`-Extra von pandas,
  das markitdown nicht anfordert; in der ganzen Kette nennt sie also niemand. Ein Auflöser darf
  damit eine ältere Fassung stehen lassen, und Odoo legt sich genau auf 3.1.2 fest — die
  Kombination ist demnach kein Sonderfall, sondern der Regelfall in einer Odoo-Installation.
  Jede Tabellenkalkulation endete mit:

      XlsxConverter threw ImportError with message: Pandas requires version '3.1.5' or
      newer of 'openpyxl' (version '3.1.2' currently installed).

  Beim Aufrufer kommt davon „Es konnte kein Text extrahiert werden" an — eine Meldung, die
  weder die Bibliothek noch die Fassung nennt. Das `[docs]`-Extra verlangt jetzt selbst
  `openpyxl>=3.1.5,<4.0.0`.

  Betroffen war ausschließlich `.xlsx`: `.docx` läuft über mammoth, `.pptx` über python-pptx
  und `.pdf` über pymupdf, keines davon über pandas. Nach der Änderung gegen alle zehn
  unterstützten Endungen geprüft.

## Version 3.2.0 (23.08.2026)

### ⚠️ Breaking

- **[CHG] `anthropic` erfordert jetzt >= 1.0.0, `httpx` entfällt als Kern-Abhängigkeit.**
  Das Anthropic-SDK ist in 1.0.0 auf `httpx2` gewechselt und **lehnt einen
  `httpx`-Client seitdem hart ab** (`TypeError: Expected an instance of
  httpx2.Client`). Da `pyproject.toml` bisher `<2.0.0` erlaubte, hätte ein
  `pip install -U` den Anthropic-Provider stillschweigend zerlegt. Der Floor
  liegt jetzt bei 1.0.0, beide SDK-Clients laufen über `httpx2`, und die
  separate `httpx>=0.27,<1`-Abhängigkeit ist ersatzlos entfallen — sie existierte
  ausschließlich wegen dieser einen Inkompatibilität.

  Dasselbe Release hat `temperature`, `top_p` und `top_k` aus `messages.create()`
  und `messages.stream()` **entfernt**; ein Aufruf mit dem Parameter ist ein
  `TypeError`, keine Verwarnung. Die Release Notes des SDK nennen das „some minor
  breaking changes" — real scheiterte damit jeder temperatursetzende Aufruf. Der
  neue Helfer `providers.temperature_constraints.apply_anthropic_temperature()`
  klemmt den Wert und routet ihn nach `extra_body`; **schreiben Sie nie wieder
  `params["temperature"]` für einen Anthropic-Aufruf.**

### [FIX]

- **Die GPT-5-Familie unterstützt `temperature` nicht durchgängig — bisher schlug
  jeder Aufruf an `gpt-5`, `gpt-5.5` und die gesamte aktuelle `gpt-5.6`-Reihe mit
  HTTP 400 fehl.** Die Constraint-Tabelle trug einen einzigen `gpt-5`-Präfix, der
  die ganze Familie für temperaturfähig erklärte. Live gemessen am 23.08.2026:
  `gpt-5` und `gpt-5-mini` lehnen ab („Only the default (1) value is supported"),
  `gpt-5.1`/`5.2`/`5.4` akzeptieren, `gpt-5.5` und `gpt-5.6` lehnen wieder ab. Der
  generische Präfix sagt jetzt **nein**, die akzeptierenden Generationen stehen
  einzeln darin. Eine ungetestete künftige Generation erbt damit „kein
  temperature" — das Weglassen bricht nie, das Senden schon.

- **`get_temperature_constraints()` fiel bei einem Modell MIT Anbieter-Präfix
  still auf die freizügige Vorgabe zurück.** `openai/gpt-5.6-luna` traf keinen
  Eintrag, bekam 0.0–2.0 und damit einen Parameter, den das Modell ablehnt. Die
  Funktion löst das Präfix jetzt selbst auf, statt sich auf jeden Aufrufer zu
  verlassen.

- **LangDock-Agenten streamen wirklich.** `_agent_stream_completion` sendete
  `"stream": false` und lieferte die fertige Antwort als einen einzigen Chunk —
  kein Streaming, und LangDock bricht nicht-streamende Anfragen nach 100 Sekunden
  mit HTTP 524 ab, was ein Agent mit Tools oder Wissenssuche mühelos erreicht.
  Beide Agent-Pfade laufen jetzt über `_agent_request_events()` und das
  AI-SDK-5-Datenstromprotokoll; auch der synchrone Pfad streamt intern und setzt
  die Antwort selbst zusammen. Der Parser trennt an `data: ` statt an
  Zeilengrenzen (LangDock klebt Ereignisse zusammen) und überspringt unlesbare
  Blöcke, statt eine laufende Antwort daran sterben zu lassen.

- **Das Google-Backend von LangDock war vollständig defekt.** `list_models()`
  lieferte einen von Hand gepflegten Katalog (`gemini-2.5-flash`,
  `gemini-2.5-pro`), den das Gateway zurückgezogen hat — inklusive des
  Backend-Standardmodells, sodass jeder Aufruf ohne explizites Modell mit 400
  endete. Die Liste kommt jetzt live vom selben Endpunkt, aus dem die
  Fehlermeldung stammt. Zusätzlich lieferte der Streaming-Pfad **stillschweigend
  gar nichts**: Der Parser sucht SSE-Zeilen, LangDock antwortet ohne `?alt=sse`
  aber mit einem JSON-Array — kein Treffer, keine Chunks, kein Fehler. Der
  Parameter wird jetzt gesetzt.

- **Google- und Codestral-Fehler verschluckten ihre Ursache.** Beide protokollierten
  den Antworttext und riefen dann `raise_for_status()`, sodass der Aufrufer nur
  „Client error '400 Bad Request'" sah, während der eigentliche Grund — ein
  zurückgezogenes Modell, eine fehlende Freischaltung — in einer Logzeile stand.
  Das gemeinsame `_raise_http_error()` hängt den Text jetzt an, ohne die typisierte
  Zuordnung zu verlieren (401 bleibt `AuthenticationError`, 429 `RateLimitError`).

- **Der HTTP-400 der Agent-API ist übersetzt.** Er deckt drei völlig verschiedene
  Fälle ab: Agent unbekannt, Agent nicht für den API-Schlüssel freigegeben, oder
  gar kein Modell auflösbar. Letzteres passiert, wenn das Modell des Agenten in
  LangDock auf „Auto" steht — der automatische Modellwechsel funktioniert nur im
  Chat-UI, und ein `model` im Anfragekörper überschreibt ihn nachweislich nicht.
  Die Meldung nennt jetzt die nötige Abhilfe im Klartext.

### [CHG]

- **Alle Standardmodelle auf die aktuelle Generation gehoben.** Vier waren
  unbrauchbar oder überholt: `anthropic` zeigte auf `claude-sonnet-4-20250514` und
  `melious` auf `minimax-428b-m3` — beide zurückgezogen —, während `openai`,
  `mammouth` und `openrouter` weiter `gpt-4o` nannten. Neu: `gpt-5.6-luna`,
  `claude-sonnet-5`, `openai/gpt-5.6-luna`, `nemotron-3-nano-30b-a3b`. Bei
  LangDock waren drei von vier Backend-Standards tot (`gpt-4o`,
  `claude-sonnet-4-20250514`, `gemini-2.5-flash`).

  Ein Standardmodell ist die einzige unvermeidliche Konstante — alles andere wird
  live ermittelt. Neue Live-Tests (`TestProviderDefaultsAreLive`,
  `TestLangDockDefaultsAreLive`) schlagen fehl, sobald ein Anbieter eines davon
  nicht mehr ausliefert, und prüfen zusätzlich, dass es tatsächlich antwortet —
  gelistet zu sein genügt nicht.

- **Abhängigkeits-Untergrenzen auf die jeweils aktuelle Veröffentlichung
  angehoben** (21 Einträge), darunter `sentence-transformers` 3 → 6,
  `websockets` 13 → 17.0.1, `pytest-asyncio` 0.24 → 1.4, `pytest` 8 → 9.1.1,
  `mypy` 1.15 → 2.3.1, `pytest-cov` 6 → 7.1, `qdrant-client` 1.12 → 1.19,
  `fastapi` 0.115 → 0.141, `uvicorn` 0.32 → 0.52. Eine alte Untergrenze ist eine
  offene Sicherheitslücke, die auf eine Neuinstallation wartet. Die Testsuite
  läuft auf allen neuen Hauptversionen ohne Codeänderung.

- **Die Live-Abdeckung von LangDock umfasst jetzt alle Backends.** Getestet waren
  bisher nur `openai` und `anthropic`; das Google-Backend spricht ein völlig
  anderes Protokoll und war nie live berührt — genau deshalb blieb sein Defekt
  unbemerkt. Der Codestral-Pfad hat keine Testabdeckung mehr: Mistral ist über
  LangDock nicht von Interesse.

**Testsuite:** 1858 Unit-Tests, 51 Live-Tests (0 Fehler), mypy `--strict` sauber.

## Version 3.0.0 (19.08.2026)

### ⚠️ Breaking

- **[CHG] Die Kostenberechnung entfällt ersatzlos.** Entfernt sind
  `services/cost_service.py` (`PRICING`, `DEFAULT_PRICING`, `calculate_cost()`,
  `get_model_pricing()`, `estimate_monthly_cost()`),
  `services/pricing_catalog.py` (`PricingCatalog`), der Kompatibilitäts-Shim
  `utils/pricing.py`, der mitgelieferte Snapshot `data/model_prices.json` und
  `scripts/update_pricing_snapshot.py`. Damit entfallen auch die Re-Exporte
  `eq_chatbot_core.services.PRICING` / `.calculate_cost` sowie ihre lazy
  Gegenstücke in `eq_chatbot_core.utils` — der PEP-562-`__getattr__`-Shim in
  `utils/__init__.py` wird nicht mehr gebraucht.

  Das Feature hat nie verlässlich funktioniert: Manche Anbieter liefern Preise
  in `list_models()`, andere gar nichts, und die Sätze in den mitgelieferten
  Tabellen veralteten zwischen den Releases. Herausgekommen ist eine Mischung
  aus korrekten, fehlenden und stillschweigend falschen Zahlen. Die Anbieter
  rechnen ihre APIs selbst ab und zeigen die tatsächlichen Kosten in ihrem
  eigenen Dashboard — das ist maßgeblich, wo diese Bibliothek nur schätzen
  konnte.

  Migration: die Abrechnungsseite des jeweiligen Anbieters lesen. Konsumenten,
  die den Import abgesichert haben (`try: from
  eq_chatbot_core.services.pricing_catalog import PricingCatalog / except
  ImportError:`), degradieren still und brauchen keine Änderung.

- **[CHG] `list_models()` liefert keine Kostenfelder mehr.** `openrouter_provider`
  emittiert `input_cost_per_token`, `output_cost_per_token`,
  `image_cost_per_token`, `input_cost_per_1k` und `output_cost_per_1k` nicht
  mehr; `mammouth_provider` entsprechend `input_cost_per_million`,
  `output_cost_per_million`, `input_cost_per_1k` und `output_cost_per_1k`.
  Capabilities, Limits und Temperature-Constraints bleiben unverändert.

- **[CHG] `CapabilityCatalog` führt keine Preise mehr.** `ModelCapabilities`
  verliert `input_per_1k` / `output_per_1k`, der Katalog das Attribut
  `currency`, und `data/capability_catalog.json` enthält keine
  `pricing`-Blöcke mehr. Capability-Flags sowie Kontext- und Output-Limits
  bleiben unverändert.

- **[CHG] Die Provider Azure und Vertex AI entfallen.** `get_provider("azure")`
  und `get_provider("vertex")` werfen jetzt `ValueError: Unknown provider`.
  Entfernt sind damit auch `AzureProvider`, `VertexProvider`, die Extras
  `[azure]` und `[vertex]`, die Abhängigkeit `google-genai`, die Behandlung von
  `AZURE_API_KEY` / `AZURE_ENDPOINT` / `VERTEX_PROJECT` in CLI und
  Test-Harness sowie die Blöcke `[providers.azure]` / `[providers.vertex]` in der
  Konfigurationsvorlage.

  Beide werden bei Equitania im Alltag nicht eingesetzt, und beide waren die
  einzigen Provider mit einem **statischen** Modellkatalog (37 bzw. 8 handgepflegte
  Einträge), der zwischen Releases veraltete — während jeder andere Provider
  `/v1/models` live abfragt. Google- und Microsoft-Modelle bleiben über `langdock`
  und `openrouter` erreichbar, die sie live auflösen; der Capability-Katalog behält
  seine Gemini- und GPT-Einträge und verliert lediglich die Provider-Tags
  `azure`/`vertex` und die Aliase `azure/…` / `vertex/…`. Braucht später ein Kunde
  eine direkte Azure- oder Vertex-Anbindung, lassen sich die Provider gegen die
  heutigen APIs neu bauen — Azure hat inzwischen einen Live-Endpunkt
  `GET /openai/v1/models`, den es in brauchbarer Form noch nicht gab, als der
  statische Katalog entstand.

  Nicht betroffen: der **Gemini-Live-Realtime-Provider** (`gemini_live`, samt
  seiner Endpunkt-Variante `mode="vertex"`). Er spricht direkt WebSocket und hat
  `google-genai` nie benutzt.

- **[CHG] `qdrant-client` ist keine Core-Abhängigkeit mehr, sondern das neue Extra
  `[rag]`.** Es zog grpcio (~37 MB) und protobuf in jede Installation — auch in
  solche, die nur einen Chat-Provider bauen. Auf Modulebene importiert es niemand:
  Der Retriever bekommt einen fertigen Client übergeben und importiert
  `qdrant_client.models` erst in den beiden Methoden, die ihn brauchen. Die
  Verschiebung kostet also nichts außer einem Install-Flag. `HybridRetriever` wirft
  jetzt einen präzisen `ImportError`, der
  `pip install 'eq-chatbot-core[rag]'` nennt. Wer das bisherige Verhalten will,
  installiert `[rag]` mit.

- **[CHG] `NovaSonicStub` entfernt.** Der Realtime-Provider `nova_sonic` war ein
  Platzhalter, dessen sämtliche Methoden `NotImplementedError: "available in
  v1.9.0"` warfen — eine längst vergangene Version. `REALTIME_PROVIDERS` ist jetzt
  `["openai", "gemini_live", "elevenlabs", "mock"]`.

- **[CHG] `LangDockExportManager` entfernt** (mit `EXPORT_REPORTS` und
  `_map_status_error`). Verwaist seit v1.18.1 das `langdock-export`-CLI entfernt
  wurde; nur noch die eigenen Unit-Tests referenzierten die Klasse.
  `LangDockAgentManager` und `LangDockKnowledgeManager` bleiben unverändert — beide
  werden weiterhin benutzt.

- **[CHG] `data/capability_overrides.json` wird nicht mehr im Wheel ausgeliefert.**
  Die Datei ist Generator-Eingabe für das Katalog-Sync-Tool, und kein
  Bibliothekscode liest sie. Im Repository bleibt sie neben dem Katalog liegen.

### ✨ Neu

- **[ADD] Privatemode.ai als Provider** (`get_provider("privatemode")`) —
  Ende-zu-Ende-verschlüsselte GenAI auf Basis von Confidential Computing
  (Edgeless Systems, Infrastruktur Scaleway/EU). Prompts werden clientseitig
  verschlüsselt und erst innerhalb einer hardware-isolierten Confidential
  Computing Environment entschlüsselt; weder der Dienst noch der
  Infrastrukturbetreiber können sie lesen.

  Privatemode hat keine öffentliche API. Verschlüsselung und Remote Attestation
  übernimmt ein `privatemode-proxy`-Container, den der Betreiber lokal
  betreibt; dieser Provider spricht Klartext-OpenAI-Chat-Completions dagegen
  (default `http://localhost:8080/v1`) und setzt deshalb
  `ALLOW_PRIVATE_RANGES = True` — der Endpunkt ist konstruktionsbedingt
  Loopback. Cloud-Metadata- und Link-Local-Ziele bleiben weiterhin gesperrt.

  Da die Ende-zu-Ende-Garantie nur so weit trägt wie der Weg zum Proxy und eine
  falsche `base_url` *stillschweigend* scheitern würde, klassifiziert der
  Provider den Endpunkt schon beim Konstruieren: HTTPS (beliebig) und Loopback
  passieren; Klartext-HTTP auf eine private oder cluster-interne Adresse ist
  erlaubt und wird als INFO protokolliert (das dokumentierte Helm-Deployment des
  Herstellers); Klartext-HTTP auf eine öffentliche Adresse wirft `ValueError`
  unter Nennung der aufgelösten Adresse und der legitimen Auswege —
  übersteuerbar mit `allow_insecure_transport=True`.

  `api_key` ist optional (normalerweise hält der Proxy ihn). `cache_salt` und
  `chat_template_kwargs` werden als normale Keyword-Argumente entgegengenommen
  und in `extra_body` geroutet. Ein statischer Modellkatalog ist bewusst nicht
  enthalten — der Hersteller kündigt konkrete Modell-IDs über die Zeit ab, also
  fragt `list_models()` den Proxy und der Default ist der Alias `kimi-latest`.
  Registriert in Factory, CLI (`PRIVATEMODE_API_KEY`) und
  `config.toml.example`. 29 Unit-Tests plus eine Live-Suite, die ohne laufenden
  Proxy sauber übersprungen wird.

### 🧪 Tests

- **1781 Unit-Tests grün, 5 xfailed** (vorher 1935). Entfernt: `test_cost_service.py`,
  `test_pricing_catalog.py`, `test_pricing_shim.py`, `test_azure.py`, `test_vertex.py`,
  `test_realtime_nova.py`, `test_azure_live.py`, `test_vertex_live.py` sowie die
  Preis-Assertions in `test_openrouter.py`, `test_mammouth.py`,
  `test_capability_catalog.py`, `test_security_hardening.py` und die
  Export-Manager-Tests in `test_langdock_backends.py`. Neu:
  `tests/unit/test_privatemode.py` (29) und `tests/integration/test_privatemode_live.py`.
- Wheel: 195 KB → **183 KB**. Kern-Installation ohne Extras: **113 MB → 48 MB**
  site-packages (gemessen in einer frischen venv), weil grpcio und protobuf mit
  `qdrant-client` ins `[rag]`-Extra gewandert sind.

## Version 2.1.0 (18.08.2026)

### ⚠️ Breaking

- **[CHG] Minimum Python is now 3.12** (was 3.10), aligning the library with the
  interpreter used for Odoo 16 deployments. Python 3.10 reaches end of life on
  31.10.2026; 3.11 is dropped in the same step so there is exactly one supported
  baseline instead of four. Installs on 3.10/3.11 now fail at resolution time
  rather than silently running an untested combination. The CI matrix is 3.12
  and 3.13. The `tomli` backport dependency is gone (`tomllib` is stdlib), and
  `puremagic` moves to the 2.x line.

### 🔒 Security

- **[FIX] DNS rebinding was possible against every LLM provider.**
  Each provider called `validate_url()` once in its constructor and then never
  pinned the addresses it resolved; the actual requests went out through SDK or
  httpx clients that re-resolved the hostname without any check. An attacker who
  controls `base_url` — which the server sidecar accepts in the body of
  `POST /chat` — could supply a hostname with a near-zero TTL that resolved to a
  harmless public address during validation and to `169.254.169.254` (cloud
  metadata) or another internal service by the time the socket was opened. The
  request, including the victim's `Authorization` header, would then go to the
  internal target. Classic TOCTOU SSRF.

  The MCP client already defended against exactly this (`_build_pinned_transport`,
  comment: "Mitigates DNS rebinding attacks") — the protection simply had never
  been applied to the providers. It is now extracted to
  `utils/url_validation.build_pinned_transport_for_url()` and used by all seven
  client-constructing providers: `openai`, `anthropic`, `openai_compatible`
  (and with it `azure`, `ionos`, `litellm`, `melious`), `langdock`, `local`,
  `mammouth`, `openrouter`. `vertex` needs none — it ignores `base_url` and talks
  to fixed Google endpoints.

  The provider transport **revalidates** instead of pinning strictly: when the
  address set diverges from the original resolution, the new addresses are run
  through the same SSRF policy and rejected only if they are private, reserved,
  or metadata targets. Strict set-pinning — correct for the MCP client's
  short-lived, self-hosted endpoints — would have turned the routine IP rotation
  of CDN-fronted provider endpoints into hard connection failures in long-running
  processes such as an Odoo worker.

- **[FIX] The `cryptography` ceiling excluded its own security fix.**
  `>=46.0.7,<50.0.0` ruled out release 50.0.0, the one that fixes
  PYSEC-2026-3552 (Bleichenbacher oracle in PKCS#7 decryption). Because
  `pip-audit --strict` is a hard CI gate, the pipeline could not go green.
  This library uses `cryptography` only for Fernet, so the vulnerable PKCS#7 path
  was never reachable from here — but the pin held every shared environment on a
  vulnerable range. Floor raised to 50.0.0.

- **[FIX] `h2` updated to 4.4.1** (PYSEC-2026-3628, HTTP/2 request smuggling via
  a duplicated Host header) through the refreshed lockfile. HTTP/2 is not enabled
  anywhere in this codebase, so the path was not reachable either; the CI gate
  flagged it regardless.

- **[FIX] Three request paths still bypassed the new rebinding guard.**
  Writing the LangDock tests surfaced them. The agent backend derived its URL
  from `base_url` but sent it via the module-level `httpx.post()` — so the one
  backend most likely to point at a self-hosted gateway was the one left
  unprotected; sync and streaming now both use the pinned client.
  `LangDockExportManager.download_signed_csv()` fetched a URL taken straight from
  an API response with `follow_redirects=True`, and `CapabilityCatalog.from_remote()`
  fetches a caller-supplied URL. Both now use the new `build_validating_transport()`,
  which re-applies the full SSRF policy to whatever host each hop names — pinning
  is no help there, since it only guards hosts it already knows and a redirect can
  introduce a new one.

### 🐛 Fixed

- **[FIX] LangDock's SDK clients were never pinned.** The DNS-rebinding guard
  had been applied to its raw httpx client, but the OpenAI and Anthropic SDK
  clients it builds from the same caller-supplied `base_url` went out unpinned.
  Both now route through the pinned transport.

- **[FIX] `pip-audit --strict` failed on every version bump.** The project is
  installed editable in CI, so between a version bump and its release the package
  cannot be resolved on PyPI — and `--strict` turns that into a hard failure. The
  security job would have gone red on this very release. The gate now runs
  `--skip-editable` without `--strict`. That does not weaken it: a real advisory
  still exits non-zero, which was confirmed by auditing a knowingly vulnerable
  package rather than taking the flag's documentation on trust.

- **[FIX] A typed `ProviderError` silently lost its status code.**
  Every LangDock backend ends in a blanket `except Exception` that routes through
  `_handle_error()`. A `ProviderError` raised deliberately inside the `try` —
  carrying `status_code=429` or `503` — was caught by that handler and flattened
  into a generic `ProviderError` with `status_code=None`. Callers could not tell
  rate limiting apart from an outage, so retry logic had nothing to key on. All
  ten handlers now re-raise typed errors untouched.

- **[FIX] `ToolDefinition` never actually worked with any chat provider.**
  `BaseLLMProvider` advertises `list[ToolDefinition] | list[dict] | None` for
  `chat_completion` and `stream_completion`, and the dataclass documents itself
  as "shared by chat and realtime providers" — but only the realtime providers
  ever converted it. The chat providers passed `tools` straight into their
  request payload, so a caller who took the base class at its word handed a
  dataclass to the JSON serializer. `ToolDefinition.to_chat_tool()` renders the
  nested Chat Completions shape (which differs from the flat Realtime shape),
  `normalize_tools()` applies it, and every chat provider normalizes at its
  entry point. The Anthropic (`input_schema`) and Vertex (function declaration)
  converters needed no change: they already translate from the OpenAI dict form.
  mypy's 16 `override` errors had been pointing straight at this gap.

- **[FIX] LangDock could silently reinterpret a positional argument.**
  Its `chat_completion`/`stream_completion` inserted `reasoning_effort` as a
  positional parameter ahead of `**kwargs`, so the 6th positional argument meant
  `reasoning_effort` on LangDock and something else on every other provider —
  a Liskov violation that type checking flagged and nothing else would have.
  The parameter is keyword-only now.

- **[FIX] An empty `candidates` list crashed the Gemini path.**
  `data.get("candidates", [{}])[0]` supplies its default only when the key is
  *absent*. Gemini returns `"candidates": []` when a response is blocked by its
  safety filters — a routine occurrence — which raised `IndexError` and reached
  the caller as `ProviderError("list index out of range")`. The same pattern was
  present for Codestral's `choices`. Both now index only after confirming the
  list is non-empty.

### ✨ Added

- **[ADD] `py.typed` marker (PEP 561).** The package is developed under
  `mypy --strict` but shipped without the marker, so type checkers ignored every
  annotation and downstream consumers saw `Any` throughout. All that typing work
  is now actually visible outside the repository.
- **[ADD] `build_pinned_transport_for_url()`** and the now-shared
  `build_pinned_transport()` in `utils/url_validation.py`.
- **[ADD] Tests for three previously untested areas.** `server/lifecycle.py`
  went from 22% to 93% coverage (port announcement, socket options, watchdog
  behaviour, cleanup on failure), `utils/pdf.py` from 40% to 88% (real PDF
  rendering plus the page/DPI/size limits that bound a decompression bomb), and
  `providers/langdock_provider.py` from 29% to 64% — the agent, google and
  codestral paths, the message converters, model listing, error mapping and the
  three manager classes. That LangDock suite is what surfaced the two bugs above,
  and it is the safety net the planned consolidation of this provider will be
  refactored against. Fifteen further tests cover the rebinding and validating
  transports, including the case that must *not* be blocked: legitimate rotation
  to another public address.

### 🔧 Changed

- **[CHG] Pre-commit hooks pinned to the versions the project actually uses**
  (ruff 0.16.3, mypy 1.19.1, pre-commit-hooks 6.0.0). They had drifted to
  ruff 0.1.9 and mypy 1.8.0 — fourteen minor versions behind the ruff in
  `pyproject.toml` — so the hook formatted code by different rules than CI then
  verified, and the two gates could contradict each other.
- **[CHG] mypy strict is clean: 157 errors -> 0.** The CI ratchet that held the
  count down is replaced by a hard gate — a ratchet earns its place only while
  there is debt to hold. Most of the work was mechanical (unannotated
  `**kwargs`, bare `dict`/`list`/`Queue` generics, lazy-init attributes typed
  `None`, `Any` leaking out of `response.json()`), but three clusters were real
  defects, listed under Fixed. Verified clean on Python 3.12 and 3.13.
- **[CHG] `websockets` ceiling raised to `<18.0`.** Note that `google-genai`
  caps it at `<17.0`, so an install combining `[realtime,vertex]` still resolves
  to 16.x — the wider bound only takes effect without the `[vertex]` extra.
- **[CHG] The streamed tool-call fold is shared instead of copied six times.**
  A streamed tool call arrives in fragments — id and function name first,
  argument text appended across later deltas — and every provider folded them
  back together inline. That fold is why `stream_completion` was the longest
  method in each of them. It now lives in
  `providers/stream_accumulator.ToolCallAccumulator`, normalizing both delta
  flavours (typed SDK objects from the openai/anthropic clients, parsed-JSON
  dicts from the raw-SSE providers). Net -125 lines across `openai`,
  `openai_compatible`, `mammouth`, `openrouter`, `local` and the LangDock OpenAI
  path, with the new module at 100% coverage.

  Each provider still builds its own `tool_call_delta` payload: those differ
  deliberately (some emit one normalized dict per delta, others pass the raw
  list through) and unifying them would change what consumers receive. The
  LangDock *Anthropic* path also keeps its own accumulation — it is
  content-block based, not an OpenAI-style delta stream.
- **[CHG] `utils/pricing.py` documented as a deliberate compatibility shim** and
  covered by tests, instead of remaining an unexplained module at 0% coverage.
- **[CHG] `mypy` ceiling raised to `<3.0.0`.** 2.3 was run against the whole
  codebase and reports the same zero errors as 1.19, so the bound was only
  holding back a major for no reason. The pre-commit hook moves with it, so hook
  and CI keep judging the code by the same rules.

- **[CHG] `openai` floor raised to 3.0.0; this library's networking moved to
  `httpx2`.** httpx2 is Pydantic's maintained continuation of httpx — httpx
  itself has seen little activity, and openai 3.x moved across. The MCP client,
  the LangDock/local/Mammouth/OpenRouter providers and both catalog fetchers now
  use httpx2 too.

  **`httpx` remains a declared dependency and is not redundant.** The Anthropic
  SDK requires `httpx<1` in every release up to the current 0.122 and rejects an
  httpx2 client, so `anthropic_provider` and the LangDock Anthropic backend stay
  on httpx. A clean single-library migration is therefore not possible today.
  Rather than maintain two copies of security-critical code, the transport
  builders take the client library as a parameter —
  `build_pinned_transport_for_url(url, http=httpx)` — so one implementation
  guards both. Tests assert which library each side gets, so the split cannot
  drift unnoticed.

  Verified end-to-end rather than by test mocks: a real HTTP round-trip through
  a local server against openai 3.2 with the pinned httpx2 transport, the same
  for the raw httpx2 providers, and the rebinding guard firing on both the httpx2
  stack and the httpx one.

- **[CHG] `twine` floor raised to 7.0.0.** Current hatchling emits
  Metadata-Version 2.5 and twine 6.x rejects that as invalid, so `twine check`
  failed on every freshly built artifact — which would have blocked the local
  release workflow at the last step.

## Version 2.0.2 (06.08.2026)

### 🐛 Fixed

- **[FIX] Temperature was sent to Claude models that reject it.**
  Anthropic removed the `temperature` parameter on Claude Opus 4.7 and every
  model after it; a request carrying it is answered with
  `400 invalid_request_error: "temperature is deprecated for this model"`.
  `MODEL_TEMPERATURE_CONSTRAINTS` held a single `"claude"` prefix entry
  declaring `supports_temperature: True`, which matched the whole family — so
  `clamp_temperature()` returned a value and the providers passed it on.
  Callers that set a temperature saw every request to those models fail.
  Found through `eq_ai_translate`, where the website page translation sets a
  temperature per text block: on `claude-sonnet-5` every block of a page
  failed, which is the whole page.

  Explicit entries now precede the generic prefix (longest-prefix match gives
  them priority, including dated variants such as
  `claude-opus-4-7-20260101`): `claude-fable-5`, `claude-mythos-5`,
  `claude-mythos-preview`, `claude-opus-5`, `claude-opus-4-8`,
  `claude-opus-4-7` and `claude-sonnet-5`. For those,
  `clamp_temperature()` returns `None` and the providers omit the parameter,
  which is what they already do for the OpenAI reasoning models. Claude Opus
  4.6, Sonnet 4.6 and older keep their `0.0-1.0` range — the removal starts at
  Opus 4.7.

## Version 2.0.1 (27.07.2026)

### 🐛 Fixed

- **[FIX] SSRF guard rejected every IPv4-only provider on DNS64/NAT64 networks.**
  On a network with a DNS64 resolver, hosts that publish only an A record also get
  a synthesized AAAA record inside the RFC 6052 well-known prefix `64:ff9b::/96` —
  `api.melious.ai`, for example, resolves to both `162.19.136.184` and
  `64:ff9b::a213:88b8`. That prefix lies inside `::/8`, which Python classifies as
  `is_reserved`, so `validate_url()` refused the URL with *"URL resolves to
  private/reserved IP"* even though the embedded IPv4 is publicly routable. Every
  provider without native IPv6 was affected (Melious, OpenAI, …); hosts with real
  AAAA records such as Anthropic were not.

  `validate_url()` now classifies the **embedded** IPv4 for NAT64 and IPv4-mapped
  (`::ffff:0:0/96`) addresses. The synthesized form is still returned for IP
  pinning, so DNS-rebinding protection is unchanged, and rejection messages now
  name both forms — `64:ff9b::a9fe:a9fe (embeds 169.254.169.254)`.

  **Security note:** the prefix is unwrapped, never waved through.
  `64:ff9b::a9fe:a9fe` resolves to the cloud-metadata endpoint 169.254.169.254 and
  stays blocked in strict *and* LAN mode; embedded loopback and private ranges
  likewise. 14 regression tests in `tests/unit/test_url_validation.py` pin this down.

## Version 2.0.0 (25.07.2026)

### ⚠️ Breaking

- **[CHG] Azure provider migrated off the retired `azure-ai-inference` SDK.**
  Microsoft deprecated the Azure AI Inference beta SDK and **retires it on
  26 August 2026**; the official replacement is the GA OpenAI SDK pointed at the
  resource's OpenAI `/v1` endpoint. `AzureProvider` now derives from
  `OpenAICompatibleProvider` and speaks plain OpenAI Chat Completions.

  **What callers must change:**

  | | Before | After |
  |---|---|---|
  | `base_url` | `https://<res>.services.ai.azure.com/models` | `https://<res>.openai.azure.com/openai/v1/` |
  | Install | `pip install eq-chatbot-core[azure]` | no extra needed (`openai` is core) |
  | `api_version` | honoured | obsolete — accepted but ignored, emits `DeprecationWarning` |

  The old endpoint form is **detected and rejected at construction time** with a
  message naming the replacement and linking the migration guide, rather than
  failing later with an opaque 404. The `[azure]` extra is kept as an empty no-op
  so existing install commands and deployment scripts do not break.

  **Not affected:** model coverage. The `/v1` endpoint serves Azure OpenAI models
  *and* Foundry Models from other providers (DeepSeek, Llama, Mistral, Cohere,
  ...); the full `KNOWN_MODELS` catalog is retained unchanged. Reasoning
  deployments (o-series, DeepSeek-R1, MAI-DS-R1) now correctly send
  `max_completion_tokens` instead of `max_tokens`. `AzureProvider` additionally
  gained the `model` constructor argument shared by the other providers.

  Reference: [Microsoft migration guide](https://learn.microsoft.com/en-us/azure/ai-foundry/how-to/model-inference-to-openai-migration)

### Changed

- **[CHG] `sse-starlette` ceiling raised to `<4.0.0`** (`[server]` extra, was
  `<3.0.0` while upstream is at 3.4.6). The only API used is
  `EventSourceResponse`, exercised end-to-end by the server streaming tests.
- **[CHG] `google-genai` floor/ceiling moved to `>=2.0.0,<3.0.0`** (`[vertex]`
  extra, was `<2.0.0` while upstream is at 2.14.0). Verified against the API
  surface the provider actually uses: `genai.Client(vertexai=/project=/location=)`,
  `models.generate_content(_stream)(model=, contents=, config=)`, and the
  `types.Content` / `Part.from_text` / `Part.from_function_response` /
  `FunctionDeclaration` / `Tool` / `GenerateContentConfig` constructors.
- **[CHG] mypy CI baseline lowered 167 → 155** — the Azure rewrite removed a
  further chunk of typing debt.

### Security

- **[FIX] Lock refreshed against the newly-hard `pip-audit` gate.** Turning the
  gate hard in 1.20.0 surfaced vulnerable pins that had previously only been
  logged: `python-dotenv` 1.2.1 → 1.2.2 (PYSEC-2026-2270; the declared floor is
  raised to `>=1.2.2` so the range itself excludes it), `pyasn1` 0.6.3 → 0.6.4
  (3 advisories; transitive via `google-auth`), `setuptools` 80.9.0 → 83.0.0
  (PYSEC-2026-3447), and — behind the `[local]` extra — `torch` 2.9.1 → 2.13.0
  (4 advisories incl. CVE-2025-3001) with `transformers` 4.57.6 → 5.14.1
  (5 advisories). `pip-audit` is clean for the extras CI installs.

### Fixed

- **[FIX] CI was red before this release and is now green.** Three independent
  causes, two of them long-standing:
  - `tests/unit/realtime/test_pyproject.py` imported `tomllib` at module level
    behind a `pytestmark = skipif(python < 3.11)`. Marks are evaluated *after* the
    module import, so the whole Python 3.10 job died during collection. Now falls
    back to `tomli` (already a declared dependency for `python_version < '3.11'`),
    and the test runs on every matrix entry instead of being skipped.
  - The CI jobs did not install the `[image]` extra, so
    `test_cli_image.py::test_fit_option_resizes_image` and
    `test_cli_listing_assets.py::test_fit_option_resizes_asset` failed with
    `ModuleNotFoundError: No module named 'PIL'` on all Python versions. The extra
    is now installed — the image code paths were previously never exercised in CI.
  - The mypy ratchet baseline was measured with Pillow present while CI ran
    without it, which adds errors in `utils/image.py`. Baseline corrected.
- **[FIX] mypy ratchet no longer passes on an aborted run.** A blocking
  syntax/stub error makes mypy stop early ("errors prevented further checking"),
  which yields a near-zero error count — the ratchet would then report success
  for the wrong reason. An aborted run is now an explicit failure.

### Tests

- `tests/unit/test_azure.py` rewritten against the OpenAI SDK. It no longer
  starts with `pytest.importorskip("azure.ai.inference")`, so the Azure suite now
  runs **always** instead of being silently skipped wherever the optional SDK was
  absent — this previously hid the Azure error paths from local runs entirely.
  Added coverage for the legacy-endpoint rejection, the `api_version`
  deprecation, and the reasoning-model token-parameter switch. 1747 tests pass.

## Version 1.20.0 (25.07.2026)

### Security

- **[FIX] SSRF guard closed on the remaining network entry points** — `OpenAIProvider`,
  `AnthropicProvider`, `OpenAIEmbedder` and `MeliousEmbedder` accepted a caller-supplied
  `base_url` and passed it straight into the SDK client without validation, while every
  other cloud provider already called `validate_url()`. Because the `[server]` sidecar
  forwards the client-supplied `ChatRequest.base_url` into `get_provider()`, an
  authenticated caller could steer requests at internal addresses (e.g. the
  `169.254.169.254` cloud-metadata endpoint). All four now run
  `validate_url(base_url, allow_private_ranges=False)`. Only caller-supplied URLs are
  validated — fixed built-in defaults are trusted and skip the DNS round-trip.
- **[FIX] Secret scrubbing completed across all providers** — `openai`, `anthropic`,
  `azure`, `openrouter`, `vertex` and `mammouth` built `ProviderError(message=str(error))`
  without `scrub_secrets()`, unlike the other five providers. For the HTTP-based providers
  the message is parsed out of the gateway error body, which can echo request credentials.
  All provider error paths now scrub.
- **[FIX] Server error responses scrub defensively** — `server/app.py`'s
  `_provider_error_to_http`, `_provider_error_to_json` and the streaming catch-all handler
  now apply `scrub_secrets()` themselves instead of relying on every provider to have done
  so upstream.
- **[CHG] Dependency floors raised to exclude known CVEs** — `click>=8.3.3`
  (CVE-2026-7246, command injection in `click.edit()`), `cryptography>=46.0.7`
  (CVE-2026-26007 / CVE-2026-39892 / CVE-2026-34073), and `Pillow>=12.3.0` in the
  `[image]` extra (CVE-2026-59205, ImageCmsTransform buffer overflow — affects *every*
  earlier release, so the previous `>=12.2.0` floor did not exclude it). Lock refreshed;
  `pip-audit` is clean.

### Fixed

- **[FIX] `AttributeError` during GC after a rejected `base_url`** — the SSRF check ran
  *before* the HTTP-client attribute was assigned in `LangDockProvider`, `MammouthProvider`,
  `IonosProvider`, `LiteLLMProvider` and `MeliousProvider` (in LangDock's case directly
  contradicting its own "Initialize clients BEFORE validation" comment). A rejected URL left
  the instance without `_client`/`_http_client`, so garbage collection raised inside
  `__del__`. Client attributes are now initialized first in every provider.

### Changed

- **[CHG] New `OpenAICompatibleProvider` base class** (`providers/openai_compatible.py`) —
  `IonosProvider`, `MeliousProvider` and `LiteLLMProvider` carried byte-identical copies of
  `chat_completion`, `stream_completion`, `list_models`, `_handle_error`, `close` and the
  context-manager protocol (ionos vs. melious differed only in docstrings, constants and the
  class name). That duplication is why the two fixes above had to be applied N times and were
  applied inconsistently. Subclasses now declare `PROVIDER_NAME`, `DEFAULT_BASE_URL`,
  `DEFAULT_MODEL` and `ALLOW_PRIVATE_RANGES`; LiteLLM additionally keeps its Audio API
  (`text_to_speech`, `transcribe`). **Public API is unchanged** — class names, constructor
  signatures and the module-level `DEFAULT_BASE_URL` / `DEFAULT_MODEL` constants are
  preserved. ~600 lines of duplication removed.
- **[CHG] CI gates tightened** (`.github/workflows/ci.yml`) — `pip-audit --strict` is now a
  hard gate instead of advisory (this is what let the vulnerable `click` pin sit in the lock).
  `mypy` stays advisory for pre-existing debt but is now *ratcheted*: a change that increases
  the error count fails the job. The stale comment claiming "~108 issues across 21 files" is
  replaced by a measured baseline.

### Documentation

- **[CHG] AGPL notice for `pymupdf`** (`pyproject.toml`) — the `[pdf]` and `[docs]` extras pull
  in an AGPL-3.0-or-later dependency into an otherwise MIT-licensed library. Keeping it optional
  limits the blast radius, but the obligation was previously undocumented.

### Tests

- SSRF regression tests (metadata IP, private range, non-HTTP scheme) for `OpenAIProvider`,
  `AnthropicProvider`, `MeliousEmbedder` and the provider factory; secret-scrubbing regression
  tests for all six newly-hardened providers. Four existing tests used unresolvable placeholder
  hostnames (`custom.openai.com`) and were switched to loopback URLs, matching the hermetic
  convention already used by the ionos/melious/litellm suites. 1738 unit tests pass.

## Version 1.19.0 (11.07.2026)

### Added

- **[ADD] Model capability catalog** (`services/capability_catalog.py`,
  `CapabilityCatalog`) — a curated, Equitania-hosted Single Source of Truth for
  per-model *capabilities* (vision, audio in/out, file input, tools, reasoning),
  context/output *limits* and per-1k-token *pricing*. Mirrors the
  `PricingCatalog` pattern (`from_remote(url)` / `from_snapshot()` with graceful
  offline fallback) and resolves a configured `model_id` to the canonical entry
  via per-provider `aliases`. Bundled snapshot `data/capability_catalog.json`
  (curated seed; will be regenerated by the future `eq-model-catalog` sync tool)
  plus `data/capability_overrides.json` (generator override template).
  Replaces the per-provider name-guessing heuristics as the capability source
  and unifies pricing. Tests: `tests/unit/test_capability_catalog.py`.

## Version 1.18.1 (09.07.2026)

### Removed

- **[CHG] Removed the `langdock-export` CLI command** — the `eq-chatbot langdock-export`
  backup command, the `services/langdock_export.py` module (`LangDockBackupExporter`),
  `tests/unit/test_langdock_export.py`, and `docs/langdock-export.md` have been removed.
  The feature is no longer shipped. **Unaffected:** the LangDock *chat* provider
  (`providers/langdock_provider.py`) and the knowledge-sync helpers
  `services/knowledge_service.py::KnowledgeExporter.prepare_for_langdock` /
  `export_to_langdock` remain fully supported — only the agent/knowledge *backup*
  CLI is gone. References in the README, `docs/README.md`, `docs/cli.md`,
  `usage/AGENT.md`, and the `cli.py` group docstring / `info` output have been
  cleaned up.

## Version 1.18.0 (07.07.2026)

### Added

- **[ADD] Document-to-Markdown extraction** (`services/document_extractor.py`) — converts
  uploaded office documents (PDF, DOCX, PPTX, XLSX, HTML, CSV, MD, TXT) into Markdown for
  knowledge ingestion (consumed by the Odoo `eq_knowledge_ai` module). `extract_markdown()`
  returns an `ExtractionResult` (markdown, embedded images as blobs, warnings);
  `is_document_extraction_available()` / `supported_extensions()` gate rich formats behind the
  new optional extra `eq-chatbot-core[docs]` (markitdown + pymupdf). Plain `.md`/`.txt`
  extraction is dependency-free. Hard resource limits (50 MB input, 50 images, 10 MB/image)
  bound untrusted uploads; embedded-image extraction from PDFs via PyMuPDF is best effort.

## Version 1.17.2 (04.07.2026)

### Fixed

- **[FIX] Pillow security update** (`pyproject.toml`) — the `[image]` extra now requires
  `Pillow>=12.2.0,<13.0` (was `<12.0`). The old upper bound made it impossible to install the
  patched Pillow 12.2.x line and left consumers exposed to six published CVEs in 11.x (PSD
  out-of-bounds write/memory corruption CVE-2026-25990 / CVE-2026-42311, FITS decompression bomb
  CVE-2026-40192, and further DoS issues — all fixed in 12.1.1/12.2.0). `uv.lock` refreshed
  (Pillow 12.3.0, transitive msgpack 1.2.0 → 1.2.1 for GHSA-6v7p-g79w-8964).
- **[FIX] Secret scrubbing applied consistently to log output** — the generic error path in
  `services/error_handler.py` (`_handle_generic_error`, `_try_fallback_provider`) now runs
  exception text through `scrub_secrets()` before logging, matching the already-scrubbed
  `original_error` field; the MCP SSE client (`mcp/client.py`) scrubs the caller-supplied
  SSE URL and error text in its connect/timeout log lines and the `TimeoutError` message; the
  LangDock attachment-upload error path (`langdock_provider.py`) routes log and raised
  `ProviderError` text through `_scrub()` like every other httpx handler in the file.
- **[FIX] SSRF guard extended to all caller-supplied base_urls** — `validate_url()` (blocks
  non-HTTP schemes, private/link-local/cloud-metadata targets) is now enforced in the Azure
  provider (base_url is always caller-supplied) and in LangDock, OpenRouter and Mammouth when a
  non-default `base_url` override is given, closing the gap against the already-guarded
  litellm/ionos/melious/local providers. Explicit localhost URLs remain allowed.
- **[FIX] Circular import on fresh `import eq_chatbot_core.services`** (`utils/__init__.py`) —
  the eager `PRICING`/`calculate_cost` re-export completed the cycle
  `utils → pricing → services.cost_service → providers → local_provider → utils` and broke any
  interpreter that imported `eq_chatbot_core.services` first (e.g.
  `from eq_chatbot_core.services.error_handler import ChatbotErrorHandler`). The re-export is now
  lazy via PEP 562 module `__getattr__`; the public API is unchanged.

### Tests

- New `TestLogScrubbing` (error handler caplog checks) and per-provider `Test*SSRFGuard` classes
  (metadata endpoint rejected, non-HTTP scheme rejected, localhost accepted, default URL exempt).
  Azure/OpenRouter/Mammouth/LangDock unit tests now use hermetic `localhost` base URLs so the new
  `validate_url` call needs no DNS in unit runs.

## Version 1.17.1 (23.06.2026)

### Changed

- **[CHG] `listing-assets --help` examples** (`cli.py`) — the help now opens with a concrete
  `eq-listing-assets/v1` recipe that mixes a **banner carrying rendered title text** with a
  **pure no-text icon**, making the text-and-image batch tangible, plus three realistic CLI
  invocations (`--dry-run` preview, full run, `--only banner --dest …/static/description`).
  Click `\b` no-rewrap markers keep the inline JSON and commands verbatim. No behaviour change —
  the pipeline stays text-to-image. Mirrored into `docs/cli.md` (EN + DE) and `usage/AGENT.md`.

## Version 1.17.0 (22.06.2026)

### Added

- **[ADD] User config file** (`utils/config.py`, `cli.py`) — the CLI now reads a TOML config
  from `~/.config/eq-chatbot/config.toml` (XDG-aware; override with `EQ_CHATBOT_CONFIG`). Per
  provider you can store `api_key`, `base_url` and `model`; globally a `default_provider` and chat
  `[defaults]` (temperature, max_tokens). Resolution order: flag > `<PROVIDER>_API_KEY` env >
  `LLM_API_KEY` env > config (for api_key); flag > config > built-in default (for base_url, model,
  provider, chat defaults). With `default_provider` set, `--provider` becomes optional.
- **[ADD] `eq-chatbot config` command** — `config init` writes a commented template (mode 0600,
  refuses to overwrite without `--force`), `config show` prints the path/permissions and a
  key-masked view, `config path` prints the resolved path. The template ships as a package resource
  (`data/config.toml.example`).
- Keys are stored in plain text; the loader warns when the file is group/other-readable. New
  dependency `tomli` for Python < 3.11 (stdlib `tomllib` is used on 3.11+).

## Version 1.16.0 (22.06.2026)

### Added

- **[ADD] Provider-specific API-key env vars** (`cli.py`) — the CLI now resolves the API key in the
  order `--api-key` > `<PROVIDER>_API_KEY` > `LLM_API_KEY`. Each cloud provider has its own variable
  (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `LANGDOCK_API_KEY`, `OPENROUTER_API_KEY`, `MAMMOUTH_API_KEY`,
  `AZURE_API_KEY`, `LITELLM_API_KEY`, `IONOS_API_KEY`, `MELIOUS_API_KEY`), so multiple provider keys
  can be stored on the host at once and no call needs `-k`. A key set for one provider never satisfies
  another. Applies to `chat`, `test-provider`, `list-models`, `image`, and `listing-assets`;
  `langdock-export` (own `LANGDOCK_API_KEY`) and local/Vertex providers are unchanged. New helper
  `resolve_api_key()` plus the `PROVIDER_API_KEY_ENV` mapping; the generic `LLM_API_KEY` fallback is
  preserved.

## Version 1.15.0 (21.06.2026)

Security hardening release — resolves all findings from the project security audit
(2 HIGH-priority, 4 further MEDIUM, 2 LOW), plus additive security primitives.

### Security

- **[FIX] LangDock Bearer-token leak** (`providers/langdock_provider.py`) — both `httpx.HTTPError`
  branches now run the error through `scrub_secrets()` before logging/raising, so an
  `Authorization: Bearer <token>` header echoed in an HTTP error is masked.
- **[FIX] SSRF / DNS-rebinding bypass** (`utils/url_validation.py`) — in strict mode an unresolvable
  hostname is rejected (`ValueError`) instead of silently passing with IP pinning disabled. LAN mode
  still allows it without a pin but logs a warning.
- **[FIX] MCP stdio env injection** (`mcp/client.py`) — caller-supplied environment variables are
  refused when they carry loader/startup code-injection keys (`LD_PRELOAD`, `LD_LIBRARY_PATH`,
  `DYLD_INSERT_LIBRARIES`, `PYTHONSTARTUP`, `PYTHONINSPECT`, `BASH_ENV`, …). `PYTHONPATH` remains the
  documented escape hatch for custom module paths.
- **[FIX] Image path traversal** (`utils/image.py`) — `save_png()` accepts an optional `base_dir`
  and refuses to write outside it; the `listing-assets` CLI passes `base_dir=dest_dir` so an
  untrusted asset `out` name (absolute path or `../`) cannot escape `--dest`.
- **[FIX] Knowledge-export filename hardening** (`services/knowledge_service.py`) — export filenames
  are `os.path.basename`-d before joining the temp directory.
- **[FIX] Local-provider error scrubbing** (`providers/local_provider.py`) — connection and timeout
  error messages scrub both `base_url` and the underlying exception text.

### Added

- **[ADD] Race-free rate limiting** (`security/rate_limit.py`) — `enforce_rate_limit()` plus the
  optional `AtomicRateLimitStorage` protocol. Prefers a backend that performs check-and-record
  atomically; the non-atomic fallback documents and logs the TOCTOU window.
- **[ADD] Indirect prompt-injection primitives** (`security/injection.py`) —
  `scan_external_content()` (detection) and `wrap_external_content()` (data-fencing without
  HTML-escaping) for MCP tool results and retrieved RAG passages.

### Changed

- **[CHG] Dependency bounds** — `cryptography` upper bound raised to `<50.0.0`; `azure` and `vertex`
  extras pinned with upper bounds (`azure-ai-inference<2.0.0`, `azure-core<2.0.0`,
  `google-genai<2.0.0`).

### Tests

- New unit tests covering the env denylist, base-dir confinement, atomic/non-atomic rate-limit
  paths, external-content scan/wrap, strict-vs-LAN URL resolution, and error scrubbing.

## Version 1.14.0 (21.06.2026)

### Added

- **[ADD] Text-to-image generation** in the provider layer — new `ImageResult` dataclass +
  `supports_image_generation` flag + a non-abstract `generate_image()` on `BaseLLMProvider`
  (`providers/base.py`). Implemented for **OpenAI** (`gpt-image-1` via the `/images` endpoint,
  base64 decode) and **OpenRouter** (image models such as `google/gemini-2.5-flash-image` via
  `chat/completions` with `modalities`, data-URL parsing). Providers without support raise a clear
  `ProviderError`.
- **[ADD] `eq-chatbot image`** CLI command — generate a single PNG from a text prompt
  (`-p openai|openrouter`, `--prompt`/`--prompt-file`, `--model`, `--size`, `--fit WxH:mode`, `-o`).
- **[ADD] `eq-chatbot listing-assets`** CLI command — batch-generate images from a recipe JSON
  (schema `eq-listing-assets/v1`): per-asset prompt/size/fit, writes each PNG to `--dest`; supports
  `--only`, `--dry-run` and provider/model overrides. Built for App-Store listing assets
  (icon/banner/eyecatchers).
- **[ADD] `utils/image.py`** — `save_png()`, `fit_to()` (cover/contain/stretch crop+resize) and
  `parse_size()`, backed by **Pillow** (new optional extra `[image]`, `Pillow>=10.0,<12.0`).
- Unit tests for the image stack (`test_cli_image.py`, `test_cli_listing_assets.py`,
  `test_openai_image.py`, `test_openrouter_image.py`, `test_utils_image.py` — 76 tests).

## Version 1.13.0 (21.06.2026)

### Added

- **[ADD] `MeliousEmbedder`** (`rag/embedder.py`) — RAG embedding adapter for the Melious.ai
  sovereign EU gateway (OpenAI-compatible). Mirrors `LangDockEmbedder` but, because Melious'
  embedding model ids/dimensions are advertised dynamically via `/v1/models` (no fixed catalog),
  it skips the static `MODELS` validation and takes the vector `dimensions` explicitly
  (default 1536, overridable to match the chosen model). `base_url` defaults to
  `https://api.melious.ai/v1`. Enables Melious as an embedding provider for the `eq_chatbot_rag`
  Odoo add-on alongside OpenAI and LangDock.

## Version 1.12.0 (21.06.2026)

### Added

- **[ADD] Melious.ai provider** — sovereign, EU-hosted, OpenAI-compatible inference gateway
  (GDPR-compliant, green hosting, 60+ open-weight models). Fixed public endpoint
  `https://api.melious.ai/v1`; `base_url` is optional. Default model `minimax-428b-m3`.
  - `get_provider("melious", api_key="sk-mel-...")` — chat completion, streaming, tool calls,
    and dynamic model listing via the OpenAI-compatible Chat Completions / Models API.
  - Built on the existing `openai` SDK (no new dependency); SSRF-guarded `base_url`, shared
    temperature clamping, secret-scrubbed error mapping — mirrors the IONOS provider.
  - Pricing for the default model added to `cost_service.py`; remaining per-model rates are
    filled once the live `/v1/models` ids are confirmed.
  - 28 unit tests + factory test + live integration suite (`test_melious_live.py`).

## Version 1.11.2 (17.06.2026)

### Changed

- **[CHG] Docs:** clarified the document-content limitation in `docs/langdock-export.md` (EN+DE) and
  `usage/AGENT.md` after live export of a real agent. An agent's knowledge lives either in a
  **Knowledge Folder** (metadata + semantic search only — no raw download) or as **attachments**
  (no download endpoint at all — HTTP 404, only the IDs are captured in the agent `.json`). An agent
  can show `knowledgeFolderIds: []` while its documents live as attachments. `langdock-export` backs
  up the agent definition + system prompt + attachment IDs, never the document bytes.

## Version 1.11.1 (17.06.2026)

### Changed

- **[CHG] `langdock-export` UX after live testing against the real LangDock API:**
  - When agent retrieval fails with access errors, the CLI now collapses the per-agent error flood
    (shows the first 3, then a count) and prints a clear hint that **each agent must be shared with
    the API key** in LangDock — the `AGENT_API` scope alone grants no per-agent access. (Discovery
    can list e.g. 58 workspace agents while the key can retrieve 0 until they are shared.)
  - Documented the per-agent sharing prerequisite in `docs/langdock-export.md` (EN+DE) and
    `usage/AGENT.md`.

### Verified

- End-to-end live validation: a shared agent is correctly exported — `.md` carries the real system
  prompt (verified, 4 KB instruction) and `.json` the full raw definition; empty `knowledgeFolderIds`
  are omitted defensively.

## Version 1.11.0 (17.06.2026)

### Added

- **[ADD] LangDock backup/export tool** — decentralised backup of LangDock agents and
  knowledge-folder metadata so they stay portable when LangDock is unavailable (and reusable in
  other AI tools, e.g. as Claude Code subagent prompts).
  - **HTTP layer** (`providers/langdock_provider.py::LangDockExportManager`): `get_agent()` via the
    non-deprecated `GET /agent/v1/get`, `export_report()` via `POST /export/{report}`,
    `download_signed_csv()`. Reuses the existing `_safe_detail()` credential scrubbing and maps
    HTTP status onto `AuthenticationError`/`RateLimitError`/`ProviderError`.
  - **Orchestration** (`services/langdock_export.py::LangDockBackupExporter`): agent discovery via
    the `/export/agents` usage CSV, UI-URL/UUID normalisation, portable Markdown rendering
    (YAML frontmatter + system prompt), per-agent `.md` + `.json` backup, knowledge-folder metadata
    backup, and a run `manifest.json`. A single failed agent never aborts the run.
  - **CLI**: new `eq-chatbot langdock-export` command (`--agent-id` / `--discover` / `--no-discover`
    / `--knowledge-folder-id` / `--format md|json|both` / `--output-dir`, `LANGDOCK_API_KEY` env).
  - **Tests**: 26 new unit tests (`tests/unit/test_langdock_export.py`) — httpx-mock + CliRunner.
- **Agent capability card** (`usage/AGENT.md`): token-efficient, machine-skimmable CLI reference for
  LLM/agent consumers, generated deterministically from the Click command tree.

### Notes

- **API limits (by design):** LangDock exposes no "list all agents" endpoint — ids come from the UI
  URL or the `/export/agents` CSV (which needs an admin key with the `USAGE_EXPORT_API` scope).
  Knowledge-folder *content* cannot be downloaded via the API — only file metadata is backed up.
- No new runtime dependency: `httpx` and `click` are already core.

## Version 1.10.0 (14.06.2026)

### Added

- **[ADD] IONOS AI Model Hub provider** (`ionos_provider.py`, `get_provider("ionos")`): connects to the
  IONOS Cloud AI Model Hub, a German/EU-hosted (Berlin / `de-txl`), OpenAI-compatible inference gateway.
  Built on the existing `openai` SDK, so **no new dependency** is added. Key properties:
  - **`base_url` has a default** (`https://openai.inference.de-txl.ionos.com/v1`) and is optional —
    unlike the `litellm` provider, the official endpoint is used unless an override is passed.
  - Stricter SSRF guard: `validate_url(allow_private_ranges=False)` — IONOS is a fixed public endpoint.
  - API token sent as `Authorization: Bearer <api_key>` (generated in the IONOS DCD Token Manager).
  - Configurable default model via the `model=` constructor arg (soft default
    `meta-llama/Llama-3.3-70B-Instruct`). Catalogue includes Llama 3.x, Mistral Small/Nemo and the
    German `openGPT-X/Teuken-7B-instruct-commercial`.
  - Full chat contract: `chat_completion`, `stream_completion`, `list_models` (no name filtering),
    tool calls, gateway-robust streaming with token usage on the authoritative final chunk.
  - Error messages scrubbed via `utils.scrub_secrets`.
- **Curated IONOS pricing** added to `services/cost_service.py` (real IONOS EUR/1M-token rates,
  converted to USD/1K). Verify against current IONOS rates before relying on exact cost figures.
- **Unit tests** (`tests/unit/test_ionos.py`, factory case in `tests/unit/test_factory.py`) + **live
  integration tests** (`tests/integration/test_ionos_live.py`, gated on `IONOS_API_KEY`).
- Report wiring fix: `litellm` was missing from the test report dictionaries in `conftest.py`
  (`_MODULE_GROUPS`, `_RESOLUTION_LABELS`, etc.) — both `litellm` and `ionos` are now wired in.

### Notes

- DSGVO/GDPR: IONOS hosts in the EU (Germany), making it suitable for EU-regulated workloads.

## Version 1.9.0 (14.06.2026)

### Added

- **[ADD] LiteLLM provider** (`litellm_provider.py`, `get_provider("litellm")`): connects to any
  OpenAI-compatible gateway — a LiteLLM proxy, vLLM, or custom endpoint. Built on the existing `openai`
  SDK, so **no new dependency** is added. Key properties:
  - **`base_url` is required, no default** — the endpoint must be passed explicitly (keeps the provider
    open/extensible; any future gateway works by supplying a different URL).
  - Configurable default model via the `model=` constructor arg (soft default `qwen3.6-35b-a3b`).
  - Full chat contract: `chat_completion`, `stream_completion`, `list_models` (no provider-specific
    name filtering, so non-`gpt-*` models like `qwen3.6-35b-a3b` are kept). Reasoning models'
    `reasoning_content` is preserved in `raw_response`, never merged into `content`.
  - **Gateway-robust streaming:** content/tool deltas are streamed as they arrive, then a single
    authoritative final chunk carries `finish_reason`, accumulated tool calls, and token usage — so
    gateways (LiteLLM/vLLM) that send `finish_reason` and `usage` in *separate* trailing frames still
    report correct token counts on the final chunk.
  - **Audio:** `text_to_speech()` (e.g. `kokoro-tts-1`) and `transcribe()` (e.g. `whisper-large-v3`)
    via the OpenAI Audio API.
  - SSRF guard on `base_url` (reuses `utils.validate_url`); error messages scrubbed via
    `utils.scrub_secrets`.
- **30 unit tests** (`tests/unit/test_litellm.py`) + **live integration tests**
  (`tests/integration/test_litellm_live.py`, gated on `LITELLM_API_KEY` / `LITELLM_BASE_URL`).
- Registry entry in `providers/__init__.py` (`CLOUD_PROVIDERS`, factory, exports); test config in
  `tests/.env.example`, `tests/conftest.py`, `tests/model_registry.py`; docs in `docs/providers.md`
  (EN + DE, incl. TTS/STT and GDPR note).

### Changed

- **Version**: `1.8.1` → `1.9.0`

## Version 1.8.1 (14.06.2026)

### Security

Hardening pass from a structured security review (no remote-exploitable critical issues found;
all changes are fail-safe / defense-in-depth).

- **[FIX] FileValidator no longer fails open**: when the optional `puremagic` dependency
  (`[security]` extra) is missing, `_validate_mime_type` previously returned the file as
  *verified* while silently skipping magic-byte inspection, allowing content/extension spoofing
  (e.g. a script uploaded as `x.pdf`). The validator now surfaces the degradation via a new
  `FileValidationResult.mime_verified` flag and a `WARNING`, and a new `FileValidator(require_magic=True)`
  fails closed when `puremagic` is unavailable.
- **[ADD] Secret scrubbing for logs and error surfaces** (`utils.scrub_secrets`): API-key prefixes
  (`sk-`, `sk-ant-`, `sk-or-`, `ld-`, `mm-`), `Bearer` tokens, and secret query parameters are masked.
  LangDock upstream error bodies are now scrubbed + length-bounded before logging or being embedded
  in raised `ProviderError` messages; `ChatbotErrorHandler.ErrorResult.original_error` is scrubbed too.
- **[FIX] `retry-after` is now clamped** to `MAX_RETRY_AFTER` (3600s) in `ChatbotErrorHandler`,
  preventing a manipulated provider response from forcing an unbounded caller-side wait (self-DoS).
- **[ADD] SSRF validation for the local provider `base_url`** (`utils.validate_url`): non-HTTP schemes
  and cloud-metadata / link-local targets (e.g. `169.254.169.254`) are rejected; private/LAN ranges
  stay allowed since local model servers legitimately live there. The MCP SSE client now shares this
  helper (strict mode, unchanged behavior).
- **[ADD] PDF resource limits** (`utils.pdf`): `MAX_PDF_BYTES` (50 MB), `MAX_PAGES_HARD` (50), and
  `MAX_DPI` (600) bound memory/CPU when rendering untrusted PDFs (decompression-bomb / huge-DPI DoS).
- **[CHG] MCP stdio command validation hardened**: both the literal and PATH-resolved command basenames
  are checked against the allowlist; the PATH trust model is now documented.
- **[CHG] API key encapsulation**: `BaseLLMProvider.api_key` is now a read-only property backed by a
  non-public attribute. Negative token counts in `calculate_cost` raise `ValueError`.
- **[ADD] Supply-chain gate**: `pip-audit` added to CI and dev dependencies; vulnerable transitive
  dependencies (cryptography, urllib3, starlette, requests, idna, protobuf, pygments, pytest) bumped
  to patched versions in `uv.lock`; upper version bounds added to dev tooling.
- Documented caller security responsibilities (injection / rate-limit primitives are not auto-enforced)
  in the README and `security` package docstring.

## Version 1.7.6 (04.06.2026)

### Fixed

- **[FIX] Local provider silently swallowed server-side error bodies**: LM Studio / Ollama
  return **HTTP 200** with an `error` object in the body (chat) or an `event: error` /
  `data: {"error": {...}}` SSE frame (stream) when a request fails — most commonly when the
  prompt exceeds the model's context length. The parser found no `choices`, produced empty
  content and the user saw a **blank chat reply** with no explanation. `chat_completion` and
  `stream_completion` now detect the `error` field and raise `ContextLengthError` (for
  context/token errors) or `ProviderError` with the server message. Added regression tests
  (`test_chat_completion_surfaces_error_body`, `test_stream_completion_surfaces_error_event`).

## Version 1.7.5 (03.06.2026)

### Fixed

- **[FIX] Spurious "Failed to parse SSE chunk" warnings for SSE comment lines**: the
  OpenRouter and Mammouth streaming parsers tried to JSON-parse SSE comment / keep-alive
  lines (which start with `:`, e.g. OpenRouter's `: OPENROUTER PROCESSING` emitted while the
  upstream model warms up), logging a `WARNING` for every ping. Such lines are now skipped
  per the SSE spec. The `local` and `langdock` providers already ignored non-`data:` lines
  and were unaffected. Added a regression test (`test_stream_skips_sse_comment_lines`).

## Version 1.7.4 (02.06.2026)

### Fixed

- **[FIX] OpenRouter `list_models()` crash on null model fields**: `list_models()`
  aborted the entire model listing with `AttributeError: 'NoneType' object has no
  attribute 'get'` whenever OpenRouter returned a model whose `default_parameters`
  field was an explicit JSON `null` (e.g. `openrouter/owl-alpha`). The `dict.get(key,
  default)` fallback only applies when the key is *absent*, not when it is present with
  a `null` value, so `default_params` became `None` and downstream `.get()` calls
  failed. Consumers (e.g. the chatbot application) therefore received an empty model
  list. All container fields (`default_parameters`, `supported_parameters`,
  `input_modalities`, `output_modalities`, `top_provider`) are now coerced with `or`
  to tolerate explicit `null` values. Verified live against all 342 current OpenRouter
  models.

## Version 1.7.3 (02.06.2026)

### Fixed

- **[FIX] Local provider (Ollama/LM Studio) streaming tool calls**: `stream_completion`
  only emitted raw `tool_call_delta` fragments and never populated `chunk.tool_calls`.
  Consumers that read the assembled `tool_calls` (e.g. the Odoo IHA tool loop) therefore
  never saw any tool call, so function calling was effectively dead for local models in
  streaming mode. The provider now accumulates the chunked tool-call deltas by index and
  exposes the complete `tool_calls` list on the final chunk, mirroring the OpenAI provider.

## Version 1.7.0 (07.05.2026)

HTTP/SSE-Server-Mode für cross-language-Integrationen — eq_chatbot_core kann jetzt als lokaler Sidecar gestartet werden, den z.B. Desktop-Apps (Avalonia, Electron) per HTTP ansprechen.

### Added

- **`eq-chatbot serve`-Subcommand** (`src/eq_chatbot_core/cli.py`): startet einen lokalen FastAPI/Uvicorn-Server, der die Provider-Abstraktion über HTTP exponiert. Bind-Default `127.0.0.1:0` (ephemeral Port → in stdout als `LISTENING ON host=H port=P` für Parent-Process). Bearer-Token-Auth via `--auth-token-fd <fd>` (Token aus Datei-Deskriptor lesen, nicht in `argv`/`ps`-Output) oder `--auth-token <token>` (insecure-Fallback) oder `EQ_CHATBOT_AUTH_TOKEN`-Env. Optionaler `--parent-pid <pid>` aktiviert einen Watchdog der den Sidecar killt sobald der Parent-Prozess verschwindet (verhindert Zombie-Sidecars bei Parent-Crash).
- **Server-Modul `eq_chatbot_core/server/`** mit Submodulen:
  - `app.py` — FastAPI-App-Factory mit Endpoints `GET /health` (auth-frei), `GET /providers` (Provider-Catalog), `POST /models` (per-Provider Model-Listing), `POST /chat` (Single-Shot LLMResponse als JSON), `POST /chat/stream` (SSE-Stream). Provider-Errors werden auf passende HTTP-Codes gemappt (`AuthenticationError` → 401, `RateLimitError` → 429 mit `retry_after`, `ContextLengthError` → 413, `OverloadedError` → 503).
  - `auth.py` — `BearerTokenMiddleware` mit `hmac.compare_digest`-Vergleich (constant-time, gegen Timing-Attacks). `/health`, `/docs`, `/openapi.json`, `/redoc` sind auth-frei.
  - `streaming.py` — `StreamChunk` → SSE-Events: `event: chunk` per Token, `tool_call_delta` für Streaming-Tool-Calls, `usage` mit Token-Counts, `tool_calls` mit akkumulierten Tool-Calls, `done` als finaler Marker, `error` bei Provider-Fehlern mid-stream.
  - `lifecycle.py` — Pre-bound Socket für ephemeral-Port-Discovery (uvicorn bekommt den fertigen Socket via `Server.serve(sockets=[...])`), Parent-PID-Watchdog (poll alle 5s `os.kill(parent_pid, 0)`, sendet SIGTERM an sich selbst bei Parent-Exit).
  - `models.py` — Pydantic-Schemas für alle Endpoints (`ChatRequest`, `ChatResponse`, `ListModelsRequest`, `ProviderInfo`, `HealthResponse`).
- **38 neue Unit-Tests** in `tests/unit/server/`: `test_streaming.py` (8 Tests für SSE-Translation), `test_auth.py` (7 Tests für Bearer-Middleware), `test_app.py` (15 Tests für Endpoints, mocked provider), `test_cli_serve.py` (8 Tests für CLI-Auth-Resolution + Subcommand-Wiring). Sse-Starlette-Eventloop-Bind-Workaround (`AppStatus.should_exit_event` zwischen Tests reset) als autouse-Fixture.
- **Optional-Extra `[server]`** (`pyproject.toml`): `fastapi>=0.115`, `uvicorn>=0.32`, `sse-starlette>=2.1` — werden nur installiert wenn explizit angefordert (`pip install eq-chatbot-core[server]`). Pure CLI/RAG/MCP-Imports laufen weiterhin ohne diese Pakete.

### Changed

- **Version**: `1.6.0` → `1.7.0`

### Use case

Designed für Apps die Python nicht direkt einbetten können (Avalonia/.NET, Electron, native iOS/Android). Parent generiert ein Random-Token, pipet es über stdin in den Sidecar, scrappt den gebundenen Port aus stdout, und kommuniziert ab da via HTTP+SSE auf 127.0.0.1. Nächster Schritt (separate Phase): PyInstaller-Frozen-Binary für Plattform-Distribution.

## Version 1.6.0 (06.05.2026)

### Added
- **CI/CD pipeline** (`.github/workflows/ci.yml`) — GitHub Actions workflow with three stages: lint
  (ruff check, ruff format check, mypy), test matrix across Python 3.10–3.13 with coverage, and
  build verification (`python -m build` + `twine check`). Uses `astral-sh/setup-uv@v3` for fast,
  cache-aware UV-based dependency installation. Triggered on push and PR to `main`.
- **7 new unit tests** in `tests/unit/test_mcp.py` covering the security hardening below:
  `test_pythonpath_not_forwarded_to_subprocess`, `test_pythonpath_via_explicit_env_still_works`,
  `test_validate_url_returns_resolved_ips`, `test_validate_url_returns_empty_set_for_unresolvable`,
  `test_pinned_transport_rejects_rebinding`, `test_pinned_transport_passes_when_resolution_matches`,
  `test_pinned_transport_skips_check_for_unpinned_hosts`,
  `test_mcpclient_pins_base_url_on_init`, `test_mcpclient_pins_endpoint_from_sse_event`.

### Changed
- **Dependency floors raised** (`pyproject.toml`): `openai>=2.0` (v2 GA with Responses API),
  `anthropic>=0.90,<2.0` (1.0 GA imminent — defuses the `<1.0.0` time bomb that would have
  broken installs), `pydantic>=2.11`, `cryptography>=44.0,<49.0` (added upper bound),
  `azure-ai-inference>=1.0.0b9`, `pymupdf>=1.26.0,<2.0.0`, `puremagic>=2.0,<3.0`,
  `sentence-transformers>=3.0.0,<6.0.0` (was `>=2.2.0`, three majors behind).

### Fixed
- **Security: DNS rebinding protection in MCP SSE client** (`mcp/client.py`) — `_validate_url()`
  now returns the resolved IP set and the new `_build_pinned_transport()` produces an
  `httpx.HTTPTransport` subclass that re-resolves the hostname on every request and raises
  `httpx.ConnectError("DNS rebinding detected")` if the resolution diverges from the pinned set.
  Both the SSE listener client and the request client share the same `_pinned_ips` map; endpoint
  redirects sent by the server are also pinned. Mitigates the TOCTOU between `__init__`'s
  validation and httpx's actual connect (a small TOCTOU window remains — for complete protection
  deploy network-level egress filtering).
- **Security: PYTHONPATH removed from `_ENV_WHITELIST`** (`mcp/client.py`) — `StdioMCPClient.start()`
  no longer forwards `PYTHONPATH` from `os.environ` to MCP server subprocesses. `PYTHONPATH`
  inheritance allowed arbitrary module injection that could override stdlib imports inside the
  subprocess, defeating the existing command whitelist. Callers needing a custom Python path
  must now pass it via the explicit `env=` argument.
- **Type hints**: `_validate_url()` and `_build_pinned_transport()` use precise `frozenset[str]`
  types; explicit `str()` cast on `socket.getaddrinfo` sockaddr tuples to satisfy strict mypy.

## Version 1.5.1 (27.04.2026)

### Fixed
- **Security: SSRF protection in MCP SSE endpoint handler** (`mcp/client.py`) — server-supplied
  endpoint URLs are now validated against `_validate_url()`, preventing a hostile MCP server
  from redirecting POST traffic to private/reserved IPs after SSE connection setup. Malformed
  schemes (e.g. `file:///…`) and non-`/`-relative paths are rejected outright.
- **Security: Subprocess env whitelist for stdio MCP** (`mcp/client.py`) — `StdioMCPClient.start()`
  no longer forwards the full caller `os.environ` to MCP server subprocesses. A minimal
  whitelist (`PATH`, `HOME`, `LANG`, `LC_ALL`, `TZ`, `TMPDIR`, `USER`, `LOGNAME`, `SHELL`,
  `PYTHONPATH`, `SystemRoot`/`SYSTEMROOT`) plus the explicitly supplied `self.env` is used
  instead, preventing accidental leakage of API keys to child processes.
- **Security: Injection detection runs before HTML escape** (`security/injection.py`) —
  `sanitize_input()` previously escaped HTML before pattern matching, which silently bypassed
  angle-bracket and paren-based patterns. Detection now runs on the raw text.
- **Security: Disable redirect following on direct httpx calls** — added `follow_redirects=False`
  to standalone `httpx.get/post` calls in `mammouth_provider.py:326` and
  `langdock_provider.py:455, 950, 1698` to prevent SSRF via DNS-based redirect manipulation.
- **Test setup: Skip Azure tests cleanly when SDK missing** — `tests/unit/test_azure.py` now uses
  `pytest.importorskip("azure.ai.inference")`, turning 38 cascading `ImportError` failures into
  a single sane skip when the optional `[azure]` extra is not installed. `test_factory.py::test_get_azure_provider`
  patches `_azure_available` analogous to the existing Vertex test pattern.
- **Test: Version assertion no longer hardcoded** (`tests/unit/test_mcp.py`) — switched from
  literal `"1.3.0"` comparison to a PEP-440 regex check so the test does not regress on every
  release bump.

### Added
- 4 regression tests covering the security fixes above:
  `test_handle_endpoint_event_rejects_private_ip`,
  `test_handle_endpoint_event_rejects_non_http_scheme`,
  `test_start_does_not_leak_secrets_to_subprocess`,
  `test_angle_bracket_injection_detected_before_escape`.

## Version 1.5.0 (30.03.2026)

### Added
- New `chat` CLI command for programmatic single-turn LLM interaction with JSON I/O
  - Reads `{"messages": [...]}` from stdin, writes `{"content": "...", "model": "...", "input_tokens": N, "output_tokens": N}` to stdout
  - Supports all providers via `--provider`, `--model`, `--temperature`, `--max-tokens` flags
  - Designed for integration with external tools (e.g., sysReporter Rust CLI)
  - Error responses as JSON on stderr with non-zero exit code
  - Input validation: message schema (role, content), stdin size limit (1 MB)
  - 16 unit tests covering all error paths and success scenarios

## Version 1.4.0 (23.03.2026)

### Changed
- LangDock Agent API migration: `/assistant/v1/` → `/agent/v1/` endpoints
- LangDock payload field: `assistantId` → `agentId`
- LangDock chat/completions: Vercel AI SDK UIMessage format (parts[], metadata.attachments)
- LangDock response parsing: `result[]` → `messages[]` format
- LangDock Knowledge search: `/knowledge/{folder_id}/search` → `/knowledge/search` (API-key scoped)
- LangDock AgentManager CRUD: camelCase field names (`agentId`, `knowledgeFolderIds`, `instruction`)
- New `_convert_to_agent_messages()` method extracts duplicated message conversion logic
- Simplified streaming code (removed legacy SSE fallback)

## Version 1.3.0 (17.03.2026)

### Added
- Google Vertex AI provider with Gemini 2.0/2.5 model support via `google-genai` SDK
- Vertex AI uses Application Default Credentials (ADC) — no API key needed
- EU region support (europe-west1, europe-west3, europe-west4) for GDPR compliance
- 44 unit tests + 5 integration tests for Vertex provider
- `[vertex]` optional dependency group in pyproject.toml
- Gemini 2.0-flash and 2.0-flash-lite pricing in cost_service

### Changed
- CLI: Added `vertex` to cloud providers with API-key bypass (uses ADC)
- Factory: `get_provider("vertex", project="...", location="...")` registration
- README.md: Bilingual documentation with Vertex AI usage examples
- Test infrastructure: Vertex module group in conftest.py report generation

### Fixed
- LangDock Knowledge Manager endpoint corrections (from v1.2.1)

## Version 1.2.1 (14.03.2026)

### Fixed
- LangDock Knowledge Manager endpoint corrections

## Version 1.2.0 (13.03.2026)

### Changed
- Azure model catalog expansion + temperature constraint fixes
- LangDock export: switch from JSON to Markdown format
