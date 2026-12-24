# Lesesaal

Eine lokale Pipeline, die Podcasts, YouTube-Videos, TikTok-Videos, Fediverse-Konten, Terminkalender und Zeitungsausgaben als PDF abfragt, Audio transkribiert, alles mit einem lokalen Sprachmodell auswertet und das Ergebnis als kleinen, durchsuchbaren Online-Zettelkasten veröffentlicht. Zu jeder neuen Notiz geht ein Hinweis als Thread auf Mastodon. Am Ende jedes Laufs kommt ein Bericht als Direktnachricht.

Alles läuft auf einem eigenen Rechner. Kein Text und kein Audio geht an einen externen KI-Dienst.

Der Code ist mit Hilfe eines KI-Assistenten entstanden und wird von Hand getestet.

## Was dabei herauskommt

Aus einer Folge von mehreren Stunden wird eine Notiz mit höchstens acht Einträgen pro Liste. Ausgewählt wird nach einem Interessenprofil, das ich selbst schreibe. Jeder Eintrag hat einen Titel, eine Art (Werkzeug, Projekt, Organisation, These und so weiter), ein bis drei Sätze und eine Zeitmarke. Ein Klick auf die Zeitmarke spielt die Folge genau an dieser Stelle ab, im Player der Seite oder im Video.

Formate:

- **Tech-Radar:** Liste der Fundstücke einer Folge.
- **Gesprächsnotiz:** für Interviews, getrennt in „Thesen und Begriffe“ und „Hinweise“.
- **Finanznotiz:** wie die Gesprächsnotiz, mit Hinweisen auf Unternehmen, Institutionen und Ereignisse.
- **Lernnotiz:** Begriffe, Regeln und Methoden, dazu Gesetze, Standards und Literatur.
- **Meldungsliste:** Tagesnotiz aus öffentlichen Fediverse-Konten, je Eintrag mit Link zum Beitrag und den Links darin.
- **Termine:** eine Seite mit den ausgewählten Terminen der nächsten Wochen und ein Kalender zum Abonnieren.
- **Zeitungsnotiz:** je Ausgabe einer Finanzzeitung die Themen mit Seitenzahl, getrennt nach „Finanzwissen“ und weiteren Themen nach Ressort, dazu Fachbegriffe mit Fundstelle.

Die Seite ist statisch (Hugo), hat eine Volltextsuche im Browser (Pagefind), Seiten pro Hashtag, Quelle und Format und einen RSS-Feed für alles. Sie liegt unter einem nicht erratbaren Pfad und ist für Suchmaschinen gesperrt: lesbar für alle, die den Link haben, aber nicht auffindbar.

Jede Notiz hat ein Kästchen „gelesen“, auf ihrer Seite und in jeder Liste. Den Stand speichert das kleine Skript `seite/static/gelesen.php` auf dem Webspace in `lesehaken.json`, gemeinsam für alle Geräte und Browser; `seite/static/gelesen.js` setzt die Haken in der Seite. Die Leiste oben hat dafür „Ungelesen“ und „Gelesen“ (Neueste mit `?zeige=ungelesen` oder `?zeige=gelesen`, das geht auch auf den Seiten je Hashtag und Quelle). Gelesenes erscheint in den übrigen Listen blass. `bauen.py` lässt `lesehaken.*` beim Hochladen auf dem Webspace stehen und sichert danach eine Kopie nach `DATEN/lesehaken.json`. Der Webspace braucht dafür PHP.

## Ablauf

```
Feed, Kanal ──► holen ──► transkribieren ──► auswerten ──┐
(Podcast, YouTube,  (Audio)   (faster-whisper)   (Ollama)   │
 TikTok)                                                   ├──► bauen + hochladen ──► posten
Fediverse-Konten ──────────► szene ────────────────────────┤    (Hugo, Pagefind,      (Mastodon-
Kalender, Feeds, Pads ─────► termine ──────────────────────┘     lftp)                 Thread)
```

`tagesbetrieb.py` führt diese Schritte für alle Quellen nacheinander aus und merkt sich den Stand jeder Folge.

1. **Feeds abfragen.** Beim ersten Lauf einer Quelle kommt nur die neueste Folge dazu, danach nur Folgen, die neuer sind als die bekannten. Ältere Folgen im Rückstand der Quelle werden zur Aufarbeitung eingetragen, siehe unten. Mit `vorauswahl` bewertet das Modell vorher die Titel gegen das Interessenprofil und nimmt nur die passendsten.
2. **Laden und transkribieren**, neue Folgen zuerst. Bei Videos nur die Tonspur. Die Audiodatei wird danach gelöscht.
3. **Auswerten**, erst wenn alles transkribiert ist. Whisper und das Sprachmodell passen nicht gleichzeitig in den Grafikspeicher.
4. **Fedi:** öffentliche Beiträge ausgewählter Fediverse-Konten lesen und als Tagesnotiz „Fedi am TT.MM.JJJJ“ auswerten. Die Quellenseite zeigt alle beobachteten Konten mit Profil, Zustand des Feeds und Zahl der gelesenen Beiträge (`inhalt/quelle/szene/_index.md`, bei jedem Lauf erneuert). Intern heißen Skript, Ordner und Kennung weiter `szene`.
5. **Termine:** Kalender, Feeds und Pads lesen, Termine auswählen, Seite und Kalender schreiben.
6. **Veröffentlichen:** Seite bauen und hochladen, je neue Notiz einen Thread posten, die Notizen im Notizen-Repository committen und pushen. Scheitert der Push, steht das im Tagesbericht, und der Commit bleibt lokal bis zum nächsten Lauf.
7. **Bericht** als Datei und als Direktnachricht, mit den Terminen der nächsten 48 Stunden, den neuen Notizen nach Quelle gruppiert und einem Link zur Seite.
8. **Aufarbeitung** älterer Folgen bis `archiv_bis`, siehe unten.

Stufen je Folge: `gefunden`, `geladen`, `transkribiert`, `ausgewertet`, `veroeffentlicht`, `ohne_funde` oder `uebersprungen`. Der Stand liegt in `DATEN/stand.json`. Bricht ein Lauf ab, macht der nächste dort weiter. Was schon existiert, wird nicht noch einmal gemacht. Nach drei Fehlern bleibt eine Folge liegen und erscheint im Bericht. Aufzeichnungen von media.ccc.de kommen über `cdn.media.ccc.de`, das jede Anfrage an einen Spiegelserver weiterleitet. Ist dieser nicht erreichbar, fragt `holen.py` bis zu dreimal neu an und bekommt dabei meist einen anderen Spiegel. Folgen der Aufarbeitung sind im Stand mit `archiv` markiert, `--stand` zeigt sie mit einem A. Am Ende nennt `--stand` die Aufarbeitung insgesamt und in einer Zeile „Aufarbeitung nach Art“ getrennt nach Vorträgen mit Relevanz 5, übrigen Vorträgen, Eingang und allen anderen Quellen, je erledigt und offen. Der Dirigent liest daraus Bericht und Profil. Scheitert nur das Hochladen der Seite, zählt das nicht als Fehler der Folgen: Sie bleiben ausgewertet, und der nächste Lauf lädt nach. Hochgeladen werden nur Dateien, die sich seit dem letzten Bau geändert haben. `bauen.py` merkt sie in `DATEN/seite_ausstehend.json` vor und lädt sie gezielt hoch, ohne die Ordner auf dem Webspace aufzulisten, denn das allein dauerte bei über 3.000 Ordnern fast 20 Minuten. `--alles` lädt alle Dateien neu hoch, `--vollstaendig` gleicht den ganzen Webspace mit `lftp mirror` ab. In die Wurzel des Webspace legt `bauen.py` außer `index.html` und `robots.txt` eine `.htaccess` und eine schlichte `404.html`. Fehlende Seiten beantwortete der Webspace sonst mit 500: Apache meldet 404, der vorgeschaltete nginx fängt das ab, auch eine eigene Fehlerseite per `ErrorDocument 404`. Die `.htaccess` leitet fehlende Dateien und Ordner deshalb auf Status 410 („gibt es nicht mehr“) mit der Seite `404.html` um, den lässt nginx durch. Der Webspace bei All-inkl lässt von einer Adresse nur 10 gleichzeitige Verbindungen zu und weist weitere mit „530“ ab. Scheitert lftp, folgt ein zweiter Versuch, nach einer 530 nach 3 Minuten, sonst nach 1 Minute. Nach `[seite] hochladen_hoechstens_minuten` (Vorgabe 20) bricht das Hochladen ab und gilt als gescheitert.

**Netzfehler beim Lesen:** Ist ein Feed, ein Fediverse-Konto oder eine Terminquelle nicht lesbar, folgt nach einer Minute ein zweiter Versuch, gesammelt am Ende der jeweiligen Runde. Erst wenn auch er scheitert, steht der Fehler im Bericht. Ein kurzer Netzausfall, etwa beim Wechsel zwischen Kabel und WLAN, kostet so keine Folgen und keine Termine.

**Posten:** Ist Mastodon nicht erreichbar, wiederholt `mastodon_api.py` jede Anfrage bis zu fünfmal, mit Pausen von 10 Sekunden bis 2 Minuten. Scheitert das Posten trotzdem, zählt das nicht als Fehler der Folge: Sie bleibt ausgewertet, die übrigen Threads des Laufs warten mit, und der nächste Lauf postet nach. Ein abgebrochener Thread wird fortgesetzt, nicht neu begonnen. `DATEN/threads.json` hält dafür je Notiz die schon geposteten Beiträge. Fehlt dort ein Eintrag, findet `posten.py` den ersten Beitrag über `gepostet.json` oder am Link zur Notiz unter den letzten Beiträgen des Kontos und liest die Antworten darunter nach. Jeder Beitrag trägt einen festen Idempotency-Key, damit eine verlorene Antwort keinen doppelten Beitrag erzeugt. `tagesbetrieb.py --nur-veroeffentlichen` holt Liegengebliebenes ohne einen ganzen Lauf nach.

**Stoppsignal:** Die Datei `DATEN/stopp`. Zwischen zwei Schritten hält das Programm sofort an. Eine laufende Transkription oder Auswertung macht es fertig, wenn der geschätzte Rest in `stopp_hoechstens_minuten` passt, sonst bricht es sie ab. Fertige Notizen werden noch veröffentlicht. Steht in der Datei `aus`, fährt der Rechner danach herunter.

**Temperatur:** Erreicht eine Grafikkarte `temperatur_pause`, wird der laufende Schritt mit SIGSTOP angehalten, bis alle Karten unter `temperatur_weiter` liegen.

## Finanzpresse

`finanzpresse.py` wertet Zeitungsausgaben aus, die als PDF von Hand in einen Eingangsordner geladen werden, zuerst das Handelsblatt (Ganzausgabe über Genios und den VÖBB). Es gibt keine automatischen Downloads aus Bibliotheksangeboten. Das Programm ist für Finanzthemen gedacht: Themen werden nach dem Interessenprofil (Abschnitte Finanzen und Lernstoff) und nach den Fächern des Bilanzbuchhalter-Lehrgangs ausgewählt, Fachbegriffe vor allem aus den eigenen Mitschriften. Zeitungen mit anderen Schwerpunkten brauchen eine eigene Auswertung. Den Text liest `pdf_text.py`, das auch dafür gedacht ist.

1. **Eingang:** Dateien zum Muster einer Zeitung aus `[[finanzpresse.zeitung]]` kommen in den Ordner `ablage`, ohne diese Einstellung nach `DATEN/finanzpresse/<kennung>/`. Das Datum steht im Dateinamen. Dieselbe Datei ein zweites Mal im Eingang wird dort gelöscht.
2. **Text:** pdftotext ohne Spaltenlayout. Zeilen, die auf mindestens der Hälfte der Seiten wiederkehren (Lizenzvermerk, Copyright, Kopfzeile), fallen weg, Lizenz- und Rechtezeilen in jedem Fall. Zeilen mit Zeichensalat aus Schriften ohne Zuordnung zu Buchstaben (beim Handelsblatt vor allem Überschriften und Kästen) fallen weg. Absätze mit mindestens zwei Impressumwörtern (Bezugspreis, Abonnement, Leserservice und ähnliche) fallen weg, auf einer solchen Seite auch kurze Absätze mit einem davon. Seiten mit mehr als 30 Prozent Ziffern (Kursteil) und Seiten mit weniger als 150 Wörtern werden ausgelassen.
3. **Ressorts:** Das erste Wort einer Seite ist ihr Ressort (`ressorts`). Die Titelseite, die nur aus Anreißern besteht, und die Ressorts aus `ressorts_aus` fallen weg.
4. **Auswerten:** Abschnitte von höchstens 2.400 Wörtern. Das Modell liefert Themen (Seite, Titel, zwei Sätze, Fachgebiet aus `faecher`), in den `begriffe_ressorts` außerdem höchstens zwei Fachbegriffe je Abschnitt, ohne Erklärung, nur mit dem, was der Artikel dazu sagt, jeweils mit wörtlicher Belegstelle. Der Code sucht sie auf der angegebenen Seite. Begriffe, die dort und in ihrer Belegstelle nicht vorkommen, Alltagswörter, Begriffe unter Relevanz 4 und Sätze wie „Der Begriff wird im Kontext … verwendet“ fallen weg. Themen, die denselben Artikel meinen, fasst der Code zusammen. Jede Antwort wird sofort gespeichert, nach einem Abbruch geht es beim nächsten Abschnitt weiter.
5. **Begriffe aus den eigenen Mitschriften:** `glossar.py` sammelt, was in den Mitschriften unter `mitschriften` fett gesetzt ist, und merkt sich die Mitschrift, in der ein Begriff zuerst steht. Der Code sucht diese Begriffe in der Ausgabe als ganze Wörter. Was auf mehr als fünf Seiten vorkommt, ist dort Alltagssprache. Noch nicht eingeordnete Kandidaten ordnet das Modell einmalig als Fachbegriff oder nicht ein, das Ergebnis steht in `DATEN/finanzpresse/glossar.tsv` und darf von Hand geändert werden. Für die besten Treffer prüft das Modell, ob der Begriff an der Fundstelle fachlich gemeint ist, und schreibt einen Satz, was der Artikel dazu sagt. Aus den Mitschriften wird nichts zitiert.
6. **Erklärungen aus der Wikipedia:** Für diese Begriffe und für die vom Modell gefundenen, Fachbegriffe vor Rollen wie Finanzvorstand, sucht `wikipedia.py` bis zu drei Artikel in der deutschsprachigen Wikipedia, ohne Begriffsklärungen. Das Modell wählt den Artikel, der den Begriff in der Bedeutung des Zeitungsartikels erklärt, oder keinen. Übernommen wird wörtlich der Anfang der Zusammenfassung, mit Link (CC BY-SA). Das ist die einzige Quelle für Erklärungen: Das Modell erklärt keine Begriffe selbst. Ohne passenden Artikel kommt der Begriff nur unter „Zum Nachschlagen“ in die Notiz, bei Begriffen aus dem Lehrgang mit der Mitschrift.
7. **Notiz** „Handelsblatt vom TT.MM.JJJJ“ mit Format `zeitung`: „Finanzwissen“ (Artikel mit Bezug zu einem Fachgebiet aus `faecher`), „Themen nach Ressort“ (bis zu `themen_hoechstens`, je Ressort höchstens `themen_je_ressort`), „Begriffe“ und „Zum Nachschlagen“, dazu die Quellenseite `inhalt/quelle/<kennung>/_index.md`.
8. **Veröffentlichen:** Seite bauen und hochladen, Notiz committen und pushen, eine Direktnachricht mit kurzer Zusammenfassung und Link. Kein Thread, weil die Ausgaben über eine Bibliothekslizenz kommen. Die Ausgabe von lftp nennt jede Datei mit dem geheimen Pfad, sie geht deshalb nur nach `DATEN/finanzpresse/hochladen.log`, ins Terminal kommt die Zusammenfassung ohne den Pfad.
9. **Zettel:** bis zu `glossar_je_ausgabe` Begriffe aus den Mitschriften und bis zu `neue_je_ausgabe` weitere, jeweils mit der Erklärung aus der Wikipedia, als einzelne Beiträge über [zettel-posten](https://github.com/sozialwelten/vault-assistenz) in ein Zettelkasten-Konto, nur für Follower. Jeder Zettel trägt den Vermerk `vermerk_wikipedia`, Begriffe aus dem Lehrgang dazu `vermerk_mitschrift` und eine Zeile mit der Mitschrift („Mitschrift Finanzmanagement vom 13.10.2026“). Wird ein Zettel zu lang, wird zuerst der Satz zum Artikel an einer Wortgrenze gekürzt, solange davon 100 Zeichen bleiben, sonst das Wikipedia-Zitat. Jeder Zettel beginnt mit `zettel_kopf` und endet mit den Sammel-Hashtags der Zeitung als eigenem Absatz. Gepostete Begriffe stehen in `DATEN/finanzpresse/begriffe.json` und kommen frühestens nach `wiederholung_tage` wieder, dann mit dem neuen Artikel.

Jeder Schritt wird in `DATEN/finanzpresse/stand.json` vermerkt, ein neuer Lauf macht dort weiter. Stoppsignal, Temperaturpause und Fehlversuche wie beim Tagesbetrieb, dieselbe Sperre. Exit-Codes: 0 fertig, 1 Fehler, 3 abgebrochen durch Stopp oder `--bis`, 5 Sperre belegt.

## Aufarbeitung

Ältere Folgen arbeitet der Tagesbetrieb nach dem eigentlichen Lauf auf. Wie weit es zurückgeht, legt `rueckstand` je Quelle fest: Eine Zahl heißt so viele Folgen vor der neuesten, `"alles"` heißt der ganze Feed. Ohne Angabe gilt `rueckstand_wochen` aus `[betrieb]`, Vorgabe 4 Wochen, 0 schaltet ab. Bei YouTube enthält der Feed nur die letzten 15 Videos. Reicht das nicht, listet yt-dlp den Kanal und speichert die Liste unter `DATEN/archiv/`.

Aufgearbeitete Folgen kommen nur ins Archiv der Seite, mit ihrem echten Datum. Sie bekommen keinen Thread, die Direktnachricht nennt nur den Fortschritt („Aufarbeitung: 29 erledigt, 509 offen“). Gearbeitet wird in Blöcken von `archiv_block` Folgen, Vorgabe 4: Vorrat auffüllen, transkribieren, auswerten, Seite hochladen, Notizen committen. Das wiederholt sich, bis `archiv_bis` erreicht ist (Vorgabe 17:00), das Stoppsignal kommt, nichts mehr offen ist oder ein Block keinen Fortschritt bringt. Die Frist wird zwischen zwei Schritten geprüft. Eine Transkription oder Auswertung, die vor der Frist begonnen hat, läuft zu Ende.

Zuerst kommen die Quellen mit begrenztem Rückstand dran, neueste Folge zuerst, danach die Quellen mit `"alles"` reihum, je eine Folge. Mit `rueckstand_reihenfolge = "alt_zuerst"` arbeitet eine Quelle von ihrer ältesten Folge an auf. Bei Quellen mit `vorauswahl` bewertet das Modell auch die älteren Titel, außer bei `"alles"`.

Das Ergebnis wird unter „Aufarbeitung“ an die Berichtsdatei des Tages angehängt. Die Direktnachricht ist zu diesem Zeitpunkt schon verschickt.

**Nur Aufarbeitung:** `tagesbetrieb.py --nur-archiv --archiv-bis HH:MM` arbeitet nur ältere Folgen auf, ohne Feeds, Fedi, Termine, Threads und Direktnachricht. Die Grenze darf auch Datum und Uhrzeit sein, etwa `--archiv-bis 2026-12-14T01:30`. So übergibt der Dirigent seine Blockgrenzen, damit ein Block über Mitternacht nicht an einer Uhrzeit von heute scheitert. Der Bericht kommt in eine eigene Datei `DATEN/berichte/…_aufarbeitung.md`. So lässt sich die Aufarbeitung von außen in Zeitblöcken aufrufen, etwa von einem Zeitplan, der den Rechner über den Tag zwischen mehreren Aufgaben aufteilt. Die Sperre gegen einen doppelten Start gilt auch hier. Ist sie belegt, endet `tagesbetrieb.py` mit Exit-Code 5, wie die Finanzpresse. Der Dirigent wartet dann und versucht es erneut.

**Vorrat und Netzausfall:** Die Aufarbeitung hält `vorrat` geladene Folgen bereit, Vorgabe 30, und füllt sie vor jedem Block auf, je Block mit höchstens doppelt so vielen, wie er verarbeitet. So wächst der Vorrat an einer langsamen Leitung neben der Arbeit. Fehlt das Netz, arbeitet sie von diesem Vorrat weiter. Fertige Notizen warten dann und werden mit dem nächsten Block hochgeladen, in dem das Netz wieder da ist. Ob das Netz da ist, prüft `netz.py` an drei voneinander unabhängigen Servern. Ein Netzausfall und ein Download unter 30 kB/s, etwa in einem gedrosselten Mobilfunktarif, zählen nicht als Fehlversuch. Ist nur ein einzelner Server nicht erreichbar, zählt das je Folge höchstens einmal am Tag, und dessen übrige Folgen warten bis zum nächsten Lauf. Fehlt das Netz dem Tagesbetrieb beim Lesen der Feeds, endet er mit Exit-Code 4, und der Dirigent holt ihn nach. `tagesbetrieb.py --netzfehler-zuruecksetzen` nimmt Folgen wieder in die Reihe, die am Netz gescheitert und liegen geblieben sind. `--stand` nennt den Vorrat und die liegen gebliebenen Folgen.

Anlass: In der Nacht zum 24.12.2026 fehlte das Netz mehrere Stunden. Jeder vergebliche Download zählte als Fehlversuch, nach drei Versuchen blieben 25 Folgen liegen, und die Aufarbeitung stand still.

## Auswertung im Detail

Das lokale Modell (qwen3:32b mit 8.192 Token Kontext) bekommt das Transkript in Abschnitten von rund 1.800 Wörtern. Was sich bewährt hat:

- **Einordnen statt verbieten.** Verbote in der Anweisung befolgt das Modell nicht zuverlässig. Es liefert deshalb zu jedem Kandidaten eine Einordnung: konkreter Name, Teil einer Erzählung, Hinweis der Sendung auf sich selbst, Relevanz von 1 bis 5. Der Code sortiert danach aus und zählt die Gründe.
- **Belegstelle.** Zu jedem Kandidaten gibt das Modell ein wörtliches Stück aus dem Transkript an. Der Code sucht es. Fehlt es, oder steht in einer Minute Umkreis kein Wort des Titels, fällt der Eintrag weg. Die Zeitmarke kommt sekundengenau aus der gefundenen Stelle. Das verhindert erfundene Einträge, die nur zum Interessenprofil passen.
- **Zusammenführen mit Nachdenken.** Die relevantesten Kandidaten jeder Liste gehen in einen letzten Durchgang, der Doppeltes zusammenfasst. Der Code prüft, dass nur eingereichte Zeitmarken zurückkommen, und bringt sie vorher in eine einheitliche Form. Hat die Folge nur einen Abschnitt und nicht mehr Einträge, als die Notiz aufnimmt, entfällt der Durchgang, weil es nichts zusammenzuführen gibt. Erreicht das Nachdenken die Grenze von 4.000 Token, ohne zu antworten, folgt ein zweiter Versuch ohne Nachdenken. Erst wenn auch der scheitert, wird nach Relevanz ausgewählt.
- **Hashtags ohne Interessenprofil.** Ein eigener Durchgang sieht nur die fertigen Einträge. Danach gleicht der Code die Schreibweise an vorhandene Hashtags an, und ein kurzer Durchgang meldet echte Entsprechungen wie KI und KuenstlicheIntelligenz. Neue Hashtags bleiben erlaubt, aber nur als Schlagwort: Hashtags aus mehr als drei Wortteilen oder mit Füllwörtern wie Und, Ist oder Von verwirft der Code, etwa KriegIstProfitabelFuerKapital.
- **Schutz gegen Überlauf.** Läuft ein Abschnitt fast über den Kontext, wird er geteilt.
- **Entscheidungen speichern.** Das Modell antwortet auf dieselbe Frage nicht immer gleich. Bei Terminen bewertet es jede Reihe deshalb nur einmal, die Entscheidung bleibt gespeichert und lässt sich von Hand ändern.
- **Zählen und Daten macht der Code**, nicht das Modell.

Jede Notiz hat zuerst den Status „ungeprüft“. Nach dem Abgleich mit dem Original wird sie mit `pruefen.py` auf „geprüft“ gesetzt.

## Dateien

| Datei | Aufgabe |
|---|---|
| `holen.py` | Feed, YouTube-Kanal oder TikTok-Konto anzeigen, eine Folge laden, Angaben als `.meta.json` daneben |
| `netz.py` | Prüft, ob das Internet erreichbar ist (Exit-Code 0 oder 4), auch für den Dirigenten |
| `transkribieren.py` | Audio mit faster-whisper transkribieren, Ergebnis als JSON und Text |
| `auswerten.py` | Transkript mit dem Sprachmodell auswerten, Notiz schreiben; enthält die Formate |
| `szene.py` | Fediverse-Konten über ihre RSS-Feeds lesen, mit Ausweichsuche über WebFinger, als Tagesnotiz auswerten |
| `finanzpresse.py` | Zeitungsausgaben als PDF auswerten, Notiz, Direktnachricht und Begriffe als Zettel |
| `glossar.py` | Glossar aus eigenen Mitschriften: fett gesetzte Begriffe mit der Mitschrift, in der sie zuerst stehen, vom Modell als Fachbegriff eingeordnet (`--aufbauen`, `--zeigen`) |
| `wikipedia.py` | Fachbegriffe in der deutschsprachigen Wikipedia suchen, Zusammenfassungen zwischenspeichern |
| `pdf_text.py` | Text aus Zeitungs-PDFs Seite für Seite, ohne Lizenz- und Kopfzeilen, ohne Kurs- und Tabellenseiten |
| `termine.py` | Termine aus iCal, Feeds und Pads sammeln, auswählen, Seite und Kalender schreiben |
| `bauen.py` | Seite mit Hugo bauen, Suchindex mit Pagefind, geänderte Dateien per FTPS hochladen |
| `posten.py` | Hinweis auf eine Notiz als Thread bei Mastodon, setzt abgebrochene Threads fort |
| `mastodon_api.py` | Anfragen an Mastodon mit neuen Versuchen bei Netz- und Serverfehlern, für alle Skripte, die posten |
| `nachricht.py` | Text von der Standardeingabe als Direktnachricht an `bericht_an`, etwa für den Bericht des Dirigenten |
| `profil.py` | Profilfelder des Kontos setzen, je Zeile Name und Wert, getrennt durch `\|`, von der Standardeingabe, etwa für die Fortschrittsbalken des Dirigenten; `--probe` zeigt nur, `--entfernen NAME` nimmt ein vorhandenes Feld heraus |
| `threads_loeschen.py` | alle Threads des Kontos löschen, Direktnachrichten bleiben |
| `tagesbetrieb.py` | alle Schritte für alle Quellen, mit Stand, Stopp, Temperatur, Bericht |
| `pruefen.py` | Status einer Notiz auf „geprüft“ setzen, committen, hochladen |
| `config.toml` | Pfade, Modell, Whisper, Quellen, Tagesbetrieb, Fedi (Abschnitt `[szene]`), Termine, Finanzpresse, Adresse der Seite |
| `config.lokal.toml` | optional, nicht im Repository: persönliche Pfade, ergänzt und überschreibt `config.toml` |
| `einstellungen.py` | liest `config.toml` und `config.lokal.toml` zusammen |
| `seite/` | Hugo-Konfiguration und Vorlagen |
| `requirements.txt` | Python-Pakete |

Notizen, Interessenprofil und die persönlichen Listen liegen in einem eigenen, privaten Repository. Hugo liest die Notizen von dort (`--contentDir`).

## Voraussetzungen

- Linux mit NVIDIA-Grafikkarten. Getestet auf Ubuntu Studio 26.04 mit zwei RTX 3060 (je 12 GB) und einem Intel Core i7-2700K.
- Python 3.12 (pyenv). Das System-Python 3.14 ist für faster-whisper und CTranslate2 zu neu.
- [Ollama](https://ollama.com) mit `qwen3:32b`. Dauerhafte Einstellungen: `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_KV_CACHE_TYPE=q8_0`. So liegt das Modell vollständig auf zwei 12-GB-Karten.
- Ein Whisper-Modell im CTranslate2-Format, hier das Modell „precise“ von noScribe.
- ffmpeg, lftp, git, [yt-dlp](https://github.com/yt-dlp/yt-dlp) (am besten über pipx).
- [Hugo](https://gohugo.io) extended (getestet 0.164.0).
- [Pagefind](https://pagefind.app) (getestet 1.6.0). Auf Prozessoren ohne AVX2 stürzen die fertigen Pakete ab. Dann selbst kompilieren: `cargo install pagefind --locked --root ~/.local`.
- Webspace mit FTPS-Zugang und ein Mastodon-Konto mit einem Token für `write:statuses`, `read:statuses` und `profile`. Das Leserecht braucht nur `threads_loeschen.py`, `profil.py` braucht zusätzlich `write:accounts`.

## Einrichtung

```
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Die CUDA-Bibliotheken kommen als Python-Pakete in die `.venv` (nvidia-cublas-cu12, nvidia-cudnn-cu12, nvidia-cuda-nvrtc-cu12). `transkribieren.py` startet sich einmal neu und setzt `LD_LIBRARY_PATH` darauf. Das Audio dekodiert ffmpeg, nicht PyAV.

`.env` im Projektordner, Rechte 600, nie im Repository:

```
FTP_HOST=...
FTP_BENUTZER=...
FTP_PASSWORT=...
GEHEIMER_PFAD=...          # etwa python3 -c "import secrets; print(secrets.token_urlsafe(12))"
MASTODON_ADRESSE=https://...
MASTODON_TOKEN=...
```

Im Notizen-Repository:

- `interessenprofil.md` mit den Abschnitten `## Ausrichtung`, `## Tech`, `## Lernstoff`, `## Theorie`, `## Finanzen`, `## Netzwerk und Andocken`, `## Grenzfälle`
- der Ordner `inhalt/notizen/`
- `szene.txt`: eine Fediverse-Adresse pro Zeile, etwa `@konto@instanz.example`
- `termine.txt`: eine Terminquelle pro Zeile, `typ adresse Name | Ort`, mit den Typen `ical` (Kalenderdatei), `feed` (RSS, Datum im Titel wie „am 25. November um 19 Uhr“) und `pad` (Textexport eines Pads mit Zeilen „★ TT.MM. HH:MM - HH:MM ~ Titel“)
- `belegt.txt`, freiwillig: eigene feste Termine, etwa `Di Do 18:00-21:30 Kurs ab 2026-09-01 bis 2027-06-30`. Termine, die darin aufgehen, kommen nicht in den Kalender und nicht in die Direktnachricht, sondern auf der Seite in einen eigenen Abschnitt.

Zeilen mit `#` sind in allen drei Listen Kommentare.

## Konfiguration

Alle Skripte lesen die Einstellungen über `einstellungen.py`: erst `config.toml`, darüber die optionale `config.lokal.toml` neben ihr. Dort stehen Einstellungen, die nicht ins Repository gehören, etwa Pfade zu persönlichen Ordnern. Die Datei steht in der `.gitignore`. Ihre Abschnitte ergänzen die der `config.toml`, gleiche Schlüssel überschreiben sie, auch in Unterabschnitten. Ein Beispiel:

```toml
[finanzpresse]
ablage = "/home/NAME/Cloud/Presse"
mitschriften = "/home/NAME/Cloud/Vault/Mitschriften"
```

Eine Podcast-Quelle in `config.toml`:

```toml
[[quelle]]
kennung = "netzpolitik-offon"          # wird zur Adresse der Quellenseite
name = "netzpolitik.org Off/On"        # wird angezeigt
typ = "podcast"
feed = "https://netzpolitik.org/feed/podcast/off-on/"
sprache = "de"                          # ohne Angabe erkennt Whisper die Sprache selbst
zweck = "tech"
rueckstand = 1                          # optional: Zahl oder "alles", sonst rueckstand_wochen aus [betrieb]
formate = [{muster = "On The Record", format = "gespraech"}, {muster = "Off The Record", format = "tech"}]
hinweise = "..."                        # optional, geht in die Anweisung an das Modell
```

Ein YouTube-Kanal und ein TikTok-Konto:

```toml
[[quelle]]
kennung = "beispielkanal"
name = "Beispielkanal"
typ = "youtube"
kanal_id = "UC..."
sprache = "en"
zweck = "finanzen"
format = "finanzen"
sprunglink = "&t={sekunden}s"           # Zeitmarke als Link ins Video
hoechstens_pro_lauf = 1                 # optional
vorauswahl = true                       # optional: Titel vorher bewerten lassen
vorauswahl_ab = 3                       # optional: Mindestrelevanz
ohne_livestreams = true                 # optional
rueckstand_reihenfolge = "alt_zuerst"   # optional: Aufarbeitung von der ältesten Folge an
hoechstdauer_minuten = 90               # optional

[[quelle]]
kennung = "beispielkonto"
name = "Beispielkonto"
typ = "tiktok"
konto = "beispielkonto"
sprache = "en"
zweck = "finanzen"
format = "finanzen"
ohne_titel_mit = ["#ad"]                # optional
```

Formate: `tech`, `gespraech`, `finanzen`, `lernstoff`. Die Meldungsliste schreibt `szene.py`.

Der Tagesbetrieb, Fedi und die Termine:

```toml
[betrieb]
rueckstand_wochen = 4                   # Aufarbeitung bei Quellen ohne rueckstand, 0 schaltet ab
archiv_bis = "17:00"                    # bis zu dieser Uhrzeit wird aufgearbeitet
archiv_block = 4                        # Folgen je Block
vorrat = 30                             # geladene Folgen, die für einen Netzausfall bereitliegen
stopp_hoechstens_minuten = 10
temperatur_pause = 83
temperatur_weiter = 70
fehlversuche = 3
bericht_an = "konto"                    # Empfangskonto der Direktnachricht, ohne @
bericht_als_direktnachricht = true

[szene]
aktiv = true
name = "Fedi"

[termine]
aktiv = true
tage = 28
```

Die Finanzpresse:

```toml
[finanzpresse]
aktiv = true
eingang = "/home/NAME/Downloads"
ablage = "/home/NAME/Cloud/Presse"       # Ordner für die PDFs, nur in der eigenen Infrastruktur, am besten in config.lokal.toml
zettel_konto = "konto"                  # Begriffe als Zettel über zettel-posten, leer schaltet ab
glossar_je_ausgabe = 4                  # Begriffe aus den Mitschriften je Ausgabe
neue_je_ausgabe = 3                     # vom Modell gefundene Begriffe mit Wikipedia-Artikel je Ausgabe
themen_hoechstens = 12                  # weitere Themen in der Notiz, nach Relevanz
themen_je_ressort = 3                   # davon höchstens so viele aus einem Ressort
wiederholung_tage = 28
mitschriften = "/pfad/zu/den/Mitschriften"   # optional, ohne kein Glossar, am besten in config.lokal.toml
mitschriften_muster = "_(Finanzmanagement|KLR)_"
faecher = ["Finanzmanagement", "Kosten- und Leistungsrechnung", "Jahresabschluss", "Steuern"]
ressorts_aus = ["Inhalt", "Literatur", "Kunstmarkt"]
begriffe_ressorts = ["Finanzen", "Märkte", "Unternehmen", "Immobilien"]
direktnachricht = true
zettel_kopf = "==Finanzpresse=="        # erste Zeile jedes Zettels
vermerk_wikipedia = "#Wikipedia"        # jeder Zettel, Erklärung wörtlich aus der Wikipedia
vermerk_mitschrift = "#Mitschrift"      # zusätzlich bei Begriffen aus den eigenen Mitschriften

[[finanzpresse.zeitung]]
kennung = "handelsblatt"
name = "Handelsblatt"
muster = "HB_HEFTE_HB_*.pdf"
fusszeile = "#Finanzpresse #Handelsblatt #Fachbegriff #Bilanzbuchhalter"
```

## Aufrufe

Aus dem Projektordner:

```
.venv/bin/python tagesbetrieb.py                  ein Lauf über alle Quellen
.venv/bin/python tagesbetrieb.py --danach-aus     danach herunterfahren
.venv/bin/python tagesbetrieb.py --stand          Stufe jeder Folge anzeigen
.venv/bin/python tagesbetrieb.py --ohne-archiv    ohne Aufarbeitung
.venv/bin/python tagesbetrieb.py --archiv-bis 15:00
                                                  Aufarbeitung heute nur bis 15:00
.venv/bin/python tagesbetrieb.py --nur-archiv --archiv-bis 11:30
                                                  nur Aufarbeitung bis 11:30, ohne Feeds, Posten und Direktnachricht
.venv/bin/python tagesbetrieb.py --neu-auswerten AUSWAHL
                                                  fertige Folgen neu auswerten: alle, Quelle oder Namensteil
.venv/bin/python tagesbetrieb.py --netzfehler-zuruecksetzen
                                                  am Netz gescheiterte Folgen wieder in die Reihe nehmen
.venv/bin/python tagesbetrieb.py --nur-veroeffentlichen
                                                  nur Ausgewertetes hochladen, posten und committen

.venv/bin/python holen.py QUELLE                  neueste Folgen anzeigen
.venv/bin/python holen.py QUELLE --laden NR       Folge Nr. NR laden
.venv/bin/python transkribieren.py AUDIODATEI     transkribieren (--neu, --sprache de)
.venv/bin/python auswerten.py TRANSKRIPT.json     auswerten und Notiz schreiben
.venv/bin/python szene.py --nur-zeigen            neue Beiträge der beobachteten Konten anzeigen (--tage N)
.venv/bin/python termine.py --nur-zeigen          Termine und Auswahl anzeigen
.venv/bin/python finanzpresse.py                  neue Zeitungsausgaben auswerten (--bis HH:MM oder 2026-12-14T01:30, --ohne-senden)
.venv/bin/python vortraege.py sichten --minuten 60  Vorträge von media.ccc.de bewerten, Fundliste pflegen
.venv/bin/python vortraege.py pflegen             Verzeichnis auffrischen, Auswahl aus der Fundliste übernehmen
.venv/bin/python vortraege.py --stand             wie viele Vorträge bewertet und offen sind
.venv/bin/python finanzpresse.py --stand          offene Ausgaben anzeigen
.venv/bin/python finanzpresse.py --nur-zeigen     Seiten und Abschnitte zeigen, ohne Modell
.venv/bin/python finanzpresse.py --probe 2        zwei Abschnitte auswerten und nur zeigen (--ab SEITE)
.venv/bin/python finanzpresse.py --neu-ab notiz   offene Ausgaben ab der Notiz neu durchlaufen, Modellantworten bleiben
.venv/bin/python glossar.py --zeigen              Glossar aus den Mitschriften zeigen (--aufbauen: alles einordnen)
.venv/bin/python termine.py --an "MUSTER"         eine Terminreihe künftig aufnehmen (--aus: weglassen)
.venv/bin/python bauen.py --vorschau              lokale Vorschau unter http://localhost:1313/
.venv/bin/python bauen.py --hochladen             bauen und hochladen
.venv/bin/python posten.py NOTIZ.md               Hinweis nur anzeigen (--senden, --neu)
.venv/bin/python posten.py NOTIZ.md --senden --fortsetzen
                                                  begonnenen Thread vervollständigen
.venv/bin/python threads_loeschen.py              anzeigen, was gelöscht würde (--loeschen)
.venv/bin/python pruefen.py TEIL_DES_NAMENS       Notiz auf „geprüft“ setzen (--zurueck)
```

Aliase in `~/.bash_aliases`:

```
lesesaal              Tagesbetrieb im Hintergrund starten, Ausgabe nach DATEN/logs/tagesbetrieb.log
lesesaal-aus          dasselbe, danach herunterfahren
lesesaal-stand        letzte 40 Zeilen des Verlaufs
lesesaal-folgen       Stufe jeder Folge
lesesaal-stopp        an der nächsten sinnvollen Stelle anhalten
lesesaal-feierabend   anhalten und herunterfahren
lesesaal-geprueft     Notiz als geprüft markieren
```

## Arbeitsdaten

```
DATEN/
  audio/<quelle>/           Audio (wird nach der Transkription gelöscht) und .meta.json
  transkripte/<quelle>/     Transkripte als .json und .txt
  auswertungen/<quelle>/    Rohprotokolle jeder Auswertung, mit allen Kandidaten
  szene/                    gesehene Beiträge und funktionierende Feed-Adressen
  termine/                  Auswahl je Terminreihe, bekannte Termine, Termine der nächsten 48 Stunden
  archiv/                   Kanallisten von YouTube für die Aufarbeitung
  finanzpresse/             PDFs je Zeitung, Stand, Antworten des Modells, Glossar, Wikipedia-Zwischenspeicher, Zettel, gepostete Begriffe
  seite_bau/                frisch gebaute Seite, wird danach mit seite/ abgeglichen
  seite/                    Seite wie auf dem Webspace, unveränderte Dateien behalten ihre Zeit
  berichte/                 Tagesberichte und Berichte der Aufarbeitung
  logs/tagesbetrieb.log     Verlauf
  stand.json                Stufe jeder Folge
  gepostet.json             gepostete Notizen mit Link zum Thread
  lesehaken.json            Kopie der Gelesen-Haken vom Webspace, nach jedem Hochladen
  seite_ausstehend.json     geänderte und gelöschte Dateien der Seite, die noch hochzuladen sind
  threads.json              je Notiz die schon geposteten Beiträge und ihre Gesamtzahl
```

## Gemessen

- Transkription mit gut 13-facher Echtzeit, Auswertung rund 11 Minuten pro Stunde Audio. Eine Folge von vier Stunden braucht zusammen gut eine Stunde.
- Erster Tageslauf: 14 Folgen aus sechs Podcasts, rund 24 Stunden Audio, in gut sechs Stunden, ohne Fehler und ohne Temperaturpause.
- Terminauswahl: rund 50 neue Terminreihen in zwei Stapeln in zwei Minuten. Danach nur noch neue Reihen.
- Offene Desktop-Programme mit Grafikbeschleunigung (Browser, Office) verdrängen einen Teil des Modells auf den Prozessor. Dann wird die Auswertung etwa dreimal langsamer. Der Tagesbetrieb prüft das über die Schnittstelle von Ollama und warnt im Bericht.

## Vorträge

`vortraege.py` sichtet die Vorträge von media.ccc.de für das Projekt Vorlesungen und Vorträge. Das Verzeichnis kommt über die öffentliche Schnittstelle (api.media.ccc.de/public): je Vortrag Titel, Untertitel, Beschreibung, Sprache, Länge, Personen, Konferenz und Schlagworte, aber keine Aufnahmen. Eine Konferenz wird nur neu abgerufen, wenn dort etwas erschienen ist. Am 13.12.2026 waren es 476 Konferenzen mit 17.516 Vorträgen, davon 17.481 auf Deutsch oder Englisch.

Das Modell aus `[ollama]` bewertet je Anfrage 15 Vorträge gegen das ganze Interessenprofil, mit Relevanz 1 bis 5 und einem Satz Begründung. Zuerst kommen Vorträge, bei denen eines der `[vortraege] stichworte` am Wortanfang in Titel, Untertitel oder Schlagworten steht, danach alle übrigen, jeweils die neuesten zuerst. Die Beschreibung zählt für die Reihenfolge nicht, weil dort Textbausteine wie Lizenz- und Förderhinweise stehen. Eine Anfrage dauert etwa 70 Sekunden. Sperre, Stoppsignal und Temperaturpause wie bei der Finanzpresse. Ist die Zeit um, endet das Programm mit Exit-Code 0, beim Stoppsignal mit 3, bei belegter Sperre mit 5. Im Dirigenten läuft das als Aufgabe `sichtung`.

Bis 18.12.2026 wurde über eine Fundliste ausgewählt: Die Funde ab Relevanz `[vortraege] fundliste_ab` standen in der Notiz `[vortraege] fundliste` im Vault, höchstens `offen_hoechstens` auf einmal, die besten zuerst. Jeder Fund hat ein Kästchen und darunter eines für „nicht interessant“. Eine Legende oben in der Notiz erklärt sie. Haken am Fund heißt auswerten mit Notiz im Lesesaal, Haken bei „nicht interessant“ heißt nicht auswerten. So reicht Antippen, auch in der Leseansicht von Obsidian. Ohne Haken bleibt ein Fund stehen. Aus einer fehlenden Zeile folgt nichts, der Fund steht beim nächsten Durchgang wieder da. Entschiedene Funde verschwinden aus der Liste, die Entscheidung steht in `DATEN/vortraege/bestand.json`. Die Notiz wird nur geschrieben, wenn sie sich seit dem Lesen nicht verändert hat. `vortraege.py pflegen` übernimmt die Auswahl ohne Grafikkarte, der Dirigent ruft es bei jedem Blick nach neuer Arbeit auf.

Seitdem ist `[vortraege] fundliste` leer, und die Quelle `vortraege` (`typ = "vortraege"`) nimmt aus dem Bestand alle Vorträge ab Relevanz `auswerten_ab` (seit 22.12.2026 4, vorher 5), außer denen mit „nein“, dazu die früher ausgewählten. Sie laufen durch die Aufarbeitung, mit `vorrang = true` vor den Quellen mit „alles“, nach Stufen: erst alle mit Relevanz 5, dann die mit 4, innerhalb einer Stufe die neuesten zuerst. Die Relevanz steht dafür auch im Stand der Aufarbeitung. Neu veröffentlichte Vorträge kommen von selbst dazu: `vortraege.py` frischt das Verzeichnis alle `holen_alle_stunden` auf, die Sichtung bewertet sie, und ab `auswerten_ab` landen sie beim nächsten Lauf in der Aufarbeitung. Die MP3 in der Originalsprache kommt über die API von media.ccc.de, noScribe transkribiert ohne Oberfläche (`transkription = "noscribe"`, Einstellungen unter `[noscribe]`), die Auswertung schreibt eine Vortragsnotiz, deren Zeitmarken auf die Seite bei media.ccc.de springen. Der Zettelkasten-Vault als Ziel ist vorläufig zurückgestellt: „beides“ zählt wie Lesesaal, „zettelkasten“ bleibt liegen.

Gespeicherte Vorträge, die es bei keinem Portal gibt, kommen über einen Eingangsordner. Die Quelle `eingang` (`typ = "ordner"`) liest den Ordner aus `[eingang] ordner`, der als persönlicher Pfad in `config.lokal.toml` steht. Jede Video- oder Tondatei dort wird zu einem Vortrag: Titel und Vortragende aus dem Dateinamen nach dem Muster `Person - Titel.mp4`, das Datum aus einem vorangestellten `JJJJ-MM-TT ` oder sonst aus dem Änderungsdatum der Datei. Versteckte Dateien, etwa halbe Downloads der Nextcloud, bleiben liegen. Die Aufarbeitung sieht zu Beginn in den Eingang und nimmt diese Vorträge vor allen anderen. Beim Laden zieht ffmpeg die Tonspur als Opus (Mono, 48 kbit/s) heraus, danach wird die Datei im Eingang gelöscht. Der Eingang bleibt so leer, abgelegt wird nur, was sich wiederbeschaffen lässt. In der Notiz steht die Person dort, wo sonst die Konferenz steht. Weil es keine Seite bei einem Portal gibt, stehen die Zeitmarken als Text da. `tagesbetrieb.py --stand` zählt Dateien, die noch im Eingang warten, bei der Aufarbeitung als offen mit, damit der Dirigent die Aufarbeitung auch dann startet, wenn sonst nichts offen ist.

## Lizenz

GPL-3.0, siehe `LICENSE`.
