"""Normalform: was in den Zellen steht, in Werte verwandeln, mit denen man rechnen kann.

Personenzeile   "Haag, Nicolaus, weyl., gewesener adelicher Kutscher"
                -> name Haag, vorname Nicolaus, verstorben, beruf "gewesener adelicher Kutscher"
Marker          (W) (Witwe) verwitwet · (in) weibliche Endung · geb. X Geburtsname
                N. NN. NN unbekannt · ? (?) (??) unsicher · weyl. weil. + † verstorben
                "Rosenfeld von" -> "von Rosenfeld" · "Mädchen - totgeboren" -> Totgeburt
Alter           "59 J 10 M 4 T", "3 J., 7 M., 14 T", "24 Wochen", "1 Monat", "0" -> Tage
Datum           "1778-08-31", "1699-08-00", "12.03.1778", "1750" -> (jahr, monat, tag)
Schluessel      Koelner Phonetik fuer Nachnamen (Haag/Hag, Kriehmann/Kriemann treffen sich),
                Vornamen vereinheitlicht (Nicolaus/Nikolaus, Catharina/Katharina)

Nichts hier entscheidet etwas. Es liefert Merkmale, die das Verknuepfen benutzt,
und behaelt den Rohwert daneben.
"""
import re

TOTGEBURT = re.compile(r"\b(tot|tod)\s*-?\s*geb\w*", re.I)
ANONYM = re.compile(r"\banonym\w*", re.I)
GESCHLECHT_WORT = {"mädchen": "F", "töchterlein": "F", "tochter": "F", "knabe": "M", "söhnlein": "M", "sohn": "M", "knäblein": "M"}


def _leer(t):
    return t is None or not str(t).strip()


# ----------------------------------------------------------------- Namen
# Ein Teil des Zusatzes spricht von der Person selbst, wenn der Vermerk an seinem Rand steht: "+", "weyl. Bauknecht",
# "geb. Huber", "Wittwe", "Bauknecht +", "Seiler als Witwer". Mitten im Satz ("S.d. Peter K., u.d. + Anna geb. Ruland") gilt er einem anderen.
ZUSATZ_EIGEN = re.compile(r"^\s*(\+|†|(weyl|weil|weiland|sel|seel|selig|seelig|gest|verst|geb)\b|\(?(W|Witt?wer?|Wwe|Wwer)\b)"
                          r"|(\+|†)\s*$|\b(Witt?wer?|Wwe|Wwer)\)?\s*$", re.I)


PARTIKEL = ("von und zu", "von der", "von dem", "von", "zu", "de", "v.", "van")
TITEL = re.compile(r"^(Dr\.?|Freiherr|Reichsfreiherr|Graf|Reichsgraf|Baron)$")
NAMENLOS = re.compile(r"^\s*(Kind|Sohn|Tochter|Junge|Mädchen|Knabe|Knäblein|Söhnlein|Töchterlein)\s*[-–]\s*(\S.*)$", re.I)
# Herkunft hinter dem Vornamen: "Philipp Jacob von Altdorf", "Elisabet (aus Kippenheim?)", "NN. aus Brüssel gebürtig"
HERKUNFT_IM_VORNAMEN = re.compile(r"^(.*?)[\s*]*(?:\.\*)?\s*\(?\b((?:von|aus|in|zu)\s+(?:hier\b|[A-ZÄÖÜ]).*?)\)?\s*$")
HERKUNFT_GEBUERTIG = re.compile(r"^\(?geb(ürtig)?\.?\s+(aus|in|zu)\s", re.I)
# Satz zur Abstammung oder zum Witwenstand hinter dem Namen ("weyl. Johannes Gruppen ... ehel. ledigen Tochter"): spricht von
# anderen Personen, ist weder Beruf noch Geburtsname noch Sterbevermerk der Person selbst.
ABSTAMMUNG = re.compile(r"\b(ehel\w*|ehrelich|ledige\w*|erzeugte\w*|nachgeblieben\w*|hinterla\w+|zurückgel\w*|nachgel\w*)\.?,?\s+"
                        r"(?:\w+\.?\s+){0,2}(Tochter|Sohn|Witt?we|Wittib|Wittwer|Witwer)\b", re.I)


def namenlos(vorname):
    """'Kind - totgeboren', 'Sohn - nach der Nottaufe gestorben': kein Vorname. -> (Geschlecht oder None, Vermerk) oder None."""
    m = NAMENLOS.match(vorname or "")
    if not m:
        return None
    return GESCHLECHT_WORT.get(m.group(1).lower()) or {"junge": "M"}.get(m.group(1).lower()), re.sub(r"\s+", " ", vorname).strip()


def _nur_vornamen(text):
    """Besteht der Text nur aus Vornamen? Das erste Wort ist bekannt (auch in anderer Schreibung: Marie, Elisabet), kein Wort
    endet auf Punkt oder Doppelpunkt, alle sind gross geschrieben ("Franz. Einwohner", "Stallknecht" sind es nicht)."""
    worte = text.split()
    if not worte or any(not w[:1].isupper() or w[-1] in ".:;" for w in worte):
        return False
    erstes = worte[0]
    return _vorname_bekannt(erstes) or vorname_kanon(erstes) in {vorname_kanon(n) for n in MAENNLICH | WEIBLICH}


def _wort(w):
    return re.sub(r"[^\wäöüß]", "", w.lower())


def ohne_komma(kopf, rest):
    """Namenszelle ohne Komma zwischen Nachname und Vorname -> (name, vorname) oder None.
    'Greter Friedrich' (Nachname zuerst, alles Weitere bekannte Vornamen) und 'Dominico Massino' (bekannte Vornamen, dann
    ein Wort, das keiner ist). Nur wenn danach kein Vorname mehr folgt; Adelsnamen und Doppelnamen bleiben."""
    worte = kopf.split()
    if ";" in kopf or len(worte) < 2 or any(w.lower() in PARTIKEL or len(_wort(w)) < 3 for w in worte):
        return None
    if rest and rest[0].split() and _vorname_bekannt(rest[0].split()[0]):
        return None
    bekannt = [_vorname_bekannt(w) for w in worte]
    if not bekannt[0] and all(bekannt[1:]):
        return worte[0].rstrip("."), " ".join(worte[1:])
    if all(bekannt[:-1]) and not bekannt[-1]:
        return worte[-1], " ".join(worte[:-1])
    return None


_NAMENSWORT_KLEIN = {"von", "zu", "de", "v.", "van", "od.", "oder", "alias", "sen.", "jun.", "sen", "jun", "gen.", "genannt", "d.j.", "d.ä."}


def _berufswort(w):
    """Gross geschriebenes Wort, das kein bekannter Vorname ist und wie ein Beruf oder Stand endet ("Sergeant", "Trompeter",
    "Musquetier", "Hof-Musiker", "Bürger"), oder ein Wort der Abstammung ("Sohn", "Tochter", "T.d.")."""
    if not w[:1].isupper() or _vorname_bekannt(w):
        return False
    return bool(re.fullmatch(r"(Sohn|Tochter|Witt?we|Wittib|Witt?wer|[TS]\.\s?d\.?|[KC]orporal|Feldwebel|Profo(s|ß)|Tambour|Husar|Major"
                             r"|Fähnrich|Leutnant|Lieutenant|Invalide?)[.,]?", w) or "-" in w and len(w) > 4
                or re.search(r"(er|mann|meister|macher|knecht|geselle?|ist|ant|at|ier|eur)$", w.rstrip(".,"))
                and len(w) > 5 and not w.rstrip(".,").lower() in MAENNLICH | WEIBLICH)


def beruf_im_vornamen(vn):
    """Beruf oder Zusatz ohne Komma hinter dem Vornamen -> (Vorname, Zusatz oder None).
    "Joseph ein Maurer", "Johann Adam Bürger u. Beckermeister", "Andreas. Musquetier", "Aloys Sergeant", "Anna Maria (geb.)",
    "Joseph (angeblich) K.k. Soldat". Der Zusatz beginnt bei einem klein geschriebenen Wort, das kein Vorname ist, bei einer
    Klammer, nach einem bekannten Vornamen mit Punkt oder bei einem Berufswort direkt hinter bekannten Vornamen; Berufswoerter
    unmittelbar davor gehoeren mit dazu. Namensteile ("von", "sen.") und Klammern, die der Name selbst braucht ("(in)", "(?)",
    "(W)", ein Vorname), bleiben; ein seltener Vorname ("Maria Charitas") bleibt Vorname."""
    worte = (vn or "").split()
    schnitt = None
    for i in range(1, len(worte)):
        w, vor = worte[i], worte[i - 1]
        if w.startswith("("):
            innen = w.strip("()?")
            if re.fullmatch(r"\(?(in|\?+|W|Wwe|Wwer|Witt?we|Witt?wer)\)?", w, re.I) or innen and _vorname_bekannt(innen):
                continue
            schnitt = i
        elif w[:1] in "\"„“":
            schnitt = i
        elif w[:1].islower() and w.lower() not in _NAMENSWORT_KLEIN and not _vorname_bekannt(w) \
                and not (w.lower() in ("der", "dem") and vor.lower() in ("von", "zu")):
            schnitt = i
        elif vor.endswith(".") and vor[:-1].lower() in MAENNLICH | WEIBLICH and _berufswort(w):
            schnitt = i
        elif _berufswort(w) and (i == 1 or all(_vorname_bekannt(x) for x in worte[:i])):
            schnitt = i
        if schnitt:
            break
    if not schnitt:
        return vn, None
    while schnitt > 1 and (_berufswort(worte[schnitt - 1]) or worte[schnitt - 1] == "B."):   # "B. u. Zimmermann": Bürger
        schnitt -= 1
    kopf = " ".join(worte[:schnitt])
    letztes = worte[schnitt - 1]
    if letztes.endswith(".") and (_vorname_bekannt(letztes[:-1]) or len(letztes) > 6):   # "Margarethe. T.d. ..."
        kopf = kopf[:-1]
    if worte[0][:1].islower() or schnitt == 1 and _berufswort(worte[0]):
        return "", vn                   # Zelle ohne Vornamen: "im Amt Tryberg ansässig", "Feldwebel bei der Artillerie"
    return kopf, " ".join(worte[schnitt:])

def person_zerlegen(text):
    """Eine Personenangabe (eine Zelle) -> dict mit name, vorname, beruf, Markern.

    Schreibweise im Kirchenbuchstil: "Nachname, Vorname, Zusatz, Zusatz". Alles
    hinter dem Vornamen ist Zusatz (Beruf, Herkunft, Stand). Marker werden aus
    den Teilen herausgezogen und als Flags geliefert. Nach "Nachname, Vorname"
    beginnt der Zusatz auch mit einem Semikolon oder einer neuen Zeile der Zelle
    ("Kessler, Peter; Schutzbürger"); steht davor kein Komma, gilt das nicht.
    """
    p = dict(name=None, vorname=None, beruf=None, geburtsname=None, stand=None,
             verstorben=False, unsicher=False, unbekannt=False, totgeburt=False,
             geschlecht=None, alternative=None, roh=text)
    if _leer(text):
        return p
    t = re.sub(r"\s+", " ", str(text)).strip()
    p["roh"] = t
    zeilen = [z for z in (re.sub(r"[ \t]+", " ", z).strip() for z in str(text).splitlines()) if z]
    erste, weitere = (zeilen[0], zeilen[1:]) if zeilen and "," in zeilen[0] else (t, [])
    if "," not in erste and (erste.count(";") > 1 or ";" in erste and
                                (ohne_komma(erste.split(";")[0].strip(), []) or re.search(r"\sgeb\.?\s", erste.split(";")[0]))):
        # "Wurtin; Magdalena; aus Neustadt", "Streitberger Sebastian; Schneider": Semikolon trennt; "Ruland; Peter" bleibt
        teile = [x.strip() for x in erste.split(";")]
    else:
        teile = [x.strip() for x in erste.split(",")]
    kopf, rest = teile[0], teile[1:]
    def semikolon(rest):
        if rest and ";" in rest[0]:
            vn, nach = rest[0].split(";", 1)
            rest = [vn.strip()] + ([nach.strip()] if nach.strip() else []) + rest[1:]
        return rest
    rest = semikolon(rest)
    rest += weitere
    kopf, flags = marker(kopf)
    p.update(flags)
    if TOTGEBURT.search(kopf) or TOTGEBURT.search(t):
        p["totgeburt"] = True
        kopf = geschlechtswort_entfernen(TOTGEBURT.sub("", kopf))
    getrennt = ohne_komma(kopf, rest)
    if getrennt:                                             # "Greter Friedrich, Grenadier": das Komma fehlt
        kopf, rest = getrennt[0], [getrennt[1]] + rest
    vermerke = []
    while len(rest) > 1:                                     # eigenes Glied vor dem Vornamen: "Beck, v., Georg", "Nußbaumer, Dr., Georg"
        glied = rest[0].strip()
        if glied.lower() in PARTIKEL:
            kopf = f"{glied} {kopf}"
        elif TITEL.match(glied):
            vermerke.append(glied)
        elif glied and not (marker(glied)[0] == "" and marker(glied)[1]["geburtsname"]):
            break
        else:
            gn = marker(glied)[1]["geburtsname"] if glied else None
            if gn:                                           # "Günther, geb. Müller; Maria Anna"
                p["geburtsname"] = gn
        rest = semikolon(rest[1:])
    p["name"] = kopf or None
    if rest and namenlos(rest[0]):                           # "Kind - totgeboren": kein Vorname
        g, vermerk = namenlos(rest[0])
        p["geschlecht"] = g or p["geschlecht"]
        p["unbekannt_vorname"] = True
        p["totgeburt"] = p["totgeburt"] or bool(TOTGEBURT.search(vermerk))
        vermerke.append(vermerk)
        rest = rest[1:]
    elif rest:
        m = HERKUNFT_IM_VORNAMEN.match(rest[0])
        if m and not re.search(r"\b(Freiherr|Graf|Baron|Edle\w*|Ritter)\b", rest[0]) \
                and not _vorname_bekannt(m.group(2).split()[1]) and not m.group(2).split()[1].lower().startswith("nepomu") \
                and re.fullmatch(r"(N\.?N?\.?|NN\.?)?", m.group(1).strip()) or m and _nur_vornamen(m.group(1)) \
                and not re.search(r"\b(Freiherr|Graf|Baron|Edle\w*|Ritter)\b", rest[0]) \
                and not _vorname_bekannt(m.group(2).split()[1]) and not m.group(2).split()[1].lower().startswith("nepomu"):
            p["herkunft"] = re.sub(r"\s+", " ", rest[0][m.start(2):]).strip(" ()") if "(" not in rest[0] else rest[0][rest[0].index("("):].strip()
            rest = [m.group(1).strip()] + rest[1:]
        nach_dp = rest[0].split(":", 1)[1].split() if ":" in rest[0] else []
        if nach_dp and (len(nach_dp) > 1 or len(rest) > 1) and not any(re.fullmatch(r"\w{1,2}\.", w) for w in nach_dp) \
                and _nur_vornamen(rest[0].split(":", 1)[0]):
            # "Heider, Michael: Johann Heiders, ... Sohn"; nicht "Anna Catharina M: Josepha", "Carl L: B. von"
            vn, nach = rest[0].split(":", 1)
            rest = [vn.strip()] + ([nach.strip()] if nach.strip() else []) + rest[1:]
        vn_eigen, schwanz = beruf_im_vornamen(rest[0])   # "Joseph ein Maurer": das Komma vor dem Beruf fehlt
        if schwanz:
            klammer = re.match(r"(\([^)]*\))\s*(.*)$", schwanz)
            if klammer:                                  # "(angeblich)", "(geb.)": Vermerk zum Namen, kein Beruf
                if marker(klammer.group(1).strip("()"))[1]["verstorben"]:
                    p["verstorben"] = True               # "(weiland)"
                else:
                    vermerke.append(klammer.group(1))
                schwanz = klammer.group(2)
            rest = [vn_eigen] + ([schwanz] if schwanz else []) + rest[1:]
        vn, flags = marker(rest[0])
        for k, v in flags.items():
            if v:
                p[k] = v
        if TOTGEBURT.search(vn):
            p["totgeburt"] = True
            vn = geschlechtswort_entfernen(TOTGEBURT.sub("", vn))
        p["vorname"] = vn or None
        rest = rest[1:]
    partikel_umsetzen(p)
    zusatz = []
    satz = ", ".join(rest)
    if ABSTAMMUNG.search(satz):                              # Abstammungssatz: als Ganzes Vermerk, nichts daraus gilt der Person
        if re.search(r"\b(Witt?we|Wittib)\b", satz, re.I) and p.get("geschlecht") != "M" or re.search(r"\bWitt?wer\b", satz):
            p["stand"] = "verwitwet"
        vermerke.append(satz)
        rest = []
    if vermerke:
        p["bemerkung"] = "; ".join(vermerke)
    for z in rest:
        if HERKUNFT_GEBUERTIG.match(z):                      # "geb. aus Rastatt" = gebuertig, kein Geburtsname
            p["herkunft"] = f"{p['herkunft']}; {z}" if p.get("herkunft") else z
            continue
        z2, flags = marker(z)
        if not ZUSATZ_EIGEN.search(z):
            # Vermerk mitten im Satz gilt einem anderen ("u.d. + Anna geb. Ruland"): keine Angabe der Person, Text bleibt
            z2, flags = z, {}
        for k, v in flags.items():
            if v:
                p[k] = v
        if z2:
            zusatz.append(z2)
    if zusatz:
        p["beruf"] = ", ".join(zusatz)
    return p


def partikel_umsetzen(p):
    """'Rebenfels' + 'Maria Magdalena von' -> 'von Rebenfels' + 'Maria Magdalena'."""
    vn = p.get("vorname") or ""
    m = re.match(r"^(von der|von dem|von|zu|de|v\.)\s+(.+)$", vn) or re.match(r"^(.+?)\s+(von der|von dem|von|zu|de|v\.)$", vn)
    if m:
        partikel, rest = (m.group(1), m.group(2)) if m.group(1) in ("von der", "von dem", "von", "zu", "de", "v.") else (m.group(2), m.group(1))
        p["vorname"] = rest.strip() or None
        if p.get("name") and not p["name"].lower().startswith(partikel):
            p["name"] = f"{partikel} {p['name']}"
    if p.get("vorname") and ANONYM.search(p["vorname"]):
        p["vorname"] = ANONYM.sub("", p["vorname"]).strip() or None
        p["unbekannt_vorname"] = True


def geschlechtswort_entfernen(t):
    """'Mädchen - totgeboren' -> '': Geschlechtswoerter aus einer Namenszelle streichen, Rest bereinigen."""
    for wort in GESCHLECHT_WORT:
        t = re.sub(rf"\b{wort}\b", "", t, flags=re.I)
    return re.sub(r"[\s\-–,;]+", " ", t).strip(" -–,;") or ""


def marker(teil):
    """Marker aus einem Namensteil ziehen -> (bereinigter Teil, flags)."""
    f = dict(verstorben=False, unsicher=False, unbekannt=False, stand=None,
             geburtsname=None, geschlecht=None, alternative=None)
    t = teil.strip()
    if re.fullmatch(r"(weyl|weil|weiland|sel|seel|selig|seelig|gest|verst)\.?", t, re.I) or t in ("+", "†"):
        f["verstorben"] = True
        return "", f
    if re.match(r"(weyl|weil|weiland)\.?\s", t, re.I):
        f["verstorben"] = True
        t = re.sub(r"^(weyl|weil|weiland)\.?\s*", "", t, flags=re.I)
    if re.search(r"^\+\s|\s\+\s|\s\+$|†", t):                     # auch nachgestellt: "Berger +"
        f["verstorben"] = True
        t = re.sub(r"(^\+\s|\s\+\s|\s\+$|†)", " ", t).strip()
    if re.search(r"\((W|Witwe|Witwer|Wwe|Wwer)\)", t, re.I) or re.search(r"\bWitt?we(r)?\b", t):
        f["stand"] = "verwitwet"
        t = re.sub(r"\((W|Witwe|Witwer|Wwe|Wwer)\)", "", t, flags=re.I)
        t = re.sub(r",?\s*\bWitt?we(r)?\b", "", t).strip()
    m = re.search(r";\s*geb\.?\s+(?!(?:aus|in|zu|am|den)\b|\d)(.+)$", t) \
        or re.search(r"\bgeb\.?\s+(?!(?:aus|in|zu|am|den)\b|\d)([^\s(,;]+(?:\s[^\s(,;]+)?)", t)   # "Eberfeld von; geb. von Troxelle von Sauersberg"
    if m:
        f["geburtsname"] = re.sub(r"\(in\)$", "", m.group(1)).strip()
        t = re.sub(r"\s*;\s*", " ", t[:m.start()] + t[m.end():]).strip()
    m = re.search(r"\(\?\??\)\s*=\s*(\S+)|=\s*(\S+)\s*$", t)
    if m:
        f["alternative"] = m.group(1) or m.group(2)
        t = t[:m.start()].strip()
    if re.search(r"\?", t):
        f["unsicher"] = True
        t = re.sub(r"\s*\(\?+\)|\s*\?+", "", t).strip()
    if re.search(r"\(in\)$|\(in\)", t):
        f["geschlecht"] = "F"
        t = re.sub(r"\(in\)", "", t).strip()
    if re.fullmatch(r"N\.?N?\.?|NN\.?|N\. N\.|unbekannt|unknown", t, re.I):
        f["unbekannt"] = True
        return "", f
    m = re.fullmatch(r"(.+?)\s+(von und zu|von der|von dem|von|v\.|de|zu)", t)
    if m:
        t = f"{m.group(2)} {m.group(1)}"
    for wort, g in GESCHLECHT_WORT.items():
        if re.search(rf"\b{wort}\b", t, re.I):
            f["geschlecht"] = g
    t = re.sub(r"\s+", " ", t).strip(" ,;")
    return t, f


# ------------------------------------------------------------------ Alter
EINHEIT = [(r"j(ahre?|\.)?", 365), (r"m(o|onate?|\.)?", 30), (r"w(o|ochen?|\.)?", 7), (r"t(age?|\.)?", 1), (r"st(unden?|d\.?)?", 0)]


def alter_tage(text):
    """'59 J 10 M 4 T', '24 Wochen', '1 Monat', '0' -> Tage (int) oder None."""
    if _leer(text):
        return None
    t = str(text).strip().lower().replace("½", " 0.5")
    if re.fullmatch(r"\d+", t):
        return int(t) * 365                     # nackte Zahl: Jahre ("45" = 45 Jahre; 0 bleibt 0), nie Tage
    tage, gefunden = 0, False
    for zahl, einheit in re.findall(r"(\d+(?:[.,]\d+)?)\s*([a-zäöü.]+)", t):
        for muster, faktor in EINHEIT:
            if re.fullmatch(muster, einheit.rstrip(".")):
                tage += float(zahl.replace(",", ".")) * faktor
                gefunden = True
                break
    if not gefunden:
        m = re.fullmatch(r"(\d+)\s*j.*", t)
        return int(m.group(1)) * 365 if m else None
    return int(round(tage))


# ------------------------------------------------------------------ Datum
def _gueltig(j, mo, ta):
    """Unmoegliche Monate oder Tage (Tippfehler wie 1793-93-04) gelten als unbekannt, das Jahr bleibt."""
    mo = mo if mo and 1 <= mo <= 12 else None
    ta = ta if ta and 1 <= ta <= 31 and mo else None
    return j, mo, ta


def datum_zerlegen(text):
    """-> (jahr, monat|None, tag|None) oder None. 00 heisst unbekannt; unmoegliche Werte ebenso."""
    if _leer(text):
        return None
    t = str(text).strip()
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        j, mo, ta = (int(x) for x in m.groups())
        return _gueltig(j, mo, ta)
    m = re.match(r"(\d{4})-(\d{1,2})$", t)
    if m:
        return _gueltig(int(m.group(1)), int(m.group(2)), None)
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", t)
    if m:
        return _gueltig(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", t)
    return (int(m.group(1)), None, None) if m else None


def datum_praefix(text):
    """'um 1750', 'vor 1800', 'CAL' -> GEDCOM-Praefix oder None."""
    t = str(text or "").strip().lower()
    for muster, p in ((r"^(um|ca|etwa|abt)", "ABT"), (r"^(vor|bef)", "BEF"), (r"^(nach|aft)", "AFT"), (r"^(err|cal|berechnet)", "CAL"), (r"^(est|gesch)", "EST")):
        if re.match(muster, t):
            return p
    return None


def tage_seit(jmt):
    """Ordinal eines (jahr, monat, tag) mit Ersatz fuer Unbekanntes (Mitte)."""
    import datetime as dt
    j, m, t = jmt
    try:
        return dt.date(j, m or 6, t or 15).toordinal()
    except ValueError:                                       # 31. Februar, Monat 93 und aehnliche Schreibfehler
        return dt.date(j, m if m and 1 <= m <= 12 else 6, 1).toordinal()


def datum_minus_tage(jmt, tage):
    """Kalenderdatum `tage` vor dem Datum (Jahr, Monat, Tag): Geburt aus Sterbedatum und Alter."""
    import datetime as dt
    return dt.date.fromordinal(tage_seit(jmt) - tage)


# ------------------------------------------------------------- Schluessel
def koelner(name):
    """Koelner Phonetik: Haag/Hag -> 0, Kriehmann/Kriemann -> 3566, Eberle/Eberlin -> 0175/01756."""
    if not name:
        return ""
    s = name.lower().replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss").replace("ph", "f")
    s = re.sub(r"[^a-z]", "", s)
    if not s:
        return ""
    code = []
    for i, c in enumerate(s):
        prev = s[i - 1] if i else ""
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if c in "aeijouy":
            k = "0"
        elif c == "h":
            k = "-"
        elif c == "b":
            k = "1"
        elif c == "p":
            k = "3" if nxt == "h" else "1"
        elif c in "dt":
            k = "8" if nxt and nxt in "csz" else "2"          # '' in "csz" ist wahr: am Wortende sonst 8 (Schmid/Schmidt)
        elif c in "fvw":
            k = "3"
        elif c in "gkq":
            k = "4"
        elif c == "c":
            if i == 0:
                k = "4" if nxt in "ahkloqrux" else "8"
            elif prev in "sz":
                k = "8"
            elif nxt in "ahkoqux":
                k = "4"
            else:
                k = "8"
        elif c == "x":
            k = "8" if prev and prev in "ckq" else "48"
        elif c == "l":
            k = "5"
        elif c in "mn":
            k = "6"
        elif c == "r":
            k = "7"
        elif c in "sz":
            k = "8"
        else:
            k = ""
        code.append(k)
    raw = "".join(code).replace("-", "")
    out = raw[0] if raw else ""
    for a, b in zip(raw, raw[1:]):
        if b != a:
            out += b
    return out[0] + out[1:].replace("0", "") if out else ""


VORNAME_REGELN = [(r"(?<=...)(?:ius|ii)$|(?<=..[^aeiouäöü])us$", ""),   # lateinisch: Georgius/Georgii -> Georg, Jacobus -> Jacob, Paulus -> Paul
                  (r"(?<!s)c(?=[aou])", "k"), (r"ck", "k"), (r"th", "t"), (r"ph", "f"), (r"y", "i"), (r"ie", "i"), (r"ia$", "ia"),
                  (r"(.)\1", r"\1"), (r"dt$", "t"), (r"ae", "ä"), (r"oe", "ö"), (r"ue", "ü"), (r"ß", "ss"),
                  (r"(?<=[^aeiou])a$", "e")]        # weibliche Endung a/e wechselt (Friderica/Friderike, Catharina/Catharine)
VORNAME_TABELLE = {"johannes": "johann", "joannes": "johann", "johan": "johann", "georgius": "georg", "jacobus": "jacob",
                   "jakobus": "jacob", "jakob": "jacob", "nicolaus": "nikolaus", "conrad": "konrad", "carl": "karl", "caspar": "kaspar",
                   "catharina": "katharina", "christoph": "kristof", "christof": "kristof", "christina": "kristina", "christine": "kristina", "christian": "kristian",
                   "hans": "johann", "hanß": "johann", "hanss": "johann", "hanns": "johann", "jerg": "georg", "jörg": "georg", "görg": "georg", "jeorg": "georg", "jeorgius": "georg", "petrus": "peter", "petri": "peter",
                   "fridrich": "friedrich", "friderich": "friedrich", "friederich": "friedrich",
                   "friderica": "friederike", "friederika": "friederike", "friedrika": "friederike", "friederica": "friederike",
                   "luisa": "luise", "louise": "luise", "luise": "luise", "elisabetha": "elisabeth", "katarina": "katharina",
                   "margretha": "margaretha", "margarete": "margaretha", "magdalene": "magdalena",
                   "dorothee": "dorothea", "sophie": "sophia", "marie": "maria", "rosine": "rosina", "regine": "regina",
                   "hanna": "johanna", "hanne": "johanna", "johanne": "johanna",                      # Maria Hanna = Maria Johanna
                   "matthias": "matthäus", "mathias": "matthäus", "matthes": "matthäus", "mathes": "matthäus", "matheus": "matthäus",
                   "mattheus": "matthäus", "mathäus": "matthäus"}                                      # die Schreiber wechseln zwischen allen


VORNAMEN_AUTOR = {}      # Schreibungen eines Autors: "m" -> "maria", "jos" -> ("joseph", "josepha"); je Projekt, siehe vornamen_setzen


def vornamen_setzen(tabelle):
    """Abkuerzungen und Schreibungen des Autors fuer den Vergleich setzen (Zuordnung, [allgemein.vornamen]):
    {"M.": "Maria", "Jos.": ["Joseph", "Josepha"]}; eine Liste nennt die maennliche und die weibliche Form.
    Ohne Tabelle (None, leer) gilt wieder nur das allgemeine Regelwerk."""
    VORNAMEN_AUTOR.clear()
    for kurz, lang in (tabelle or {}).items():
        k = re.sub(r"[^\wäöüß]", "", kurz.lower())
        if k:
            VORNAMEN_AUTOR[k] = tuple(x.lower() for x in lang) if isinstance(lang, (list, tuple)) else lang.lower()


def vornamen_laden(con):
    """Die Tabelle des Projekts aus der Projektdatei setzen (einstellung 'vornamen', geschrieben beim Einlesen)."""
    import json
    r = con.execute("SELECT wert FROM einstellung WHERE name='vornamen'").fetchone()
    vornamen_setzen(json.loads(r[0]) if r and r[0] else None)


def vorname_kanon(vorname, geschlecht=None):
    """'Nicolaus Christoph' -> 'nikolaus kristof': Schreibvarianten zusammenziehen. Schreibungen des Autors
    (vornamen_setzen) werden vorher aufgeloest; haengt die Langform am Geschlecht und es fehlt, bleibt die Kurzform."""
    if not vorname:
        return ""
    woerter = []
    for w in re.split(r"[\s-]+", vorname.lower().strip()):
        w = re.sub(r"[^\wäöüß]", "", w)
        lang = VORNAMEN_AUTOR.get(w)
        if isinstance(lang, tuple):
            lang = lang[0] if geschlecht == "M" else lang[1] if geschlecht == "F" and len(lang) > 1 else None
        woerter += lang.split() if lang else [w]
    out = []
    for w in woerter:
        w = re.sub(r"[^\wäöüß]", "", w)
        if not w:
            continue
        w = VORNAME_TABELLE.get(w, w)
        for muster, ersatz in VORNAME_REGELN:
            w = re.sub(muster, ersatz, w)
        out.append(w)
    return " ".join(out)


MAENNLICH = set("""antonius silvester sylvester evangelist christ aloys aloysius antoni baptist johann hans georg michael martin jacob jakob christian christoph andreas friedrich adam bernhard
david daniel philipp peter paul konrad conrad leonhard ludwig matthias matthäus nicolaus nikolaus sebastian simon
stephan stefan tobias valentin wilhelm wolf wolfgang zacharias kaspar caspar melchior balthasar gottfried gottlieb
josef joseph karl carl heinrich ernst ferdinand franz lorenz benedikt bartholome bartholomäus jörg ulrich albrecht
alexander anton august eberhard erhard friedlieb israel johannes markus marcus nikolaus vollrad
leopold lucas lukas augustin gregor gregorius franciscus barnabas vincenz florian anselm isidor laurentius ignatius
dominicus dionys dionysius benedict theobald hubert albert eduard gabriel egidius julius theodor leonardus fridericus
josephus raymund simeon robert paulus maximilian clemens stanislaus blasius jonas cornelius theodosius hilarius roman
magnus elias moritz norbert stephanus georgius leo hermann hieronymus gustav""".split())
WEIBLICH = set("""anna maria margaretha margarete katharina catharina elisabeth elisabetha barbara eva susanna susanne
christina christine dorothea dorothee magdalena agnes ursula rosina regina sabina judith juliana sophia sophie
friederike friederika friderica friedrika johanna justina lucia sara sarah salome helena helene anastasia apollonia
cordula felicitas gertrud hedwig kunigunde kunigunda ottilia sibylla sibilla veronica veronika agatha agathe
brigitte brigitta clara klara eleonora eleonore luisa luise louise eberhardina francisca franziska wilhelmina
wilhelmine augusta auguste karoline caroline charlotte amalia amalie philippina ernestina
apolonia cäcilia caecilia cecilia lutgard luitgard krescentia crescentia rosa margareth paulina martina florentina bertha martha ignatia
udalrica birgitta albertina angela beate seraphina josephina mathilda""".split())


def stand_art(stand):
    """Familienstand grob: 'ehe' (verheiratet, Witwe, Hausfrau ...), 'ledig', 'kind' (Saeugling, Knabe ...) oder None."""
    s = (stand or "").lower()
    if not s:
        return None
    if re.search(r"witw|verh|ehe|hausfrau|weib|uxor|vidu", s):
        return "ehe"
    if re.search(r"ledig|jungfr|jungges|gesell|virgo", s):
        return "ledig"
    if re.search(r"s[äa]ugl|kind|knab|m[äa]dchen|s[öo]hn|t[öo]chter|infans|puer", s):
        return "kind"
    return None


# Ehepartner-Spalte als freier Satz: "ledig", "verh.; k.A. zur Ehefrau", "Ehemann war Peter Kessler; Maurer",
# "Wittwe des Johannes Baumann, Bürger". Nur was sicher ist, wird Person; der Rest bleibt Text.
_STAND_WORT = [(re.compile(r"^\(?(offensichtlich\s+)?(ledig|unverheiratet\w*|jungfer|jungfrau)\)?$", re.I), "ledig"),
               (re.compile(r"^(verh|verheiratet|ver|verlh)\.?$", re.I), "verheiratet"),
               (re.compile(r"^((soldaten)?witt?we(r)?|wittib)(\s+dahier)?$", re.I), "verwitwet")]
_OHNE_ANGABE = re.compile(r"^(k\.?\s?a\.?|keine angabe)(\s+(zur|zum)\s+(ehefrau|ehemann|ehegattin|gatten|gattin))?$|^(ehemann|ehefrau)$", re.I)
_EHE_SATZ = re.compile(r"\b(?P<wort>Ehemann|Ehefrau|Mann|Witt?we|Wittib|Witwer|Gattin|Gatte)\b"
                       r"(?:\s+(?:war|ist|heißt|heisst|des|der|von))*\s*:?\s*(?P<tot>(?:weil\.|weyl\.|verst\.|\+)\s*)?"
                       r"(?P<name>[A-ZÄÖÜ][\wäöüß]*\.?(?:\s+[A-ZÄÖÜ][\wäöüß]*\.?){1,3})(?P<rest>.*)$")


def _vorname_bekannt(w):
    w = re.sub(r"[^\wäöüß]", "", w.lower())
    return w in MAENNLICH or w in WEIBLICH or w in VORNAMEN_AUTOR


def ehepartner_satz(text):
    """Inhalt einer Ehepartner-Spalte -> (Personenangabe oder None, Familienstand der Hauptperson oder None, Resttext oder None).

    "Name, Vorname, Zusatz" bleibt unveraendert. Nur Familienstand ("ledig", "verh.; k.A. zur Ehefrau") wird Stand der
    Hauptperson, keine Person. Ein Satz wird nur dann Person, wenn nach Ehemann/Ehefrau/Wittwe des ... ein bekannter
    Vorname und ein Nachname folgen ("Ehemann war Peter Kessler; Maurer" -> "Kessler, Peter, Maurer"). Mehrere Ehen und alles
    Unklare bleiben als Text (Rest)."""
    if _leer(text):
        return None, None, None
    t = re.sub(r"\s+", " ", str(text)).strip().strip('"').strip()
    kopf = re.split(r"[,;:]", t)[0].strip()
    if re.match(r"^[^,;:]+,\s*\S", t) and not any(m.match(kopf) for m, _ in _STAND_WORT) and not _OHNE_ANGABE.match(kopf) \
            and not _EHE_SATZ.search(kopf) and not re.search(r"\b(des|der|ihr|ihres)\b", kopf, re.I):
        return text, None, None                                       # gewohnte Form "Name, Vorname"
    teile = [x.strip() for x in re.split(r"[;,]", t) if x.strip()]
    stand = None
    if teile and all(any(m.match(x) for m, _ in _STAND_WORT) or _OHNE_ANGABE.match(x) for x in teile):
        for x in teile:
            for m, s in _STAND_WORT:
                if m.match(x) and not stand:
                    stand = s
        return None, stand, None
    if re.search(r"\b[12]\.\s*(Ehe|Mann)", t) or re.search(r"\bder\s+2\.", t):
        return None, "verwitwet", t                                   # mehrere Ehen: nur Text
    if re.search(r"\b(witt?we|wittib|witwer|verst\.|weil\.|weyl\.)", t, re.I):
        stand = "verwitwet"
    m = re.match(r"^(?:ihr\s+|der\s+)?(?:Ehemann|Ehefrau)(?:\s+war)?\s*:\s*([^,;:]+,\s*[A-ZÄÖÜ].*)$", t)
    if m:                                                             # "Ehefrau: Rulandin, Barbara": gewohnte Form nach dem Wort
        return m.group(1) + (", weyl." if stand == "verwitwet" else ""), stand, None
    m = _EHE_SATZ.search(t)
    if m:
        worte = m.group("name").split()
        vornamen, name = worte[:-1], worte[-1]
        if vornamen and _vorname_bekannt(vornamen[0]) and not _vorname_bekannt(name) and not name.endswith("."):
            zusatz = re.sub(r"^[\s,;:]+", "", m.group("rest")).strip(" ;,")
            person = f"{name}, {' '.join(vornamen)}" + (", weyl." if m.group("tot") or stand == "verwitwet" else "") + (f", {zusatz}" if zusatz else "")
            return person, stand, None
    return None, stand, t


def geschlecht_aus_vorname(vorname):
    """M/F aus bekannten Vornamen (Listen MAENNLICH/WEIBLICH), sonst None."""
    if not vorname:
        return None
    for w in re.split(r"[\s-]+", vorname.lower()):
        w = re.sub(r"[^\wäöüß]", "", w)
        if w in MAENNLICH:
            return "M"
        if w in WEIBLICH:
            return "F"
    return None


def levenshtein(a, b):
    """Schreibdistanz zweier Strings (Einfuegen, Loeschen, Ersetzen), ohne Gross/Klein."""
    a, b = (a or "").lower(), (b or "").lower()
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def namen_aehnlich(a, b, schl_a=None, schl_b=None):
    """Nachnamen gleich genug? Gleicher Koelner Schluessel oder kleine Schreibdistanz."""
    if not a or not b:
        return False
    if a.lower() == b.lower():
        return True
    if (schl_a or koelner(a)) == (schl_b or koelner(b)):
        return True
    d = levenshtein(a, b)                                    # ein Buchstabe immer; zwei nur bei laengeren Namen mit
    return d <= 1 or (d == 2 and max(len(a), len(b)) >= 7 and a[:3].lower() == b[:3].lower())   # gleichem Anfang (Aberle/Aberlin, nicht Weber/Wegmer)




FUELLNAMEN = {w for n in ("Johann", "Johannes", "Hans", "Anna", "Maria") for w in vorname_kanon(n).split()}   # Beinamen, die fast jeder traegt


def vornamen_punkte(a_kanon, b_kanon):
    """100 gleich; einer gegen mehrere: 90 Rufname vorn (Jacob = Jacob Friedrich), 80 Rufname hinten
    (Jacob = Johann Jacob), 60/40 wenn der gemeinsame Name nur Johann/Anna/Maria ist; mehrere gegen mehrere:
    70 zwei gemeinsame, sonst 0 verschieden; None wenn einer fehlt."""
    if not a_kanon or not b_kanon:
        return None
    if a_kanon == b_kanon:
        return 100
    ta, tb = a_kanon.split(), b_kanon.split()
    if len(ta) == 1 or len(tb) == 1:
        einer, mehrere = (ta[0], tb) if len(ta) == 1 else (tb[0], ta)
        if einer == mehrere[0]:
            return 60 if einer in FUELLNAMEN else 90
        if einer in mehrere:
            return 40 if einer in FUELLNAMEN else 80
        return 0
    gemeinsam = [t for t in ta if t in tb]
    return 70 if len(gemeinsam) >= 2 else 0                  # Johann Georg gegen Christoph Georg: verschieden


def vornamen_widerspruch(a_kanon, b_kanon):
    """Echter Widerspruch fuer Vetos: beide bekannt und kein gemeinsamer Namensteil."""
    if not a_kanon or not b_kanon:
        return False
    return not (set(a_kanon.split()) & set(b_kanon.split()))
