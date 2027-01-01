# ReefManager für Home Assistant

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue)](LICENSE)

Diese inoffizielle Home-Assistant-Integration liest pH-Wert, Temperatur, Kanisterfüllstände, Dosierpläne und die Dosierhistorie deines ReefManagers aus. Die Integration und ihre Dashboard-Karte dienen ausschließlich der Anzeige. Sie senden keine Steuerbefehle an das Gerät.

## Update auf 0.5.0-beta.6

Der KH-Tagesverbrauch stammt jetzt direkt aus der Dosierhistorie des Controllers (manuell und zeitgesteuert). Der bisherige Gesamtzähler und die Entitäts-IDs bleiben bei einem Update erhalten. Der erste gültige Historienabruf dient als Basis, damit bereits aus dem Füllstand erfasste Mengen nicht erneut gezählt werden. Die 24-h-Bilanz baut nach dem Wechsel einen neuen Beobachtungszeitraum auf.

### Änderungen seit 0.5.0-beta.5

Bei der Bedienung über Home Assistant wurden Abstürze des ReefManagers gemeldet. Ab dieser Version entfallen die Pumpensteuerung, Füllstandskorrektur und PIN-Anmeldung. Der Controller behält seine eigenen Zeitpläne und Pausen. Prüfe ihren aktuellen Stand direkt am Gerät.

1. Deaktiviere Automationen, die bisher ReefManager-Aktionen auslösen. Aktualisiere die Integration über HACS oder ersetze den vollständigen Integrationsordner.
2. Starte Home Assistant neu. Behalte den bestehenden Konfigurationseintrag. Beim Laden entfernt die Integration die bisherigen Bedienelemente und die gespeicherte PIN aus dem Eintrag. Die PIN am Gerät bleibt unverändert.
3. Entferne Verweise auf die bisherigen Bedienelemente aus eigenen Dashboards und Automationen. Die Sensoren und Untergeräte behalten ihre bisherigen Kennungen.

## Funktionen

- Lokale Abfragen im Minutentakt, optionale externe Versionsprüfung, kein zusätzlicher Account.
- Alle von der API gelieferten Verbrauchsbehälter automatisch als Sensoren: Füllstand (%), Restmenge (mL), Kapazität (mL), geplante Tagesdosierung (mL/d), Restlaufzeit (d), Alarmkonfiguration.
- pH-Messwert, Sondenspannung, ADC-Rohwert, Stabilität.
- Wassertemperatur einer ausgewählten Temperaturregelung inkl. Sollwert, Heizung, Lüfter und Alarmstatus, soweit vom Gerät bereitgestellt.
- pH- und Temperaturhistorie direkt aus dem Geräteprotokoll. Diagnoseentitäten und letzter protokollierter Messzeitpunkt.
- Optionaler, aus der Dosierhistorie des ausgewählten KH-Ports ermittelter Verbrauch: seit Installation, heute, rollierende 24 Stunden.
- Geräte- und Netzwerkstatus, WLAN-Signalstärke, Firmware, ausgewählte UI-Diagnosefelder.

### Geräte und Untergeräte

Der ReefManager bleibt als Hauptgerät mit Verbindungsstatus erhalten. Unter Geräteinfos findest du Firmware, Netzwerk und Systemdiagnose. pH und Temperatur besitzen eigene Untergeräte mit ihren Messwerten, Verläufen und zugehörigen Diagnosewerten. Lüfter und Heizung gehören zur Temperatur.

Jeder Port erhält ein Untergerät für Dosierpumpe und Kanister. Der konfigurierte KH-Port enthält außerdem die bisherige KH-Bilanz. Kanister ohne Pumpe erscheinen separat. Die Zuordnung verwendet stabile Portnummern. Die bisherigen Unique IDs und der Konfigurationseintrag bleiben erhalten. Bitte die Integration beim Update nicht löschen. Prüfe Automationen, die das gesamte Hauptgerät als Ziel verwenden, da die zugehörigen Entitäten jetzt auf Untergeräte verteilt sind.

### Diagnose

- Die Füllstandswarnung entspricht der Geräteoberfläche. Leer bis 0,1 mL, kritisch bei aktivierter und erreichter Alarmgrenze, niedrig bis 20 %. Eine Füllstandswarnung fasst diese Zustände zusammen.
- Die Anzahl aktiver Zeitpunkte bleibt auch bei pausierten Programmen positiv. „Pumpenstörung“ zeigt das Gerätefeld `crashDetected`.
- „Gefilterte Protokolleinträge“ zählt erkannte Hinweise im aktuellen Gerätespeicher. Das Attribut `entries` enthält maximal 50 Hinweise mit Gerätezeit, Typ und gegebenenfalls Port. „Wegen Pause übersprungen“ zählt die pausierten Stunden der bis zu sieben gespeicherten Tage aus der Pumpenhistorie. Diese Auswertung bleibt unabhängig vom Zugriff auf das allgemeine Log. Logrotation kann die Zähler reduzieren. Fehlerstichwörter sind Hinweise, keine bestätigten Dosierfehler. Rohtexte werden verworfen.
- „Firmware (Herstellerabfrage)“ ist standardmäßig deaktiviert. Aktivierung ruft alle zwölf Stunden das öffentliche Verzeichnis auf reefmanager.eu auf. Die Prüfung vergleicht nur stabile Versionen der Reihe `s_BLE`. Keine Firmwareinstallation.

### Dosierpumpen

- **Dosierzeitpunkte** zeigt die aktiven Uhrzeiten inklusive Minutenversatz. Die Attribute enthalten die Abstände bis zum jeweils folgenden Termin in Minuten, einschließlich des Übergangs zum Folgetag. **Nächste geplante Dosierung** berücksichtigt Pause und Sperre. Berechnung nach HA-Ortszeit, Gerät und HA müssen dieselbe Zeitzone nutzen. Eine Planung ist keine Ausführungsbestätigung.
- **Dosierhistorie** zeigt das neueste Gerätedatum. Das Attribut `days` enthält bis zu sieben Tage mit Tagesmengen für Zeitplan, manuell und gesamt sowie den Stundenmarkierungen für ausgeführte und pausierte Termine. Die drei heutigen Mengen sind eigene Sensoren. Fehlende Tagesdaten bleiben unbekannt. Die Stundenmarkierung gibt keine exakte Startminute oder Einzelmenge an. Ein fehlender Eintrag belegt keinen Fehler. Die KH-Bilanz verwendet dieselbe Gerätehistorie.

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
| KH-Verbrauch gesamt | Gespeicherter Altbestand plus bestätigte Zählerzuwächse am KH-Port |
| KH-Verbrauch heute / 24h | Gerätetageswert bzw. bestätigte Zählerzuwächse der letzten 86.400 Sekunden; unbekannt bei unvollständiger Erfassung |
| `observed_ml` | Bei unvollständigem Zeitraum sicher zuordenbare erfasste Menge, kein vollständiger Verbrauch |
| Letzter Protokollzeitpunkt | Zeitstempel aus dem binären Gerätehistorienformat |
| Verfügbarkeit | Mindestens eine direkte HTTP-Antwort mit Status 200; einzelne Felder können trotzdem ungültig sein |
| Alarmgrenze / Alarmstatus (API) | Gerätefeld; nicht unabhängig verifizierte Codes oder Einheiten werden nicht umgedeutet |

### KH-Verbrauch: Grenzen

Die Gerätehistorie liefert Tagesmengen und Stundenmarkierungen, aber keine exakten Einzelmengen mit Zeitstempel.

- Heute: gemeldete Gesamtdosierung des lokalen Kalendertags (HA und Gerät müssen dieselbe Zeitzone verwenden). Fehlt der Tagesdatensatz, bleibt der Wert unbekannt; ein expliziter Nullwert wird als 0 angezeigt.
- Gesamt: gespeicherter Altbestand plus positive Änderungen der Tageszähler. Die erste Abfrage nach dem Wechsel wird nicht nachgezählt, da die Überlappung mit den alten Füllstandsdifferenzen unbekannt ist. Befüllung und Füllstandskorrektur werden nicht als Dosierung gezählt.
- Zählerstände werden lokal gespeichert. Wiederholte Daten und Neustarts zählen nicht doppelt. Sind die betreffenden Tageswerte noch vorhanden, können Zuwächse während einer Unterbrechung berücksichtigt werden. Fehlende Tage oder Zählerrückgänge lassen keine lückenlose Bilanz zu. Bei Rückgängen bleibt der bisherige Höchststand erhalten; neue Mengen werden erst oberhalb dieses Standes gezählt.
- 24 Stunden: bestätigte Zuwächse werden dem Intervall zwischen zwei Historienabfragen zugeordnet. Überschneidet ein dosiertes Intervall die 24-h-Grenze oder fehlt ein Teil der Erfassung, bleibt der Wert unbekannt. Das Attribut `observed_ml` enthält den sicher zuordenbaren Teilwert. Der Zeitstempel der letzten erfassten Dosierung bezeichnet den Abruf, nicht die tatsächliche Dosierminute.
- Die KH-Historie wird bevorzugt im Minutentakt abgefragt, andere Pumpenhistorien etwa alle fünf Minuten.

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
| `/api/pumps/overview`, `/api/pump/status?port=…` | 60 s |
| `/api/pump/getHistory?port=…` | KH ca. 1 min, sonst ca. 5 min je Pumpe |
| `/api/system/health`, `/api/logs` | 5 min |
| `/api/ph/history.bin` | 10 min |
| `/api/temperature/history.bin` | 10 min |
| `/api/ui/config` | 60 min |

Der ReefManager wird ausschließlich über HTTP GET abgefragt. Bei HTTP 401 oder 403 setzt die Integration die Abfrage des betroffenen Endpunkts bis zum Neuladen aus. Geschützte Daten wie das Gerätelog können dadurch fehlen. Die Pumpenhistorie wird separat abgerufen. Fehlende oder ungültige Messwerte bleiben unbekannt bzw. nicht verfügbar. Zugangsdaten, PINs, WLAN-SSID und MAC-Adressen werden nicht in Entitäten übernommen. Die Netzwerkdiagnose enthält lokale IP und Hostname; bei Fehlerberichten unbedingt anonymisieren.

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
