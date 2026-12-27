"""Verknuepfen: aus den Nennungen je Eintrag die realen Personen (Identitaeten) und Familien bilden.

    famrecon verknuepfen daten/projekt.db        Lauf; Ergebnis in identitaet, familie, kind, zuordnung
    famrecon familien daten/projekt.db           Familien mit Kindern zeigen
    famrecon pruefliste daten/projekt.db         offene Faelle zeigen

DAS SCHEMA (so liest man dieses Modul)
======================================

  Eingabe   person: je Eintrag und Rolle eine Nennung in Normalform (kern.py), mit name, vorname,
            name_schl (Koelner Phonetik), vorname_kanon (Einheitsform), geb (Jahr/Monat/Tag, bei
            Toten aus dem Alter gerechnet), stand, ref (Kennung), pfad (kind, vater, braut_vater ...).
  Zustand   Bestand: Identitaeten und Familien im Speicher, indiziert nach Lautschluessel des Nachnamens.
  Ablauf    alle Eintraege CHRONOLOGISCH, die drei Register gemischt, je Eintrag ein Schritt:

    Taufe       1. familie_finden(vater, mutter): gibt es eine Familie, deren Mann zum genannten Vater
                   passt und deren Frau der Mutter nicht widerspricht (und bei der Taufe noch lebte)?
                   Zwei gleich gute -> offen: eigene Familie, die Mutter (oder der Vater) mit den
                   Ehen als Alternativen in die Pruefliste.
                2. sonst Vater und Mutter einzeln suchen (finde) oder neu anlegen, neue Familie "eltern".
                3. Kind: immer neue Identitaet, Geburt = Geburtsdatum, sonst Taufdatum; Sterbedatum aus
                   einem Rueckverweis der Taufzeile gleich mit. Mit Kennung: an die vorgegebene Person.
                   Ausnahme: dieselbe Taufe in einem anderen Kirchenbuch (volles Datum, Kind, Eltern gleich, kein
                   Zwillingsvermerk) haengt an Kind und Eltern der ersten.
    Trauung     Braeutigam und Braut je mit finde(...) suchen (Anker: Vorname, Alter, genannte Eltern,
                Heiratsalter); der Stand zaehlt: "ledig" schliesst aus, wer schon eine Ehe hat (eine aus Taufen
                erschlossene Familie nur, wenn ihr Partner nicht die andere Seite dieser Trauung ist), "verwitwet"
                spricht fuer einen Kandidaten mit frueherer Ehe, ein noch lebender Ehepartner schliesst aus. Eine
                Witwe ohne Namen oder mit dem Namen des ersten Mannes wird ueber diesen gesucht. Genannte Eltern
                werden ihre Elternfamilie (eltern_anbinden), ein voriger Ehepartner eine Vorehe. Dann Familie "ehe"
                anlegen oder eine "eltern"-Familie des Paares (Kinder vor der Trauung) zur Ehe machen.
    Begraebnis  Verstorbenen suchen (finde; bei Gleichstand offen: eigene Person, Kandidaten in die Pruefliste);
                Anker: Vorname, Geburt aus dem Alter, Vater, Ehepartner, Sterbedatum aus Rueckverweis.
                Dann die Nachpruefungen: Vetos (ledig/verheiratet), Kind ohne Anker -> eigene Person, ein
                Begraebnis ohne Vornamen nur an ein ebenso namenloses Kind derselben Eltern oder mit Datum.
                Genannter Ehepartner wird gesucht oder angelegt, genannte Eltern angebunden.
    Nachlese    nach dem Durchlauf (identitaeten_zusammenlegen): zwei Ehepartner derselben Person, die einander
                nicht widersprechen (vereinbar: Name oder NN, Vornamen, Geburt, Tod, Rollen, Lebenszeit), sind
                eine, aber nur bei gegenseitiger Eindeutigkeit; offene Faelle, deren Kandidaten dabei zusammen-
                fielen, gehen in diesen auf. Zuletzt familien_zusammenlegen (gleiches Paar, eine Familie).

  Bewertung person_punkte(i, p): Punkte fuer "Nennung p ist Identitaet i" oder None (ausgeschlossen).
            Ausschluss: Geschlecht widerspricht; Alter ausserhalb des Fensters der Rolle; Lebenslauf
            (geboren nach dem ersten Auftreten als Erwachsener); Vorname widerspricht (0 Punkte);
            errechnete und belegte Geburt mehr als MAX_GEB_DIFF Jahre auseinander; schon begraben
            (MAX_TOD_DIFF); verheiratet begraben, aber unter 14; Saeugling, dessen Taufe mehr als ein Jahr
            neben der Geburt aus dem Alter liegt (gleichnamiges Geschwister). Widerspruch mit Anker: Spricht
            bei einem Alters- oder Stand-Widerspruch ein harter Anker (Ehepartner, Vater, Rueckverweis,
            Geburtsdatum) fuer den Kandidaten, wird er nicht verworfen, sondern "Widerspruch: ..." vermerkt;
            so einer wird nie automatisch gewaehlt, steht aber in der Pruefliste (Altersangaben irren oft).
  Fallen    Frau mit dem Namen ihres Mannes und ohne Geburtsnamen: Ehename, Geburtsname unbekannt
            (ehename_erkennen); Verstorbene dann ueber den Mann suchen. Vater = Ehemann im Begraebnis:
            nur einer zaehlt. Geschwister weniger als MIN_GESCHWISTER_TAGE auseinander: anderes Paar.
            Ehepartner, der Elter, Kind oder Geschwister waere: eigene Person (nah_verwandt).
            Punkte: siehe die Konstanten unten; die Gruende werden als Klartext mitgefuehrt.
  Entscheidung entscheiden(kandidaten, schwelle) -> Stufe:
            sicher          ein Anker ueber den Namen hinaus und kein Zweiter innerhalb ABSTAND_SICHER
            wahrscheinlich  ueber der Schwelle, kein Zweiter innerhalb ABSTAND_KLAR
            unsicher        ueber der Schwelle, aber ein Zweiter liegt naeher als ABSTAND_KLAR
            neu             kein Kandidat ueber der Schwelle
            vorgabe         eine Kennung (Feld ref) hat entschieden
  Grundsatz Keine Eindeutigkeit -> offen lassen, dokumentiert. Bei Gleichstand wird nie geraten:
            eigene Person bzw. Familie, Stufe "neu" mit den Kandidaten als Alternativen und dem Grund
            "offen, ..."; das erscheint in der Pruefliste, ein Urteil dort gilt beim naechsten Lauf.
            Ebenso ein Veto gegen einen Kandidaten mit Anker. Jeder Ausschluss wird je Regel gezaehlt
            (famrecon ausschluesse). Begraebnis eines Kindes nur mit Anker an eine
            Taufe. Mutter mit widersprechendem Vornamen: Veto fuer diese Familie. Vetos bei einem
            Kandidaten mit Anker machen ihn unsicher statt ihn zu verwerfen.
  Mensch    entscheidung: Urteile aus der Pruefliste, an der Tabellenzeile festgemacht (Datei, Blatt,
            Zeile, Rolle), ueberleben jeden Lauf und gehen der Rechnung vor (von_hand).
            Kennungen (Einstellung kennungen): gleiche Kennung = dieselbe Person, Widerspruch -> Pruefliste.
  Ausgabe   schreiben(): Tabellen identitaet, familie, kind, zuordnung (je Nennung: Identitaet, Stufe,
            Punkte, Grund, Alternativen fuer die Pruefliste). Zuletzt familien_zusammenlegen().

Die Punkte und Vetos stammen aus einer Vorgaenger-Pipeline, die an rund 2.800 echten Eintraegen
eingestellt wurde, und sind seither an zwei handgepruefte Ortsfamilienbuecher gemessen
(Praezision und Vollstaendigkeit ueber 0,9; Kinder zu ueber 98 % bei den richtigen Eltern).
Jede Aenderung an Regeln wird gegen diese Bestaende und gegen beispiel/falkenrath.ged gemessen,
bevor sie bleibt (tests/test_messung.py haelt die Untergrenzen).
"""
import json
import re
from collections import Counter
from itertools import combinations

from . import beteiligte, normalform as nf, nummern

# Ausschluesse je Regel, je Lauf neu gezaehlt: alle Faelle, und die, bei denen der Vorname gepasst haette
# (dort entscheidet die Regel wirklich). Ergebnis in einstellung 'ausschluesse', Anzeige: famrecon ausschluesse.
AUSSCHLUSS, AUSSCHLUSS_TREFFER = Counter(), Counter()
_RELEVANT = [False]


def _aus(regel, relevant=None):
    """Ausschluss zaehlen und None liefern (fuer `return _aus(...)` in den Bewertungen)."""
    AUSSCHLUSS[regel] += 1
    if _RELEVANT[0] if relevant is None else relevant:
        AUSSCHLUSS_TREFFER[regel] += 1
    return None

# ---------------------------------------------------------------- Stellschrauben
# Alle Zahlen, an denen die Verknuepfung haengt. Mehr sollen es nicht werden: Was sich damit nicht
# ausdruecken laesst, ist ein Sonderfall und gehoert in die Pruefliste, nicht in eine neue Regel.
P_VORNAME, P_VORNAME_TEIL = 100, 70      # Vorname gleich / teilweise gleich (Details: normalform.vornamen_punkte)
P_GEB_EXAKT, P_GEB_JAHR, P_GEB_NAH = 100, 50, 30   # Geburtsdatum exakt / Jahr gleich / Jahr bis MAX_GEB_DIFF daneben
P_VATER, P_MUTTER, P_PARTNER, P_TOD_RV = 30, 50, 50, 200   # genannter Vater, Mutter, Ehepartner passt; Sterbedatum = Rueckverweis
P_NAME_EXAKT = 20                        # Nachname buchstabengleich (nicht nur lautgleich)
SCHWELLE, SCHWELLE_TOD, SCHWELLE_NIEDRIG = 100, 80, 50   # Mindestpunkte: allgemein / Verstorbene / Partner und Vorehen
ABSTAND_SICHER, ABSTAND_KLAR = 50, 30    # Vorsprung vor dem Zweiten: ab 50 "sicher", unter 30 "unsicher" (Gleichstand)
NUR_NAME = {"Vorname", "Vorname teils", "Heiratsalter"}   # Gruende, die allein keine Zuordnung tragen (siehe finde)
MAX_GEB_DIFF = 5                         # Jahre zwischen gerechneter (Alter) und belegter Geburt, sonst nicht dieselbe Person
ALTER_VATER = (16, 75)                   # plausibles Alter in der Rolle beim Ereignis; ausserhalb: ausgeschlossen
ALTER_MUTTER = (15, 50)
ALTER_EHE = (14, 80)
MAX_KINDERSPANNE = 22                    # Jahre zwischen erstem und letztem Kind einer Familie
ZWILLING = re.compile(r"zwilling|gemell", re.I)   # Vermerk im Eintrag: keine doppelte Taufe, sondern zwei Kinder
MIN_GESCHWISTER_TAGE = 210              # zwei Geburten einer Mutter liegen mindestens 7 Monate auseinander (Zwillinge: 2 Tage)
MAX_TOD_DIFF = 10                        # Tage: wer schon einen Begraebniseintrag hat, wird nicht noch einmal begraben


class Bestand:
    """Identitaeten und Familien im Speicher, nach Namensschluessel indiziert."""

    def __init__(self):
        self.idents, self.fams, self.kinder = {}, {}, {}
        self.by_schl = {}
        self.by_anfang = {}           # (erste zwei Buchstaben, Laenge//2) -> [ident]: fuer aehnliche Schreibungen
        self.fams_von = {}            # ident -> [familie] als Mann/Frau
        self.next_i = self.next_f = 1

    def neu_ident(self, p, pfad=None):
        """Neue Identitaet aus einer Nennung: Geburtsname wird Hauptname, der genannte Name dann Ehename; Lautschluessel und Vornamensform gleich mit; in die Namensindizes eintragen."""
        i = dict(id=self.next_i, geschlecht=p.get("geschlecht"), name=p.get("geburtsname") or p.get("name"),
                 vorname=p.get("vorname"), geburtsname=p.get("geburtsname"),
                 ehename=p.get("name") if p.get("geburtsname") else p.get("ehename_genannt"), unbekannt=int(bool(p.get("unbekannt"))),
                 geb=None, geb_praefix=None, tod=None, famc=None, pfade=[], ref=None, erwachsen_ab=None)
        i["name_schl"] = nf.koelner(i["name"]) or None
        i["vorname_kanon"] = nf.vorname_kanon(i["vorname"], i["geschlecht"]) or None
        self.next_i += 1
        self.idents[i["id"]] = i
        self._index(i)
        return i

    def _index(self, i):
        for s in {i["name_schl"], nf.koelner(i["ehename"]) or None} - {None}:
            self.by_schl.setdefault(s, []).append(i["id"])
        for n in {i["name"], i["ehename"]} - {None}:
            self.by_anfang.setdefault(self._anfang(n), []).append(i["id"])

    @staticmethod
    def _anfang(name):
        n = name.lower()
        return (n[:2], len(n) // 2)

    def name_setzen(self, i, name, geburtsname=None):
        """NN-Frau bekommt spaeter einen Namen: Index nachziehen."""
        i["name"] = geburtsname or name
        i["geburtsname"] = geburtsname or i["geburtsname"]
        i["name_schl"] = nf.koelner(i["name"]) or None
        i["unbekannt"] = 0
        self._index(i)

    def neu_fam(self, mann=None, frau=None, art="ehe", trauung=None, eintrag=None):
        """Neue Familie (art: ehe = Traueintrag, eltern = nur aus Taufen/Toden erschlossen); Mann und Frau in fams_von eintragen."""
        f = dict(id=self.next_f, mann=mann, frau=frau, art=art, tr=trauung, eintrag=eintrag, kinder=[])
        self.next_f += 1
        self.fams[f["id"]] = f
        for p in (mann, frau):
            if p:
                self.fams_von.setdefault(p, []).append(f["id"])
        return f

    def partner_setzen(self, f, rolle, ident):
        """Fehlenden Partner (NN-Frau, spaeter genannter Mann) in eine bestehende Familie setzen."""
        f[rolle] = ident
        self.fams_von.setdefault(ident, []).append(f["id"])

    def kind_setzen(self, f, ident):
        """Kind in die Familie haengen und famc der Identitaet setzen (eine Elternfamilie je Person)."""
        if ident not in f["kinder"]:
            f["kinder"].append(ident)
        self.idents[ident]["famc"] = f["id"]

    def kandidaten_name(self, name, schl, geschlecht=None):
        """Alle Identitaeten mit lautgleichem Nachnamen, dazu kleine Schreibvarianten (gleicher Anfang, aehnliche Laenge); Geschlecht muss passen, wenn beides bekannt."""
        ids = set(self.by_schl.get(schl or nf.koelner(name), []))
        # kleine Schreibdistanz ohne gleichen Schluessel (Bindermann/Bindemann): nur gleicher Anfang, aehnliche Laenge
        if name and len(name) >= 5:
            a, b = self._anfang(name)
            for bucket in ((a, b - 1), (a, b), (a, b + 1)):
                for i in self.by_anfang.get(bucket, []):
                    if i not in ids and (nf.namen_aehnlich(name, self.idents[i]["name"]) or nf.namen_aehnlich(name, self.idents[i]["ehename"])):
                        ids.add(i)
        return [self.idents[i] for i in ids if not geschlecht or not self.idents[i]["geschlecht"] or self.idents[i]["geschlecht"] == geschlecht]

    def zirkel(self, ident, fam):
        """Wuerde `ident` als Kind von `fam` sein eigener Vorfahre?"""
        vorfahren, offen = set(), [p for p in (fam["mann"], fam["frau"]) if p]
        while offen:
            cur = offen.pop()
            if cur in vorfahren:
                continue
            vorfahren.add(cur)
            famc = self.idents[cur]["famc"]
            if famc:
                offen += [p for p in (self.fams[famc]["mann"], self.fams[famc]["frau"]) if p]
        if ident in vorfahren:
            return True
        nach, offen = set(), [ident]
        while offen:
            cur = offen.pop()
            if cur in nach:
                continue
            nach.add(cur)
            for fid in self.fams_von.get(cur, []):
                offen += self.fams[fid]["kinder"]
        return bool({fam["mann"], fam["frau"]} & nach)

    def geb_jahr(self, i):
        """Geburtsjahr der Identitaet oder None."""
        return i["geb"][0] if i["geb"] else None


# ------------------------------------------------------------ Bewertung
def person_punkte(best, i, p, jahr, vater=None, mutter=None, partner=None, tod=None, vorname_pflicht=True, tot_erlaubt=False, alter=None, gegenueber=None):
    """Punkte fuer: Person p (Normalform) ist Identitaet i. -> (punkte, gruende) oder None bei Ausschluss.
    `alter` = (min, max): erlaubtes Alter der Identitaet beim Ereignisjahr (Vater bei Taufe, Brautleute ...).
    `gegenueber`: bei einer Trauung die andere Seite des Paares (fuer den Stand "ledig")."""
    punkte, gruende = 0, []
    konflikt = None                                           # Alterswiderspruch: Ausschluss, ausser ein harter Anker haelt dagegen
    vp = nf.vornamen_punkte(p.get("vorname_kanon"), i["vorname_kanon"])
    _RELEVANT[0] = bool(vp)                                   # Vorname passt: ein Ausschluss entscheidet hier wirklich
    if alter and jahr and best.geb_jahr(i) and not (alter[0] <= jahr - best.geb_jahr(i) <= alter[1]):
        konflikt = "Alter ausserhalb des Fensters der Rolle"
    if p.get("geschlecht") and i["geschlecht"] and p["geschlecht"] != i["geschlecht"]:
        return _aus("Geschlecht widerspricht")
    # Lebenslauf: wer schon als Erwachsener auftrat, kann nicht danach geboren sein (und umgekehrt)
    if p.get("geb") and i.get("erwachsen_ab") and p["geb"][0] > i["erwachsen_ab"] - ALTER_EHE[0]:
        konflikt = konflikt or "geboren nach erstem Auftreten als Erwachsener"
    # Trauung: Stand der Brautleute. "ledig" heisst nie verheiratet: wer schon eine Ehe hat, scheidet aus; eine nur aus
    # Taufen erschlossene Familie zaehlt, wenn ihr Partner nicht die andere Seite dieser Trauung ist (Kind vor der Hochzeit).
    # Ein bisheriger Ehepartner, der erst nach dieser Trauung stirbt, schliesst ebenfalls aus.
    if alter == ALTER_EHE and best.fams_von.get(i["id"]):
        ledig = nf.stand_art(p.get("stand")) == "ledig"
        for fid in best.fams_von[i["id"]]:
            f = best.fams[fid]
            pid = f["frau"] if f["mann"] == i["id"] else f["mann"]
            if pid and jahr and best.idents[pid]["tod"] and best.idents[pid]["tod"][0] and best.idents[pid]["tod"][0] > jahr:
                return _aus("bisheriger Ehepartner lebt bei der Trauung noch")
            if ledig and (f["art"] == "ehe" or not (pid and gegenueber and vater_passt(best.idents[pid], gegenueber))):
                konflikt = konflikt or "ledig, aber Kandidat hat schon eine Familie"
        if nf.stand_art(p.get("stand")) == "ehe":
            punkte += P_VORNAME_TEIL // 2; gruende.append("fruehere Ehe")   # verwitwet: eine bekannte Ehe spricht fuer ihn
    if jahr and best.geb_jahr(i) and p.get("pfad") not in ("kind", "verstorbener") and jahr - best.geb_jahr(i) < ALTER_EHE[0]:
        return _aus("juenger als 14 in einer Erwachsenenrolle")
    if jahr and best.geb_jahr(i) and p.get("pfad") == "verstorbener" and nf.stand_art(p.get("stand")) == "ehe" \
            and jahr - best.geb_jahr(i) < ALTER_EHE[0] and not (p.get("alter_tage") is not None and p["alter_tage"] < ALTER_EHE[0] * 365):
        return _aus("verheiratet oder verwitwet, aber juenger als 14")   # ausser das Alter sagt selbst: ein Kind (Stand verrutscht)
    # Geburtsname genannt ("Berger geb. Huber"): ist der Maedchenname des Kandidaten bekannt (Geburtsname, oder Name aus
    # einer Rolle, die ihn traegt: Braut, Taeufling), muss er passen; sonst traefe nur der Ehename zufaellig ihren Namen.
    if p.get("geburtsname") and i["name"] and (i["geburtsname"] or any(r in ("braut", "kind") for _e, r in i["pfade"])) \
            and not nf.namen_aehnlich(p["geburtsname"], i["geburtsname"] or i["name"]) \
            and not nf.namen_aehnlich(p["geburtsname"], i["name"]):
        return _aus("Geburtsname widerspricht")
    if tod and tod[0] and i.get("begraben") and abs(nf.tage_seit(tod) - nf.tage_seit(i["begraben"])) > MAX_TOD_DIFF:
        return _aus("schon begraben (anderes Sterbedatum)")
    if vp is None:
        if vorname_pflicht and p.get("vorname_kanon") and not i["vorname_kanon"] and not p.get("totgeburt"):
            return _aus("Kandidat ohne Vorname")
    elif vp == 0:
        return _aus("Vorname widerspricht")
    else:
        punkte += vp
        gruende.append("Vorname" if vp == 100 else "Vorname teils")
    if p.get("name") and i["name"] and p["name"].lower() == i["name"].lower():
        punkte += P_NAME_EXAKT
    if alter == ALTER_EHE and jahr and best.geb_jahr(i) and 18 <= jahr - best.geb_jahr(i) <= 32:
        punkte += 10; gruende.append("Heiratsalter")          # Zuenglein bei Namensvettern: der 23-Jaehrige vor dem 39-Jaehrigen
    gj = p.get("geb")[0] if p.get("geb") else None
    ij = best.geb_jahr(i)
    # Kind mit Alter in Tagen, Wochen oder Monaten: die gerechnete Geburt ist fast ein Datum. Passt die Taufe des
    # Kandidaten dazu, zaehlt das wie ein Geburtsdatum; liegt sie mehr als ein Jahr daneben, ist es ein
    # gleichnamiges Geschwister (Namensweitergabe). Dazwischen bleibt es beim Jahr: Altersangaben irren oft.
    if p.get("alter_tage") is not None and p["alter_tage"] < 2 * 365 and gj and p["geb"][1] and p["geb"][2] \
            and ij and i["geb"][1] and i["geb"][2]:
        d = abs(nf.tage_seit(p["geb"]) - nf.tage_seit(i["geb"]))
        if d > 365:
            return _aus("Geburt passt nicht zum Alter in Tagen (gleichnamiges Geschwister)")
        if d <= max(31, p["alter_tage"] // 4):
            punkte += P_GEB_EXAKT; gruende.append("Geburtsdatum")
            gj = ij = None                                    # schon bewertet
    if gj and ij:
        if p["geb"] == i["geb"] and p["geb"][1] and p["geb"][2]:
            punkte += P_GEB_EXAKT; gruende.append("Geburtsdatum")
        elif abs(gj - ij) <= 1:
            punkte += P_GEB_JAHR; gruende.append("Geburtsjahr")
        elif abs(gj - ij) <= MAX_GEB_DIFF:
            punkte += P_GEB_NAH
        else:
            konflikt = konflikt or "Geburt weicht mehr als 5 Jahre ab"
    if nach_dem_tod(i, p) and not tot_erlaubt:
        return _aus("handelt nach dem eigenen Tod")           # Braut, Braeutigam, Mutter, Vater: auf den Tag, auch mit Sterbevermerk
    if jahr and i["tod"] and i["tod"][0] and i["tod"][0] < jahr and not p.get("verstorben") and not tot_erlaubt \
            and p.get("pfad") not in HANDELND:
        if not (p.get("pfad") == "verstorbener" and not i.get("begraben") and jahr - i["tod"][0] <= 1):
            return _aus("schon tot")                          # Ausnahme: Rueckverweis ein Jahr daneben
    if jahr and ij and not (0 <= jahr - ij <= 100):
        return _aus("aelter als 100")
    if tod and tod[0] and i["tod"] and i["tod"] == tod:
        punkte += P_TOD_RV; gruende.append("Sterbedatum aus Rueckverweis")
    if vater and i["famc"]:
        v = best.fams[i["famc"]]["mann"]
        if v and vater_passt(best.idents[v], vater):
            punkte += P_VATER; gruende.append("Vater")
        elif v and vater.get("name") and not nf.namen_aehnlich(best.idents[v]["name"], vater.get("name")):
            return _aus("anderer Vater")
    if mutter and i["famc"]:
        m = best.fams[i["famc"]]["frau"]
        if m and mutter_passt(best.idents[m], mutter) >= P_MUTTER:
            punkte += P_MUTTER; gruende.append("Mutter")
    # Wer mit der genannten Mutter verheiratet ist, ist der Vater, nicht das Kind (Johannes 1768 vs. Sohn Johann 1795)
    eltern_p = mutter if i["geschlecht"] == "M" else vater
    if eltern_p and not partner:
        for fid in best.fams_von.get(i["id"], []):
            f = best.fams[fid]
            pid = f["frau"] if f["mann"] == i["id"] else f["mann"]
            if pid and vater_passt(best.idents[pid], eltern_p):
                return _aus("mit der genannten Mutter verheiratet (ist der Vater)")
    if partner:
        for fid in best.fams_von.get(i["id"], []):
            f = best.fams[fid]
            pid = f["frau"] if f["mann"] == i["id"] else f["mann"]
            if pid and vater_passt(best.idents[pid], partner):
                punkte += P_PARTNER; gruende.append("Ehepartner")
                break
    if konflikt:
        # Alter oder Geburt widersprechen. Ohne harten Anker ist das ein Ausschluss. Spricht ein Anker
        # (Ehepartner, Vater, Rueckverweis, Geburtsdatum) fuer die Person, bleibt sie als Kandidat mit
        # Widerspruch: nie automatisch gewaehlt, aber in der Pruefliste (Altersangaben irren oft).
        if not any(g in ("Ehepartner", "Vater", "Sterbedatum aus Rueckverweis", "Geburtsdatum") for g in gruende):
            return _aus(konflikt)
        _aus(konflikt + " (offen, Anker dagegen)", True)
        gruende.append("Widerspruch: " + konflikt)
    return punkte, gruende


# Wer in einem Eintrag selbst handelt, lebt an diesem Tag: Brautleute bei der Trauung, die Mutter bei der Geburt. Der Vater
# kann vor der Geburt gestorben sein (nachgeborenes Kind), aber nicht laenger als eine Schwangerschaft. Wert = Tage, die der
# Tod vor dem Ereignis liegen darf. Ein Sterbevermerk an der Nennung hebt das nicht auf: er gilt oft einem anderen in der
# Zelle ("Tochter des weil. ..."), und auch eine wirklich Verstorbene ("+ Mutter") starb nicht vor der Geburt.
HANDELND = {"braut": 0, "braeutigam": 0, "mutter": 0, "vater": 300}
UNGENAU = 30                                                  # nur das Taufdatum bekannt, oder Begraebnis statt Tod: Spielraum in Tagen


def nach_dem_tod(i, p, datum=None):
    """Handelt die Nennung p (Braut, Braeutigam, Mutter, Vater) nach dem Tod der Identitaet i? Auf den Tag gerechnet, wo
    beide Daten Monat und Tag haben; sonst nach Jahren (Vater: ein Jahr Spielraum)."""
    frist = HANDELND.get(p.get("pfad"))
    tod = i.get("tod")
    datum = datum or p.get("datum")
    if frist is None or not tod or not tod[0] or not datum or not datum[0]:
        return False
    if tod[1] and tod[2] and datum[1] and datum[2]:
        return nf.tage_seit(datum) - nf.tage_seit(tod) > frist + (0 if p.get("datum_genau") else UNGENAU)
    return datum[0] - tod[0] > (1 if frist else 0)


def vater_passt(i, p):
    """Genannter Vater/Partner p passt auf Identitaet i (Name aehnlich, Vorname nicht widerspruechlich).
    Ohne Nachname in der Nennung zaehlt nur der Vorname."""
    if p.get("name") and not nf.namen_aehnlich(i["name"], p["name"], i["name_schl"]) and not nf.namen_aehnlich(i["ehename"], p["name"]):
        return False
    vp = nf.vornamen_punkte(p.get("vorname_kanon"), i["vorname_kanon"])
    return vp is None or vp > 0


def widerspruch(i, p):
    """Echter Widerspruch zwischen Identitaet i und Nennung p: Nachname unaehnlich oder kein gemeinsamer Vornamensteil."""
    if p.get("name") and not p.get("unbekannt") and i["name"] and not i["unbekannt"] \
            and not nf.namen_aehnlich(i["name"], p["name"], i["name_schl"]) and not nf.namen_aehnlich(i["ehename"], p["name"]):
        return True
    return nf.vornamen_widerspruch(p.get("vorname_kanon"), i["vorname_kanon"])


def elter_passt(i, p):
    """Ist die Nennung p der Elternteil i, der schon in der Elternfamilie der Person steht? Die Familie ist durch die
    Person bestimmt, also genuegt, dass nichts deutlich widerspricht: ein Nachname (Geburts- oder Ehename, auch mit der
    Endung -in: Zittel/Zittlin) gleich genug, und Vornamen ohne Widerspruch oder mit gleichem Anfang in einem Teil
    (Carl/Carlo, Marianna/Maria Anna, Franz/Francois, Amandi/Amandus: Kirchenbuchformen desselben Namens)."""
    def stamm(n):
        n = n.lower()
        return n[:-2] if n.endswith("in") and len(n) >= 5 else n
    namen_p = {x for x in (None if p.get("unbekannt") else p.get("name"), p.get("geburtsname")) if x}
    namen_i = {x for x in (None if i["unbekannt"] else i["name"], i["ehename"], i["geburtsname"]) if x}
    if namen_p and namen_i and not any(nf.namen_aehnlich(x, y) or nf.namen_aehnlich(stamm(x), stamm(y)) for x in namen_p for y in namen_i):
        return False
    vp, vi = p.get("vorname_kanon"), i["vorname_kanon"]
    punkte = nf.vornamen_punkte(vp, vi)
    if punkte is None or punkte > 0:
        return True
    # Kirchenbuchform: jeder Vorname ausser Johann, Anna, Maria (die traegt fast jeder) hat ein Gegenstueck mit gleichem
    # Anfang; Johann Heinrich und Johann Friedrich sind zwei Maenner
    eigen_p = [x for x in vp.split() if x not in nf.FUELLNAMEN]
    eigen_i = [y for y in vi.split() if y not in nf.FUELLNAMEN]
    return bool(eigen_p) and bool(eigen_i) and len(eigen_p) == len(eigen_i) and all(
        len(x) >= 4 and any(len(y) >= 4 and x[:4] == y[:4] for y in eigen_i) for x in eigen_p)


def ehename_erkennen(frau, mann):
    """Frau mit dem Familiennamen ihres Mannes und ohne eigenen Geburtsnamen ("Anna, Kaspar Brenners Hausfrau",
    oder die Abschrift gab der Mutter den Namen des Vaters): der Name ist ihr Ehename, der Geburtsname unbekannt.
    Sonst haelt man ihn fuer den Geburtsnamen, sie findet ihre Trauung nicht und es entsteht eine zweite Familie."""
    if not frau or not mann or frau.get("geburtsname") or frau.get("unbekannt") or not frau.get("name") \
            or not mann.get("name") or not nf.namen_aehnlich(frau["name"], mann["name"]):
        return frau
    _aus("Name des Mannes bei der Frau als Ehename gelesen", True)
    return dict(frau, name=None, name_schl=None, unbekannt=1, ehename_genannt=frau["name"])


def nah_verwandt(best, a, b):
    """Sind die Identitaeten a und b Elter und Kind oder Geschwister? Dann sind sie kein Ehepaar."""
    def eltern(x):
        f = best.fams.get(x["famc"]) if x["famc"] else None
        return {f["mann"], f["frau"]} - {None} if f else set()
    return b["id"] in eltern(a) or a["id"] in eltern(b) or (a["famc"] is not None and a["famc"] == b["famc"])


def mutter_passt(i, p):
    """-> Punkte: 50 Name+Vorname, 30 NN-Frau mit gleichem Vornamen, 10 Mutter fehlt, -1 Veto bei Widerspruch.
    Ein anderer Vorname der Mutter (Margaretha gegen Anna Maria) ist ein Veto, auch wenn eine Seite NN heisst:
    sonst landen Kinder bei der falschen Frau desselben Mannes."""
    vp = nf.vornamen_punkte(p.get("vorname_kanon"), i["vorname_kanon"])
    if nf.vornamen_widerspruch(p.get("vorname_kanon"), i["vorname_kanon"]):
        return -1
    if p.get("unbekannt") or not p.get("name"):
        return P_MUTTER // 2 if vp and vp > 0 else 10
    if i["unbekannt"] or not i["name"]:
        return 30 if vp and vp > 0 else 10
    if nf.namen_aehnlich(i["name"], p["name"], i["name_schl"]) or nf.namen_aehnlich(i["ehename"], p["name"]):
        return P_MUTTER if (vp is None or vp > 0) else -1
    return -1


def entscheiden(kandidaten, schwelle):
    """kandidaten: [(ident, punkte, gruende)] -> (ident|None, stufe, punkte, grund, alternativen)."""
    # Reihenfolge: erst die Kandidaten ohne Widerspruch (nach Punkten), dann die mit Widerspruch (Alter oder Geburt passen
    # nicht, aber ein Anker spricht fuer sie). So wird ein Widerspruchskandidat nie der Beste, solange ein sauberer da ist.
    kandidaten = sorted((k for k in kandidaten if k[1] >= schwelle), key=lambda k: (any(g.startswith("Widerspruch") for g in k[2]), -k[1]))
    if not kandidaten:
        return None, "neu", 0, "", []
    best, punkte, gruende = kandidaten[0]
    zweiter = kandidaten[1][1] if len(kandidaten) > 1 else None
    anker = any(g in ("Geburtsdatum", "Geburtsjahr", "Vater", "Mutter", "Ehepartner", "Sterbedatum aus Rueckverweis") for g in gruende)
    if any(g.startswith("Widerspruch") for g in gruende):
        stufe = "unsicher"                                    # nur Kandidaten mit Widerspruch: offen lassen
    elif zweiter is not None and punkte - zweiter < ABSTAND_KLAR:
        stufe = "unsicher"
    elif anker and (zweiter is None or punkte - zweiter >= ABSTAND_SICHER):
        stufe = "sicher"
    else:
        stufe = "wahrscheinlich"
    alternativen = [[k[0]["id"], k[1], ", ".join(k[2])] for k in kandidaten[1:4]]
    return best, stufe, punkte, ", ".join(gruende), alternativen


# ------------------------------------------------------------- Durchlauf
def lade(con):
    """Alle Eintraege mit ihren Feldern und Nennungen aus der Projektdatei, chronologisch sortiert (Jahr, Monat, Tag; bei gleichem Datum Trauung vor Taufe vor Tod). Fehlende Monate/Tage zaehlen als Jahresmitte."""
    eintraege = {}
    for e in con.execute("SELECT id, register, jahr, monat, tag FROM eintrag"):
        eintraege[e["id"]] = dict(e) | {"personen": {}, "felder": {}}
    for f in con.execute("SELECT eintrag, name, wert FROM feld WHERE wert IS NOT NULL"):
        eintraege[f["eintrag"]]["felder"][f["name"]] = f["wert"]
    for p in con.execute("SELECT * FROM person"):
        d = dict(p)
        d["geb"] = (p["geburt_jahr"], p["geburt_monat"], p["geburt_tag"]) if p["geburt_jahr"] else None
        d["jahr"] = eintraege[p["eintrag"]]["jahr"]
        e = eintraege[p["eintrag"]]
        d["datum"] = (e["jahr"], e["monat"], e["tag"]) if e["jahr"] else None   # Tag des Ereignisses (Taufe: ersetzt durch die Geburt, wo bekannt)
        eintraege[p["eintrag"]]["personen"][p["pfad"]] = d
    return sorted(eintraege.values(), key=lambda e: (e["jahr"] or 9999, e["monat"] or 6, e["tag"] or 15,
                                                      {"ehe": 0, "taufe": 1, "tod": 2}[e["register"]]))


def verknuepfen(con, kennungen=None, _tod_eigen=frozenset()):
    """kennungen: Kennungen (Feld ref) als Vorgabe nutzen; None = Einstellung des Projekts.
    `_tod_eigen` (nur intern, zweiter Durchgang): Begraebnisse, die im ersten Durchgang nur ueber den Namen an eine Frau
    gehaengt wurden, die danach noch ein Kind bekam; sie bleiben eigene Personen."""
    if kennungen is None:
        r = con.execute("SELECT wert FROM einstellung WHERE name='kennungen'").fetchone()
        kennungen = bool(r and r["wert"] == "1")
    best = Bestand()
    nf.vornamen_laden(con)
    AUSSCHLUSS.clear(); AUSSCHLUSS_TREFFER.clear()
    offen = {}                        # familie_finden legt hier Gleichstaende ab, die Taufe dokumentiert sie
    ident_von_ref = {}                # Kennung -> ident_id (nur mit `kennungen`)
    zuordnungen = []                  # (person_id, ident_id, stufe, punkte, grund, alternativen)
    schluessel = {r["id"]: f"{r['datei']}|{r['blatt']}|{r['zeile']}|{r['pfad']}" for r in con.execute(
        "SELECT p.id, q.datei, q.blatt, e.zeile, p.pfad FROM person p JOIN eintrag e ON e.id=p.eintrag JOIN quelle q ON q.id=e.quelle")}
    person_von_schluessel = {v: k for k, v in schluessel.items()}
    entsch, gleich_mit = {}, {}
    for r in con.execute("SELECT schluessel, art, ziel FROM entscheidung"):
        if r["schluessel"] in person_von_schluessel:
            entsch[person_von_schluessel[r["schluessel"]]] = (r["art"], person_von_schluessel.get(r["ziel"]))
            if r["art"] == "gleich" and r["ziel"] in person_von_schluessel:   # gilt in beiden Richtungen: wer zuerst verarbeitet wird, ist das Ziel
                gleich_mit.setdefault(person_von_schluessel[r["ziel"]], []).append(person_von_schluessel[r["schluessel"]])
    ident_von_person = {}             # fuer Entscheidungen "gleich wie Nennung X"
    tod_fraglich = set()              # Begraebnis ohne Anker, dem ein eigenes Kind der Frau folgt: im zweiten Durchgang eigene Person

    def merke(p, i, stufe="neu", punkte=0, grund="", alt=None):
        """Zuordnung festhalten: Nennung p gehoert zu Identitaet i (Stufe, Punkte, Grund, Alternativen); Kennung und erstes Erwachsenenjahr der Identitaet nachziehen."""
        if p and i:
            zuordnungen.append((p["id"], i["id"], stufe, punkte, grund, json.dumps(alt or [], ensure_ascii=False)))
            i["pfade"].append((p["eintrag"], p["pfad"]))
            ident_von_person[p["id"]] = i["id"]
            if p["pfad"] not in ("kind", "verstorbener") and p.get("jahr"):   # Vater, Braut, Partner ...: hier erwachsen
                i["erwachsen_ab"] = min(i["erwachsen_ab"] or 9999, p["jahr"])
            if kennungen and p.get("ref") and not i["ref"]:
                i["ref"] = p["ref"]
                ident_von_ref[p["ref"]] = i["id"]

    def ref_passt(i, p):
        """Mit Kennungen: eine Identitaet mit fremder Kennung kommt fuer p nicht in Frage."""
        return not kennungen or not p or not p.get("ref") or i["ref"] in (None, p["ref"])

    def vorgabe_fuer(p):
        """Die Identitaet, die p laut Kennung sein muss, oder None."""
        if kennungen and p and p.get("ref") and p["ref"] in ident_von_ref:
            return best.idents[ident_von_ref[p["ref"]]]
        return None

    def von_hand(p):
        """Entscheidung aus der Pruefliste: (ident|None, stufe) oder None, wenn keine vorliegt."""
        e = entsch.get(p["id"]) if p else None
        if p and p["id"] in _tod_eigen and not e:
            return (None, "neu", 0, "offen, nur der Name passt, und die Namensgleiche bekommt danach noch ein Kind: eigene Person", [])
        for q in gleich_mit.get(p["id"], []) if p else []:
            if q in ident_von_person:
                return (best.idents[ident_von_person[q]], "sicher", 999, "von Hand bestaetigt", [])
        if not e:
            return None
        if e[0] == "neu":
            return (None, "neu", 0, "von Hand: eigene Person", [])
        if e[0] == "gleich" and e[1] in ident_von_person:
            return (best.idents[ident_von_person[e[1]]], "sicher", 999, "von Hand bestaetigt", [])
        return None

    def finde(p, jahr, geschlecht=None, schwelle=SCHWELLE, raten=False, **ctx):
        """raten=False: bei Gleichstand keine Wahl (eigene Person, Kandidaten fuer die Pruefliste);
        raten=True: den Besten nehmen, Stufe unsicher (wird nicht mehr benutzt: offen lassen ist der Grundsatz)."""
        hand = von_hand(p)
        if hand:
            return [], hand
        vorgabe = vorgabe_fuer(p)
        ueber_mann = p and ctx.get("partner") and ctx["partner"].get("name") \
            and (p.get("ehename_genannt") or (not p.get("name") and not p.get("geburtsname")))   # "Anna Magdalena, Stuchs Wittib"
        if not p or (not p.get("name") and not p.get("geburtsname") and not ueber_mann):
            return [], ((vorgabe, "vorgabe", 999, "Kennung " + p["ref"], []) if vorgabe else (None, "neu", 0, "", []))
        kand = []
        if ueber_mann:                    # nur Ehename bekannt: die Ehefrauen der Maenner, die zum genannten Ehemann passen
            for m in best.kandidaten_name(ctx["partner"]["name"], ctx["partner"].get("name_schl"), "M"):
                if not vater_passt(m, ctx["partner"]):
                    continue
                for fid in best.fams_von.get(m["id"], []):
                    w = best.fams[fid]["frau"] if best.fams[fid]["mann"] == m["id"] else None
                    if w and ref_passt(best.idents[w], p) and not any(k[0]["id"] == w for k in kand):
                        r = person_punkte(best, best.idents[w], p, jahr, **ctx)
                        if r:
                            kand.append((best.idents[w], r[0], r[1]))
        for name in dict.fromkeys(x for x in (p.get("name"), p.get("geburtsname")) if x):   # feste Reihenfolge (eine Menge wechselt sie je Lauf)
            for i in best.kandidaten_name(name, nf.koelner(name), geschlecht or p.get("geschlecht")):
                if not vorgabe and not ref_passt(i, p):     # mit Vorgabe zaehlen alle: die Rechnung soll widersprechen duerfen
                    continue
                r = person_punkte(best, i, p, jahr, **ctx)
                if r and not any(k[0]["id"] == i["id"] for k in kand):
                    kand.append((i, r[0], r[1]))
        ergebnis = entscheiden(kand, schwelle)
        # Nur der Name (Vorname, Nachname, allenfalls Heiratsalter) und kein Anker: fuer Brautleute reicht das nicht, wenn der
        # Kandidat schon eine Ehe hat und nichts die Witwerschaft belegt. Das waere eine zweite Ehe allein aus dem Namen, der
        # haeufigste Fehler an einem Register ohne Alter (gemessen am Familienbuch desselben Autors: 20 von 47 falschen
        # Paaren). Beleg der Witwerschaft: Stand "verwitwet" im Akt oder der Tod des bisherigen Ehepartners vor dieser Trauung.
        # Gilt nur, wenn das Register den Stand der Brautleute fuehrt (dann ist ein fehlender Stand eine Aussage); ohne
        # Standspalte (Simulation, Buergerregister) bleibt alles beim Alten. Eine Familie nur aus Taufen mit der anderen Seite
        # dieser Trauung (Kind vor der Hochzeit) zaehlt nicht als Ehe. Offen heisst: eigene Person, Kandidat in die Pruefliste.
        if ergebnis[1] == "wahrscheinlich" and not vorgabe and p.get("pfad") in ("braeutigam", "braut") and p["pfad"] in stand_gefuehrt:
            i, _st, punkte, grund, alt = ergebnis
            if set(grund.split(", ")) <= NUR_NAME:
                ehen = []
                for fid in best.fams_von.get(i["id"], []):
                    f = best.fams[fid]
                    q = f["frau"] if f["mann"] == i["id"] else f["mann"]
                    if f["art"] != "ehe" and q and ctx.get("gegenueber") and vater_passt(best.idents[q], ctx["gegenueber"]):
                        continue                               # Kind vor der Hochzeit mit demselben Partner
                    ehen.append(q)
                verwitwet = nf.stand_art(p.get("stand")) == "ehe" or any(
                    q and best.idents[q]["tod"] and best.idents[q]["tod"][0] and best.idents[q]["tod"][0] < jahr for q in ehen)
                if ehen and not verwitwet:
                    _aus("nur der Name: zweite Ehe ohne Beleg der Witwerschaft", True)
                    ergebnis = (None, "neu", 0, f"offen, nur der Name ({grund}) und schon eine Ehe, Witwerschaft nicht belegt; Kandidat siehe Alternativen",
                                [[i["id"], punkte, grund]] + alt)
        if ergebnis[1] == "unsicher" and not vorgabe and not raten:
            # Gleichstand (Namensvettern ohne weiteren Anker): nicht raten. Eigene Person, Kandidaten in die
            # Pruefliste; eine Entscheidung dort zieht alle spaeteren Nennungen der Familie mit.
            i, _st, punkte, grund, alt = ergebnis
            _aus("offen: zwei Personen passen gleich gut", True)
            ergebnis = (None, "neu", 0, f"offen, unentschieden zwischen {len(alt) + 1} Kandidaten: {grund}", [[i["id"], punkte, grund]] + alt)
        if vorgabe:                       # Kennung entscheidet; widerspricht die Rechnung deutlich, in die Pruefliste
            i, stufe, punkte, grund, alt = ergebnis
            if i is not None and i["id"] != vorgabe["id"]:
                return kand, (vorgabe, "unsicher", 999, f"Kennung {p['ref']}; Rechnung spricht für [{i['id']}]: {grund}",
                              [[i["id"], punkte, grund]] + alt)
            return kand, (vorgabe, "vorgabe", 999, "Kennung " + p["ref"], [])
        return kand, ergebnis

    def person_oder_neu(p, jahr, geschlecht=None, schwelle=SCHWELLE, raten=False, **ctx):
        """Nennung suchen (finde) oder neue Identitaet anlegen; die Zuordnung wird in jedem Fall gemerkt."""
        if not p:
            return None
        kand, (i, stufe, punkte, grund, alt) = finde(p, jahr, geschlecht, schwelle, raten, **ctx)
        if i is None:
            i = best.neu_ident(p)
            if geschlecht and not i["geschlecht"]:
                i["geschlecht"] = geschlecht               # Ehepartner: Gegenstueck des Verstorbenen
        merke(p, i, stufe, punkte, grund, alt)
        return i

    def eltern_anbinden(kind_i, vater_p, mutter_p, jahr, art="eltern"):
        """Genannte Eltern einer Person: passende Familie suchen oder anlegen, Kind einhaengen.
        `jahr` ist das Ereignisjahr; das Geburtsjahr des Kindes wird daraus geschaetzt, wenn es fehlt."""
        if not vater_p and not mutter_p:
            return None
        kind_jahr = best.geb_jahr(kind_i) or (jahr - 25)
        f = familie_finden(vater_p, mutter_p, kind_jahr, kind_name=kind_i["name"], grob=not best.geb_jahr(kind_i))
        if f is None:
            v = person_oder_neu(vater_p, jahr, "M", schwelle=SCHWELLE) if vater_p else None
            m = person_oder_neu(mutter_p, jahr, "F", schwelle=SCHWELLE) if mutter_p else None
            f = best.neu_fam(v["id"] if v else None, m["id"] if m else None, art=art)
        if not best.zirkel(kind_i["id"], f):
            best.kind_setzen(f, kind_i["id"])
        return f

    def eltern_zuordnen(kind_i, vater_p, mutter_p, jahr):
        """Genannte Eltern einer Person, die vielleicht schon eine Elternfamilie hat (aus der Taufe). Ohne Elternfamilie:
        eltern_anbinden. Mit Elternfamilie: jede Nennung dem Elternteil dort zuordnen, wenn sie ihm nicht widerspricht
        (dann tragen Beruf, Herkunft und Namensform dieses Eintrags zu ihm bei); fehlt der Elternteil dort, ihn suchen
        oder anlegen und einsetzen; widerspricht sie, eigene Person, offen, mit dem Elternteil als Alternative. So
        bleibt keine Nennung ohne Person (sonst fehlte, was der Eintrag ueber die Eltern sagt)."""
        if not vater_p and not mutter_p:
            return
        if not kind_i["famc"]:
            eltern_anbinden(kind_i, vater_p, mutter_p, jahr)
            return
        f = best.fams[kind_i["famc"]]
        for p, rolle, g in ((vater_p, "mann", "M"), (mutter_p, "frau", "F")):
            if not p:
                continue
            pid = f[rolle]
            if von_hand(p):                               # Urteil aus der Pruefliste geht vor
                person_oder_neu(p, jahr, g)
            elif pid and elter_passt(best.idents[pid], p) and ref_passt(best.idents[pid], p):
                elter = best.idents[pid]
                merke(p, elter, "sicher", SCHWELLE, "Elternteil der Elternfamilie (aus einem anderen Eintrag)")
                gn = p.get("geburtsname")                 # nur ein echter Geburtsname: "geb. NN." laesst sie unbekannt
                if rolle == "frau" and elter["unbekannt"] and gn and not re.fullmatch(r"N\.?\s*N?\.?", gn.strip()):
                    best.name_setzen(elter, p["name"], gn)
            elif pid is None:
                elter = person_oder_neu(p, jahr, g, schwelle=SCHWELLE)
                if elter["id"] != kind_i["id"] and not nah_verwandt(best, kind_i, elter):
                    best.partner_setzen(f, rolle, elter["id"])
            else:
                _aus("genannter Elternteil widerspricht der Elternfamilie", True)
                elter = best.neu_ident(p)
                elter["geschlecht"] = elter["geschlecht"] or g
                merke(p, elter, "neu", 0, "offen, widerspricht dem Elternteil der Elternfamilie aus einem anderen Eintrag",
                      [[pid, 0, "Elternteil der Elternfamilie"]])

    def familie_finden(vater_p, mutter_p, jahr, kind_name=None, grob=False, geburt=None):
        """Familie, in der vater_p Mann ist (und mutter_p nicht widerspricht). None, wenn keine passt.
        `geburt` (Jahr, Monat, Tag) des Taeuflings: ein Geschwister weniger als MIN_GESCHWISTER_TAGE daneben
        (und kein Zwilling) heisst, es ist ein anderes Paar gleichen Namens."""
        if not vater_p or not vater_p.get("name"):
            return None
        if von_hand(vater_p) or von_hand(mutter_p):          # Urteil zu Vater oder Mutter: die Einzelsuche (finde) folgt ihm
            return None
        kand = []
        vorgabe = vorgabe_fuer(vater_p)
        for i in ([vorgabe] if vorgabe else best.kandidaten_name(vater_p["name"], vater_p.get("name_schl"), "M")):
            if not ref_passt(i, vater_p):
                continue
            r = person_punkte(best, i, vater_p, jahr, vorname_pflicht=True, tot_erlaubt=grob, alter=None if grob else ALTER_VATER)
            if vorgabe and not r:
                r = (SCHWELLE, ["Kennung"])
            if not r or any(g.startswith("Widerspruch") for g in r[1]):      # als Vater einer Familie nur ohne Widerspruch
                continue
            ij = best.geb_jahr(i)
            if ij and not grob and not (ALTER_VATER[0] <= jahr - ij <= ALTER_VATER[1]):
                continue
            for fid in best.fams_von.get(i["id"], []):
                f = best.fams[fid]
                if f["mann"] != i["id"]:
                    continue
                punkte = r[0]
                gruende = list(r[1])
                if f["frau"] and jahr and best.idents[f["frau"]]["tod"] and best.idents[f["frau"]]["tod"][0] \
                        and (best.idents[f["frau"]]["tod"][0] < jahr - 1
                             or (mutter_p and mutter_p.get("pfad") == "mutter" and nach_dem_tod(best.idents[f["frau"]], mutter_p))):
                    # Die Mutter dieser Taufe passt zur Ehefrau, deren Begraebnis nur am Namen haengt: dann ist das
                    # Begraebnis das einer Namensgleichen, nicht die Taufe die einer zweiten Frau.
                    fi = best.idents[f["frau"]]
                    if mutter_p and mutter_p.get("pfad") == "mutter" and fi.get("tod_ohne_anker") \
                            and nach_dem_tod(fi, mutter_p) and mutter_passt(fi, mutter_p) >= P_MUTTER:
                        tod_fraglich.add(fi["tod_ohne_anker"])
                    _aus("Ehefrau vor der Taufe gestorben", True)
                    continue
                if mutter_p:
                    mp = mutter_passt(best.idents[f["frau"]], mutter_p) if f["frau"] else 10
                    if mp < 0 or (f["frau"] and not ref_passt(best.idents[f["frau"]], mutter_p)):
                        _aus("Mutter widerspricht", True)
                        continue
                    if f["frau"] and vorgabe_fuer(mutter_p) is not None and vorgabe_fuer(mutter_p)["id"] != f["frau"]:
                        continue
                    punkte += mp
                    if mp >= P_MUTTER:
                        gruende.append("Mutter")
                if f["tr"] and f["tr"][0] and jahr and f["tr"][0] > jahr:
                    _aus("Trauung nach der Taufe", True)
                    continue
                if geburt and geburt[1] and geburt[2] and any(
                        best.idents[k]["geb"] and best.idents[k]["geb"][1] and best.idents[k]["geb"][2]
                        and 2 < abs(nf.tage_seit(best.idents[k]["geb"]) - nf.tage_seit(geburt)) < MIN_GESCHWISTER_TAGE
                        for k in f["kinder"]):
                    _aus("Geschwister zu dicht (kein Zwilling): anderes Paar", True)
                    continue
                kj = [best.geb_jahr(best.idents[k]) for k in f["kinder"]]
                kj = [k for k in kj if k]
                spanne = MAX_KINDERSPANNE + (15 if grob else 0)
                if kj and (jahr - min(kj) > spanne or min(kj) - jahr > spanne):
                    _aus("Kinderspanne ueberschritten", True)
                    continue
                if kind_name and any(nf.namen_aehnlich(best.idents[k]["name"], kind_name) for k in f["kinder"]):
                    punkte += 20; gruende.append("Geschwister")
                kand.append((f, punkte, gruende))
        # bei gleichen Punkten zuerst die juengere Ehe (ein Witwer lebt mit der zweiten Frau)
        kand.sort(key=lambda k: (-k[1], -((k[0]["tr"] or (0,))[0] or 0), -k[0]["id"]))
        gleichstand = [k for k in kand[1:] if kand[0][1] - k[1] < ABSTAND_KLAR and k[0]["id"] != kand[0][0]["id"]]
        if kand and kand[0][1] >= SCHWELLE and gleichstand:
            # Zwei Familien passen gleich gut: NICHT raten. Die Taufe bekommt eine eigene Elternfamilie, und die
            # Nennung, an der es haengt, geht dokumentiert in die Pruefliste (Stufe neu mit Alternativen).
            # Derselbe Mann mit zwei Frauen -> die Mutter ist offen; verschiedene Maenner -> der Vater (finde).
            alle = [kand[0]] + gleichstand
            offen["grund"] = "offen, zwei Ehen passen gleich gut: " + ", ".join(
                f"F{k[0]['id']}" + (f" (Trauung {k[0]['tr'][0]})" if k[0]["tr"] and k[0]["tr"][0] else "") for k in alle)
            offen["frauen"] = [[k[0]["frau"], k[1], ", ".join(k[2])] for k in alle if k[0]["frau"]]
            offen["gleicher_mann"] = len({k[0]["mann"] for k in alle}) == 1
            _aus("offen: zwei Familien passen gleich gut", True)
            return None
        if kand and kand[0][1] >= SCHWELLE:
            f = kand[0][0]
            merke(vater_p, best.idents[f["mann"]], "sicher" if "Mutter" in kand[0][2] else "wahrscheinlich", kand[0][1], ", ".join(kand[0][2]),
                  [[k[0]["mann"], k[1], ", ".join(k[2])] for k in kand[1:4] if k[0]["mann"] != f["mann"]])
            if mutter_p:
                if f["frau"]:
                    fi = best.idents[f["frau"]]
                    if fi["unbekannt"] and mutter_p.get("name") and not mutter_p.get("unbekannt"):
                        best.name_setzen(fi, mutter_p["name"], mutter_p.get("geburtsname"))
                    merke(mutter_p, fi, "wahrscheinlich", kand[0][1], "ueber den Mann")
                else:
                    m = best.neu_ident(mutter_p)
                    best.partner_setzen(f, "frau", m["id"])
                    merke(mutter_p, m)
            return f
        return None

    # Welche Rollen das Register mit Stand fuehrt (ledig, verwitwet ...): nur dort ist ein fehlender Stand eine Aussage
    stand_gefuehrt = {r[0] for r in con.execute("SELECT DISTINCT pfad FROM person WHERE stand IS NOT NULL AND stand<>''")}
    doppel = {}                       # taufe_schluessel -> (Familie, Kind, Eintrag) der ersten Taufe

    def taufe_schluessel(e, kind_p, vater_p, mutter_p):
        """Schluessel einer Taufe zum Erkennen eines zweiten Eintrags derselben Taufe, oder None (zu wenig Angaben):
        volles Datum (Geburt, sonst Taufe), Vorname und Nachname des Kindes, Eltern nach Lautschluessel und Vorname."""
        if not kind_p or not kind_p.get("vorname_kanon") or not (vater_p or mutter_p):
            return None
        d = kind_p.get("geb") or ((e["jahr"], e["monat"], e["tag"]) if e["jahr"] else None)
        if not d or not all(d):
            return None
        def teil(p):                                  # unbekannter Name oder Vorname (NN): nur "genannt, unbekannt"
            if not p:
                return None
            return (p.get("name_schl"), p.get("vorname_kanon")) if p.get("name_schl") and p.get("vorname_kanon") else "?"
        eltern = (teil(vater_p), teil(mutter_p))
        if not any(isinstance(x, tuple) for x in eltern):   # mindestens ein Elternteil mit Namen und Vornamen
            return None
        # die Mutter nur, ob genannt: ihr Name wird beim Vergleich mit Toleranz geprueft (mutter_gleich), denn die
        # zweite Abschrift schreibt ihn oft anders ("Kerner"/"Kernerin", "Walburga"/"Walpurga")
        return (tuple(d), kind_p["vorname_kanon"], kind_p.get("name_schl"), eltern[0], bool(mutter_p))

    def mutter_gleich(a, b):
        """Dieselbe Mutter in zwei Abschriften derselben Taufe? Nachname aehnlich (namen_aehnlich, auch -in) und
        Vornamen gleich bis auf eine kleine Schreibdistanz."""
        if not a or not b:
            return not a and not b
        na, nb = (re.split(r"[\s(]", (x.get("name") or "").strip())[0] for x in (a, b))   # "Kerner (Körner)" -> Kerner
        if not na and not nb:                         # beide ohne Nachnamen (NN): nur die Vornamen
            pass
        elif not na or not nb:
            return False
        nb_ohne = re.sub(r"(?i)in$", "", nb); na_ohne = re.sub(r"(?i)in$", "", na)
        if na and not (nf.namen_aehnlich(na, nb, a.get("name_schl"), b.get("name_schl")) or (na_ohne and na_ohne.lower() == nb_ohne.lower())):
            return False
        va, vb = a.get("vorname_kanon") or "", b.get("vorname_kanon") or ""
        if va == vb or nf.levenshtein(va, vb) <= 2:
            return True
        ta, tb = (re.findall(r"[^\s.]+\.?", (x.get("vorname") or "").lower()) for x in (a, b))   # abgekuerzt: "Mar. Walb."
        return len(ta) == len(tb) > 0 and all(x.rstrip(".") and y.rstrip(".") and (x.rstrip(".") == y.rstrip(".") or
                   (x.endswith(".") and y.startswith(x.rstrip("."))) or (y.endswith(".") and x.startswith(y.rstrip("."))))
                   for x, y in zip(ta, tb))

    # ---- der Durchlauf: ein Eintrag nach dem anderen, chronologisch, alle Register gemischt
    for e in lade(con):
        P, jahr = e["personen"], e["jahr"] or 0
        if e["register"] == "taufe":                      # Taufe: Elternfamilie finden oder anlegen, Kind einhaengen
            vater_p, mutter_p, kind_p = P.get("vater"), ehename_erkennen(P.get("mutter"), P.get("vater")), P.get("kind")
            # Dieselbe Taufe zweimal eingetragen (etwa im Register der ehelichen und dem der unehelichen Kinder): gleiches
            # volles Datum, gleiches Kind, gleiche Eltern, aber ein anderes Kirchenbuch (Feld kb) -> dieselben Personen, keine
            # zweite Familie. Im selben Buch sind das Zwillinge gleichen Namens; "Zwilling" im Eintrag schliesst ebenfalls aus.
            # Nie gegen ein Urteil.
            dkey = taufe_schluessel(e, kind_p, vater_p, mutter_p)
            kb = (e["felder"].get("kb") or "").strip()
            if dkey and dkey in doppel and kb and doppel[dkey][3] and kb != doppel[dkey][3] and mutter_gleich(doppel[dkey][4], mutter_p) \
                    and not ZWILLING.search(" ".join(str(e["felder"].get(x) or "") for x in ("bemerkung", "kind_vorname"))) \
                    and not any(p and (von_hand(p) or vorgabe_fuer(p)) for p in (kind_p, vater_p, mutter_p)):
                f0, k0, eid0, _kb0, _m0 = doppel[dkey]
                grund = f"dieselbe Taufe wie Eintrag {eid0} (Datum, Kind und Eltern gleich)"
                merke(kind_p, best.idents[k0], "sicher", 999, grund)
                if vater_p and f0["mann"]:
                    merke(vater_p, best.idents[f0["mann"]], "sicher", 999, grund)
                if mutter_p and f0["frau"]:
                    merke(mutter_p, best.idents[f0["frau"]], "sicher", 999, grund)
                _aus("Taufe doppelt eingetragen: an die erste gehaengt", True)
                continue
            offen.clear()
            geburt = (kind_p or {}).get("geb") or ((e["jahr"], e["monat"], e["tag"]) if e["jahr"] else None)
            for x in (vater_p, mutter_p):                 # Eltern handeln am Tag der Geburt, nicht der Taufe
                if x and (kind_p or {}).get("geb"):
                    x["datum"], x["datum_genau"] = kind_p["geb"], True
            f = familie_finden(vater_p, mutter_p, jahr, geburt=geburt)
            if f is None:
                v = person_oder_neu(vater_p, jahr, "M", alter=ALTER_VATER, partner=mutter_p) if vater_p else None
                m = None
                hand_m = von_hand(mutter_p) if mutter_p else None
                if hand_m and hand_m[0]:                       # Urteil: diese Ehefrau, auch bei "N., Catharina"
                    m = hand_m[0]; merke(mutter_p, m, hand_m[1], hand_m[2], hand_m[3])
                elif mutter_p and not mutter_p.get("unbekannt"):
                    m = person_oder_neu(mutter_p, jahr, "F", alter=ALTER_MUTTER, partner=vater_p)
                elif mutter_p:
                    m = best.neu_ident(mutter_p)
                    if offen.get("gleicher_mann") and offen.get("frauen") and not hand_m:
                        merke(mutter_p, m, "neu", 0, offen["grund"], offen["frauen"])   # offen: welche Ehefrau?
                    else:
                        merke(mutter_p, m)
                vorhanden = next((best.fams[x] for x in best.fams_von.get(v["id"], []) if v and m
                                  and best.fams[x]["mann"] == v["id"] and best.fams[x]["frau"] == m["id"]), None) if v and m else None
                f = vorhanden or best.neu_fam(v["id"] if v else None, m["id"] if m else None, art="eltern")
            # Eltern der Mutter (manche Register nennen sie): als deren Elternfamilie, auch wenn die Familie schon gefunden
            # war und die Mutter noch keine Elternfamilie hat
            if f["frau"] and (P.get("mutter_vater") or P.get("mutter_mutter")):
                eltern_zuordnen(best.idents[f["frau"]], P.get("mutter_vater"), P.get("mutter_mutter"), jahr)
            if kind_p:
                vorgabe = vorgabe_fuer(kind_p)
                k = vorgabe or best.neu_ident(kind_p)
                rv = nf.datum_zerlegen(e["felder"].get("sterbe_datum_rv"))
                ab = kind_p["geb"] or ((e["jahr"], e["monat"], e["tag"]) if e["jahr"] else None)
                if rv and ab and nf.tage_seit(rv) < nf.tage_seit(ab):
                    _aus("Rueckverweis: Tod vor Geburt oder Taufe, nicht uebernommen", True)
                    rv = None
                if rv:
                    k["tod"] = rv
                best.kind_setzen(f, k["id"])
                if dkey and dkey not in doppel and not ZWILLING.search(" ".join(str(e["felder"].get(x) or "") for x in ("bemerkung", "kind_vorname"))):
                    doppel[dkey] = (f, k["id"], e["id"], kb, mutter_p)
                if vorgabe and (k["geb"] or k["famc"] not in (None, f["id"])):   # zweite Taufe auf eine Kennung: Tippfehler?
                    merke(kind_p, k, "unsicher", 999, f"Kennung {kind_p['ref']}; Rechnung spricht für eine neue Person: schon getauft {k['geb'][0] if k['geb'] else ''}", [])
                else:
                    merke(kind_p, k, "vorgabe" if vorgabe else "neu", 999 if vorgabe else 0, "Kennung " + kind_p["ref"] if vorgabe else "")
                # ohne Geburtsdatum gilt das Taufdatum als Geburt (Tage danach): sonst fehlt der Anker fuers Begraebnis
                k["geb"] = k["geb"] or kind_p["geb"] or nf.datum_zerlegen(e["felder"].get("tauf_datum"))
        elif e["register"] == "ehe":                     # Trauung: Brautleute finden, Eltern anbinden, Familie anlegen
            if e["felder"].get("ereignis") == "scheidung" and P.get("braeutigam") and P.get("braut"):
                # Scheidung: zuerst die Familie des Paares (Mann passt, Frau passt); die Suche nach einzelnen Personen schloesse
                # sie aus, weil beide schon verheiratet sind. Ohne passende Familie weiter wie eine Trauung (unten).
                f = familie_finden(P["braeutigam"], P["braut"], jahr, grob=True)
                if f and f["frau"] and mutter_passt(best.idents[f["frau"]], P["braut"]) >= P_MUTTER:
                    grund = "Scheidung: Paar dieser Familie"
                    merke(P["braeutigam"], best.idents[f["mann"]], "wahrscheinlich", SCHWELLE, grund)
                    merke(P["braut"], best.idents[f["frau"]], "wahrscheinlich", SCHWELLE, grund)
                    f.setdefault("scheidungen", []).append(e["id"])
                    continue
            paar = {}
            for rolle, g in (("braeutigam", "M"), ("braut", "F")):
                p = P.get(rolle)
                if not p:
                    continue
                vater_p, mutter_p = P.get(f"{rolle}_vater"), ehename_erkennen(P.get(f"{rolle}_mutter"), P.get(f"{rolle}_vater"))
                vorehe_p = P.get(f"{rolle}_vorehe")
                if vorehe_p:                                  # Witwe mit dem Namen des ersten Mannes oder ohne Namen: dessen Frau
                    p = ehename_erkennen(p, vorehe_p)
                kand, (i, stufe, punkte, grund, alt) = finde(p, jahr, g, vater=vater_p, mutter=mutter_p, alter=ALTER_EHE, partner=vorehe_p,
                                                             gegenueber=P.get("braut" if rolle == "braeutigam" else "braeutigam"))
                if i is None:
                    i = best.neu_ident(p)
                merke(p, i, stufe, punkte, grund, alt)
                # Genannte Eltern anbinden, auch bei einer gefundenen Person, wenn sie noch keine Elternfamilie hat (der
                # Taeufling von 1700 bekommt sie erst hier); hat sie schon eine, bleibt die (Taufe ist der staerkere Beleg), die Nennungen gehen an deren Eltern (eltern_zuordnen).
                if vater_p or mutter_p:
                    eltern_zuordnen(i, vater_p, mutter_p, jahr)
                if p.get("geburtsname") and not i["geburtsname"]:
                    best.name_setzen(i, p["name"], p["geburtsname"])
                if vorehe_p:
                    vi = person_oder_neu(vorehe_p, jahr, "F" if g == "M" else "M", schwelle=SCHWELLE_NIEDRIG, tot_erlaubt=True)
                    mann, frau = (vi["id"], i["id"]) if g == "F" else (i["id"], vi["id"])
                    # die Vorehe nur einmal anlegen: ist das Paar schon eine Familie (aus Taufen oder einer frueheren Trauung), keine zweite
                    if not any(best.fams[x]["mann"] == mann and best.fams[x]["frau"] == frau for x in best.fams_von.get(mann, [])):
                        best.neu_fam(mann, frau, art="ehe")
                paar[rolle] = i
            if paar and e["felder"].get("ereignis") == "scheidung":
                # Scheidung: an die Familie des Paares (die mit Traueintrag zuerst), sonst eine Familie ohne Trauung
                m_id, w_id = paar.get("braeutigam", {}).get("id"), paar.get("braut", {}).get("id")
                fams = [best.fams[fid] for fid in best.fams_von.get(m_id, []) if m_id and w_id and best.fams[fid]["frau"] == w_id]
                f = next((x for x in fams if x["eintrag"]), None) or (fams[0] if fams else best.neu_fam(m_id, w_id, art="ehe"))
                f.setdefault("scheidungen", []).append(e["id"])
            elif paar:
                m_id, w_id = paar.get("braeutigam", {}).get("id"), paar.get("braut", {}).get("id")
                tr = (e["jahr"], e["monat"], e["tag"]) if e["jahr"] else None
                vorhanden = next((best.fams[fid] for fid in best.fams_von.get(m_id, []) if m_id and w_id
                                  and best.fams[fid]["frau"] == w_id and best.fams[fid]["eintrag"] is None), None)
                if vorhanden:                                 # Kinder vor der Trauung getauft: dieselbe Familie
                    vorhanden.update(art="ehe", tr=tr, eintrag=e["id"])
                else:
                    best.neu_fam(m_id, w_id, art="ehe", trauung=tr, eintrag=e["id"])
        else:                                             # Begraebnis: Verstorbenen finden, Vetos, Partner, Eltern
            p = P.get("verstorbener")
            if not p:
                continue
            vater_p, partner_p = P.get("verstorbener_vater"), P.get("verstorbener_ehepartner")
            mutter_p = ehename_erkennen(P.get("verstorbener_mutter"), vater_p)
            tod = (e["jahr"], e["monat"], e["tag"]) if e["jahr"] else None
            stand_art = nf.stand_art(p.get("stand"))
            kind = (p.get("alter_tage") is not None and p["alter_tage"] < 15 * 365) or (p.get("geb") and jahr and jahr - p["geb"][0] < 15)
            # Derselbe Mann als Vater und als Ehemann genannt (Abschreibfehler): nur einer kann es sein. Kind oder
            # ledig -> Vater, verheiratet/verwitwet -> Ehemann, sonst keiner (sonst heiratet der Vater die Tochter).
            if vater_p and partner_p and vater_p.get("vorname_kanon") and vater_p.get("vorname_kanon") == partner_p.get("vorname_kanon") \
                    and nf.namen_aehnlich(vater_p.get("name"), partner_p.get("name")):
                _aus("Begraebnis: Vater und Ehepartner gleich genannt", True)
                if kind or stand_art in ("kind", "ledig"):
                    partner_p = None
                elif stand_art == "ehe":
                    vater_p = None
                else:
                    vater_p = partner_p = None
            if p.get("geschlecht") != "M" and partner_p:   # "Anna, Kaspar Brenners Hausfrau": Brenner ist ihr Ehename
                p = ehename_erkennen(p, partner_p)
            kand, (i, stufe, punkte, grund, alt) = finde(p, jahr, None, SCHWELLE_TOD, vater=vater_p, mutter=mutter_p,
                                                        partner=partner_p, tod=tod, vorname_pflicht=not p.get("totgeburt"))
            # Totgeburt / Kind ohne Vornamen: ueber Eltern und Jahr an ein ebenso namenloses Kind (genau eines), sonst
            # nur mit Geburtsdatum oder Rueckverweis. Ein benannter Taeufling ist nicht "das Kind NN" desselben Jahres.
            if (p.get("totgeburt") or not p.get("vorname")) and vater_p:
                namenlos = []
                for fi in best.fams.values():
                    if fi["mann"] and vater_passt(best.idents[fi["mann"]], vater_p):
                        for kid in fi["kinder"]:
                            ki = best.idents[kid]
                            if ki["geb"] and ki["geb"][0] == e["jahr"] and (p.get("totgeburt") or not ki["vorname"]) and not ki.get("begraben"):
                                namenlos.append(ki)
                if len(namenlos) == 1 and (i is None or not any(g in grund for g in ("Geburtsdatum", "Rueckverweis"))):
                    i, stufe, punkte, grund, alt = namenlos[0], "sicher", 150, "Eltern und Jahr, ohne Vornamen", []
                elif i is not None and i["vorname"] and not p.get("vorname") and not any(g in grund for g in ("Geburtsdatum", "Rueckverweis")):
                    _aus("Begraebnis ohne Vornamen: benannter Taeufling nur mit Datum", True)
                    alt = [[i["id"], punkte, grund]] + alt
                    i, stufe, punkte, grund = None, "neu", 0, "Kind ohne Vornamen; Kandidaten siehe Alternativen"
            anker = any(g in grund for g in ("Geburtsjahr", "Geburtsdatum", "Rueckverweis", "Vater", "Mutter", "Ehepartner"))
            # Vetos nach Hollerbach: ledig -> genannter Vater darf dem Vater der Familie nicht widersprechen;
            # verheiratet/verwitwet -> ein Partner muss passen. Nur echter Widerspruch zaehlt (Johann Philipp
            # gegen Philipp Jakob ist keiner). Mit Anker wird der Fall unsicher und geht in die Pruefliste,
            # statt still eine zweite Person zu erzeugen.
            if i is not None and not (kennungen and p.get("ref") and i["ref"] == p["ref"]):    # eine Kennung schlaegt Vetos
                veto = None
                if stand_art == "ledig" and vater_p and i["famc"] and best.fams[i["famc"]]["mann"] \
                        and widerspruch(best.idents[best.fams[i["famc"]]["mann"]], vater_p):
                    veto = "ledig, genannter Vater widerspricht"
                elif stand_art == "ehe" and partner_p and best.fams_von.get(i["id"]) and "Ehepartner" not in grund:
                    partner_ids = [best.fams[fid]["frau"] if best.fams[fid]["mann"] == i["id"] else best.fams[fid]["mann"] for fid in best.fams_von[i["id"]]]
                    if all(widerspruch(best.idents[pid], partner_p) for pid in partner_ids if pid):
                        veto = "verheiratet, kein Partner passt"
                if veto:
                    _aus("Begraebnis: " + veto, True)
                    if anker:                                 # offen lassen, dokumentiert: Kandidat als Alternative
                        alt = [[i["id"], punkte, f"{grund}; Veto: {veto}"]] + alt
                        i, stufe, punkte, grund = None, "neu", 0, f"offen, Veto: {veto}"
                    else:
                        i = None
            # Begraebnis eines Kindes: nur mit Anker (Geburt, Vater, Rueckverweis) an eine Taufe; bei zwei gleich guten
            # Taufen (Zwillinge, Namenswiederholung) nie von selbst. Sonst eigene Person, Kandidaten fuer die Pruefliste.
            if i is not None and kind and (not anker or stufe == "unsicher") and not (kennungen and p.get("ref")):
                _aus("Begraebnis: Kind ohne klaren Anker an eine Taufe", True)
                alt = [[i["id"], punkte, grund]] + alt
                i, stufe, punkte, grund = None, "neu", 0, "Kind ohne klaren Anker; Kandidaten siehe Alternativen"
            if i is None:
                i = best.neu_ident(p)
            merke(p, i, stufe, punkte, grund, alt)
            if not i["geb"] and p.get("geb"):         # vor der Elternsuche: ohne Geburtsjahr sucht sie grob (auch tote Vaeter)
                i["geb"], i["geb_praefix"] = p["geb"], p.get("geburt_praefix")
            # Genannte Eltern anbinden, auch bei einer gefundenen Person ohne Elternfamilie (z. B. nur aus einer Trauung bekannt)
            if vater_p or mutter_p:
                eltern_zuordnen(i, vater_p, mutter_p, (i["geb"][0] if i.get("geb") else jahr))
            if tod:
                i["tod"] = i["begraben"] = tod                # begraben: nur aus einem Begraebniseintrag, nicht aus Rueckverweisen
                i["tod_ohne_anker"] = p["id"] if stufe == "wahrscheinlich" and not anker else None
            if not i["geb"] and p.get("geb"):
                i["geb"], i["geb_praefix"] = p["geb"], p.get("geburt_praefix")
            if partner_p:
                pg = "F" if i["geschlecht"] == "M" else "M" if i["geschlecht"] == "F" else None
                vorhanden = None
                for fid in best.fams_von.get(i["id"], []):
                    f = best.fams[fid]
                    pid = f["frau"] if f["mann"] == i["id"] else f["mann"]
                    if pid and vater_passt(best.idents[pid], partner_p) and ref_passt(best.idents[pid], partner_p):
                        vorhanden = best.idents[pid]
                        merke(partner_p, vorhanden, "sicher", P_PARTNER, "Ehepartner des Verstorbenen")
                        break
                if not vorhanden:
                    pi = person_oder_neu(partner_p, jahr, pg, schwelle=SCHWELLE_NIEDRIG, tot_erlaubt=True)
                    if pi and nah_verwandt(best, i, pi):     # Elter, Kind oder Geschwister ist kein Ehepartner: eigene Person
                        _aus("Ehepartner waere Elter, Kind oder Geschwister", True)
                        zuordnungen[:] = [z for z in zuordnungen if z[0] != partner_p["id"]]
                        pi = best.neu_ident(partner_p)
                        pi["geschlecht"] = pi["geschlecht"] or pg
                        merke(partner_p, pi, "neu", 0, "offen, der gefundene Kandidat ist Elter, Kind oder Geschwister")
                    if pi:
                        mann, frau = (i["id"], pi["id"]) if i["geschlecht"] == "M" else (pi["id"], i["id"])
                        best.neu_fam(mann, frau, art="ehe")
    if tod_fraglich - _tod_eigen:                     # zweiter Durchgang: diese Begraebnisse bleiben eigene Personen
        return verknuepfen(con, kennungen, _tod_eigen | tod_fraglich)
    jahre = {e["id"]: e["jahr"] for e in lade(con)}
    identitaeten_zusammenlegen(best, zuordnungen, jahre)
    familien_zusammenlegen(best)
    person_von = {(r["eintrag"], r["pfad"]): r["id"] for r in con.execute("SELECT id, eintrag, pfad FROM person")}
    verschieden = [(person_von_schluessel[r["a"]], person_von_schluessel[r["b"]]) for r in con.execute("SELECT a, b FROM verschieden")
                   if r["a"] in person_von_schluessel and r["b"] in person_von_schluessel]
    gleichzeitige_ehen_trennen(best, zuordnungen, person_von, [(p, e[1]) for p, e in entsch.items() if e[0] == "gleich" and e[1]], verschieden)
    kind_abtrennen(best, zuordnungen, person_von, verschieden)
    con.execute("INSERT OR REPLACE INTO einstellung(name, wert) VALUES ('ausschluesse', ?)",
                (json.dumps({r: [AUSSCHLUSS[r], AUSSCHLUSS_TREFFER[r]] for r in AUSSCHLUSS}, ensure_ascii=False),))
    schreiben(con, best, zuordnungen)
    beteiligte.zuordnen(con)                      # Paten und Zeugen, nur eindeutige; aendert keine Familie
    return best, zuordnungen


def vereinbar(best, a, b, jahre):
    """Koennen die Identitaeten a und b derselbe Mensch sein? Namen aehnlich oder eine Seite unbekannt, Vornamen nicht
    widerspruechlich, Geburt hoechstens MAX_GEB_DIFF Jahre auseinander, Tod gleich oder nur einmal bekannt, nicht zwei
    Taufen, nicht zwei Begraebnisse, nicht zwei Trauungen, keiner nach dem Tod des anderen genannt, nicht nah verwandt."""
    if a["geschlecht"] and b["geschlecht"] and a["geschlecht"] != b["geschlecht"]:
        return False
    if a["name"] and b["name"] and not (a["unbekannt"] or b["unbekannt"]) and not nf.namen_aehnlich(a["name"], b["name"], a["name_schl"]) \
            and not nf.namen_aehnlich(a["ehename"], b["name"]) and not nf.namen_aehnlich(b["ehename"], a["name"]):
        return False
    if nf.vornamen_widerspruch(a["vorname_kanon"], b["vorname_kanon"]) or nf.vornamen_punkte(a["vorname_kanon"], b["vorname_kanon"]) == 0:
        return False
    ga, gb = best.geb_jahr(a), best.geb_jahr(b)
    if ga and gb and abs(ga - gb) > MAX_GEB_DIFF:
        return False
    if a["tod"] and b["tod"] and a["tod"][0] != b["tod"][0]:
        return False
    rollen = Counter(r for i in (a, b) for _e, r in i["pfade"])
    if rollen["kind"] > 1 or rollen["verstorbener"] > 1 or rollen["braut"] + rollen["braeutigam"] > 1:
        return False
    for x, y in ((a, b), (b, a)):
        if x["tod"] and x["tod"][0] and any((jahre.get(e) or 0) > x["tod"][0] for e, _r in y["pfade"]):
            return False
    return not nah_verwandt(best, a, b)


def identitaeten_zusammenlegen(best, zuordnungen, jahre):
    """Nachlese nach dem Durchlauf: Zwei Ehepartner derselben Person, die einander nicht widersprechen (vereinbar), sind
    eine. So finden die Frau aus der Trauung und die "NN, Anna Maria" aus den Taufen desselben Mannes zusammen, wenn die
    Taufen sie nur mit Vornamen nennen. Die Zuordnungen und Alternativen werden auf die bleibende Identitaet umgeschrieben."""
    ersetzt = {}
    def ziel(x):
        while x in ersetzt:
            x = ersetzt[x]
        return x
    geaendert = True
    while geaendert:
        geaendert = False
        for pid in list(best.idents):
            if pid in ersetzt or pid not in best.idents:
                continue
            partner = []
            for fid in list(best.fams_von.get(pid, [])):
                f = best.fams.get(fid)
                if not f:
                    continue
                q = f["frau"] if f["mann"] == pid else f["mann"]
                if q and q not in partner:
                    partner.append(q)
            partner = [q for q in partner if q in best.idents and q not in ersetzt]
            # nur bei gegenseitiger Eindeutigkeit: a ist der einzige Partner, der zu b passt, und b der einzige zu a.
            # Passt "N., Catharina" zu zwei Ehefrauen (Burckhardt und Haas), bleibt sie offen, wie die Pruefliste es zeigt.
            passend = {b: [a for a in partner if a != b and vereinbar(best, best.idents[a], best.idents[b], jahre)] for b in partner}
            # Ebenso eine geschlossene Gruppe: mehrere Partner, die alle zueinander passen und zu keinem ausserhalb (dieselbe
            # Frau, bei jeder Taufe neu angelegt, weil schon zwei gleichnamige da waren). Je Durchgang ein Paar, dann neu pruefen.
            for b in sorted(partner, reverse=True):
                gruppe = set(passend[b]) | {b}
                if len(gruppe) > 1 and all(set(passend[g]) | {g} == gruppe for g in gruppe) and all(g in best.idents for g in gruppe):
                    a = min(gruppe)
                    _aus("Nachlese: zwei Ehepartner derselben Person sind eine", True)
                    _verschmelzen(best, a, b)
                    ersetzt[b] = a
                    geaendert = True
    if ersetzt:
        for n, z in enumerate(zuordnungen):
            alt = json.loads(z[5]) if z[5] else []
            zuordnungen[n] = (z[0], ziel(z[1]), z[2], z[3], z[4], json.dumps([[ziel(x[0])] + x[1:] for x in alt], ensure_ascii=False))
    # Offen gelassene Nennungen, deren Kandidaten jetzt eine Person sind (drei "Barbara, Vogelgesangs Frau" wurden eine):
    # die eigene Person geht in diesen Kandidaten auf, wenn nichts dagegen spricht.
    for n, z in enumerate(zuordnungen):
        alt = json.loads(z[5]) if z[5] else []
        kand = {x[0] for x in alt if x[0] in best.idents}
        if z[2] == "neu" and len(alt) > 1 and len(kand) == 1 and z[1] in best.idents and "Veto" not in (z[4] or ""):
            a, b = kand.pop(), z[1]
            if a != b and vereinbar(best, best.idents[a], best.idents[b], jahre):
                _aus("Nachlese: offene Kandidaten sind eine Person", True)
                _verschmelzen(best, a, b)
                ersetzt[b] = a
                for m, y in enumerate(zuordnungen):
                    if y[1] == b:
                        zuordnungen[m] = (y[0], a, "wahrscheinlich", alt[0][1], "Nachlese: die Kandidaten sind eine Person; " + (y[4] or ""), "[]")


def _verschmelzen(best, a, b):
    """Identitaet b in a aufgehen lassen: Familien, Kinder, Nennungen, fehlende Angaben."""
    ia, ib = best.idents[a], best.idents[b]
    for fid in best.fams_von.pop(b, []):
        f = best.fams[fid]
        for rolle in ("mann", "frau"):
            if f[rolle] == b:
                f[rolle] = a
        best.fams_von.setdefault(a, []).append(fid)
    for f in best.fams.values():
        if b in f["kinder"]:
            f["kinder"] = [a if k == b else k for k in f["kinder"]] if a not in f["kinder"] else [k for k in f["kinder"] if k != b]
    ia["pfade"] += ib["pfade"]                     # (famc anderer Personen zeigt auf Familien, nicht auf b: nichts umzubiegen)
    for k in ("name", "vorname", "geburtsname", "ehename", "geb", "geb_praefix", "tod", "famc", "ref", "geschlecht", "begraben"):
        if not ia.get(k) and ib.get(k):
            ia[k] = ib[k]
    if ia["unbekannt"] and not ib["unbekannt"] and ib["name"]:
        ia["name"], ia["name_schl"], ia["unbekannt"] = ib["name"], ib["name_schl"], 0
    if ib.get("erwachsen_ab"):
        ia["erwachsen_ab"] = min(ia["erwachsen_ab"] or 9999, ib["erwachsen_ab"])
    ia["name_schl"] = nf.koelner(ia["name"]) or None
    ia["vorname_kanon"] = nf.vorname_kanon(ia["vorname"], ia["geschlecht"]) or None
    del best.idents[b]


def familien_zusammenlegen(best):
    """Zwei Familien mit demselben Mann und derselben Frau sind eine: Kinder zusammenfuehren,
    die mit Traueintrag behalten. Entsteht, wenn Taufen und Trauung sich nicht gefunden haben."""
    nach_paar = {}
    for f in list(best.fams.values()):
        if f["mann"] and f["frau"]:
            nach_paar.setdefault((f["mann"], f["frau"]), []).append(f)
    for paar, liste in nach_paar.items():
        if len(liste) < 2:
            continue
        liste.sort(key=lambda f: (f["eintrag"] is None, f["id"]))
        ziel = liste[0]
        for f in liste[1:]:
            for k in f["kinder"]:
                best.kind_setzen(ziel, k)
            ziel.setdefault("scheidungen", []).extend(f.get("scheidungen", []))
            for p in paar:
                best.fams_von[p] = [x for x in best.fams_von.get(p, []) if x != f["id"]]
            del best.fams[f["id"]]


def gleichzeitige_ehen_trennen(best, zuordnungen, person_von, von_hand_gleich=(), von_hand_verschieden=()):
    """Nachlese: Wer in denselben Jahren Kinder mit zwei klar verschiedenen Ehepartnern haette, ist nicht eine Person,
    sondern zwei gleichen Namens. Die Familie, die spaeter beginnt, bekommt eine eigene Identitaet; deren Nennungen
    stehen als offen mit dem bisherigen Kandidaten in der Pruefliste. Ein Urteil von Hand (eine Nennung der Familie ist
    dieser Person gleichgesetzt) geht vor: die Familie bleibt bei ihr.

    Ebenso eine Mutter mit zwei Geburten in zwei Familien, die weniger als MIN_GESCHWISTER_TAGE auseinanderliegen (keine
    Zwillinge): das sind zwei Frauen, gleich wie die Maenner heissen; auch wenn die zweite Familie keinen Vater nennt.

    Klar verschieden: beide Partner mit Namen, Nachnamen nicht aehnlich und Vornamen ohne gemeinsamen Teil.
    Dieselben Jahre: die Geburtsjahre der Kinder beider Familien greifen ineinander. Ein Witwer, dessen zweite
    Familie im Jahr des letzten Kindes der ersten beginnt oder spaeter, bleibt eine Person. Getrennt wird nur eine
    Familie ohne Traueintrag (nur aus Taufen erschlossen): dort haengt die Gleichsetzung allein am Namen.
    `person_von`: {(eintrag, pfad): nennung}; `von_hand_gleich`: Paare von Nennungen, die ein Urteil gleichsetzt.

    `von_hand_verschieden`: Paare von Nennungen, die ein Urteil trennt (Tabelle `verschieden`). Stehen sie als Vater oder
    Mutter in zwei Familien derselben Person, bekommt die spaetere Familie eine eigene Identitaet, gleich wie die Partner
    heissen, ob die Jahre ineinandergreifen und ob es einen Traueintrag gibt; auch eine Familie ohne Partner (ledige
    Mutter). Diese Nennungen sind danach nicht offen, sondern entschieden."""
    hand = {frozenset(p) for p in von_hand_verschieden}
    def jahre(f):
        j = [best.geb_jahr(best.idents[k]) for k in f["kinder"] if k in best.idents]
        j = [x for x in j if x]
        return (min(j), max(j)) if j else None

    def verschieden(a, b):
        if not a or not b or a == b:
            return False
        a, b = best.idents[a], best.idents[b]
        if a["unbekannt"] or b["unbekannt"] or not a["name"] or not b["name"]:
            return False
        if nf.namen_aehnlich(a["name"], b["name"], a["name_schl"], b["name_schl"]) \
                or nf.namen_aehnlich(a["ehename"], b["name"]) or nf.namen_aehnlich(b["ehename"], a["name"]):
            return False
        return nf.vornamen_widerspruch(a["vorname_kanon"], b["vorname_kanon"])

    def geburten(f):
        g = [best.idents[k]["geb"] for k in f["kinder"] if k in best.idents]
        return [nf.tage_seit(d) for d in g if d and d[0] and d[1] and d[2]]

    def zu_dicht(f, g):
        return any(2 < abs(a - b) < MIN_GESCHWISTER_TAGE for a in geburten(f) for b in geburten(g))

    zeile = {z[0]: n for n, z in enumerate(zuordnungen)}
    for rolle, gegen, als in (("mann", "frau", "vater"), ("frau", "mann", "mutter")):
        for x in sorted(best.idents):
            if x not in best.idents:
                continue
            fams = [best.fams[fid] for fid in dict.fromkeys(best.fams_von.get(x, [])) if fid in best.fams and best.fams[fid][rolle] == x]
            fams = sorted(((jahre(f), f) for f in fams if (f[gegen] or hand or rolle == "frau") and jahre(f)), key=lambda t: (t[0], t[1]["id"]))
            bleibt = fams[:1]

            def nennungen(f):                              # Nennungen von x als Vater bzw. Mutter in den Eintraegen dieser Familie
                st = {(e, als if pf == "kind" else f"{pf}_{als}") for k in f["kinder"] if k in best.idents for e, pf in best.idents[k]["pfade"]}
                return {person_von.get(s) for s in st if s in best.idents[x]["pfade"]} - {None}

            for (von, bis), f in fams[1:]:
                getrennt = bool(hand) and any(frozenset((a, b)) in hand for a in nennungen(f) for _s, g in bleibt for b in nennungen(g))
                dicht = not getrennt and rolle == "frau" and not f["eintrag"] and any(g[gegen] != f[gegen] and zu_dicht(f, g) for _s, g in bleibt)
                if not getrennt and not dicht and (f["eintrag"] or not f[gegen]
                                                   or not any(v < bis and von < b and verschieden(g[gegen], f[gegen]) for (v, b), g in bleibt)):
                    bleibt.append(((von, bis), f))
                    continue
                alt = best.idents[x]
                stellen = {(e, als if pf == "kind" else f"{pf}_{als}") for k in f["kinder"] if k in best.idents for e, pf in best.idents[k]["pfade"]}
                eigene = {person_von.get(st) for st in stellen if st in alt["pfade"]}
                if not getrennt and any((a in eigene) != (b in eigene) and zuordnungen[zeile[a]][1] == x == zuordnungen[zeile[b]][1]
                                        for a, b in von_hand_gleich if a in zeile and b in zeile):
                    bleibt.append(((von, bis), f))             # ein Urteil sagt: dieselbe Person; es geht der Rechnung vor
                    continue
                neu = best.neu_ident(dict(geschlecht=alt["geschlecht"], name=alt["name"], vorname=alt["vorname"], geburtsname=alt["geburtsname"],
                                          ehename_genannt=alt["ehename"] if not alt["geburtsname"] else None, unbekannt=alt["unbekannt"]))
                neu["ehename"] = alt["ehename"]
                f[rolle] = neu["id"]
                best.fams_von[x] = [fid for fid in best.fams_von.get(x, []) if fid != f["id"]]
                best.fams_von.setdefault(neu["id"], []).append(f["id"])
                _aus("Nachlese: von Hand getrennt, zwei Personen" if getrennt
                     else "Nachlese: zwei Geburten einer Mutter zu dicht in zwei Familien, zwei Personen" if dicht
                     else "Nachlese: gleichzeitig Kinder mit zwei verschiedenen Ehepartnern, zwei Personen", True)
                for st in stellen:
                    if st not in alt["pfade"]:
                        continue
                    alt["pfade"].remove(st)
                    neu["pfade"].append(st)
                    n = zeile.get(person_von.get(st))
                    if n is not None and zuordnungen[n][1] == x:
                        z = zuordnungen[n]
                        if getrennt:
                            zuordnungen[n] = (z[0], neu["id"], "neu", 0, "von Hand: nicht dieselbe Person wie in der anderen Familie", "[]")
                            continue
                        zuordnungen[n] = (z[0], neu["id"], "neu", 0, "offen, Veto: zwei Geburten in weniger als sieben Monaten in zwei Familien; Kandidat siehe Alternativen" if dicht
                                          else "offen, Veto: in denselben Jahren Kinder mit zwei verschiedenen Ehepartnern; Kandidat siehe Alternativen",
                                          json.dumps([[x, z[3], z[4] or "gleicher Name"]], ensure_ascii=False))


def kind_abtrennen(best, zuordnungen, person_von, von_hand_verschieden):
    """Urteil von Hand "nicht dieselbe Person" zwischen einem Geburts- oder Taufeintrag (Rolle kind) und einer spaeteren
    Nennung als Erwachsener: das Kind wird eine eigene Person mit seiner Geburt und seinen Eltern; der Erwachsene behaelt
    alle uebrigen Nennungen und seine Familien, aber weder Geburtsdatum noch Elternfamilie."""
    stelle = {v: k for k, v in person_von.items()}
    zeile = {z[0]: n for n, z in enumerate(zuordnungen)}
    for a, b in von_hand_verschieden:
        if a not in zeile or b not in zeile or a not in stelle or b not in stelle:
            continue
        if stelle[b][1] == "kind":
            a, b = b, a
        x = zuordnungen[zeile[a]][1]
        if stelle[a][1] != "kind" or stelle[b][1] == "kind" or zuordnungen[zeile[b]][1] != x or x not in best.idents:
            continue
        alt = best.idents[x]
        if stelle[a] not in alt["pfade"]:
            continue
        neu = best.neu_ident(dict(geschlecht=alt["geschlecht"], name=alt["name"], vorname=alt["vorname"], geburtsname=alt["geburtsname"],
                                  ehename_genannt=None, unbekannt=alt["unbekannt"]))
        neu["geb"], neu["geb_praefix"], neu["famc"] = alt["geb"], alt["geb_praefix"], alt["famc"]
        alt["geb"], alt["geb_praefix"], alt["famc"] = None, None, None
        if neu["famc"] in best.fams:
            best.fams[neu["famc"]]["kinder"] = [neu["id"] if k == x else k for k in best.fams[neu["famc"]]["kinder"]]
        alt["pfade"].remove(stelle[a])
        neu["pfade"].append(stelle[a])
        z = zuordnungen[zeile[a]]
        zuordnungen[zeile[a]] = (z[0], neu["id"], "neu", 0, "von Hand: nicht dieselbe Person wie der spaeter Genannte", "[]")
        _aus("Nachlese: von Hand getrennt, Kind ist nicht der spaeter Genannte", True)


def schreiben(con, best, zuordnungen):
    """Ergebnis in die Projektdatei: identitaet, familie, kind werden ersetzt, zuordnung je Nennung mit Stufe, Punkten, Grund und Alternativen (JSON) fuer die Pruefliste.
    Personen und Familien behalten dabei die Nummern des vorigen Laufs, soweit sie wiederzuerkennen sind (nummern.py)."""
    pi, pf = nummern.zuordnen(con, best, zuordnungen)
    P = (lambda x: pi.get(x, x) if x else x) if pi else (lambda x: x)
    F = (lambda x: pf.get(x, x) if x else x) if pf else (lambda x: x)
    if pi:
        zuordnungen[:] = [(z[0], P(z[1]), z[2], z[3], z[4], json.dumps([[P(a[0])] + list(a[1:]) for a in json.loads(z[5])], ensure_ascii=False)
                           if isinstance(z[5], str) and z[5] not in ("", "[]") else z[5]) for z in zuordnungen]
    con.execute("DELETE FROM zuordnung"); con.execute("DELETE FROM kind"); con.execute("DELETE FROM scheidung"); con.execute("DELETE FROM familie"); con.execute("DELETE FROM identitaet")
    for i in best.idents.values():
        g = i["geb"] or (None, None, None)
        t = i["tod"] or (None, None, None)
        con.execute("INSERT INTO identitaet(id, geschlecht, name, vorname, name_schl, vorname_kanon, geburtsname, ehename, unbekannt, "
                    "geb_jahr, geb_monat, geb_tag, geb_praefix, tod_jahr, tod_monat, tod_tag, famc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (P(i["id"]), i["geschlecht"], i["name"], i["vorname"], i["name_schl"], i["vorname_kanon"], i["geburtsname"], i["ehename"],
                     i["unbekannt"], g[0], g[1], g[2], i["geb_praefix"], t[0], t[1], t[2], F(i["famc"])))
    for f in best.fams.values():
        tr = f["tr"] or (None, None, None)
        con.execute("INSERT INTO familie(id, mann, frau, trauung_eintrag, tr_jahr, tr_monat, tr_tag, art) VALUES (?,?,?,?,?,?,?,?)",
                    (F(f["id"]), P(f["mann"]), P(f["frau"]), f["eintrag"], tr[0], tr[1], tr[2], f["art"]))
        con.executemany("INSERT OR IGNORE INTO kind(familie, ident) VALUES (?,?)", [(F(f["id"]), P(k)) for k in f["kinder"]])
        con.executemany("INSERT OR IGNORE INTO scheidung(familie, eintrag) VALUES (?,?)", [(F(f["id"]), x) for x in f.get("scheidungen", [])])
    con.executemany("INSERT OR REPLACE INTO zuordnung(person, ident, stufe, punkte, grund, alternativen) VALUES (?,?,?,?,?,?)", zuordnungen)
    con.commit()
    nummern.merken(con)


def person_schluessel(con, person_id):
    """Stabiler Schluessel einer Nennung 'datei|blatt|zeile|pfad': ueberlebt jedes Neu-Einlesen, daran haengen die Entscheidungen von Hand."""
    r = con.execute("SELECT q.datei, q.blatt, e.zeile, p.pfad FROM person p JOIN eintrag e ON e.id=p.eintrag JOIN quelle q ON q.id=e.quelle WHERE p.id=?", (person_id,)).fetchone()
    return f"{r['datei']}|{r['blatt']}|{r['zeile']}|{r['pfad']}" if r else None


def entscheiden_von_hand(con, person_id, art, ziel_id=None):
    """Entscheidung aus der Pruefliste speichern (art 'gleich'|'neu') oder loeschen (art None)."""
    import datetime as dt
    k = person_schluessel(con, person_id)
    if art is None:
        con.execute("DELETE FROM entscheidung WHERE schluessel=?", (k,))
    else:
        con.execute("INSERT OR REPLACE INTO entscheidung(schluessel, art, ziel, angelegt) VALUES (?,?,?,?)",
                    (k, art, person_schluessel(con, ziel_id) if ziel_id else None, dt.datetime.now().isoformat(timespec="seconds")))
    con.commit()


def statistik(con):
    """Zahlen fuer die Meldung nach dem Lauf: Nennungen, Identitaeten, Familien, Kinder, Verteilung der Stufen."""
    z = dict(con.execute("SELECT stufe, COUNT(*) FROM zuordnung GROUP BY stufe"))
    n_i = con.execute("SELECT COUNT(*) FROM identitaet").fetchone()[0]
    n_p = con.execute("SELECT COUNT(*) FROM person").fetchone()[0]
    n_f = con.execute("SELECT COUNT(*) FROM familie").fetchone()[0]
    n_fk = con.execute("SELECT COUNT(DISTINCT familie) FROM kind").fetchone()[0]
    n_k = con.execute("SELECT COUNT(*) FROM kind").fetchone()[0]
    return dict(personen=n_p, identitaeten=n_i, familien=n_f, familien_mit_kindern=n_fk, kinder=n_k, stufen=z)


def familien_zeigen(con, limit=200):
    """Familien mit Kindern als Text (Kommandozeile `famrecon familien`)."""
    def wer(i):
        """Kurztext einer Identitaet fuer die Ausgabe."""
        if not i:
            return "—"
        r = con.execute("SELECT * FROM identitaet WHERE id=?", (i,)).fetchone()
        geb = f" *{r['geb_praefix'] or ''}{r['geb_jahr']}" if r["geb_jahr"] else ""
        tod = f" †{r['tod_jahr']}" if r["tod_jahr"] else ""
        name = r["name"] or ("NN" if r["unbekannt"] else "—")
        if r["ehename"]:
            name += f" (verh. {r['ehename']})"
        return f"{name}, {r['vorname'] or '—'}{geb}{tod} [{r['id']}]"
    for f in con.execute("SELECT * FROM familie ORDER BY COALESCE(tr_jahr, (SELECT MIN(geb_jahr) FROM kind k JOIN identitaet i ON i.id=k.ident WHERE k.familie=familie.id), 9999), id LIMIT ?", (limit,)):
        tr = f" oo {f['tr_jahr']}" if f["tr_jahr"] else ""
        print(f"F{f['id']} ({f['art']}){tr}: {wer(f['mann'])}  &  {wer(f['frau'])}")
        for k in con.execute("SELECT i.* FROM kind k JOIN identitaet i ON i.id=k.ident WHERE k.familie=? ORDER BY i.geb_jahr", (f["id"],)):
            print(f"      - {wer(k['id'])}")


def pruefliste_zeigen(con, stufe=None):
    """Offene Faelle als Text (Kommandozeile `famrecon pruefliste`): unsichere Zuordnungen und neue Personen mit Kandidaten, je mit den Alternativen."""
    sql = ("SELECT z.*, p.pfad, p.roh, e.register, e.jahr, i.name iname, i.vorname ivorname, i.geb_jahr, i.id iid "
           "FROM zuordnung z JOIN person p ON p.id=z.person JOIN eintrag e ON e.id=p.eintrag JOIN identitaet i ON i.id=z.ident "
           "WHERE (z.stufe IN ('unsicher'" + (",'wahrscheinlich'" if stufe == "alle" else "") + ") OR (z.stufe='neu' AND z.alternativen<>'[]')) ORDER BY e.jahr")
    n = 0
    for r in con.execute(sql):
        n += 1
        print(f"{r['register']:6} {r['jahr']} {r['pfad']:24} {(r['roh'] or '')[:50]!r}")
        print(f"       -> [{r['iid']}] {r['iname']}, {r['ivorname']} *{r['geb_jahr'] or '?'}  {r['punkte']} Punkte ({r['grund']})  {r['stufe']}")
        for alt in json.loads(r["alternativen"] or "[]"):
            a = con.execute("SELECT name, vorname, geb_jahr FROM identitaet WHERE id=?", (alt[0],)).fetchone()
            print(f"          oder [{alt[0]}] {a['name']}, {a['vorname']} *{a['geb_jahr'] or '?'}  {alt[1]} Punkte ({alt[2]})")
    if not n:
        print("Keine offenen Faelle.")


def ausschluesse(con):
    """Gezaehlte Ausschluesse des letzten Laufs: [(regel, alle, bei passendem Vornamen)], absteigend."""
    r = con.execute("SELECT wert FROM einstellung WHERE name='ausschluesse'").fetchone()
    d = json.loads(r["wert"]) if r else {}
    return sorted(((k, v[0], v[1]) for k, v in d.items()), key=lambda x: -x[2])


def ausschluesse_zeigen(con):
    """Tabelle der Ausschluesse und offenen Faelle fuer die Kommandozeile."""
    zeilen = ausschluesse(con)
    if not zeilen:
        print("Keine Zaehlung vorhanden (erst verknuepfen).")
        return
    print(f"{'Regel':58} {'alle':>8} {'Vorname passt':>14}")
    for regel, alle, treffer in zeilen:
        print(f"{regel:58} {alle:>8} {treffer:>14}")
    offen = con.execute("SELECT COUNT(*) FROM zuordnung WHERE stufe='neu' AND alternativen<>'[]'").fetchone()[0]
    print(f"\nOffen gelassen und dokumentiert (Stufe neu mit Kandidaten): {offen}")
