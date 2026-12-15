"""Abgleich gegen einen Referenzstand: Wie nah ist die Rekonstitution an einem gepruefen Familienbuch?

    famrecon vergleiche daten/projekt.db referenz.ged [--ab 1747] [--inhalt] [--xlsx abweichungen.xlsx]

Die Referenz ist eine GEDCOM, zum Beispiel das von Hand nachgearbeitete Ortsfamilienbuch desselben Orts.
Gekoppelt wird je Eintrag der Register:

    Fundstelle   (Standard) ueber die Zitate: die Referenz traegt an ihren Ereignissen PAGE "Taufe 1647/01",
                 famrecon kennt dieselbe Fundstelle aus der Tabelle. Exakt, aber nur wenn die Referenz die
                 Fundstellen fuehrt und die Nummerierung nicht verrutscht ist.
    Inhalt       (--inhalt) ueber Registerart, Jahr, Lautschluessel des Nachnamens und ersten Vornamen der
                 Hauptperson. Robust gegen Nummern, aber Namensvettern im selben Jahr fallen heraus.

Gezaehlt werden Paare von Eintraegen, die dieselbe Person betreffen (Taufe, Begraebnis, Trauung als Mann oder
Frau): sollten zusammen (laut Referenz), sind zusammen (laut famrecon), Treffer -> Praezision und
Vollstaendigkeit; dazu je Taufe, ob Vater und Mutter dieselben sind wie in der Referenz, und wie oft
famrecons Stufen "sicher"/"wahrscheinlich" mit der Referenz uebereinstimmen. --ab begrenzt auf Eintraege
ab einem Jahr (wenn die Tabellen spaeter beginnen als die Referenz).

Die Abweichungen (zu viel verbunden, verpasst) kommen als Liste mit beiden Lesarten und famrecons
Begruendung heraus, auf Wunsch als xlsx zum Durchsehen. Eine Referenz ist selbst nicht fehlerfrei:
Abweichungen sind Fragen an beide Seiten.
"""
import json
import re
from collections import Counter, defaultdict
from itertools import combinations

from . import simulation
from . import normalform as nf

REG_KURZ = {"taufe": "Tau", "ehe": "Tra", "tod": "Beg"}


def _sub(k, tag):
    return [c for c in k["kinder"] if c["tag"] == tag]


def _wert(k, *pfad):
    for t in pfad:
        n = _sub(k, t)
        if not n:
            return None
        k = n[0]
    return k["wert"]


def _jahr(d):
    m = re.search(r"(\d{4})", d or "")
    return int(m.group(1)) if m else None


def _norm_fund(pg):
    """'Taufe 1647/01' und 'Taufe 1647/1' sollen zusammenfinden: Art-Kuerzel, Jahr, Nummer ohne fuehrende Nullen."""
    m = re.match(r"\s*(Tauf|Trau|Begr|Heirat|Ehe|Tod|Sterb|Beerd)\w*\s+(\d{4})\s*/\s*0*(\d+)", pg or "", re.I)
    if not m:
        return re.sub(r"\s+", " ", (pg or "").strip())
    art = {"Tauf": "Tau", "Trau": "Tra", "Heirat": "Tra", "Ehe": "Tra", "Begr": "Beg", "Tod": "Beg", "Sterb": "Beg", "Beerd": "Beg"}[m.group(1).capitalize()[:len(m.group(1))].title() if False else m.group(1).title()]
    return f"{art} {m.group(2)}/{m.group(3)}"


def _inhalt_key(art, jahr, nn, vn):
    v = nf.vorname_kanon(vn or "").split()
    return f"{art} {jahr or '?'} {nf.koelner(nn or '') or (nn or '').lower()} {v[0] if v else '-'}"

ROLLE_KURZ = {"kind": "Tau", "verstorbener": "Beg", "braeutigam": "TraH", "braut": "TraW"}   # Schluessel-Praefix je Hauptrolle


def _schluessel(art, fund):
    """'Tra 1738/2' mit Rolle -> 'TraH 1738/2' (Mann) oder 'TraW 1738/2' (Frau); Taufe und Begraebnis unveraendert."""
    return art + fund[3:] if art in ("TraH", "TraW") and fund.startswith("Tra") else fund


def referenz_laden(pfad, kopplung="fundstelle"):
    """GEDCOM -> Personen mit Schluesseln (Fundstellen oder Inhaltsschluessel), Familien.
    Schluessel: Tau (Taufe, an BIRT/CHR), Beg (Begraebnis, an DEAT/BURI), TraH/TraW (Mann/Frau der Trauung, am MARR der Familie)."""
    indis, fams = simulation.lesen(pfad)
    P, F = {}, {}
    alle = Counter()
    for x, i in indis.items():
        name = _wert(i, "NAME") or ""
        m = re.match(r"(.*?)/(.*?)/", name)
        vn, nn = (m.group(1).strip(), m.group(2).strip()) if m else (name, "")
        d = dict(x=x, vn=vn, nn=nn, geb=None, tod=None, keys=set(), famc=[w["wert"] for w in _sub(i, "FAMC")])
        for ev in i["kinder"]:
            if ev["tag"] in ("BIRT", "CHR", "BAPM", "DEAT", "BURI"):     # Taufe heisst CHR oder BAPM, je nach Programm
                art = "Tau" if ev["tag"] in ("BIRT", "CHR", "BAPM") else "Beg"
                j = _jahr(_wert(ev, "DATE"))
                if art == "Tau" and j and not d["geb"]:
                    d["geb"] = j
                if art == "Beg" and j and not d["tod"]:
                    d["tod"] = j
                if kopplung == "inhalt":
                    if j:
                        d["keys"].add(_inhalt_key(art, j, nn, vn))
                else:
                    for s in _sub(ev, "SOUR"):
                        k = _norm_fund((_wert(s, "PAGE") or "").split(";")[0])
                        if k.startswith(art):                         # Trauungs-Fundstelle an der Geburt (Herkunft) zaehlt nicht
                            d["keys"].add(k)
        P[x] = d
    for x, f in fams.items():
        F[x] = dict(x=x, husb=_wert(f, "HUSB"), wife=_wert(f, "WIFE"), chil=[c["wert"] for c in _sub(f, "CHIL")])
        for ev in _sub(f, "MARR"):
            j = _jahr(_wert(ev, "DATE"))
            funde = [_norm_fund((_wert(s, "PAGE") or "").split(";")[0]) for s in _sub(ev, "SOUR")]
            for rolle, art in (("husb", "TraH"), ("wife", "TraW")):
                p = P.get(F[x][rolle])
                if not p:
                    continue
                if kopplung == "inhalt":
                    if j:
                        p["keys"].add(_inhalt_key(art, j, p["nn"], p["vn"]))
                else:
                    p["keys"].update(_schluessel(art, k) for k in funde if k.startswith("Tra"))
    for d in P.values():
        for k in d["keys"]:
            alle[k] += 1
    if kopplung == "inhalt":                                  # mehrdeutige Schluessel (Namensvettern im Jahr) weglassen
        for d in P.values():
            d["keys"] = {k for k in d["keys"] if alle[k] == 1}
    return P, F


def eigene_laden(con, kopplung="fundstelle"):
    """famrecon-Stand aus der Projektdatei: je Hauptnennung (Kind, Verstorbener, Braeutigam, Braut) Schluessel -> Identitaet, dazu Stufe/Grund."""
    felder = defaultdict(dict)
    for f in con.execute("SELECT eintrag, name, wert FROM feld WHERE name IN ('zitat','kb','seite','lfd_nr') AND wert IS NOT NULL"):
        felder[f["eintrag"]][f["name"]] = f["wert"]
    rows = con.execute("SELECT z.ident, z.stufe, z.grund, z.alternativen, p.id person, p.pfad, p.name, p.vorname, p.roh, e.id eid, e.register, e.jahr, e.zeile "
                       "FROM zuordnung z JOIN person p ON p.id=z.person JOIN eintrag e ON e.id=p.eintrag "
                       "WHERE p.pfad IN ('kind', 'verstorbener', 'braeutigam', 'braut')").fetchall()
    alle = Counter()
    key_von = {}
    for r in rows:
        fl = felder.get(r["eid"], {})
        art = ROLLE_KURZ[r["pfad"]]
        if kopplung == "inhalt":
            k = _inhalt_key(art, r["jahr"], r["name"], r["vorname"])
        else:
            fund = fl.get("zitat") or " ".join(x for x in (fl.get("kb"), f"S. {fl['seite']}" if fl.get("seite") else None,
                                                            f"Nr. {fl['lfd_nr']}" if fl.get("lfd_nr") else None) if x) or f"Zeile {r['zeile']}"
            k = _schluessel(art, _norm_fund(fund))
        alle[k] += 1
        key_von[r["person"]] = (k, r)
    idents = {i["id"]: dict(i) for i in con.execute("SELECT * FROM identitaet")}
    fams = {f["id"]: dict(f) for f in con.execute("SELECT * FROM familie")}
    out = {}
    for person, (k, r) in key_von.items():
        if kopplung == "inhalt" and alle[k] > 1:
            continue
        out[k] = dict(ident=r["ident"], stufe=r["stufe"], grund=r["grund"] or "", alternativen=r["alternativen"], roh=r["roh"], register=r["register"], jahr=r["jahr"], person=person,
                      name=r["name"], vorname=r["vorname"])
    return out, idents, fams


def _wer_ref(p):
    return f"{p['nn']}, {p['vn']} *{p['geb'] or '?'} †{p['tod'] or '?'}" if p else "—"


def _wer_eigen(i):
    return f"{i['name'] or 'NN'}, {i['vorname'] or '—'} *{i['geb_jahr'] or '?'} †{i['tod_jahr'] or '?'}" if i else "—"


def paarart(paar):
    """'Beg-Tau', 'Tau-TraH', 'TraH-TraH' (zweite Ehe) ...: die Arten der beiden Schluessel, alphabetisch."""
    return "-".join(sorted(k.split()[0] for k in paar))


def vergleichen(con, referenz, ab=0, kopplung="fundstelle", zeigen=15):
    """-> dict mit Kennzahlen und Listen (falsch, verpasst, eltern, arten) fuer Text, Seite und Tabelle.
    Ein Paar = zwei Eintraege (Taufe, Begraebnis, Trauung als Mann oder Frau), die dieselbe Person betreffen."""
    R, RF = referenz_laden(referenz, kopplung)
    E, idents, fams = eigene_laden(con, kopplung)
    ref_von_key = {}
    for x, p in R.items():
        for k in p["keys"]:
            ref_von_key.setdefault(k, x)
    def passt(k):
        """Die Fundstelle fuehrt auf beiden Seiten zu demselben Namen? Sonst ist die Nummerierung verrutscht."""
        e, r = E[k], R[ref_von_key[k]]
        nn_r = r["nn"].upper().strip(". ")
        if not e["name"] or nn_r in ("NN", "N", ""):
            return True
        return nf.namen_aehnlich(e["name"], r["nn"]) or nf.vornamen_punkte(nf.vorname_kanon(e["vorname"] or ""), nf.vorname_kanon(r["vn"])) not in (0, None)
    verrutscht = Counter()
    gemeinsam = []
    for k in sorted(k for k in set(E) & set(ref_von_key) if (_jahr(k) or 0) >= ab):
        if passt(k):
            gemeinsam.append(k)
        else:
            verrutscht[_jahr(k)] += 1
    nach_ref, nach_eigen = defaultdict(list), defaultdict(list)
    for k in gemeinsam:
        nach_ref[ref_von_key[k]].append(k)
        nach_eigen[E[k]["ident"]].append(k)
    soll = {frozenset(c) for v in nach_ref.values() for c in combinations(v, 2)}
    ist = {frozenset(c) for v in nach_eigen.values() for c in combinations(v, 2)}
    treffer = soll & ist
    prae = len(treffer) / len(ist) if ist else 1.0
    voll = len(treffer) / len(soll) if soll else 1.0

    def fall(paar, art):
        """Ein abweichendes Paar: beide Eintraege, famrecons Lesart (Person, Stufe, Grund) und die der Referenz."""
        a, b = sorted(paar, key=lambda k: (k.split()[0] != "Tau", k))   # Taufe zuerst, dann das spaetere Ereignis
        eb, ea = E[b], E[a]
        return dict(art=art, paarart=paarart(paar), taufe=a, begraebnis=b, nennung=eb["roh"] or "", stufe=eb["stufe"], grund=eb["grund"],
                    eigen=_wer_eigen(idents.get(eb["ident"])), eigen_tau=_wer_eigen(idents.get(ea["ident"])),
                    referenz_beg=_wer_ref(R[ref_von_key[b]]), referenz_tau=_wer_ref(R[ref_von_key[a]]))
    def fraglich(paar):
        """famrecon verbindet, die Referenz fuehrt zwei Personen, die einander nicht widersprechen (gleicher oder
        unbekannter Nachname, Vornamen vereinbar, Geburts- und Sterbejahr gleich oder unbekannt, keine zwei Taufen,
        keine zwei Begraebnisse): eine Frage an die Referenz, nicht an famrecon."""
        a, b = (R[ref_von_key[k]] for k in paar)
        if {k[:3] for k in a["keys"]} & {k[:3] for k in b["keys"]} & {"Tau", "Beg"}:
            return False
        nn_a, nn_b = a["nn"].upper().strip(". "), b["nn"].upper().strip(". ")
        if not (nn_a in ("NN", "N", "") or nn_b in ("NN", "N", "") or nf.namen_aehnlich(a["nn"], b["nn"])):
            return False
        vp = nf.vornamen_punkte(nf.vorname_kanon(a["vn"]), nf.vorname_kanon(b["vn"]))
        if vp is not None and vp == 0:
            return False
        return all(x is None or y is None or x == y for x, y in ((a["geb"], b["geb"]), (a["tod"], b["tod"])))
    fragl = {p for p in ist - soll if fraglich(p)}
    arten = {}
    for a in sorted({paarart(p) for p in soll | ist}):
        s = {p for p in soll if paarart(p) == a}; i = {p for p in ist if paarart(p) == a}; f = {p for p in fragl if paarart(p) == a}
        arten[a] = dict(soll=len(s), ist=len(i), treffer=len(s & i), falsch=len(i - s - f), fraglich=len(f), verpasst=len(s - i))
    falsch = sorted((fall(p, "fraglich" if p in fragl else "zu viel") for p in ist - soll), key=lambda f: (f["art"], f["paarart"], f["begraebnis"]))
    verpasst = sorted((fall(p, "verpasst") for p in soll - ist), key=lambda f: (f["paarart"], f["begraebnis"]))
    # Stufen: stimmt, was famrecon sicher nennt? Je Nennung, die an eine fruehere angebunden wurde (alle Paare richtig?)
    stufen = defaultdict(lambda: [0, 0])
    for ident, keys in nach_eigen.items():
        for k in keys:
            fruehere = [o for o in keys if o != k and (_jahr(o) or 0) <= (_jahr(k) or 0) and o < k]
            if fruehere:
                richtig = all(ref_von_key[o] == ref_von_key[k] for o in fruehere)
                stufen[E[k]["stufe"]][0] += 1
                stufen[E[k]["stufe"]][1] += richtig
    # Eltern je Taufe
    def eltern_ref(x):
        for fx in R[x]["famc"]:
            f = RF.get(fx)
            if f:
                return f["husb"], f["wife"]
        return None, None
    def gleich(ei, rx):
        """Eigene Identitaet und Referenzperson: dieselben Schluessel, sonst Name aehnlich und Vorname nicht widerspruechlich."""
        if ei is None or rx is None:
            return ei is None and rx is None
        i, rp = idents.get(ei), R.get(rx)
        if not i or not rp:
            return False
        meine = {k for k, e in E.items() if e["ident"] == ei}
        if meine & rp["keys"]:
            return True
        if {k[:3] for k in meine} & {k[:3] for k in rp["keys"]}:
            return False
        vp = nf.vornamen_punkte(nf.vorname_kanon(i["vorname"] or ""), nf.vorname_kanon(rp["vn"]))
        unbekannt_i = bool(i["unbekannt"]) or not i["name"]
        unbekannt_r = rp["nn"].upper().strip(". ") in ("NN", "N", "")
        name_ok = (unbekannt_i and unbekannt_r) or nf.namen_aehnlich(i["name"], rp["nn"]) or nf.namen_aehnlich(i["ehename"], rp["nn"])
        return name_ok and (vp is None or vp > 0)
    eltern, eltern_faelle = Counter(), []
    for k in gemeinsam:
        if not k.startswith("Tau"):
            continue
        i = idents.get(E[k]["ident"])
        f = fams.get(i["famc"]) if i and i["famc"] else None
        hb, wb = eltern_ref(ref_von_key[k])
        if not f and not hb and not wb:
            eltern["ohne Eltern"] += 1; continue
        if not f:
            eltern["nur Referenz hat Eltern"] += 1; continue
        if not hb and not wb:
            eltern["nur famrecon hat Eltern"] += 1; continue
        v_ok, m_ok = gleich(f["mann"], hb), gleich(f["frau"], wb)
        lab = "gleich" if v_ok and m_ok else "anderer Vater" if not v_ok and m_ok else "andere Mutter" if v_ok else "beide anders"
        eltern[lab] += 1
        if lab != "gleich":
            eltern_faelle.append(dict(art=lab, taufe=k, kind=E[k]["roh"] or "", eigen_vater=_wer_eigen(idents.get(f["mann"])), eigen_mutter=_wer_eigen(idents.get(f["frau"])),
                                      referenz_vater=_wer_ref(R.get(hb)), referenz_mutter=_wer_ref(R.get(wb)), stufe=E[k]["stufe"], grund=E[k]["grund"]))
    return dict(kopplung=kopplung, ab=ab, referenz_personen=len(R), eigene_personen=len(idents), gemeinsam=len(gemeinsam),
                soll=len(soll), ist=len(ist), treffer=len(treffer), praezision=prae, vollstaendigkeit=voll, arten=arten,
                fraglich=len(fragl), praezision_ohne_fragliche=len(treffer) / (len(ist) - len(fragl)) if len(ist) > len(fragl) else 1.0,
                verrutscht=dict(sorted(verrutscht.items())),
                falsch=falsch, verpasst=verpasst, stufen={k: (n, ok) for k, (n, ok) in stufen.items()}, eltern=dict(eltern), eltern_faelle=eltern_faelle)


def bericht(v, zeigen=10):
    """Text fuer die Kommandozeile."""
    z = [f"Kopplung über {v['kopplung']}" + (f", Einträge ab {v['ab']}" if v["ab"] else "") + f": {v['gemeinsam']} gemeinsame Einträge "
         f"(Referenz {v['referenz_personen']} Personen, famrecon {v['eigene_personen']})"
         + (f"; {sum(v['verrutscht'].values())} Fundstellen ausgelassen, weil der Name nicht passt (Nummerierung verrutscht?): "
            + ", ".join(f"{j}: {n}" for j, n in v["verrutscht"].items()) if v.get("verrutscht") else ""),
         f"Personenpaare: sollen {v['soll']}, sind {v['ist']}, Treffer {v['treffer']} -> Präzision {v['praezision']:.3f}, Vollständigkeit {v['vollstaendigkeit']:.3f}",
         f"  zu viel verbunden {len(v['falsch']) - v['fraglich']}, dazu {v['fraglich']} fraglich (Referenz führt zwei Personen ohne Widerspruch; "
         f"ohne sie Präzision {v['praezision_ohne_fragliche']:.3f}), verpasst {len(v['verpasst'])}",
         f"  {'Paarart':10} {'Referenz':>9} {'famrecon':>9} {'Treffer':>8} {'zu viel':>8} {'fraglich':>9} {'verpasst':>9}"]
    for a, n in v["arten"].items():
        z.append(f"  {a:10} {n['soll']:9} {n['ist']:9} {n['treffer']:8} {n['falsch']:8} {n['fraglich']:9} {n['verpasst']:9}")
    z += ["Stufen (Anbindung an frühere Einträge stimmt mit Referenz überein): " + ", ".join(f"{k} {ok}/{n}" for k, (n, ok) in sorted(v["stufen"].items())),
          "Eltern je Taufe: " + ", ".join(f"{k} {n}" for k, n in sorted(v["eltern"].items()))]
    for titel, liste in (("ZU VIEL", v["falsch"]), ("VERPASST", v["verpasst"])):
        for f in liste[:zeigen]:
            z.append(f"  {titel:8} {f['taufe']} + {f['begraebnis']}: famrecon {f['eigen']} [{f['stufe']}: {f['grund'][:40]}] | Referenz: {f['referenz_tau']} / {f['referenz_beg']}")
    for f in v.get("eltern_faelle", [])[:zeigen]:
        z.append(f"  ELTERN   {f['taufe']} ({f['art']}): famrecon {f['eigen_vater']} & {f['eigen_mutter']} | Referenz: {f['referenz_vater']} & {f['referenz_mutter']}")
    return "\n".join(z)


def tabelle(v, pfad):
    """Abweichungen als xlsx zum Durchsehen (Spalte URTEIL: famrecon | Referenz | offen)."""
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Abweichungen"
    ws.append(["ART", "PAARART", "EINTRAG A", "EINTRAG B", "NENNUNG B", "FAMRECON B", "STUFE", "BEGRUENDUNG", "FAMRECON A", "REFERENZ A", "REFERENZ B", "URTEIL", "BEMERKUNG"])
    for f in v["falsch"] + v["verpasst"]:
        ws.append([f["art"], f["paarart"], f["taufe"], f["begraebnis"], f["nennung"], f["eigen"], f["stufe"], f["grund"], f["eigen_tau"], f["referenz_tau"], f["referenz_beg"], "", ""])
    for col, b in zip("ABCDEFGHIJKLM", (9, 10, 14, 14, 36, 36, 12, 30, 36, 36, 36, 10, 30)):
        ws.column_dimensions[col].width = b
    ws.freeze_panes = "A2"
    if v.get("eltern_faelle"):
        we = wb.create_sheet("Eltern")
        we.append(["ART", "TAUFE", "KIND", "FAMRECON VATER", "FAMRECON MUTTER", "REFERENZ VATER", "REFERENZ MUTTER", "STUFE", "BEGRUENDUNG", "URTEIL", "BEMERKUNG"])
        for f in v["eltern_faelle"]:
            we.append([f["art"], f["taufe"], f["kind"], f["eigen_vater"], f["eigen_mutter"], f["referenz_vater"], f["referenz_mutter"], f["stufe"], f["grund"], "", ""])
        for col, b in zip("ABCDEFGHIJK", (14, 14, 30, 36, 36, 36, 36, 12, 30, 10, 30)):
            we.column_dimensions[col].width = b
        we.freeze_panes = "A2"
    wb.save(pfad)
    return len(v["falsch"]) + len(v["verpasst"])
