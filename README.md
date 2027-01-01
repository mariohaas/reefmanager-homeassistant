# ReefManager für Home Assistant

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue)](LICENSE)

Inoffizielle, standardmäßig lokal lesende Home-Assistant-Integration für ReefManager-Meerwasseraquarien. Mit optionaler Dashboard-Karte für pH, Temperatur und alle Dosierkanister.

> **Beta (0.5.0-beta.2):** Die API und der private Vorläufer wurden mit ReefManager-Firmware `4.3.8s_BLE` und Home Assistant `2026.12.4` erprobt. Die verallgemeinerte öffentliche Fassung ist offline getestet, aber noch nicht an weiteren Geräten oder in einer separaten Home-Assistant-Testinstanz praktisch geprüft. Andere Firmwareversionen sind nicht bestätigt.

## Funktionen

- Lokale Abfragen im Minutentakt, optionale externe Versionsprüfung, kein zusätzlicher Account.
- Alle von der API gelieferten Verbrauchsbehälter automatisch als Sensoren: Füllstand (%), Restmenge (mL), Kapazität (mL), geplante Tagesdosierung (mL/d), Restlaufzeit (d), Alarmkonfiguration.
- pH-Messwert, Sondenspannung, ADC-Rohwert, Stabilität.
- Wassertemperatur einer ausgewählten Temperaturregelung inkl. Sollwert, Heizung, Lüfter und Alarmstatus, soweit vom Gerät bereitgestellt.
- pH- und Temperaturhistorie direkt aus dem Geräteprotokoll. Diagnoseentitäten und letzter protokollierter Messzeitpunkt.
- Optionaler, aus dem ausgewählten KH-Kanister abgeleiteter Verbrauch: seit Installation, heute, rollierende 24 Stunden.
- Geräte- und Netzwerkstatus, WLAN-Signalstärke, Firmware, ausgewählte UI-Diagnosefelder.
- Alle Entitäten unter einem Home-Assistant-Gerät. Einzelne Entitäten können in HA deaktiviert werden.

### Füllstandsprotokoll

Der Sensor „letzte Füllstandsänderung“ je Port zeigt den Abfragezeitpunkt der letzten beobachteten Änderung. Das Attribut `changes` enthält bis zu 25 Änderungen, neueste zuerst. `from` und `observed_at` begrenzen das Beobachtungsintervall in UTC. Ein negatives `delta_ml` bedeutet eine Abnahme, ein positives eine Zunahme. Nach einem Neustart bleibt das Protokoll erhalten. Bei einer Umbenennung startet es neu.

Mehrere Vorgänge im selben Intervall erscheinen nur als Nettoänderung. Auch manuelle Korrekturen können darin enthalten sein. Das Protokoll belegt weder Pumpenlauf noch Erfolg, Fehler oder genaue Dosierzeit. Nach einem Ausfall, bei geänderter Kapazität oder über 150 Sekunden Abstand beginnt die Beobachtung mit einem neuen Ausgangswert.

### Geräte und Untergeräte

Der ReefManager bleibt als Hauptgerät mit Verbindungsstatus erhalten. Unter Geräteinfos findest du Firmware, Netzwerk und Systemdiagnose. pH und Temperatur besitzen eigene Untergeräte mit ihren Messwerten, Verläufen und zugehörigen Diagnosewerten. Lüfter und Heizung gehören zur Temperatur.

Jeder Port erhält ein Untergerät für Dosierpumpe und Kanister. Der konfigurierte KH-Port enthält außerdem die bisherige KH-Bilanz. Kanister ohne Pumpe erscheinen separat. Die Zuordnung verwendet stabile Portnummern. Die bisherigen Unique IDs und der Konfigurationseintrag bleiben erhalten. Bitte die Integration beim Update nicht löschen. Prüfe Automationen, die das gesamte Hauptgerät als Ziel verwenden, da die zugehörigen Entitäten jetzt auf Untergeräte verteilt sind.

### Geräteaktionen und Diagnose

- Aktiviere bei Bedarf je Kanister die deaktivierte Zahlenentität „Füllstand korrigieren“. Die Eingabe ist die absolute Restmenge in mL. Sie wird direkt nach Prüfung des bisherigen Werts mit `set_level` geschrieben und zurückgelesen. Eine Korrektur startet keine Pumpe. Bei KH entsteht eine Erfassungslücke, damit die Korrektur nicht als Verbrauch erscheint.
- Der Füllstandsstatus entspricht der Geräteoberfläche. Leer bis 0,1 mL, kritisch bei aktivierter und erreichter Alarmgrenze, niedrig bis 20 %. Eine Füllstandswarnung fasst diese Zustände zusammen.
- „Pumpe läuft“ ist eine Momentaufnahme. Kurze Läufe können zwischen Abfragen liegen. Die Anzahl aktiver Zeitpunkte bleibt auch bei pausierten Programmen positiv. „Pumpenstörung“ zeigt das Gerätefeld `crashDetected`.
- „Gefilterte Protokolleinträge“ zählt erkannte Hinweise im aktuellen Gerätespeicher. Das Attribut `entries` enthält maximal 50 Hinweise mit Gerätezeit, Typ und gegebenenfalls Port. Pro Pumpe zeigt ein Sensor die Zahl der wegen Pause übersprungenen Termine und bis zu 25 Einträge. Logrotation kann die Zähler reduzieren. Fehlerstichwörter sind Hinweise, keine bestätigten Dosierfehler. Rohtexte werden verworfen.
- „Firmware (Herstellerabfrage)“ ist standardmäßig deaktiviert. Aktivierung ruft alle zwölf Stunden das öffentliche Verzeichnis auf reefmanager.eu auf. Die Prüfung vergleicht nur stabile Versionen der Reihe `s_BLE`. Keine Firmwareinstallation.
### Dosierpumpen

Die Steuerentitäten sind standardmäßig deaktiviert. Aktiviere sie einzeln unter Einstellungen → Geräte & Dienste → ReefManager → Gerät → Entitäten. Die neuen Funktionen wurden mit simulierten Antworten getestet. Prüfe vor dem ersten Einsatz die Zuordnung von Pumpe, Port und Kanister.

- **Dosierung pausieren bis** schreibt beim Bestätigen den gewählten zukünftigen Zeitpunkt. Der ReefManager beendet die Pause selbst. **Dosierpause beenden** setzt das Pausenende sofort zurück. Die Integration liest den Wert nach dem Schreiben erneut aus. Eine Pause betrifft den Zeitplan und ist kein Not-Aus für einen laufenden Motor.
- **Manuelle Dosiermenge** nimmt mL in 0,1-mL-Schritten entgegen. Erst **Jetzt dosieren** startet die gezielte Dosierung. Die Eingabe gilt 60 Sekunden und wird durch Eingabe von 0, beim ersten Versuch oder beim Neuladen verworfen. Die manuelle Aktion erfordert einen passenden Kanister mit ausreichendem Restvolumen, eindeutige Statusdaten und eine nicht pausierte, störungsfreie, stehende Pumpe. Die Restmenge ist keine Empfehlung für eine verträgliche Dosierung. Bei fehlender Bestätigung zuerst am Gerät prüfen. Es erfolgt keine automatische Wiederholung.
- **Letzte manuelle Solllaufzeit** zeigt die vom Gerät beim Start zurückgegebene Dauer in Sekunden, falls vorhanden. Die Attribute enthalten den Zeitpunkt der Bestätigung und die angeforderte Menge. Die Anzeige gilt für Aufträge dieser HA-Sitzung. Eine tatsächlich gemessene Betriebsdauer liefert die Antwort nicht.
- **Dosierzeitpunkte** zeigt die aktiven Uhrzeiten inklusive Minutenversatz. Die Attribute enthalten die Abstände bis zum jeweils folgenden Termin in Minuten, einschließlich des Übergangs zum Folgetag. **Nächste geplante Dosierung** berücksichtigt Pause und Sperre. Berechnung nach HA-Ortszeit, Gerät und HA müssen dieselbe Zeitzone nutzen. Eine Planung ist keine Ausführungsbestätigung.
- **Dosierhistorie** zeigt das neueste Gerätedatum. Das Attribut `days` enthält bis zu sieben Tage mit Tagesmengen für Zeitplan, manuell und gesamt sowie den Stundenmarkierungen für ausgeführte und pausierte Termine. Die drei heutigen Mengen sind eigene Sensoren. Fehlende Tagesdaten bleiben unbekannt. Die Stundenmarkierung gibt keine exakte Startminute oder Einzelmenge an. Ein fehlender Eintrag belegt keinen Fehler. Die bisherige KH-Bilanz bleibt unverändert getrennt.

## Installation

### Manuell (Beta)

1. Dieses Repository als ZIP herunterladen und entpacken.
2. Den Ordner `custom_components/reefmanager` vollständig in das Home-Assistant-Konfigurationsverzeichnis kopieren, sodass `/config/custom_components/reefmanager/manifest.json` existiert.
3. Home-Assistant-Konfiguration prüfen (z. B. `ha core check` auf HA OS) und Home Assistant neu starten.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen → ReefManager**.
5. Die lokale IPv4-Adresse des Geräts eingeben. Die Integration liest die verfügbaren API-Antworten.
6. Den KH-Kanister für die Verbrauchserfassung und die Temperaturregelung für die Anzeige auswählen. Bei Nichtverwendung `—` wählen. Alle Kanister werden unabhängig davon importiert.

Die Adresse und Portnummern werden nicht vorgegeben. Die IP muss privat und für Home Assistant erreichbar sein. Eine eindeutige Bezeichnung „KH“ und eine einzelne Temperaturregelung werden in der Auswahl vorgeschlagen; bitte selbst kontrollieren.

### HACS (optional, benutzerdefiniertes Repository)

Das Repository ist für die HACS-Integrationsstruktur vorbereitet. HACS → Menü → Benutzerdefinierte Repositories:

- Repository: `https://github.com/mariohaas/reefmanager-homeassistant`
- Kategorie: **Integration**

Herunterladen, neu starten und wie oben einrichten. Eine Aufnahme in den offiziellen HACS-Katalog oder ein erfolgreicher HACS-Installationstest wird derzeit nicht behauptet. Ab Beta 2 ist die Dashboard-Karte im Integrationsordner enthalten. Nach einem Update Home Assistant neu starten und das Dashboard neu laden.

**Bestehende private Testversionen:** Die öffentliche Beta ist für Neuinstallationen vorgesehen. Nicht über bestehende angepasste Integrationen kopieren. Eine Migration des dort gespeicherten Verbrauchszählers und eine Port-Neukonfiguration ohne Neueinrichtung sind noch nicht implementiert.

## Dashboard-Karte

Keine einzelne Entität muss in einer normalen Einzelgeräte-Installation manuell zugewiesen werden.

**Bestehende Installation:** Beim Start aktualisiert ReefManager den einzelnen, über die Oberfläche verwalteten Moduleintrag für die unveränderten Originaldateien 1.0.0 und 1.0.1 unter `/local/reefmanager-overview-card.js`. Die lokale Datei bleibt erhalten. Bei späteren Änderungen der mitgelieferten Karte erneuert sich der Versionsparameter automatisch. Eigene lokale Dateien, doppelte Einträge und YAML-Ressourcen werden nicht umgestellt.

1. Bei Neuinstallation einmalig die Ressource `/reefmanager/reefmanager-overview-card.js` als **JavaScript-Modul** unter Einstellungen → Dashboards → Ressourcen hinzufügen. Bei YAML oder manueller Migration die alte URL durch diese Adresse ersetzen, nicht beide parallel laden.
2. Dashboard neu laden. Falls die Karte schon vorhanden ist, entfällt der nächste Schritt.
3. Eine manuelle Karte hinzufügen:

```yaml
type: custom:reefmanager-overview-card
title: ReefManager
history_hours: 24
warn_below: 40
critical_below: 15
show_averages: true
show_days: true
```

Die Karte erkennt Kanister anhand ihrer Entitätsattribute, zeigt den Füllstand als farbigen Ring, Restmenge in mL und die vom Gerät gemeldete Restlaufzeit. Warnfarben sind reine Anzeige und keine Dosierregeln. Als Administrator öffnest du über den Verbindungsstatus die Geräteinfos, über die Messwerte pH bzw. Temperatur und über einen Kanister das zugehörige Untergerät. Ohne Administratorrechte öffnet sich die Entitätsansicht. Ein Klick löst keine Dosierung aus.

Die Verlaufsentitäten für pH und Temperatur müssen aktiviert sein. Die Karte liest ihre `samples`-Attribute, keine zusätzlichen ReefManager-API-Anfragen. Bei mehreren ReefManagern pro HA muss pro Karte `device_id` mit der ID des gewünschten Hauptgeräts angegeben werden. Die Karte zeigt derzeit deutsche Beschriftungen.

## Sensorwerte richtig interpretieren

Unter Einstellungen → Geräte & Dienste → ReefManager findest du die tatsächlich erzeugten Entitäts-IDs. Sie hängen von Gerätename, Port und HA-Entitätsregistrierung ab; Namen können in HA angepasst werden.

| Sensor / Attribut | Bedeutung |
|---|---|
| pH | Aktuelle gültige API-Antwort, kein garantierter geräteinterner Zeitstempel |
| Temperatur | `currentTemp` des ausgewählten Temperaturreglers in °C |
| Kanister (%, `container: true`) | Rechnerischer Füllstand: `current / max × 100` |
| `current_ml` / `max_ml` | Restmenge / Kapazität laut ReefManager |
| `configured_daily_ml` | **Soll**, geplante Tagesdosierung; kein Nachweis einer Ausführung |
| `days_left` | Restlaufzeit laut ReefManager, keine eigene Prognose |
| KH-Verbrauch gesamt | Summe beobachteter Abnahmen des ausgewählten KH-Kanisters |
| KH-Verbrauch heute / 24h | Summe für lokalen Kalendertag bzw. letzte 86.400 Sekunden; unbekannt bei unvollständiger Erfassung |
| `observed_ml` | Bei unvollständigem Zeitraum trotzdem beobachtete Abnahmen, kein vollständiger Verbrauch |
| Letzter Protokollzeitpunkt | Zeitstempel aus dem binären Gerätehistorienformat |
| Verfügbarkeit | Mindestens eine direkte HTTP-Antwort mit Status 200; einzelne Felder können trotzdem ungültig sein |
| Alarmgrenze / Alarmstatus (API) | Gerätefeld; nicht unabhängig verifizierte Codes oder Einheiten werden nicht umgedeutet |

### KH-Verbrauch: Grenzen

Die Gerätehistorie liefert Tagesmengen und Stundenmarkierungen. Die bisherige KH-Verbrauchserfassung ist weiterhin eine **Ableitung aus gemeldeten Restmengen**, keine bestätigte Dosiermenge.

- Sinkt der gemeldete Füllstand zwischen gültigen Abfragen, wird die Differenz addiert. Bleibt er gleich, wird nichts addiert.
- Steigt der Füllstand (Nachfüllen), zählt das nicht als negative Dosierung.
- Abwärtskorrekturen außerhalb der Integration können als Verbrauch erscheinen. Wird zwischen zwei Abfragen gleichzeitig nachgefüllt und dosiert, ist die Dosierung nicht eindeutig rekonstruierbar.
- Dosierung während Verbindungsunterbrechung, Neustart oder Erfassungslücke wird nicht geschätzt.
- Bei ungültigem Füllstand oder Kapazitätswechsel beginnt ein neuer gültiger Beobachtungsabschnitt.
- Tages- und 24-h-Summen sind erst bei durchgängiger Erfassung verfügbar; ein beobachteter Teilwert wird als Attribut angeboten.
- Die Zuordnung zum Tag erfolgt nach dem Zeitpunkt der API-Abfrage, nicht dem tatsächlichen Dosierzeitpunkt. Die Bilanz wird lokal in Home Assistant gespeichert (UTC-Zeitstempel, Tagesgrenze nach HA-Zeitzone).
- Bei pausierter Dosierung können Sollmengen weiterhin angezeigt werden. Maßgeblich für den abgeleiteten Verbrauch ist allein die beobachtete Füllstandsänderung.

Nicht als alleinige Grundlage für automatische Dosierung oder sicherheitskritische Entscheidungen verwenden.

## Schnittstellen

Nur diese HTTP-GET-Endpunkte werden abgefragt:

| Pfad | Intervall |
|---|---|
| `/api/ph/live` | 60 s |
| `/api/containers` | 60 s |
| `/api/temperature/status` | 60 s |
| `/api/name` | 60 s |
| `/api/network/status` | 60 s |
| `/api/pumps/overview`, `/api/pump/status` | 60 s und vor Aktionen |
| `/api/pump/getHistory?port=…` | etwa 5 min je Pumpe |
| `/api/pump/setPause`, `/api/pump/startDoseAmount` | nur auf ausdrückliche Bedienung |
| `/api/system/health`, `/api/logs` | 5 min |
| `/api/containers/action` | nur manuelle Füllstandskorrektur |
| `/api/ph/history.bin` | 10 min |
| `/api/temperature/history.bin` | 10 min |
| `/api/ui/config` | 60 min |

Die Implementierung nutzt eine fest definierte Liste zulässiger Endpunkte, deaktiviert Redirects und stoppt Abfragen eines Endpunkts nach HTTP 401/403 bis zum Neustart. Keine Authentifizierungsumgehung; PIN-geschützte APIs werden nicht unterstützt. Fehlende oder ungültige Messwerte bleiben unbekannt bzw. nicht verfügbar. Zugangsdaten, PINs, WLAN-SSID und MAC-Adressen werden nicht in Entitäten übernommen. Die Netzwerkdiagnose enthält lokale IP und Hostname; bei Fehlerberichten unbedingt anonymisieren.

Das beobachtete Geräteprotokoll nutzt 8-Byte-Datensätze (Little Endian: Unix-Zeitstempel uint32, pH × 100 uint16, Temperatur × 100 uint16). Der Verlauf ist geräteseitig typischerweise ungefähr zehnminütlich und zeitlich begrenzt.

## Entwicklung und Fehlerberichte

```sh
python -m pip install aiohttp
python -m unittest discover -s tests -v
node --check custom_components/reefmanager/reefmanager-overview-card.js
```

Offline-Tests verwenden ausschließlich synthetische Beispiele. Bitte bei Fehlern Home-Assistant-Version, ReefManager-Firmware, betroffenen Endpunkt und anonymisierte strukturierte Antwort angeben. Keine IP-Adresse, Gerätekennungen, PINs, Zugangsdaten oder privaten Messhistorien veröffentlichen.

Hinweis: Das [Community-Projekt reefmanager-diy-card](https://github.com/Meisterjaegers/reefmanager-diy-card) war eine Orientierung für die API-/Historienformat-Recherche. Dieses Projekt ist unabhängig vom Hersteller und von diesem Community-Projekt.

## Lizenz

[PolyForm Noncommercial License 1.0.0](LICENSE). Nutzung und Weiterentwicklung für nichtkommerzielle Zwecke sind gemäß den Lizenzbedingungen erlaubt. Für kommerzielle Nutzung ist grundsätzlich eine gesonderte Erlaubnis erforderlich; die Lizenz sieht bestimmte Organisationen ausdrücklich als zulässige Nutzer vor. Das Projekt ist öffentlich quellverfügbar (Source Available), nicht OSI-Open-Source.

---

## English summary

Unofficial, local ReefManager integration for Home Assistant. Automatically discovers dosing containers and exposes water parameters, device history, and diagnostics. Configure your own private IPv4 address, optional KH container, and temperature control through the HA UI. KH consumption is inferred from decreases in the reported container level, not verified pump operation. Pump commands, container corrections and external firmware checks are disabled by default. The optional dashboard card displays device history, container rings and remaining volume. Public beta tested offline; other firmware and the public build in a live HA instance still need validation. German entity labels and card UI for now; setup flow is available in English and German. Noncommercial use under the license above.
