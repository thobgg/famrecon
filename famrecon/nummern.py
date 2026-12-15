"""Feste Nummern fuer Personen und Familien ueber mehrere Laeufe.

Das Verknuepfen vergibt Nummern in der Reihenfolge der Verarbeitung (nach Datum). Aendert sich an einer Tabelle ein
Datum oder kommt eine Zeile dazu, verschieben sich deshalb die Nummern vieler Personen, an denen sich nichts geaendert
hat. Wer auf eine Person verweist (GEDCOM @I12@, eine Seite, eine Notiz von Hand), zeigt dann auf eine andere.

Darum merkt sich die Projektdatei nach jedem Lauf, welche Nennung zu welcher Nummer gehoerte, und der naechste Lauf
uebernimmt die Nummern:

  Person   Jede Nennung stimmt fuer die Nummer, die sie im vorigen Lauf hatte. Die Person mit den meisten Stimmen
           fuer eine Nummer behaelt sie. Teilt sich eine Person, behaelt der groessere Teil die Nummer; werden zwei
           zusammengelegt, bleibt die Nummer des groesseren Teils. Wer leer ausgeht, bekommt eine neue Nummer oberhalb
           aller je vergebenen; eine frei gewordene Nummer wird nie wieder benutzt.
  Familie  ebenso ueber ihre Mitglieder (in festen Nummern): Mann und Frau zaehlen je zwei Stimmen, jedes Kind eine.

Eine Nennung wird an drei Schluesseln erkannt, in dieser Reihenfolge:
  z  ihre Fundstelle (Feld `zitat`), wenn sie im Register eindeutig ist;
  i  der Inhalt ihrer Tabellenzeile (Pruefsumme ueber die gefuellten Zellen), wenn er in der Tabelle eindeutig ist;
  #  Datei, Blatt und Zeilennummer.
z und i halten, wenn in der Tabelle Zeilen eingefuegt werden oder wegfallen. Die Zeilennummer zaehlt nur fuer
Nennungen, die an z und i nicht mehr zu erkennen sind (der Eintrag selbst wurde geaendert), und nur fuer Nummern, die
dann noch frei sind: sonst bekaeme nach einer eingefuegten Zeile der Nachbar die Nummer.

Beim ersten Lauf einer Projektdatei gibt es nichts zu uebernehmen; die Nummern bleiben, wie sie vergeben wurden.
`tabelle_schreiben` und `tabelle_lesen` legen den Stand als Textdatei neben das Projekt, damit er die Projektdatei
ueberlebt."""
import csv
import hashlib
import json
from collections import Counter, defaultdict


def _schluessel(con):
    """{person: [schluessel, ...]} fuer jede Nennung, der staerkste zuerst (z, i, #)."""
    zitat = {r["eintrag"]: r["wert"] for r in con.execute("SELECT eintrag, wert FROM feld WHERE name='zitat' AND wert IS NOT NULL AND wert<>''")}
    eintrag = {r["id"]: (r["register"], r["quelle"]) for r in con.execute("SELECT id, register, quelle FROM eintrag")}
    inhalt = defaultdict(list)
    for r in con.execute("SELECT eintrag, roh FROM zelle WHERE TRIM(roh)<>'' ORDER BY eintrag, spalte"):
        inhalt[r["eintrag"]].append(r["roh"].strip())
    inhalt = {e: hashlib.sha1("\x1f".join(z).encode("utf-8")).hexdigest()[:16] for e, z in inhalt.items()}
    n_zitat = Counter((eintrag[e][0], z) for e, z in zitat.items() if e in eintrag)
    n_inhalt = Counter((eintrag[e][1], h) for e, h in inhalt.items() if e in eintrag)
    aus = {}
    for r in con.execute("SELECT p.id, p.pfad, e.id eintrag, e.zeile, e.register, e.quelle, q.datei, q.blatt FROM person p "
                         "JOIN eintrag e ON e.id=p.eintrag JOIN quelle q ON q.id=e.quelle"):
        k = []
        z, h = zitat.get(r["eintrag"]), inhalt.get(r["eintrag"])
        if z and n_zitat[(r["register"], z)] == 1:
            k.append(f"z|{r['register']}|{z}|{r['pfad']}")
        if h and n_inhalt[(r["quelle"], h)] == 1:
            k.append(f"i|{r['datei']}|{r['blatt'] or ''}|{h}|{r['pfad']}")
        k.append(f"#|{r['datei']}|{r['blatt'] or ''}|{r['zeile']}|{r['pfad']}")
        aus[r["id"]] = k
    return aus


def _hoechste(con, name, mindestens=0):
    r = con.execute("SELECT wert FROM einstellung WHERE name=?", (name,)).fetchone()
    return max(int(r["wert"]) if r and r["wert"] else 0, mindestens)


def merken(con):
    """Den Stand der Projektdatei (zuordnung, familie, kind) als Vorgabe fuer den naechsten Lauf festhalten.
    Ist gerade nichts verknuepft (nach dem Neu-Einlesen der Tabellen), bleibt der gemerkte Stand stehen: (0, 0)."""
    if not con.execute("SELECT 1 FROM zuordnung LIMIT 1").fetchone():
        return 0, 0
    schl = _schluessel(con)
    personen = {}
    for r in con.execute("SELECT person, ident FROM zuordnung"):
        for k in schl.get(r["person"], ()):
            personen[k] = r["ident"]
    kinder = defaultdict(list)
    for r in con.execute("SELECT familie, ident FROM kind ORDER BY ident"):
        kinder[r["familie"]].append(r["ident"])
    familien = [(r["id"], r["mann"], r["frau"], json.dumps(kinder[r["id"]])) for r in con.execute("SELECT id, mann, frau FROM familie")]
    hp = _hoechste(con, "nummer_person_max", max(personen.values(), default=0))
    hf = _hoechste(con, "nummer_familie_max", max((f[0] for f in familien), default=0))
    con.execute("DELETE FROM nummer_person")
    con.execute("DELETE FROM nummer_familie")
    con.executemany("INSERT INTO nummer_person(schluessel, nummer) VALUES (?,?)", personen.items())
    con.executemany("INSERT INTO nummer_familie(nummer, mann, frau, kinder) VALUES (?,?,?,?)", familien)
    con.executemany("INSERT OR REPLACE INTO einstellung(name, wert) VALUES (?,?)",
                    [("nummer_person_max", str(hp)), ("nummer_familie_max", str(hf))])
    con.commit()
    return len(set(personen.values())), len(familien)


def _verteilen(stimmen, aus, vergeben):
    """stimmen: {neu: Counter({alte nummer: stimmen})}; traegt in `aus` {neu: nummer} ein. Die meisten Stimmen zuerst;
    bei Gleichstand die kleinere alte Nummer, dann die kleinere neue. Jede alte Nummer geht an hoechstens einen."""
    for _n, alt, neu in sorted((-n, alt, neu) for neu, c in stimmen.items() for alt, n in c.items()):
        if neu not in aus and alt not in vergeben:
            aus[neu] = alt
            vergeben.add(alt)


def _neue(aus, alle, hoechste):
    """Wer leer ausging, bekommt Nummern oberhalb von `hoechste`."""
    for neu in sorted(alle):
        if neu not in aus:
            hoechste += 1
            aus[neu] = hoechste
    return aus


def zuordnen(con, best, zuordnungen):
    """Abbildungen (person, familie) von den Nummern dieses Laufs auf die festen Nummern; (None, None), wenn die
    Projektdatei noch keinen frueheren Stand kennt."""
    alt = {r["schluessel"]: r["nummer"] for r in con.execute("SELECT schluessel, nummer FROM nummer_person")}
    if not alt:
        return None, None
    schl = _schluessel(con)
    stimmen, schwach = defaultdict(Counter), defaultdict(Counter)
    for person, ident in {z[0]: z[1] for z in zuordnungen}.items():
        for k in schl.get(person, ()):
            if k in alt:                                   # je Nennung eine Stimme ueber den staerksten Schluessel, den es noch gibt
                (schwach if k.startswith("#") else stimmen)[ident][alt[k]] += 1
                break
    pi, vergeben = {}, set()
    _verteilen(stimmen, pi, vergeben)
    _verteilen(schwach, pi, vergeben)                      # Zeilennummer: nur wer noch keine Nummer hat, nur freie Nummern
    _neue(pi, best.idents, _hoechste(con, "nummer_person_max", max(alt.values())))

    fruehere, von_mitglied = {}, defaultdict(set)
    for r in con.execute("SELECT nummer, mann, frau, kinder FROM nummer_familie"):
        fruehere[r["nummer"]] = (r["mann"], r["frau"], set(json.loads(r["kinder"] or "[]")))
        for m in (r["mann"], r["frau"], *fruehere[r["nummer"]][2]):
            if m:
                von_mitglied[m].add(r["nummer"])
    stimmen = defaultdict(Counter)
    for f in best.fams.values():
        mann, frau, kinder = pi.get(f["mann"]), pi.get(f["frau"]), {pi[k] for k in f["kinder"] if k in pi}
        for nr in {n for m in (mann, frau, *kinder) if m for n in von_mitglied.get(m, ())}:
            g = fruehere[nr]
            n = 2 * bool(mann and mann == g[0]) + 2 * bool(frau and frau == g[1]) + len(kinder & g[2])
            if n:
                stimmen[f["id"]][nr] = n
    pf = {}
    _verteilen(stimmen, pf, set())
    _neue(pf, best.fams, _hoechste(con, "nummer_familie_max", max(fruehere, default=0)))
    return pi, pf


def tabelle_schreiben(con, pfad):
    """Den gemerkten Stand als Textdatei (Tabulator): Zeilen `p, schluessel, nummer` und `f, nummer, mann, frau, kinder`."""
    with open(pfad, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["art", "schluessel_oder_nummer", "nummer_oder_mann", "frau", "kinder"])
        n = 0
        for r in con.execute("SELECT schluessel, nummer FROM nummer_person ORDER BY nummer, schluessel"):
            w.writerow(["p", r["schluessel"], r["nummer"], "", ""]); n += 1
        for r in con.execute("SELECT nummer, mann, frau, kinder FROM nummer_familie ORDER BY nummer"):
            w.writerow(["f", r["nummer"], r["mann"] or "", r["frau"] or "", r["kinder"]]); n += 1
        for name in ("nummer_person_max", "nummer_familie_max"):
            w.writerow(["h", name, _hoechste(con, name), "", ""])
    return n


def tabelle_lesen(con, pfad):
    """Den Stand aus der Textdatei uebernehmen (ersetzt den gemerkten Stand der Projektdatei)."""
    personen, familien, hoechste = [], [], []
    with open(pfad, newline="", encoding="utf-8") as fh:
        for z in csv.reader(fh, delimiter="\t"):
            if z and z[0] == "p":
                personen.append((z[1], int(z[2])))
            elif z and z[0] == "f":
                familien.append((int(z[1]), int(z[2]) if z[2] else None, int(z[3]) if z[3] else None, z[4] or "[]"))
            elif z and z[0] == "h":
                hoechste.append((z[1], z[2]))
    con.execute("DELETE FROM nummer_person")
    con.execute("DELETE FROM nummer_familie")
    con.executemany("INSERT OR REPLACE INTO nummer_person(schluessel, nummer) VALUES (?,?)", personen)
    con.executemany("INSERT OR REPLACE INTO nummer_familie(nummer, mann, frau, kinder) VALUES (?,?,?,?)", familien)
    con.executemany("INSERT OR REPLACE INTO einstellung(name, wert) VALUES (?,?)", hoechste)
    con.commit()
    return len(personen) + len(familien)
