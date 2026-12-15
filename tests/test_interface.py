"""Tests de l'interface de messages-ops.html : accueil par message, un écran par message, message en bas de l'écran.

Lancement, depuis la racine du dépôt :  python3 tests/test_interface.py
Référence : tests/reference-2026.11.23g.html, dernière version à onglets. Le moteur de rédaction n'a pas changé
avec la nouvelle interface : à saisie égale, les deux fichiers doivent écrire le même message.
"""
import sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright

ICI = Path(__file__).resolve().parent
V1 = (ICI / "reference-2026.11.23g.html").as_uri()
V2 = (ICI.parent / "messages-ops.html").as_uri()
echecs = []


def verifier(nom, obtenu, attendu):
    ok = obtenu == attendu
    print(("OK   " if ok else "ÉCHEC") + " — " + nom)
    if not ok:
        echecs.append(nom)
        print("  attendu : " + str(attendu).replace("\n", "\n            "))
        print("  obtenu  : " + str(obtenu).replace("\n", "\n            "))


def ouvrir(nav, url, ctx=None):
    ctx = ctx or nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("console", lambda m: erreurs.append(m.text) if m.type == "error" and "ERR_FILE_NOT_FOUND" not in m.text else None)
    page.goto(url)
    page.wait_for_selector("#ngrid button", state="attached")
    return page, erreurs, ctx


def saisir_arrivee(page):
    """La même saisie sur les deux versions : douleur thoracique, femme de 26 ans, UR, Javrezac, SMUR demandé."""
    page.locator("#ngrid button", has_text="Douleur thoracique").first.click()
    page.fill("#age", "26")
    page.locator("#sxSeg button[data-s=Femme]").click()
    page.locator("#etat .chip[data-v=UR]").click()
    page.fill("#commune", "Javrezac")
    # victime à l'adresse du départ : à cocher dans le programme, déjà cochée dans la référence
    page.evaluate("(()=>{const c=document.querySelector('#adrind .chip');if(c.getAttribute('aria-pressed')!=='true')c.click();})()")
    page.locator("#ctxlieu .chip", has_text="Domicile").first.click()
    page.locator("#surlieux .chip", has_text="Police municipale").first.click()
    page.evaluate("document.querySelector('#renf .chip[data-r=\"SMUR\"]').click()")
    # « En cours de bilan » : coché d'office dans la référence, à cocher dans le programme
    page.evaluate("(()=>{const c=[...document.querySelectorAll('#actS .chip')].find(x=>/bilan/i.test(x.textContent));if(c.getAttribute('aria-pressed')!=='true')c.click();})()")


def visible(page, sel):
    return page.locator(sel).first.is_visible()


with sync_playwright() as pw:
    nav = pw.chromium.launch(channel="chrome")

    # ── référence : ce que la version actuelle écrit pour cette saisie
    p1, e1, _ = ouvrir(nav, V1)
    saisir_arrivee(p1)
    p1.locator(".tab[data-v=codis]").click()
    ref = {}
    for sup in ("radio", "ecrit"):
        p1.locator(f"#supSeg button[data-s={sup}]").click()
        for m in ("ambiance", "cr"):
            p1.locator(f"#msgSeg button[data-m={m}]").click()
            ref[sup + " " + m] = p1.locator("#out").input_value()
    p1.close()

    # ── accueil
    page, err, ctx = ouvrir(nav, V2)
    verifier("Accueil affiché à l'ouverture", [visible(page, "#v-accueil"), visible(page, "#v-saisie"), visible(page, "#v-codis")], [True, False, False])
    verifier("Quatre messages proposés", page.locator(".carte:not(.ipmc) .ct b").all_inner_texts(), ["Ambiance", "Complément", "Bilan SAMU", "Compte rendu"])
    verifier("États de départ", page.locator(".carte:not(.ipmc) .ce").all_inner_texts(), ["À faire", "Si besoin", "À faire", "À faire"])
    verifier("Le premier message à passer est mis en avant", page.locator(".carte.actif .ct b").all_inner_texts(), ["Ambiance"])
    verifier("Engin et type d'intervention à l'accueil", [visible(page, "#engin"), visible(page, "#typeSeg")], [True, True])
    verifier("Navigation d'origine masquée", [visible(page, ".dock"), visible(page, "#phSeg")], [False, False])

    # ── ambiance : saisie puis message sur le même écran
    page.locator(".carte[data-e=ambiance]").click()
    verifier("Ambiance : saisie et message sur le même écran",
             [visible(page, "#ph-arr"), visible(page, "#ph-bil"), visible(page, "#ph-fin"), visible(page, "#out"), visible(page, "#msgSeg"), visible(page, "#aHome")],
             [True, False, False, True, False, True])
    verifier("Ambiance : titre de l'écran", page.locator(".brand b").inner_text(), "AMBIANCE")
    verifier("Ambiance : étapes numérotées dans l'ordre",
             [t for t in page.locator("#ph-arr .gl").all_text_contents() if t[:1].isdigit()],
             ["1 · Ce que je constate", "2 · La victime", "3 · Où", "4 · Déjà sur les lieux", "5 · Je demande", "6 · Je fais"])
    ordre = page.evaluate("""() => { const y = s => document.querySelector(s).getBoundingClientRect().top;
        return y('#etat') < y('#aggrav') && y('#aggrav') < y('#addxv') && y('#addxv') < y('#commune') && y('#actS') < y('#out'); }""")
    verifier("Ambiance : état de la victime avec la victime, message en bas de page", ordre, True)
    verifier("Rien de coché d'office : ni l'adresse du départ, ni un service sur les lieux, ni une action",
             page.evaluate("[multi('adrind').length, multi('surlieux').length, multi('actS').length]"), [0, 0, 0])
    verifier("Sans adresse ni case cochée, le message la réclame",
             ["à l'adresse : [adresse]" in page.locator("#out").input_value(), "Adresse manquante" in page.locator("#wC").inner_text()], [True, True])
    # ── l'âge calculé depuis une date de naissance
    from datetime import date
    auj = date.today()
    def age_attendu(j, m, a):
        mois = (auj.year - a) * 12 + (auj.month - m) - (1 if auj.day < j else 0)
        return [str(mois), "mois"] if mois < 24 else [str(mois // 12), "ans"]
    page.locator(".ddn").fill("12031968")
    verifier("Date de naissance : huit chiffres suffisent, l'âge est calculé et la date effacée",
             [page.input_value("#age"), page.input_value("#ageu"), page.input_value(".ddn"), "calculé depuis le 12/03/1968" in page.locator("#ddnInfo").inner_text()],
             age_attendu(12, 3, 1968) + ["", True])
    verifier("Date de naissance : l'âge calculé passe dans le message", ("de " + age_attendu(12, 3, 1968)[0] + " ans") in page.locator("#out").input_value(), True)
    page.locator(".ddn").fill("15/06/25")
    page.locator(".ddn").blur()
    verifier("Date de naissance : année sur deux chiffres, nourrisson compté en mois", [page.input_value("#age"), page.input_value("#ageu")], age_attendu(15, 6, 2025))
    page.locator(".ddn").fill("32131990")
    verifier("Date de naissance : une date impossible est signalée, l'âge ne bouge pas",
             ["Date non reconnue" in page.locator("#ddnInfo").inner_text(), page.input_value("#age")], [True, age_attendu(15, 6, 2025)[0]])
    page.locator(".ddn").fill("")
    verifier("Date de naissance : rien n'en est enregistré", "1968" in page.evaluate("localStorage.getItem('msgops.v1')||''"), False)
    page.fill("#age", "")
    page.select_option("#ageu", "ans")
    saisir_arrivee(page)
    page.evaluate("document.querySelector('#renf .chip[data-r=\"Chef de Groupe\"]').click()")
    verifier("Chef de groupe demandé : le choix « pour action » ou « pour information » apparaît, juste sous les demandes",
             [visible(page, "#cdgMode"), page.evaluate("document.querySelector('#cdgMode').previousElementSibling.id")], [True, "renf"])
    page.locator("#cdgMode .chip", has_text="pour information").click()
    verifier("Chef de groupe pour information : dit dans la demande", page.locator("#out").input_value().split("\n")[1], "Je demande : SMUR et Chef de Groupe pour information")
    page.evaluate("document.querySelector('#renf .chip[data-r=\"Chef de Groupe\"]').click()")
    verifier("Chef de groupe retiré : le choix disparaît", [visible(page, "#cdgMode"), page.locator("#out").input_value().split("\n")[1]], [False, "Je demande : SMUR"])
    verifier("Ambiance radio : même message que la version actuelle", page.locator("#out").input_value(), ref["radio ambiance"])
    page.locator("#supSeg button[data-s=ecrit]").click()
    verifier("Ambiance écrite : même message que la version actuelle", page.locator("#out").input_value(), ref["ecrit ambiance"])
    page.locator("#supSeg button[data-s=radio]").click()
    ambiance_passee = page.locator("#out").input_value()
    page.locator("#passeV2").click()
    verifier("Message passé : gardé au journal, bouton de copie à l'accueil",
             [page.evaluate("S.journal.map(m=>m.l)"), page.evaluate("S.journal[0].t") == ambiance_passee, page.locator("#copJ").inner_text()],
             [["Ambiance · radio"], True, "Copier le message passé"])
    verifier("Message passé : retour à l'accueil", [visible(page, "#v-accueil"), visible(page, "#v-saisie")], [True, False])
    verifier("Message passé : l'ambiance est notée, le suivant est mis en avant",
             [page.locator(".carte:not(.ipmc) .ce").all_inner_texts(), page.locator(".carte.actif .ct b").all_inner_texts()],
             [["Passé", "Si besoin", "À faire", "À faire"], ["Bilan SAMU"]])

    # ── compte rendu
    page.locator(".carte[data-e=cr]").click()
    verifier("Compte rendu : saisie de fin, groupe horaire et message",
             [visible(page, "#ph-fin"), visible(page, "#ph-arr"), visible(page, "#ghCBox"), visible(page, "#out"), page.evaluate("S.msg")],
             [True, False, True, True, "cr"])
    verifier("Compte rendu radio : même message que la version actuelle", page.locator("#out").input_value(), ref["radio cr"])
    page.locator("#supSeg button[data-s=ecrit]").click()
    verifier("Compte rendu écrit : même message que la version actuelle", page.locator("#out").input_value(), ref["ecrit cr"])
    page.locator("#supSeg button[data-s=radio]").click()
    page.locator("#aHome").click()

    # ── complément
    page.locator(".carte[data-e=comp]").click()
    verifier("Complément : demande en plus et message, sans la saisie d'arrivée",
             [visible(page, "#compBox"), visible(page, "#v-saisie"), visible(page, "#out"), visible(page, "#passeV2"), page.evaluate("S.msg")],
             [True, False, True, False, "comp"])
    verifier("Complément : catégorie et autres victimes modifiables sur place", [visible(page, "#etat"), visible(page, "#addxv")], [True, True])
    page.locator("#addxv").click()
    verifier("Complément : une victime ajoutée compte pour les messages suivants, sans bilan humain dans le complément",
             [page.evaluate("bilanHumain()"), "Bilan humain" in page.locator("#out").input_value()], ["2 victimes UR", False])
    page.evaluate("document.querySelector('#compRenf .chip').click()")
    page.locator("#compPasse").click()
    page.locator("#aHome").click()
    verifier("Complément passé : compté à l'accueil", page.locator(".carte[data-e=comp] .ce").inner_text(), "1 passé")
    page.locator(".carte[data-e=ambiance]").click()
    ordre = page.evaluate("""() => { const y = s => document.querySelector(s).getBoundingClientRect().top;
        return y('#etat') < y('#aggrav') && y('#aggrav') < y('#addxv') && y('#addxv') < y('#commune'); }""")
    verifier("Retour à l'ambiance : les victimes ont repris leur place, la victime ajoutée est là", [ordre, page.evaluate("S.sapX.length")], [True, 1])
    page.locator("#aHome").click()

    # ── bilan SAMU
    page.locator(".carte[data-e=samu]").click()
    verifier("Bilan SAMU : saisie du bilan, annonce et témoins",
             [visible(page, "#ph-bil"), visible(page, "#scr"), visible(page, ".dock .locks"), visible(page, ".dock .tabs"), visible(page, "#out")],
             [True, True, True, False, False])
    verifier("Bilan SAMU : les sept étapes dans l'ordre de la maquette",
             page.evaluate("""() => Array.from(document.querySelectorAll('#ph-bil > *')).filter(e => !e.hidden && e.offsetParent !== null)
                 .map(e => ((e.querySelector('.sh, summary b, .gl') || {}).textContent || '').replace('verrou', '')).slice(0, 7)"""),
             ["1 · Depuis quand", "2 · Constantes", "3 · Anticoagulant ou antiagrégant", "Examen clinique", "Douleur : PQRST", "Antécédents : MHTAA", "7 · Régulation CRRA 15 : je demande"])
    verifier("Bilan SAMU : examen, douleur et antécédents repliés ; anticoagulant, température et glycémie sous les yeux",
             [visible(page, "#pup"), visible(page, "#pq_r"), visible(page, "#ttt"), visible(page, "#acg"), visible(page, "#temp"), visible(page, "#gly"), visible(page, "#glyu")],
             [False, False, False, True, True, True, True])
    page.locator("#dEx > summary").click()
    verifier("Examen clinique : respiration et FAST présents, ictère retiré",
             [visible(page, "#resp"), visible(page, "#fast"), page.locator("#teg .chip", has_text="Ictère").count()], [True, True, 0])
    page.locator("#fast .chip", has_text="Visage").click()
    page.locator("#resp .chip", has_text="Tirage").click()
    verifier("Examen clinique : les signes cochés passent dans l'annonce", ["paralysie faciale" in page.evaluate("bAnnonce()").lower(), "tirage" in page.evaluate("bAnnonce()").lower()], [True, True])
    page.locator("#exRas").click()
    verifier("Examen sans particularité : tout passe à « normal »",
             page.evaluate("[multi('pup'), multi('teg'), multi('resp'), multi('fast'), one('abdo')].map(x=>String(x)).join('|')"), "__norm|__norm|__norm|__norm|__norm")
    page.locator("#sPQ > summary").click()
    page.locator("#dMh > summary").click()
    verifier("Bilan SAMU : une flèche déplie le PQRST (avec l'échelle de la douleur) et le MHTAA",
             [visible(page, "#pq_p"), visible(page, "#pq_q"), visible(page, "#en"), visible(page, "#hospit"), visible(page, "#fagg"), visible(page, "#allerg")],
             [True, True, True, True, True, True])
    page.locator("#addpq").click()
    page.locator('#pqX input[data-pk=r]').fill("au bras gauche")
    page.locator('#pqX input[data-pk=s]').fill("4")
    verifier("PQRST : une autre douleur s'ajoute avec sa région et sa cotation", page.locator("#pqEtat").inner_text(), "Douleur au bras gauche, cotée 4 sur 10.")
    page.locator('#pqX [data-pd]').click()
    verifier("PQRST : une douleur ajoutée se supprime", [page.locator('#pqX input').count(), page.evaluate("S.pqX.length")], [0, 0])
    page.fill("#en", "6")
    verifier("Bilan SAMU : la ligne repliée résume ce qui est saisi", page.locator("#pqEtat").inner_text(), "Douleur cotée 6 sur 10.")
    page.locator("#passeS").click()
    verifier("Bilan passé : noté à l'accueil", page.locator(".carte:not(.ipmc) .ce").all_inner_texts(), ["Passé", "1 passé", "Passé", "À faire"])
    verifier("Journal : ambiance, complément et bilan, dans l'ordre",
             [page.evaluate("S.journal.map(m=>m.l)"), page.locator("#copJ").inner_text()],
             [["Ambiance · radio", "Complément n° 1 · radio", "Bilan SAMU"], "Copier les 3 messages passés"])

    # ── outils
    page.locator(".acc-outils button[data-e=reglages]").click()
    verifier("Réglages et historique accessibles", [visible(page, "#s10"), visible(page, "#v-saisie")], [True, False])
    page.locator("#aHome").click()
    page.locator(".acc-outils button[data-e=glo]").click()
    verifier("Lexique accessible", visible(page, "#gsearch"), True)
    page.locator("#aHome").click()

    # ── l'accident de la circulation se déclare aussi depuis l'ambiance du secours à personne
    page.locator(".carte[data-e=ambiance]").click()
    verifier("Ambiance SAP : bouton vers le routier, rubriques routières masquées", [visible(page, "#versRoutier"), visible(page, "#vsit"), visible(page, "#axeBox")], [True, False, False])
    page.locator("#versRoutier").click()
    verifier("Accident de la circulation : l'ambiance routier s'ouvre, avec « Dans le véhicule » et les axes fréquents",
             [page.evaluate("S.type"), visible(page, "#sR"), visible(page, "#vsit"), visible(page, "#axeBox"), visible(page, "#versRoutier")],
             ["ROUTIER", True, True, True, False])
    page.locator("#aHome").click()
    page.locator("#typeSeg button[data-t=SAP]").click()
    page.select_option("#engin", "VSR")
    verifier("Engin VSR : l'accueil passe en routier", page.evaluate("S.type"), "ROUTIER")
    page.select_option("#engin", "VSAV 1")
    page.locator("#typeSeg button[data-t=SAP]").click()

    # ── routier depuis l'accueil
    page.locator("#typeSeg button[data-t=ROUTIER]").click()
    page.locator(".carte[data-e=ambiance]").click()
    verifier("Routier : la rubrique accident apparaît dans l'ambiance", [visible(page, "#sR"), visible(page, "#actR")], [True, True])
    verifier("Routier : le chargement est une rubrique à part, après « Je fais »",
             page.evaluate("(()=>{const y=q=>document.querySelector(q).getBoundingClientRect().top;return y('#actR')<y('#charg')&&!!document.querySelector('#secCharg #charg');})()"), True)
    page.evaluate("document.querySelector('#renf .chip[data-r=\"Chef de Groupe\"]').click()")
    ecart = page.evaluate("(()=>{const y=q=>document.querySelector(q).getBoundingClientRect();return Math.round(y('#cdgMode').top-y('#renf').bottom);})()")
    verifier("Routier : le choix du chef de groupe apparaît collé aux demandes", [visible(page, "#cdgMode"), 0 <= ecart < 40], [True, True])
    page.locator("#cdgMode .chip", has_text="pour action").click()
    verifier("Routier : chef de groupe pour action, dit dans la demande", page.locator("#out").input_value().split("\n")[1], "Je demande : Chef de Groupe pour action")
    page.evaluate("document.querySelector('#renf .chip[data-r=\"Chef de Groupe\"]').click()")
    verifier("Routier : rien de coché d'office, ni demande ni action",
             [page.locator("#out").input_value().split("\n")[1], page.evaluate("multi('actR').length + multi('actRf').length")], ["Secours suffisants", 0])
    page.locator("#aHome").click()
    page.locator("#typeSeg button[data-t=SAP]").click()

    # ── rechargement : l'état est conservé, l'accueil revient
    page.reload()
    page.wait_for_selector("#ngrid button", state="attached")
    verifier("Rechargement : accueil et états conservés",
             [visible(page, "#v-accueil"), page.locator(".carte:not(.ipmc) .ce").all_inner_texts(), page.input_value("#commune")],
             [True, ["Passé", "1 passé", "Passé", "À faire"], "Javrezac"])

    # ── nouvelle intervention
    page.locator("#rst").click()
    page.locator("#rst").click()
    verifier("Nouvelle intervention : tout repart de zéro, à l'accueil",
             [visible(page, "#v-accueil"), page.locator(".carte:not(.ipmc) .ce").all_inner_texts(), page.input_value("#age"), visible(page, "#copJ")],
             [True, ["À faire", "Si besoin", "À faire", "À faire"], "", False])
    page.locator(".acc-outils button[data-e=reglages]").click()
    page.locator("#s10 summary").click()
    archive = page.locator("#hist .hi").first.inner_text()
    verifier("Historique : l'intervention archivée garde tous ses messages passés",
             ["3 MESSAGES PASSÉS" in archive.upper(), "Ambiance · radio" in archive, "Complément n° 1 · radio" in archive, "Bilan SAMU" in archive, ambiance_passee.split("\n")[1] in archive],
             [True, True, True, True, True])
    page.locator("#aHome").click()
    # ── une saisie ancienne restée en mémoire est signalée dès l'accueil
    page.evaluate("document.querySelector('#age').value='40';sauver()")
    # deux heures plus tard : l'horloge de la page rechargée est avancée
    page.add_init_script("(()=>{const r=Date.now.bind(Date);Date.now=()=>r()+2*3600*1000;})()")
    page.reload()
    page.wait_for_selector("#ngrid button", state="attached")
    verifier("Saisie d'une intervention précédente : avertissement visible à l'accueil", [visible(page, "#v-accueil"), visible(page, "#bnPrev")], [True, True])
    page.locator("#bnNew").click()
    verifier("Avertissement : « Nouvelle intervention » remet à zéro", [visible(page, "#bnPrev"), page.input_value("#age")], [False, ""])
    verifier("Aucune erreur JavaScript", json.dumps(err), "[]")

    # ── passage de l'ancienne version à la nouvelle : la saisie et les réglages enregistrés sont repris
    pa, ea, ctx2 = ouvrir(nav, V1)
    pa.fill("#commune", "Cherves-Richemont")
    pa.fill("#age", "63")
    pa.evaluate("document.querySelector('#cis').value='Jarnac';sauver()")
    pa.close()
    pb, eb, _ = ouvrir(nav, V2, ctx2)
    verifier("Reprise des données de l'ancienne version",
             [pb.input_value("#commune"), pb.input_value("#age"), pb.input_value("#cis"), visible(pb, "#v-accueil"), json.dumps(eb)],
             ["Cherves-Richemont", "63", "Jarnac", True, "[]"])
    pb.close()

    # ── constantes du bilan SAMU : PAM calculée à la place du débit, débit sur la ligne du dispositif
    ctxp = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pp = ctxp.new_page()
    ep = []
    pp.on("pageerror", lambda e: ep.append(str(e)))
    pp.goto(V2)
    pp.wait_for_selector("#ngrid button", state="attached")
    pp.locator(".carte[data-e=samu]").click()
    constantes = "r=>reserve().filter(x=>x.q==='Constantes').map(x=>x.r).join('')"
    verifier("Constantes : six cases, la PAM à la place du débit ; elle se lit et ne se saisit pas",
             pp.evaluate("""(()=>{const c=[...document.querySelectorAll('.qk > *')];
               return [c.map(x=>x.querySelector('span').textContent), document.getElementById('pam').tagName,
                       !!document.getElementById('o2').closest('.qk'), document.querySelector('.qk').querySelectorAll('input').length];})()"""),
             [["SpO₂ %", "FC", "FR", "PA syst.", "PA diast.", "PAM mmHg"], "OUTPUT", False, 5])
    verifier("PAM : « — » tant que rien n'est saisi", pp.locator("#pam").inner_text(), "—")
    pp.fill("#pas", "128")
    verifier("PAM : « — » avec la systolique seule ; le bilan dit la tension sans PAM",
             [pp.locator("#pam").inner_text(), pp.evaluate(constantes)], ["—", "TA 128/? mmHg"])
    pp.fill("#pad", "80")
    verifier("PAM : (128 + 2 × 80) / 3 = 96, affichée et écrite après la tension",
             [pp.locator("#pam").inner_text(), pp.evaluate(constantes), visible(pp, "#pam")], ["96", "TA 128/80 (PAM 96) mmHg", True])
    arrondis = []
    for s_, d_ in ((125, 82), (135, 88), (130, 85), (90, 60), (85, 50)):
        pp.fill("#pas", str(s_)); pp.fill("#pad", str(d_))
        arrondis.append(pp.locator("#pam").inner_text())
    verifier("PAM : arrondie à l'entier le plus proche (96,3 → 96 ; 103,7 → 104 ; 100 ; 70 ; 61,7 → 62)", arrondis, ["96", "104", "100", "70", "62"])
    verifier("PAM : dite après une tension anormale dans l'annonce, la petite étiquette reste courte",
             ["ypotendu à 85 sur 50, PAM à 62" in pp.evaluate("bAnnonce()"), pp.locator("#q-pa").inner_text()],
             [True, "hypotendu à 85 sur 50"])
    # chacun des quatre événements met la PAM à jour, sans passer par le reste du programme
    suivis = []
    for champ, valeur, evenement in (("pas", "120", "input"), ("pas", "150", "change"), ("pad", "90", "input"), ("pad", "60", "change")):
        pp.evaluate("([c,v,e])=>{const x=document.getElementById(c);x.value=v;x.dispatchEvent(new Event(e));}", [champ, valeur, evenement])
        suivis.append(pp.locator("#pam").inner_text())
    verifier("PAM : recalculée sur input et sur change, pour la systolique comme pour la diastolique",
             suivis, ["73", "83", "110", "90"])
    pp.fill("#pas", "120"); pp.fill("#pad", "75")
    verifier("PAM : une tension normale reste « normotendu » à l'oral, la PAM figure dans les constantes écrites",
             ["PAM" in pp.evaluate("bAnnonce()"), pp.evaluate(constantes)], [False, "TA 120/75 (PAM 90) mmHg"])
    pp.fill("#pad", "")
    verifier("PAM : revient à « — » si la diastolique est effacée", [pp.locator("#pam").inner_text(), pp.evaluate(constantes)], ["—", "TA 120/? mmHg"])
    # PAM inférieure à 65 : signe de détresse circulatoire, classement UA proposé
    alerte = "(()=>{rendre();return [...document.querySelectorAll('#wC .w')].map(e=>e.textContent).filter(t=>/UA à envisager/.test(t)).join('|');})()"
    circ = "detresses().filter(d=>d.t==='circulatoire').map(d=>d.e.join(', ')).join('')"
    pp.fill("#pas", "95"); pp.fill("#pad", "40")
    verifier("PAM 58 avec une systolique à 95 : détresse circulatoire signalée, classement UA proposé",
             [pp.locator("#pam").inner_text(), pp.evaluate(circ), pp.evaluate(alerte), pp.locator("#q-pam").inner_text(),
              "a" in pp.get_attribute("#q-pam", "class").split(), "Détresse circulatoire : PAM 58" in pp.locator("#detbox").inner_text()],
             ["58", "PAM 58", "Signes de détresse circulatoire (PAM 58) : état UA à envisager.", "inférieure à 65", True, True])
    pp.fill("#pas", "85"); pp.fill("#pad", "45")
    verifier("PAM 58 avec une systolique à 85 : les deux signes sont cités", pp.evaluate(circ), "systolique 85, PAM 58")
    pp.fill("#pas", "100"); pp.fill("#pad", "46")
    verifier("PAM à 64, systolique à 100 : signalée",
             [pp.locator("#pam").inner_text(), pp.evaluate(circ), pp.locator("#q-pam").inner_text()], ["64", "PAM 64", "inférieure à 65"])
    pp.fill("#pas", "105"); pp.fill("#pad", "45")
    verifier("PAM à 65 tout juste : pas de signalement",
             [pp.locator("#pam").inner_text(), pp.evaluate(circ), pp.evaluate(alerte), pp.locator("#q-pam").inner_text()], ["65", "", "", "calculée"])
    pp.fill("#pas", "95"); pp.fill("#pad", "40")
    pp.evaluate("document.querySelector('#etat .chip[data-v=UA]').click()")
    verifier("PAM 58, victime déjà classée UA : plus de proposition", pp.evaluate(alerte), "")
    pp.evaluate("document.querySelector('#etat .chip[data-v=UA]').click()")
    pp.evaluate("document.getElementById('age').value='6';rendre()")
    verifier("PAM 58 chez un enfant de 6 ans : pas de seuil adulte appliqué",
             [pp.evaluate("estPedia()"), pp.evaluate(circ), pp.locator("#q-pam").text_content()], [True, "", "calculée"])
    pp.evaluate("document.getElementById('age').value='';rendre()")
    pp.fill("#pas", ""); pp.fill("#pad", "")
    # oxygène : air ambiant par défaut, débit sur la ligne du dispositif
    pp.fill("#spo2", "92")
    verifier("Oxygène : « En air ambiant » choisi d'office, débit inactif, saturation annoncée en air ambiant",
             [pp.evaluate("document.getElementById('disp').selectedOptions[0].textContent"), pp.input_value("#disp"), pp.is_disabled("#o2"),
              pp.evaluate("document.getElementById('o2').closest('#o2row')!==null && document.getElementById('disp').closest('#o2row')!==null"),
              "désaturé à 92 % en air ambiant" in pp.evaluate("bAnnonce()").lower(), "SpO₂ 92 % en air ambiant" in pp.evaluate(constantes)],
             ["En air ambiant", "", True, True, True, True])
    pp.select_option("#disp", "masque à haute concentration")
    verifier("Oxygène : un dispositif sans débit n'est plus annoncé en air ambiant ; le débit devient saisissable",
             [pp.is_disabled("#o2"), "désaturé à 92 % sous oxygène au masque à haute concentration" in pp.evaluate("bAnnonce()").lower()], [False, True])
    pp.fill("#o2", "9")
    verifier("Oxygène : débit et dispositif dits avec la saturation, à l'oral et à l'écrit",
             ["désaturé à 92 % sous 9 litres au masque à haute concentration" in pp.evaluate("bAnnonce()").lower(),
              "SpO₂ 92 % sous 9 L/min au masque à haute concentration" in pp.evaluate(constantes)], [True, True])
    pp.fill("#pas", "128"); pp.fill("#pad", "80")
    pp.wait_for_timeout(400)
    pp.reload()
    pp.wait_for_selector("#ngrid button", state="attached")
    verifier("Après rechargement : PAM recalculée, débit et dispositif retrouvés",
             [pp.locator("#pam").text_content(), pp.input_value("#o2"), pp.input_value("#disp"), pp.is_disabled("#o2")],
             ["96", "9", "masque à haute concentration", False])
    pp.locator(".carte[data-e=samu]").click()
    pp.select_option("#disp", "")
    verifier("Oxygène : revenir à l'air ambiant efface le débit et le rend inactif",
             [pp.input_value("#o2"), pp.is_disabled("#o2"), "en air ambiant" in pp.evaluate("bAnnonce()")], ["", True, True])
    pp.evaluate("reinitialiser()")
    verifier("Nouvelle intervention : PAM à « — », air ambiant, débit vide",
             [pp.locator("#pam").text_content(), pp.input_value("#disp"), pp.input_value("#o2"), pp.is_disabled("#o2")], ["—", "", "", True])
    verifier("Constantes : aucune erreur JavaScript", json.dumps(ep), "[]")
    pp.close()

    # ── dictée : le texte dicté est rangé par Claude (service simulé), contrôlé, puis reporté dans les cases
    ctxd = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pd = ctxd.new_page()
    ed, demandes, rep = [], [], {"statut": 200, "corps": ""}
    pd.on("pageerror", lambda e: ed.append(str(e)))
    CORSD = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "POST, OPTIONS"}
    def rangeur(route):
        rq = route.request
        if rq.method == "OPTIONS":
            return route.fulfill(status=204, headers=CORSD)
        demandes.append({"entetes": rq.headers, "corps": json.loads(rq.post_data)})
        if rep["statut"] != 200:
            return route.fulfill(status=rep["statut"], headers=CORSD, content_type="application/json",
                                 body=json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}))
        route.fulfill(status=200, headers=CORSD, content_type="application/json",
                      body=json.dumps({"content": [{"type": "thinking", "thinking": "…", "signature": "x"}, {"type": "text", "text": rep["corps"]}]}))
    pd.route("https://api.anthropic.com/**", rangeur)
    pd.goto(V2)
    pd.wait_for_selector("#ngrid button", state="attached")
    DICTE = "je suis face à une femme de 74 ans qui a chuté d'une échelle d'environ 3 mètres elle a une tension de 14 huit et un pou à 97"
    etat_cases = "[raw('sexe'),raw('age'),one('titrec'),raw('natprec'),raw('aggravlib'),raw('pas'),raw('pad'),raw('fc'),raw('spo2'),String(gcsTot()||''),multi('atcd-c').join('+'),raw('atcd'),raw('ttt'),one('delaic'),one('ctxlieu'),multi('teg').join('+'),raw('fr'),one('etat'),raw('gly')]"
    verifier("Accueil : le bouton de dictée est au-dessus des quatre messages",
             [pd.locator("#dicBtn b").inner_text(), pd.locator(".carte:not(.ipmc)").count(),
              pd.evaluate("document.getElementById('dicBtn').compareDocumentPosition(document.querySelector('.carte'))&4")], ["Dicter l'intervention", 4, 4])
    pd.locator("#dicBtn").click()
    verifier("Dictée : l'écran s'ouvre, le contrôle est caché",
             [pd.locator(".brand b").inner_text(), visible(pd, "#dicTxt"), visible(pd, "#dicCtlBox"), visible(pd, "#v-accueil")], ["DICTÉE", True, False, False])
    pd.locator("#dicGo").click()
    verifier("Dictée sans texte : rien n'est envoyé", [pd.locator("#dicMsg").inner_text()[:16], len(demandes)], ["Rien à ranger : ", 0])
    pd.fill("#dicTxt", DICTE)
    pd.locator("#dicGo").click()
    verifier("Dictée sans clé : le programme le dit, rien n'est envoyé",
             [pd.locator("#dicMsg").inner_text()[:36], len(demandes)], ["Aucune clé d'accès à Claude dans les", 0])
    pd.evaluate("document.getElementById('phcle').value='sk-ant-essai-123';sauver()")
    rep["corps"] = "```json\n" + json.dumps({"cases": {
        "sexe": "femme", "age": 74, "nature": "Chute", "nature_libre": "chute d'échelle", "nature_precision": "d'une échelle, d'environ 3 mètres.",
        "categorie": "UR", "lieu": "à son domicile", "depuis_minutes": 30, "pas": 14, "pad": 8, "fc": "97", "spo2": 98,
        "glasgow": {"y": 4, "v": 5, "m": 6}, "glycemie": 1.2, "glycemie_unite": "g", "teguments": ["pâle", "violet"], "fr": 900,
        "antecedents": ["diabète", "arthrose"], "traitements": "metformine", "truc": "x"},
        "doutes": ["« pou » compris comme pouls"], "non_classe": ["le chien est dans le jardin"]}, ensure_ascii=False) + "\n```"
    pd.locator("#dicGo").click()
    pd.wait_for_selector("#dicCtl .dci")
    dq = demandes[-1]
    verifier("Dictée : la demande part chez Claude avec la clé, le texte dicté et la liste des cases du programme",
             [len(demandes), dq["entetes"].get("x-api-key"), dq["corps"]["model"], dq["corps"]["messages"][0]["content"][0]["text"],
              all(x in dq["corps"]["system"] for x in ['"cases"', '"doutes"', '"non_classe"', "N'invente aucune valeur", "Ne recopie aucun nom de personne",
                                                         '"à son domicile"', '"Chute"', '"masque à haute concentration"', '« 14 8 »', '"UR"']),
              sorted(k for k in dq["corps"] if k in ("temperature", "top_p", "top_k", "thinking"))],
             [1, "sk-ant-essai-123", "claude-sonnet-5-5", "Texte dicté :\n" + DICTE, True, []])
    lignes = pd.evaluate("[...document.querySelectorAll('#dicCtl .dci')].map(l=>l.querySelector('b').textContent+' = '+l.querySelector('span').childNodes[1].textContent)")
    verifier("Contrôle : chaque case proposée, tension 14/8 convertie en 140 et 80",
             lignes, ["Sexe = Femme", "Âge = 74 ans", "Nature = Chute", "Nature précisée = chute d'échelle", "Précision de la nature = d'une échelle, d'environ 3 mètres",
                      "Catégorie de la victime = UR · urgence relative", "Lieu = Domicile", "Depuis = 30 min", "SpO₂ = 98 %", "Fréquence cardiaque = 97 par minute",
                      "Tension systolique = 140 mmHg", "Tension diastolique = 80 mmHg", "Glasgow = 15 (Y4 V5 M6)", "Glycémie = 1,2 g/L", "Téguments = Pâleur",
                      "Antécédents = diabète, arthrose", "Traitements = metformine"])
    notes = [d.inner_text() for d in pd.locator("#dicCtl .dcn").all()]
    verifier("Contrôle : les doutes et ce qui n'a pas pu être rangé sont affichés (case inconnue, valeur hors limites, valeur non prévue)",
             [len(notes), "« pou » compris comme pouls" in notes[0], "le chien est dans le jardin" in notes[1], "case inconnue" in notes[1],
              "Fréquence respiratoire : 900 — valeur hors limites" in notes[1], "Téguments : violet — valeur non prévue" in notes[1]],
             [2, True, True, True, True, True])
    verifier("Contrôle : rien n'est reporté avant la validation", pd.evaluate(etat_cases),
             ["", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""])
    pd.evaluate("[...document.querySelectorAll('#dicCtl .dci')].find(l=>l.textContent.includes('Catégorie')).querySelector('input').click()")
    pd.locator("#dicOk").click()
    pd.wait_for_selector("#v-accueil:not([hidden])")
    verifier("Report : les cases cochées sont remplies, la case décochée ne l'est pas, la valeur hors limites non plus",
             pd.evaluate(etat_cases),
             ["Femme", "74", "chute", "d'une échelle, d'environ 3 mètres", "", "140", "80", "97", "98", "15", "", "diabète, arthrose", "metformine", "30",
              "à son domicile", "pâle", "", "", "1,2"])
    verifier("Report : la tuile l'emporte sur la nature précisée ; le texte dicté est effacé ; retour à l'accueil avec le décompte",
             [pd.evaluate("S.natLibre"), pd.evaluate("raw('natlib')"), pd.evaluate("raw('dicTxt')"), pd.locator("#toast").inner_text(),
              pd.locator("#pam").text_content(), visible(pd, "#dicCtlBox")],
             [False, "", "", "15 cases remplies par la dictée", "100", False])
    pd.locator(".carte[data-e=ambiance]").click()
    msg = pd.input_value("#out")
    verifier("Report : le message d'ambiance reprend ce qui a été dicté",
             ["Nous sommes confrontés à une chute d'une échelle, d'environ 3 mètres, à domicile" in msg, "La victime est une femme de 74 ans" in msg], [True, True])
    verifier("Report : l'annonce SAMU aussi",
             [x in pd.evaluate("bAnnonce()") for x in ("Femme de 74 ans", "pour chute d'une échelle, d'environ 3 mètres", "depuis 30 minutes")], [True, True, True])
    # deuxième dictée : une valeur déjà saisie est signalée avant d'être remplacée
    pd.locator("#aHome").click()
    pd.locator("#dicBtn").click()
    pd.fill("#dicTxt", "le pouls est maintenant à 112 et elle est sous 9 litres au masque à haute concentration")
    rep["corps"] = json.dumps({"cases": {"fc": 112, "oxygene_dispositif": "masque à haute concentration", "oxygene_debit": 9, "nature_libre": "brûlure du dos de la main gauche",
                                         "demande_codis": ["SMUR", "Forces de l'ordre"], "sur_les_lieux": ["médecin"]},
                               "doutes": [], "non_classe": []}, ensure_ascii=False)
    pd.locator("#dicGo").click()
    pd.wait_for_selector("#dicCtl .dci")
    verifier("Contrôle : une case déjà remplie affiche ce qui sera remplacé",
             pd.evaluate("[...document.querySelectorAll('#dicCtl .dci')].map(l=>l.querySelector('b').textContent+(l.querySelector('em')?' / '+l.querySelector('em').textContent:''))"),
             ["Nature précisée", "Déjà sur les lieux", "Demande au CODIS", "Fréquence cardiaque / remplace : 97", "Oxygène", "Débit d'oxygène"])
    pd.locator("#dicNon").click()
    verifier("« Ne rien reporter » : rien ne change, le texte dicté reste",
             [pd.evaluate("raw('fc')"), pd.evaluate("raw('o2')"), visible(pd, "#dicCtlBox"), pd.evaluate("raw('dicTxt')")[:12]], ["97", "", False, "le pouls est"])
    pd.locator("#dicGo").click()
    pd.wait_for_selector("#dicCtl .dci")
    pd.locator("#dicOk").click()
    pd.wait_for_selector("#v-accueil:not([hidden])")
    pd.locator(".carte[data-e=ambiance]").click()
    verifier("Report : la demande au CODIS et les services sur les lieux dictés passent dans le message d'ambiance",
             ["Je demande : SMUR et Forces de l'ordre" in pd.input_value("#out"), "médecin" in pd.input_value("#out").lower(),
              '"SMUR"' in demandes[-1]["corps"]["system"], pd.evaluate("multi('surlieux').join('+')")], [True, True, True, "médecin"])
    pd.locator("#aHome").click()
    verifier("Report : pouls remplacé, oxygène posé, nature précisée à la place de la tuile",
             pd.evaluate("[raw('fc'),raw('disp'),raw('o2'),document.getElementById('o2').disabled,S.natLibre,raw('natlib'),raw('natprec')]"),
             ["112", "masque à haute concentration", "9", False, True, "brûlure du dos de la main gauche", "d'une échelle, d'environ 3 mètres"])
    # pannes : le texte dicté n'est jamais perdu
    pd.locator("#dicBtn").click()
    pd.fill("#dicTxt", "température 38 5")
    rep["corps"] = "Je ne peux pas ranger ce texte."
    pd.locator("#dicGo").click()
    pd.wait_for_selector("#dicMsg.err")
    verifier("Réponse illisible : le programme le dit et garde le texte",
             [pd.locator("#dicMsg").inner_text(), pd.evaluate("raw('dicTxt')"), visible(pd, "#dicCtlBox"), pd.locator("#dicGo").inner_text().lower()],
             ["Rangement impossible : réponse illisible. Le texte dicté est conservé ; la saisie à la main reste possible.", "température 38 5", False, "ranger dans les cases"])
    rep["statut"] = 401
    pd.locator("#dicGo").click()
    pd.wait_for_function("document.getElementById('dicMsg').textContent.includes('clé')")
    verifier("Clé refusée : le message le dit",
             [pd.locator("#dicMsg").inner_text().startswith("Rangement impossible : clé d'accès refusée. La vérifier dans les réglages."), pd.evaluate("raw('dicTxt')")],
             [True, "température 38 5"])
    rep["statut"] = 200
    rep["corps"] = json.dumps({"cases": {}, "doutes": [], "non_classe": ["température 38 5 : chiffre incomplet"]})
    pd.locator("#dicGo").click()
    pd.wait_for_selector("#dicCtl .dcn")
    verifier("Aucune case reconnue : le contrôle le dit et ne propose pas de report",
             ["Rien à reporter" in pd.locator("#dicCtl").inner_text(), visible(pd, "#dicOk"), visible(pd, "#dicNon")], [True, False, True])
    pd.wait_for_timeout(400)
    pd.reload()
    pd.wait_for_selector("#ngrid button", state="attached")
    verifier("Le texte dicté est gardé si le programme se ferme, effacé par une nouvelle intervention",
             [pd.evaluate("raw('dicTxt')"), pd.evaluate("(()=>{reinitialiser();return raw('dicTxt');})()")], ["température 38 5", ""])
    # ── dictée complète : variantes d'écriture tolérées, adresse indiquée, histoire du motif, signes recherchés, gestes
    pd.locator("#dicBtn").click()
    pd.fill("#dicTxt", "une dame de 82 ans a fait un malaise nous sommes bien à l'adresse indiquée")
    rep["corps"] = json.dumps({"cases": {
        "victime": {"sexe": "féminin", "age": "82 ans"}, "nature": "Malaise", "adresse_indiquee": True, "tension": "9/5", "fc": 110,
        "h_pc": "perte de connaissance brève avec retour spontané", "h_avant": ["sueurs", "nausées", "vertige"], "h_ctx": "station debout prolongée.",
        "h_saig": "pas de saignement extériorisé", "signes_absents": ["douleur dans la poitrine", "fièvre"], "signes_presents": ["vomissements", "toux"],
        "seuils": ["beta"], "allergies": "aucune connue", "problemes_traites": [{"constate": "malaise avec pâleur", "fait": "allongée jambes surélevées"}],
        "devenir": "transport", "vecteur": "VSAV", "destination": "les urgences du CH Cognac", "impression": "elle récupère bien"},
        "doutes": [], "non_classe": []}, ensure_ascii=False)
    pd.locator("#dicGo").click()
    pd.wait_for_selector("#dicCtl .dci")
    cs = demandes[-1]["corps"]["system"]
    verifier("Consigne : tout ranger, comprendre le langage courant, questions de l'histoire par motif, codes donnés avec leur libellé",
             [x in cs for x in ("rien de ce qu'il a dit ne doit disparaître", "« une dame »", '"adresse_indiquee"', "Motif « Malaise », pour la nature ACR, Malaise",
                                '"h_pc" (Perte de connaissance initiale (PCI))', '"signes_presents" et "signes_absents"', '"lsp" (Laissée sur place)',
                                '"beta" (Bêtabloquant)', '"problemes_traites"', '"collision"', "N'invente aucune valeur")],
             [True] * 11)
    lignes = pd.evaluate("[...document.querySelectorAll('#dicCtl .dci')].map(l=>l.querySelector('b').textContent+' = '+l.querySelector('span').childNodes[1].textContent)")
    verifier("Contrôle complet : sexe et âge écrits autrement, tension « 9/5 », adresse indiquée, histoire, signes, gestes, devenir",
             lignes, ["Sexe = Femme", "Âge = 82 ans", "Nature = Malaise", "Adresse = celle indiquée au départ", "Fréquence cardiaque = 110 par minute",
                      "Tension systolique = 90 mmHg", "Tension diastolique = 50 mmHg", "Allergies = aucune connue", "Terrain qui décale les seuils = Bêtabloquant",
                      "Problèmes traités = malaise avec pâleur → allongée jambes surélevées", "Mon impression = elle récupère bien",
                      "Devenir de la victime = Transportée", "Vecteur de transport = VSAV", "Destination = les urgences du CH Cognac",
                      "Perte de connaissance initiale (PCI) = Oui, brève, reprise spontanée", "Juste avant = Sueurs, Nausées", "Contexte = station debout prolongée",
                      "Signes présents = vomissements", "Signes absents = douleur dans la poitrine, fièvre"])
    note = pd.locator("#dicCtl .dcn").last.inner_text()
    verifier("Contrôle complet : ce qui ne correspond pas au motif ou à la liste est signalé, rien ne disparaît",
             ["Juste avant : vertige — valeur non prévue" in note, "h_saig : pas de saignement extériorisé — question d'un autre motif que « Malaise »" in note,
              "Signes présents : toux — signe non prévu pour ce motif" in note], [True, True, True])
    pd.locator("#dicOk").click()
    pd.wait_for_selector("#v-accueil:not([hidden])")
    verifier("Report complet : victime, adresse indiquée, tension, histoire du malaise, signes, seuils, gestes et devenir sont dans les cases",
             pd.evaluate("""[raw('sexe'),raw('age'),motif,one('titrec'),multi('adrind').join(''),raw('pas'),raw('pad'),one('h_pc'),multi('h_avant').join('+'),raw('h_ctx'),
               [...document.querySelectorAll('.neg')].map(r=>r.querySelector('button').dataset.st).join(''),multi('modif').join('+'),raw('allerg'),
               JSON.stringify(pbs),one('devenir'),raw('vect'),raw('dest'),raw('conclu')]"""),
             ["Femme", "82", "malaise", "malaise", "1", "90", "50", "perte de connaissance brève avec retour spontané", "sueurs+nausées", "station debout prolongée",
              "10001020", "beta", "aucune connue", '[{"p":"malaise avec pâleur","a":"allongée jambes surélevées"}]', "transport", "VSAV", "les urgences du CH Cognac", "elle récupère bien"])
    pd.locator(".carte[data-e=ambiance]").click()
    verifier("Report complet : le message d'ambiance dit le sexe, l'âge et l'adresse indiquée, sans rien à ressaisir",
             [x in pd.input_value("#out") for x in ("à l'adresse indiquée", "un malaise chez une femme de 82 ans")] + ["[adresse]" in pd.input_value("#out")],
             [True, True, False])
    verifier("Report complet : l'annonce SAMU reprend la victime, la tension convertie et l'histoire",
             [x in pd.evaluate("bAnnonce()") for x in ("Femme de 82 ans", "pour malaise", "90 sur 50")]
             + ["perte de connaissance brève" in pd.evaluate("JSON.stringify(reserve())") + pd.evaluate("bAnnonce()")], [True, True, True, True])
    pd.locator("#aHome").click()
    pd.add_init_script("window.__copie=null;")
    pd.evaluate("window.__copie=null;try{navigator.clipboard.writeText=t=>{window.__copie=t;return Promise.resolve();};}catch(e){}")
    pd.locator("#dicBtn").click()
    pd.locator("#dicDet").click()
    detail = pd.evaluate("window.__copie") or ""
    verifier("Détail du dernier rangement : le texte dicté et la réponse de Claude se copient pour correction",
             [visible(pd, "#dicDet"), detail.startswith("Texte dicté :\nune dame de 82 ans"), "Réponse de Claude :" in detail, '"adresse_indiquee": true' in detail],
             [True, True, True, True])
    pd.evaluate("reinitialiser();majDicDet()")
    verifier("Détail du dernier rangement : effacé par une nouvelle intervention", [visible(pd, "#dicDet"), pd.evaluate("!!S.dicDernier")], [False, False])
    # un antécédent dicté coche sa puce quand elle existe pour le motif, sinon il va dans le texte libre
    pd.evaluate("""(()=>{dicProp=dicLire(JSON.stringify({cases:{antecedents:["Diabète","arthrose"]}}),dicCases());dicAfficher();dicReporter();})()""")
    verifier("Antécédents dictés : la puce « diabète » est cochée, « arthrose » va dans le texte libre",
             pd.evaluate("[multi('atcd-c').join('+'),raw('atcd')]"), ["diabète", "arthrose"])
    # ── accident de la route dicté : le programme passe en secours routier ; sinon il reste en secours à personne
    pd.evaluate("reinitialiser();rendre()")
    verifier("Avant la dictée : secours à personne", pd.evaluate("S.type"), "SAP")
    lire = """r=>{dicProp=dicLire(JSON.stringify(r),dicCases());dicAfficher();
      return [[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent),
              [...document.querySelectorAll('#dicCtl .dcn')].map(x=>x.textContent).join(' | ')];}"""
    sap = pd.evaluate(lire, {"cases": {"sexe": "Femme", "age": 30, "nature": "Malaise", "lieu": "hors agglomération"}, "doutes": [], "non_classe": []})
    verifier("Dictée sans accident de la route : pas de bascule proposée, un lieu propre au routier est refusé",
             [sap[0], "Lieu : hors agglomération — valeur non prévue" in sap[1]], [["Sexe = Femme", "Âge = 30 ans", "Nature = Malaise"], True])
    pd.evaluate("dicReporter()")
    verifier("Dictée sans accident de la route : le programme reste en secours à personne", pd.evaluate("[S.type,motif]"), ["SAP", "malaise"])
    pd.evaluate("reinitialiser();rendre()")
    route = pd.evaluate(lire, {"cases": {
        "accident_route": True, "nature": "Accident de la route", "sexe": "Homme", "age": 40, "categorie": "UA", "vehicule": "un véhicule léger", "antagoniste": "un poids lourd",
        "lieu": "hors agglomération", "dans_vehicule": "incarcérée", "commune": "Châteaubernard", "demande_codis": ["SMUR", "VSR"], "reconnaissance": ["reco"],
        "actions_route_en_cours": ["pec"], "actions_route_realisees": ["site", "vehic"], "h_cin": ["déformation importante du véhicule", "absence de ceinture"]},
        "doutes": [], "non_classe": []})
    verifier("Accident de la route dicté : la bascule en secours routier est proposée en tête, avec les cases du routier",
             route[0], ["Type d'intervention = Secours routier (accident de la route)", "Sexe = Homme", "Âge = 40 ans", "Nature = Accident de la route",
                        "Catégorie de la victime = UA · urgence absolue", "Commune = Châteaubernard", "Lieu = hors agglomération", "Demande au CODIS = SMUR, VSR",
                        "Véhicule en cause = un véhicule léger", "Antagoniste = un poids lourd", "Dans le véhicule = Incarcérée",
                        "Reconnaissance (routier) = Poursuivons reconnaissance", "Actions en cours (routier) = Prise en charge victime(s)",
                        "Actions déjà réalisées (routier) = Sécurisation du site, Sécurisation du véhicule",
                        "Cinétique observée = Véhicule très déformé, Pas de ceinture"])
    verifier("Accident de la route dicté : collision et cinétique non dictées sont signalées, et resteront vides",
             [x in route[1] for x in ("Cinétique non dictée : à choisir avant de passer le message, il le signale entre crochets",
                                     "Collision non dictée : la case reste vide et ne sera pas dite dans le message")], [True, True])
    pd.evaluate("dicReporter()")
    verifier("Report : le programme est passé en secours routier, les cases du routier sont remplies",
             pd.evaluate("[S.type,motif,one('titrec'),one('vsit'),multi('actR').join('+'),multi('actRf').join('+'),multi('recoR').join(''),one('ctxlieu'),multi('h_cin').join('+'),raw('vehicA'),raw('antag')]"),
             ["ROUTIER", "trauma", "accident de la voie publique", "incarcérée", "pec", "site+vehic", "reco", "hors agglomération",
              "déformation importante du véhicule+absence de ceinture", "un véhicule léger", "un poids lourd"])
    pd.locator(".carte[data-e=ambiance]").click()
    amb = pd.input_value("#out")
    verifier("Report : le message d'ambiance routier se construit sans ressaisie ; la collision non dictée n'y figure pas, la cinétique manquante se voit entre crochets",
             [x in amb for x in ("Je demande : SMUR et VSR", "sur la commune de Châteaubernard",
                                 "un accident de la circulation hors agglomération mettant en cause un véhicule léger contre un poids lourd\n",
                                 "Bilan humain provisoire : 1 victime, un homme de 40 ans, UA, incarcéré", "Sécurisation du site et sécurisation du véhicule réalisées",
                                 "Poursuivons reconnaissance", "Nous sommes en cours de prise en charge de la victime")]
             + [amb.split("\n")[2], "frontale" in amb, "\n\n" in amb, pd.evaluate("raw('collision')+'|'+raw('cinetique')")],
             [True] * 7 + ["[Cinétique à préciser : faible, moyenne ou forte]", False, False, "|"])
    verifier("Contrôle du message : collision et cinétique manquantes sont rappelées",
             [x in pd.locator("#wC").inner_text() for x in ("Collision non renseignée.", "Cinétique à choisir")], [True, True])
    pd.locator("#aHome").click()
    suite = pd.evaluate(lire, {"cases": {"accident_route": True, "fc": 120, "collision": "latérale", "cinetique": "moyenne"}, "doutes": [], "non_classe": []})
    verifier("Deuxième dictée, déjà en secours routier : la bascule n'est plus proposée, les nouvelles valeurs complètent",
             suite[0], ["Collision = latérale", "Cinétique = moyenne", "Fréquence cardiaque = 120 par minute"])
    pd.evaluate("dicReporter()")
    pd.locator(".carte[data-e=ambiance]").click()
    amb2 = pd.input_value("#out")
    verifier("Deuxième dictée : collision et cinétique dictées sont dites, à la radio comme à l'écrit",
             ["Je demande : SMUR et VSR, pour un accident à moyenne cinétique\n" in amb2, "dans une collision latérale contre un poids lourd" in amb2,
              "Collision non renseignée" in pd.locator("#wC").inner_text(),
              "un accident de la circulation à moyenne cinétique, hors agglomération, mettant en cause un véhicule léger dans une collision latérale contre un poids lourd"
              in pd.evaluate("(()=>{applySup('ecrit');rendre();const t=document.getElementById('out').value;applySup('radio');rendre();return t;})()")],
             [True, True, False, True])
    pd.locator("#aHome").click()
    verifier("Deuxième dictée : ce qui avait été dicté avant est conservé",
             pd.evaluate("[S.type,raw('collision'),raw('cinetique'),raw('fc'),raw('age'),one('vsit'),raw('vehicA')]"),
             ["ROUTIER", "latérale", "moyenne", "120", "40", "incarcérée", "un véhicule léger"])
    pd.evaluate("reinitialiser();rendre()")
    seule = pd.evaluate(lire, {"cases": {"nature": "Accident de la route"}, "doutes": [], "non_classe": []})
    verifier("Nature « Accident de la route » sans autre précision : la bascule est proposée quand même",
             seule[0], ["Type d'intervention = Secours routier (accident de la route)", "Nature = Accident de la route"])
    pd.evaluate("dicProp=null;dicAfficher();applyType('SAP',true);reinitialiser();rendre()")
    # saisie à la main : en passant en routier, rien n'est choisi d'office pour la collision ni la cinétique
    pd.locator("#typeSeg button[data-t=ROUTIER]").click()
    verifier("Routier à la main : collision et cinétique vides d'office, avec une ligne « à choisir »",
             pd.evaluate("[raw('collision'),raw('cinetique'),document.getElementById('collision').selectedOptions[0].textContent,document.getElementById('cinetique').selectedOptions[0].textContent]"),
             ["", "", "Collision : à choisir", "Cinétique : à choisir"])
    pd.evaluate("applyType('SAP',true);reinitialiser();rendre()")
    verifier("Dictée : aucune erreur JavaScript", json.dumps(ed), "[]")
    pd.close()

    # ── ivresse publique manifeste : consigne opérationnelle 2026-19 (horloge simulée, arrêtée à 22 h 15)
    ctxi = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pi = ctxi.new_page()
    ei = []
    pi.on("pageerror", lambda e: ei.append(str(e)))
    pi.clock.install(time="2026-12-09T22:15:00")
    pi.goto(V2)
    pi.wait_for_selector("#ngrid button", state="attached")
    pi.clock.pause_at("2026-12-09T22:15:30")   # le temps n'avance plus que par les avances demandées ci-dessous
    def clic(sel, n=None):
        (pi.locator(sel) if n is None else pi.locator(sel).nth(n)).click()
        pi.clock.run_for(30)
    carte = ".carte[data-e=ipm]"
    avis = "[...document.querySelectorAll('#ipmAvis .ipmav')].map(x=>x.textContent)"
    fil = "[[...document.querySelectorAll('#ipmFil span')].map(x=>x.textContent).join(' | '),(document.querySelector('#ipmFil .ici')||{textContent:''}).textContent]"
    dernier = "S.journal[S.journal.length-1].l+' : '+S.journal[S.journal.length-1].t"
    verifier("Accueil : cinq cartes ; celle de l'ivresse publique manifeste dit sa place et son destinataire",
             [pi.evaluate("[...document.querySelectorAll('.carte')].map(c=>c.dataset.e).join(',')"), pi.locator(carte + " b").inner_text(),
              pi.locator(carte + " em").inner_text(), pi.locator(carte + " .ce").inner_text()],
             ["ambiance,comp,samu,cr,ipm", "Ivresse publique manifeste", "Après le bilan SAMU : message au CODIS, relance à 10 min", "Si besoin"])
    clic(".carte[data-e=ambiance]")
    pi.evaluate("document.querySelector('#renf .chip[data-r=\"Forces de l\\'ordre\"]').click()")
    verifier("Sigle FSI rappelé dans les libellés, pas dans les messages",
             [pi.evaluate("document.querySelector('#renf .chip[data-r=\"Forces de l\\'ordre\"]').textContent"),
              pi.evaluate("[...document.querySelectorAll('#surlieux .chip')].find(c=>c.dataset.v===\"forces de l'ordre\").textContent"),
              "Je demande : Forces de l'ordre" in pi.input_value("#out"), "FSI" in pi.input_value("#out")],
             ["Forces de l'ordre (FSI)", "Forces de l'ordre (FSI)", True, False])
    clic("#aHome")
    clic(carte)
    verifier("IPM : le fil des étapes donne la chronologie et s'ouvre sur le SAMU",
             pi.evaluate(fil) + [pi.locator("#ipmQuoi").inner_text().lower()],
             ["1 Signes | 2 SAMU | 3 Sur place | 4 CODIS | 5 Issue", "2 SAMU", "4 · maintenant : le samu d'abord"])
    verifier("IPM : les cinq signes de la consigne sont rappelés",
             [c.inner_text() for c in pi.locator("#ipmSig .chip").all()],
             ["Haleine fortement alcoolisée", "Propos incohérents", "Démarche titubante", "Perte d'équilibre", "Yeux vitreux"])
    verifier("IPM, pas encore régulé : le programme renvoie vers le bilan SAMU, aucun message au CODIS",
             [pi.evaluate(avis), visible(pi, "#ipmVersSamu"), visible(pi, "#ipmM1Box"), visible(pi, "#ipmM2Box")],
             [["D'abord le SAMU : bilan complet, puis régulation CRRA 15 avec la carte « Bilan SAMU ». Notez ensuite la décision du médecin régulateur à l'étape 2."
               " Aucun moyen ne quitte les lieux avant cette décision."], True, False, False])
    clic("#ipmVersSamu")
    verifier("IPM : le bouton ouvre le bilan pour le SAMU", pi.locator(".brand b").inner_text(), "BILAN SAMU")
    pi.evaluate("document.getElementById('sexe').value='Femme';document.getElementById('age').value='43';rendre();passer('samu')")
    clic(carte)
    verifier("IPM, bilan passé au SAMU : le programme demande la décision du régulateur",
             [pi.evaluate(avis)[0].startswith("Bilan passé au SAMU : notez la décision du médecin régulateur à l'étape 2."), visible(pi, "#ipmVersSamu")],
             [True, False])
    clic("#ipmReg .chip[data-v=transport]")
    verifier("IPM, transport décidé : rien à demander au CODIS",
             [pi.evaluate(avis), pi.evaluate(fil)[1], visible(pi, "#ipmM1Box")],
             [["Transport décidé par le régulateur : pas de demande de FSI, compte rendu habituel."], "5 Issue", False])
    clic("#ipmReg .chip[data-v=nontransport]")
    verifier("IPM, pas de transport : le programme demande d'abord si un proche est là",
             [pi.evaluate(avis), pi.evaluate(fil)[1], visible(pi, "#ipmM1Box"), pi.locator("#ipmTiersLbl").inner_text().lower()],
             [["Pas de transport : un proche de confiance est-il sur place ? Répondez à l'étape 3."], "3 Sur place", False, "un proche de confiance ?"])
    clic("#ipmTiers .chip[data-v=oui]")
    verifier("IPM, un proche est là pendant le bilan : pas de message au CODIS",
             [pi.evaluate(avis), visible(pi, "#ipmM1Box"), pi.evaluate("S.ipm")],
             [["Un proche de confiance est sur place : la personne peut lui être confiée, pas de demande de FSI. Notez l'issue ci-dessous."], False, None])
    clic("#ipmTiers .chip[data-v=non]")
    M1 = ("Après régulation CRRA 15, sommes en présence d'une femme de 43 ans en état d'ivresse publique manifeste. Je demande les FSI et l'information "
          "de l'autorité municipale ainsi que la requalification de l'intervention en « Ivresse Publique Manifeste ».")
    verifier("IPM, pas de transport et personne : le message de la consigne, clairement adressé au CODIS",
             [visible(pi, "#ipmM1Box"), pi.locator("#ipmM1").inner_text(), pi.evaluate(avis), pi.locator("#ipmQuoi").inner_text().lower(),
              pi.locator("#ipmM1Box .gl").inner_text().lower(), pi.locator("#ipmP1").inner_text().lower()],
             [True, "CODIS 16 de VSAV 1 Cognac\n" + M1,
              ["Le SAMU ne fait pas transporter et personne ne peut la prendre en charge : c'est au CODIS qu'il faut maintenant passer ce message."],
              "4 · maintenant : message au codis", "message au codis · demande des fsi et requalification", "passé au codis"])
    verifier("IPM : au moment du message, le fil des étapes montre le CODIS", pi.evaluate(fil)[1], "4 CODIS")
    clic("#ipmSup button[data-s=ecrit]")
    verifier("IPM à l'écrit : la même phrase, sans l'indicatif", [pi.locator("#ipmM1").inner_text(), pi.evaluate("S.sup")], [M1, "ecrit"])
    clic("#ipmSup button[data-s=radio]")
    clic("#ipmFsiQ .chip[data-v=oui]")
    M0 = ("Après régulation CRRA 15, sommes en présence d'une femme de 43 ans en état d'ivresse publique manifeste, FSI sur place. Je demande l'information "
          "de l'autorité municipale ainsi que la requalification de l'intervention en « Ivresse Publique Manifeste ».")
    verifier("IPM, FSI déjà sur place avant toute demande : pas de demande de FSI, mais la requalification reste proposée, signalée comme une adaptation",
             [pi.evaluate(avis), visible(pi, "#ipmM1Box"), visible(pi, "#ipmM0Box"), pi.locator("#ipmM0").inner_text(), pi.evaluate("S.ipm"),
              pi.locator("#ipmQuoi").inner_text().lower(), "Adaptation" in pi.locator("#ipmM0Box .mini").inner_text(), visible(pi, "#ipmSup")],
             [["FSI déjà sur place : pas de demande de FSI à passer. Reste la requalification, à demander au CODIS. Notez l'issue ci-dessous."], False, True,
              "CODIS 16 de VSAV 1 Cognac\n" + M0, None, "4 · maintenant : requalification au codis", True, True])
    verifier("FSI notées à l'écran ivresse : la case « Forces de l'ordre (FSI) » de l'ambiance est cochée du même coup",
             pi.evaluate("[multi('surlieux').join('+'),fsiSurLieux()]"), ["forces de l'ordre", True])
    clic("#ipmP0")
    verifier("Requalification passée : notée au journal avec son heure, sans décompte ni relance",
             [pi.evaluate(avis), visible(pi, "#ipmM0Box"), visible(pi, "#ipmM2Box"), pi.evaluate("S.journal[S.journal.length-1].l"),
              pi.evaluate("S.journal[S.journal.length-1].t") == "CODIS 16 de VSAV 1 Cognac\n" + M0, pi.evaluate("S.ipm.t1||null"), pi.locator(carte + " .ce").inner_text()],
             [["FSI déjà sur place : pas de demande de FSI à passer. Requalification demandée au CODIS à 2215. Notez l'issue ci-dessous."], False, False,
              "IPM · requalification au CODIS · radio", True, None, "Si besoin"])
    pi.evaluate("S.journal.pop();S.ipm=null;sauver();majIpm()")
    clic("#ipmFsiQ .chip[data-v=non]")
    verifier("« Non, pas encore » à l'écran ivresse : la case de l'ambiance est décochée, la demande de FSI revient",
             [pi.evaluate("multi('surlieux').length"), visible(pi, "#ipmM1Box"), visible(pi, "#ipmM0Box")], [0, True, False])
    pi.evaluate("[...document.querySelectorAll('#surlieux .chip')].find(c=>c.dataset.v==='police municipale').click()")
    pi.clock.run_for(30)
    verifier("Police municipale cochée dans l'ambiance : l'écran ivresse répond « oui » tout seul ; décochée, la réponse s'efface",
             [pi.evaluate("one('ipmFsiQ')"), visible(pi, "#ipmM0Box"),
              pi.evaluate("(()=>{[...document.querySelectorAll('#surlieux .chip')].find(c=>c.dataset.v==='police municipale').click();return 1})()")], ["oui", True, 1])
    pi.clock.run_for(30)
    verifier("Ambiance décochée : la question de l'écran ivresse redevient sans réponse", [pi.evaluate("one('ipmFsiQ')"), visible(pi, "#ipmM0Box")], ["", False])
    clic("#ipmFsiQ .chip[data-v=non]")
    pi.evaluate("document.getElementById('age').value='16';rendre()")
    clic("#ipmIssue .chip", 2)
    clic("#ipmFin")
    verifier("IPM, mineur : rappel des deux consignes, et il ne peut pas être noté comme laissé sur les lieux",
             [pi.evaluate(avis), pi.locator("#ipmAvisFin").inner_text(), pi.evaluate("!!(S.ipm&&S.ipm.fin)")],
             [["Mineur : la consigne SAP 05 prévoit son transport après régulation. Sinon, aucun départ avant sa remise effective à un représentant légal ou aux FSI.",
               "Pas de transport : les représentants légaux sont-ils présents ? Répondez à l'étape 3."],
              "Mineur : il ne peut pas être laissé sur les lieux. Représentant légal ou FSI.", False])
    verifier("IPM, mineur : la question sur le proche laisse la place à la rubrique « Représentants légaux », la même que dans le bilan et le compte rendu",
             [visible(pi, "#ipmTiers"), visible(pi, "#rlBox"), pi.evaluate("!!document.getElementById('rlBox').closest('#v-ipm')"),
              pi.locator("#rlTitre").inner_text().lower(), visible(pi, "#ipmM1Box")],
             [False, True, True, "représentants légaux · victime mineure", False])
    clic("#rlPres .chip[data-v=presents]")
    verifier("IPM, mineur, représentants légaux présents : pas de demande de FSI",
             [pi.evaluate(avis)[1], visible(pi, "#ipmM1Box")],
             ["Un représentant légal est sur place : la personne peut lui être confiée, pas de demande de FSI. Notez l'issue ci-dessous.", False])
    clic("#rlPres .chip[data-v=nonjoints]")
    verifier("IPM, mineur, représentants légaux absents : le message au CODIS est proposé, avec l'âge",
             [visible(pi, "#ipmM1Box"), "d'une adolescente de 16 ans" in pi.locator("#ipmM1").inner_text()], [True, True])
    clic("#ipmIssue .chip", 2)
    pi.evaluate("document.getElementById('age').value='43';rendre()")
    clic("#ipmSig .chip", 0)
    clic("#ipmSig .chip", 2)
    clic("#ipmP1")
    verifier("IPM, message passé au CODIS : noté au journal, l'écran passe à l'attente avec la relance préparée",
             [pi.evaluate("S.journal[S.journal.length-1].l"), pi.evaluate("S.journal[S.journal.length-1].t") == "CODIS 16 de VSAV 1 Cognac\n" + M1,
              visible(pi, "#ipmM1Box"), visible(pi, "#ipmM2Box"), pi.locator("#ipmM2").inner_text(), pi.locator("#ipmCompte").inner_text(),
              pi.evaluate(fil)[1], pi.locator("#ipmQuoi").inner_text().lower(), pi.locator("#ipmM2Box .gl").inner_text().lower()],
             ["IPM · demande des FSI au CODIS · radio", True, False, True,
              "CODIS 16 de VSAV 1 Cognac\nFSI non présentée à la suite de la demande initiale réalisée à 2215, VSAV en attente.",
              "Demande passée à 2215. Relance dans 10 min. Si les FSI ou un proche arrivent, notez-le à l'étape 3.",
              "4 CODIS", "4 · maintenant : attente des fsi", "relance au codis"])
    clic("#aHome")
    verifier("Accueil : la carte IPM affiche l'heure de la demande et le temps restant",
             [pi.locator(carte + " .ce").inner_text(), "alerte" in pi.get_attribute(carte, "class")], ["Demandé à 2215 · 10 min", False])
    pi.clock.fast_forward(4 * 60 * 1000 + 20 * 1000)
    verifier("Quatre minutes plus tard : le décompte avance sur la carte", pi.locator(carte + " .ce").inner_text(), "Demandé à 2215 · 6 min")
    pi.clock.fast_forward(5 * 60 * 1000 + 45 * 1000)
    verifier("Dix minutes après la demande : la carte passe en alerte « Relance à faire »",
             [pi.locator(carte + " .ce").inner_text(), "alerte" in pi.get_attribute(carte, "class")], ["Relance à faire", True])
    clic(carte)
    verifier("Dix minutes après la demande : l'écran demande la relance au CODIS, sur toute la largeur",
             [pi.locator("#ipmCompte").inner_text(), pi.evaluate("document.querySelector('#ipmCompte .ipmav').getBoundingClientRect().width>300")],
             ["Dix minutes écoulées depuis la demande de 2215 : sans FSI sur place, passez la relance au CODIS.", True])
    clic("#ipmP2")
    verifier("Relance passée : notée au journal avec l'heure de la demande initiale, nouveau décompte",
             [pi.evaluate(dernier), pi.locator("#ipmCompte").inner_text(), pi.locator("#ipmP2").inner_text().lower()],
             ["IPM · relance au CODIS · radio : CODIS 16 de VSAV 1 Cognac\nFSI non présentée à la suite de la demande initiale réalisée à 2215, VSAV en attente.",
              "Relance passée à 2225. Nouvelle relance possible dans 10 min. Si les FSI ou un proche arrivent, notez-le à l'étape 3.", "relancé à 2225 · relancer encore"])
    pi.clock.fast_forward(6 * 60 * 1000)
    clic("#ipmTiers .chip[data-v=oui]")
    clic("#aHome")
    etat_proche = pi.locator(carte + " .ce").inner_text()
    clic(carte)
    verifier("Un proche arrive après la demande : noté avec son délai, le décompte s'arrête, rappel de prévenir le CODIS",
             [pi.evaluate(dernier), pi.evaluate(avis), visible(pi, "#ipmM2Box"), etat_proche],
             ["IPM · proche sur place : 16 min 05 après la demande de 2215",
              ["Un proche de confiance est sur place : la personne peut lui être confiée, pas de demande de FSI. Les FSI ont été demandées à 2215 : "
               "pensez à prévenir le CODIS qu'elles ne sont plus nécessaires. Notez l'issue ci-dessous."], False, "Proche sur place"])
    clic("#ipmTiers .chip[data-v=non]")
    verifier("Réponse corrigée : l'attente des FSI reprend", [visible(pi, "#ipmM2Box"), pi.evaluate("S.ipm.tiers"), pi.evaluate(fil)[1]], [True, None, "4 CODIS"])
    clic("#ipmFsiQ .chip[data-v=oui]")
    verifier("Les FSI arrivent après la demande : notées avec leur délai, il reste à noter l'issue",
             [pi.evaluate(dernier), pi.evaluate(avis), visible(pi, "#ipmM2Box"), pi.evaluate(fil)[1]],
             ["IPM · FSI sur place : 16 min 05 après la demande de 2215",
              ["FSI sur place à 2231, 16 min 05 après la demande de 2215. Notez l'issue ci-dessous."], False, "5 Issue"])
    clic("#ipmIssue .chip", 0)
    clic("#ipmFin")
    verifier("Issue notée : la durée de l'intervention pour ivresse publique manifeste est gardée",
             [pi.evaluate(dernier), pi.evaluate(avis), pi.evaluate(fil)[1]],
             ["IPM · issue : Prise en charge par les FSI. Demande des FSI à 2215, issue à 2231 : 16 min 05.",
              ["Terminé. Issue notée à 2231 : prise en charge par les FSI."], ""])
    clic("#aHome")
    verifier("Accueil : carte IPM terminée ; les signes cochés sont dits dans l'annonce au SAMU ; les messages IPM se copient avec les autres",
             [pi.locator(carte + " .ce").inner_text(), "Signes d'ivresse : haleine fortement alcoolisée et démarche titubante." in pi.evaluate("bAnnonce()"),
              pi.locator("#copJ").inner_text().lower(), pi.evaluate("S.journal.map(m=>m.l.split(' · ').slice(0,2).join(' · ')).join(' | ')")],
             ["Terminé", True, "copier les 6 messages passés",
              "Bilan SAMU | IPM · demande des FSI au CODIS | IPM · relance au CODIS | IPM · proche sur place | IPM · FSI sur place | IPM · issue"])
    pi.wait_for_timeout(50)
    pi.reload()
    pi.wait_for_selector("#ngrid button", state="attached")
    verifier("Après rechargement : l'état de l'IPM et les réponses sont retrouvés",
             [pi.locator(carte + " .ce").inner_text(), pi.evaluate("[one('ipmReg'),one('ipmTiers'),one('ipmFsiQ')].join('+')"),
              pi.evaluate("multi('ipmSig').join('+')"), pi.evaluate("one('ipmIssue')")],
             ["Terminé", "nontransport+non+oui", "haleine fortement alcoolisée+démarche titubante", "prise en charge par les FSI"])
    pi.evaluate("reinitialiser();rendre();majAccueil()")
    verifier("Nouvelle intervention : l'IPM repart de zéro",
             [pi.locator(carte + " .ce").inner_text(), pi.evaluate("S.ipm"),
              pi.evaluate("[one('ipmReg'),one('ipmTiers'),one('ipmFsiQ'),one('ipmIssue')].join('')+multi('ipmSig').length")],
             ["Si besoin", None, "0"])
    verifier("IPM : aucune erreur JavaScript", json.dumps(ei), "[]")
    pi.close()

    # ── mineur ou personne sous tutelle : consigne opérationnelle CO SAP 05
    ctxr = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pr = ctxr.new_page()
    er = []
    pr.on("pageerror", lambda e: er.append(str(e)))
    pr.goto(V2)
    pr.wait_for_selector("#ngrid button", state="attached")
    sap05 = "[...document.querySelectorAll('#wC .w')].map(e=>e.textContent).filter(t=>/SAP 05/.test(t))"
    pr.evaluate("document.getElementById('sexe').value='Femme';document.getElementById('age').value='40';choisirNature('1');rendre()")
    pr.locator(".carte[data-e=samu]").click()
    verifier("Adulte : aucune rubrique en plus, rien à saisir ; la case « Sous tutelle » existe et n'est pas cochée",
             [visible(pr, "#rlBox"), pr.locator("#tutelle .chip").inner_text(), pr.evaluate("multi('tutelle').length"),
              pr.evaluate("bAnnonce()")], [False, "Sous tutelle", 0, "Je suis le VSAV 1 Cognac. Femme de 40 ans, pour malaise."])
    pr.evaluate("document.getElementById('age').value='9';rendre()")
    verifier("Mineure : la rubrique apparaît dans le bilan SAMU, juste avant la demande au régulateur ; l'âge suffit à l'annonce tant que la rubrique est vide",
             [visible(pr, "#rlBox"), pr.locator("#rlTitre").inner_text().lower(),
              pr.evaluate("document.getElementById('rlBox').nextElementSibling.querySelector('.sh').textContent"), pr.evaluate("bAnnonce()")],
             [True, "représentants légaux · victime mineure", "7 · Régulation CRRA 15 : je demande", "Je suis le VSAV 1 Cognac. Fille de 9 ans, pour malaise."])
    pr.locator("#rlPres .chip[data-v=nonjoints]").click()
    verifier("Représentants légaux non joints : l'annonce demande la position du régulateur, la rubrique rappelle de ne pas différer",
             [pr.evaluate("bAnnonce()"), pr.locator("#rlAvis").inner_text()],
             ["Je suis le VSAV 1 Cognac. Fille de 9 ans, pour malaise. Victime mineure, représentants légaux absents, non joints : je demande votre position sur le transport.",
              "Représentants légaux non joints : un transport décidé par le médecin régulateur ne se diffère pas. Demandez-lui de se positionner."])
    pr.locator("#rlPres .chip[data-v=presents]").click()
    verifier("Représentants légaux présents : une phrase courte, sans demande",
             [pr.evaluate("bAnnonce()"), pr.locator("#rlAvis").inner_text()],
             ["Je suis le VSAV 1 Cognac. Fille de 9 ans, pour malaise. Victime mineure, représentants légaux présents.", ""])
    pr.locator("#rlPres .chip[data-v=joints]").click()
    pr.locator("#aHome").click()
    pr.locator(".carte[data-e=cr]").click()
    pr.evaluate("document.querySelector('#devenir .chip[data-v=transport]').click();document.getElementById('vect').value='VSAV';document.getElementById('dest').value='les urgences pédiatriques du CH Angoulême';rendre()")
    verifier("Compte rendu : la même rubrique, déjà remplie, placée avant le devenir ; l'accompagnant est demandé sans bloquer",
             [visible(pr, "#rlBox"), pr.evaluate("document.getElementById('rlBox').nextElementSibling.id"), pr.evaluate("one('rlPres')"),
              visible(pr, "#rlPlace"), pr.evaluate(sap05)],
             [True, "devBox", "joints", False, ["Mineur : transport avec ou sans accompagnant ? (consigne SAP 05)"]])
    pr.locator("#rlAcc .chip[data-v=etab]").click()
    pr.locator("#rlPlace .chip[data-v=avant]").click()
    radio = pr.input_value("#out")
    verifier("Compte rendu radio : minorité, représentants légaux, accompagnant et sa place",
             ["Victime mineure, représentants légaux absents, joints par téléphone\n" in radio,
              "La victime est transportée par VSAV sur les urgences pédiatriques du CH Angoulême, accompagnée d'un personnel de l'établissement, à l'avant du véhicule" in radio,
              pr.evaluate(sap05), visible(pr, "#rlPlace")], [True, True, [], True])
    pr.evaluate("applySup('ecrit');rendre()")
    verifier("Compte rendu écrit : les mêmes éléments, en phrases",
             "Victime mineure, représentants légaux absents, joints par téléphone. La victime est transportée par VSAV sur les urgences pédiatriques du CH Angoulême, "
             "accompagnée d'un personnel de l'établissement, à l'avant du véhicule." in pr.input_value("#out"), True)
    pr.evaluate("applySup('radio');rendre()")
    pr.locator("#rlAcc .chip[data-v=sans]").click()
    verifier("Sans accompagnant : dit dans le compte rendu, la place n'est plus demandée",
             ["sur les urgences pédiatriques du CH Angoulême, sans accompagnant" in pr.input_value("#out"), visible(pr, "#rlPlace")], [True, False])
    pr.evaluate("document.querySelector('#devenir .chip[data-v=lsp]').click()")
    verifier("Mineure laissée sur place : alerte rouge, sans blocage",
             [pr.evaluate(sap05), pr.evaluate("[...document.querySelectorAll('#wC .w.rd')].length>0"), "laissée sur place" in pr.input_value("#out")],
             [["Mineur : la consigne SAP 05 prévoit le transport après régulation CRRA 15."], True, True])
    pr.evaluate("document.querySelector('#devenir .chip[data-v=transport]').click()")
    pr.locator("#rlPres .chip[data-v=joints]").click()
    verifier("Rubrique vide au compte rendu : rappel orange",
             pr.evaluate(sap05), ["Mineur : représentants légaux présents ou absents ? À préciser dans le compte rendu (consigne SAP 05)."])
    pr.evaluate("document.getElementById('age').value='40';rendre()")
    verifier("Retour à un adulte : la rubrique et ses mentions disparaissent, même si elle avait été remplie",
             [visible(pr, "#rlBox"), "mineure" in pr.input_value("#out"), "accompagnant" in pr.input_value("#out"), pr.evaluate(sap05)], [False, False, False, []])
    pr.evaluate("document.querySelector('#tutelle .chip').click()")
    pr.evaluate("document.querySelector('#rlPres .chip[data-v=message]').click()")
    verifier("Adulte sous tutelle : même rubrique, mention « sous tutelle » au SAMU et au CODIS",
             [visible(pr, "#rlBox"), pr.locator("#rlTitre").inner_text().lower(), "Femme de 40 ans, pour malaise. Victime sous tutelle, représentants légaux absents, message laissé : je demande votre position sur le transport." in pr.evaluate("bAnnonce()"),
              "sous tutelle, pour" in pr.evaluate("bAnnonce()"),
              "Victime sous tutelle, représentants légaux absents, message laissé" in pr.input_value("#out")],
             [True, "représentants légaux · victime sous tutelle", True, False, True])
    pr.evaluate("document.getElementById('age').value='16';rendre()")
    verifier("Mineure sous tutelle : les deux mentions", "Victime mineure sous tutelle, représentants légaux absents, message laissé" in pr.input_value("#out"), True)
    pr.wait_for_timeout(400)
    pr.reload()
    pr.wait_for_selector("#ngrid button", state="attached")
    verifier("Après rechargement : tutelle et rubrique retrouvées",
             pr.evaluate("[multi('tutelle').length,one('rlPres'),one('rlAcc')]"), [1, "message", "sans"])
    pr.evaluate("reinitialiser();rendre()")
    verifier("Nouvelle intervention : tout est vidé", pr.evaluate("[multi('tutelle').length,one('rlPres'),one('rlAcc'),one('rlPlace')].join('')"), "0")
    # la dictée remplit aussi la rubrique
    dictee = pr.evaluate("""(()=>{dicProp=dicLire(JSON.stringify({cases:{sexe:"Homme",age:15,sous_tutelle:true,representants_legaux:"joints",accompagnant:"rl",place_accompagnant:"cellule"}}),dicCases());dicAfficher();
      const l=[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent);dicReporter();return l;})()""")
    verifier("Dictée : tutelle, représentants légaux et accompagnant sont rangés et reportés",
             [dictee, pr.evaluate("[multi('tutelle').length,one('rlPres'),one('rlAcc'),one('rlPlace')]"),
              '"representants_legaux"' in pr.evaluate("dicConsigne(dicCases())")],
             [["Sexe = Homme", "Âge = 15 ans", "Sous tutelle = oui", "Représentants légaux = Absents, joints par téléphone",
               "Accompagnant pendant le transport = Un représentant légal", "Place de l'accompagnant = En cellule"], [1, "joints", "rl", "cellule"], True])
    pr.evaluate("applyType('ROUTIER',true);rendre()")
    verifier("Secours routier : la rubrique ne s'applique pas dans cette version", [pr.evaluate("vulnerable()"), visible(pr, "#rlBox")], [False, False])
    verifier("Mineur ou tutelle : aucune erreur JavaScript", json.dumps(er), "[]")
    pr.close()

    # ── traumatisme : lésion en un appui, zones de la tête, ordre de l'annonce, FSI dites au SAMU, demande sans doublon
    ctxt = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pt_ = ctxt.new_page()
    et = []
    pt_.on("pageerror", lambda e: et.append(str(e)))
    pt_.goto(V2)
    pt_.wait_for_selector("#ngrid button", state="attached")
    pt_.evaluate("document.getElementById('sexe').value='Femme';document.getElementById('age').value='17';document.getElementById('commune').value='Cognac';choisirNature('1');rendre()")
    pt_.locator(".carte[data-e=samu]").click()
    pt_.evaluate("document.getElementById('sPQ').open=true")
    verifier("Hors traumatisme : pas de rubrique « Lésion », l'étape 5 garde son nom ; le bouton « Tête » est là, replié",
             [visible(pt_, "#lesBox"), pt_.locator("#sPQ summary b").inner_text().lower(), visible(pt_, "#teteBtn"), visible(pt_, "#teteBox")],
             [False, "douleur : pqrst", True, False])
    pt_.evaluate("choisirNature(String(NATS.findIndex(x=>x[1]==='trauma')));rendre()")
    pt_.evaluate("document.getElementById('natlib')&&0")
    verifier("Traumatisme : la rubrique « Lésion constatée » ouvre l'étape 5, rien n'est coché",
             [visible(pt_, "#lesBox"), pt_.locator("#sPQ summary b").inner_text().lower(), pt_.locator("#les_t .chip").all_inner_texts(), pt_.evaluate("multi('les_t').length"),
              pt_.locator("#pqEtat").inner_text()],
             [True, "lésion et douleur : pqrst", ["Plaie", "Plaie qui saigne", "Hématome, bosse", "Déformation", "Brûlure"], 0,
              "Rien de saisi : lésion, provoquée par, qualité, région, sévérité, temps"])
    pt_.locator("#teteBtn").click()
    verifier("Tête : l'image de repère est affichée, puis quatre choix écrits et gauche ou droite ; rien de présélectionné",
             [visible(pt_, "#teteSch"), pt_.evaluate("(()=>{const i=document.getElementById('teteSch');return i.tagName+' '+(i.naturalWidth>0)})()"),
              pt_.locator("#teteZ .chip small").all_inner_texts(), pt_.locator("#teteC .chip").all_inner_texts(), pt_.evaluate("one('teteZ')+one('teteC')")],
             [True, "IMG true", ["région frontale", "région pariétale", "région temporale", "région occipitale"], ["Gauche", "Droite"], ""])
    def toucher(fx, fy):
        b = pt_.locator("#teteSch").bounding_box()
        pt_.mouse.click(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy)
        pt_.wait_for_timeout(30)
        return [pt_.input_value("#pq_r"), pt_.evaluate("one('teteZ')+'/'+one('teteC')"), pt_.evaluate("!document.getElementById('tetePt').hidden")]
    pt_.locator("#teteSch").scroll_into_view_if_needed()
    verifier("Appui hors de la tête (coin de l'image) : rien n'est choisi, rien n'est écrit", toucher(0.03, 0.03), ["", "/", False])
    verifier("Appui sur l'image : la zone et le côté touchés sont écrits, les choix écrits suivent, un repère marque l'endroit",
             [toucher(0.30, 0.55), toucher(0.85, 0.45), toucher(0.12, 0.50), toucher(0.70, 0.20), toucher(0.25, 0.86)],
             [["à la tête, en région pariétale gauche", "pariétale/gauche", True], ["à la tête, en région temporale droite", "temporale/droite", True],
              ["à la tête, en région temporale gauche", "temporale/gauche", True], ["à la tête, en région frontale droite", "frontale/droite", True],
              ["à la tête, en région occipitale gauche", "occipitale/gauche", True]])
    verifier("Appui sur la ligne médiane : la zone sans côté ; sur le mot « Pariétal » de l'image aussi",
             [toucher(0.50, 0.20)[:2], toucher(0.50, 0.54)[:2], toucher(0.50, 0.88)[:2]],
             [["à la tête, en région frontale", "frontale/"], ["à la tête, en région pariétale", "pariétale/"], ["à la tête, en région occipitale", "occipitale/"]])
    verifier("Chaque case de l'image a sa zone : les quatre zones existent, la grille est symétrique",
             pt_.evaluate("""[TETE_GRILLE.length===TETE_L*TETE_H,[...new Set(TETE_GRILLE)].sort().join(''),
               [...Array(TETE_H).keys()].every(y=>{const r=TETE_GRILLE.substr(y*TETE_L,TETE_L);return [...r].every((c,x)=>(c==='.')===(r[TETE_L-1-x]==='.'))})]"""),
             [True, ".FOPT", True])
    pt_.locator("#teteZ .chip[data-v='frontale']").click()
    pt_.wait_for_timeout(30)
    verifier("Retour au choix écrit : il remplace l'appui, le repère de l'image disparaît",
             [pt_.input_value("#pq_r"), pt_.evaluate("document.getElementById('tetePt').hidden")], ["à la tête, en région frontale", True])
    pt_.locator("#teteZ .chip[data-v='frontale']").click()
    pt_.wait_for_timeout(30)
    pt_.locator("#teteZ .chip[data-v='pariétale']").click()
    pt_.wait_for_timeout(30)
    verifier("Tête, un appui sur un choix écrit : la région est écrite", pt_.input_value("#pq_r"), "à la tête, en région pariétale")
    pt_.locator("#teteC .chip[data-v=gauche]").click()
    pt_.wait_for_timeout(30)
    verifier("Tête, deuxième appui : le côté s'ajoute", pt_.input_value("#pq_r"), "à la tête, en région pariétale gauche")
    pt_.locator("#teteZ .chip[data-v='temporale']").click()
    pt_.locator("#teteC .chip[data-v=droite]").click()
    pt_.wait_for_timeout(30)
    verifier("Autre choix : la région est remplacée, pas ajoutée", pt_.input_value("#pq_r"), "à la tête, en région temporale droite")
    pt_.locator("#teteZ .chip[data-v='temporale']").click()
    pt_.wait_for_timeout(30)
    verifier("Zone décochée : la région écrite par le bouton est retirée", pt_.input_value("#pq_r"), "")
    pt_.locator("#teteZ .chip[data-v='pariétale']").click()
    pt_.locator("#teteC .chip[data-v=gauche]").click()
    pt_.wait_for_timeout(30)
    # le ventre : neuf régions, par appui sur l'image ou par écrit
    pt_.locator("#ventreBtn").click()
    def toucher_v(fx, fy):
        b = pt_.locator("#ventreSch").bounding_box()
        pt_.mouse.click(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy)
        pt_.wait_for_timeout(30)
        return [pt_.input_value("#pq_r"), pt_.evaluate("one('ventreZ')"), pt_.evaluate("!document.getElementById('ventrePt').hidden")]
    pt_.locator("#ventreSch").scroll_into_view_if_needed()
    verifier("Ventre : l'image et neuf choix écrits rangés comme elle, le côté droit de la victime à gauche ; rien de présélectionné",
             [pt_.evaluate("(()=>{const i=document.getElementById('ventreSch');return i.tagName+' '+(i.naturalWidth>0)})()"),
              pt_.locator("#ventreZ .chip small").all_inner_texts(), pt_.evaluate("one('ventreZ')")],
             ["IMG true", ["hypochondre droit", "région épigastrique", "hypochondre gauche", "flanc droit", "région ombilicale", "flanc gauche",
                           "fosse iliaque droite", "région hypogastrique", "fosse iliaque gauche"], ""])
    verifier("Ventre, appui hors des régions (épaule, short) : rien n'est choisi", [toucher_v(0.03, 0.03)[1], toucher_v(0.50, 0.98)[1]], ["", ""])
    verifier("Ventre, appui sur chaque région de l'image : elle est écrite, le choix écrit suit, un repère marque l'endroit",
             [toucher_v(0.20, 0.25), toucher_v(0.50, 0.25), toucher_v(0.80, 0.25), toucher_v(0.20, 0.48), toucher_v(0.50, 0.48), toucher_v(0.80, 0.48),
              toucher_v(0.22, 0.75), toucher_v(0.50, 0.75), toucher_v(0.78, 0.75)],
             [["au ventre, dans l'hypochondre droit", "hypochondre droit", True], ["au ventre, en région épigastrique", "épigastrique", True],
              ["au ventre, dans l'hypochondre gauche", "hypochondre gauche", True], ["au ventre, dans le flanc droit", "flanc droit", True],
              ["au ventre, en région ombilicale", "ombilicale", True], ["au ventre, dans le flanc gauche", "flanc gauche", True],
              ["au ventre, dans la fosse iliaque droite", "fosse iliaque droite", True], ["au ventre, en région hypogastrique", "hypogastrique", True],
              ["au ventre, dans la fosse iliaque gauche", "fosse iliaque gauche", True]])
    verifier("Ventre, appui sur une étiquette de l'image (« Flanc droit », le nombril) : la région qui la porte",
             [toucher_v(0.24, 0.47)[1], toucher_v(0.52, 0.58)[1]], ["flanc droit", "ombilicale"])
    pt_.locator("#ventreZ .chip[data-v='hypogastrique']").click()
    pt_.wait_for_timeout(30)
    verifier("Ventre, choix écrit : il remplace l'appui, le repère disparaît ; l'annonce traduit le terme",
             [pt_.input_value("#pq_r"), pt_.evaluate("document.getElementById('ventrePt').hidden"),
              pt_.evaluate("gloses('douleur au ventre, en région hypogastrique').join('|')")],
             ["au ventre, en région hypogastrique", True, "région hypogastrique : le bas du ventre, au centre"])
    verifier("Chaque case de l'image du ventre a sa région : neuf régions, pas une de plus",
             pt_.evaluate("[VENTRE_GRILLE.length===VENTRE_L*VENTRE_H,[...new Set(VENTRE_GRILLE)].sort().join('')]"), [True, ".ABCDEFGHI"])
    pt_.locator("#teteSch").scroll_into_view_if_needed()
    toucher(0.30, 0.55)
    verifier("Une seule région à la fois : choisir une zone de la tête efface le choix du ventre, et inversement",
             [pt_.input_value("#pq_r"), pt_.evaluate("one('ventreZ')"),
              pt_.evaluate("(()=>{document.querySelector('#ventreZ .chip[data-v=\"flanc gauche\"]').click();return 1})()")],
             ["à la tête, en région pariétale gauche", "", 1])
    pt_.wait_for_timeout(40)
    verifier("… et inversement", [pt_.input_value("#pq_r"), pt_.evaluate("one('teteZ')+one('teteC')"), pt_.evaluate("document.getElementById('tetePt').hidden")],
             ["au ventre, dans le flanc gauche", "", True])
    pt_.locator("#ventreZ .chip[data-v='flanc gauche']").click()
    pt_.wait_for_timeout(30)
    verifier("Région du ventre décochée : la région écrite est retirée", pt_.input_value("#pq_r"), "")
    pt_.evaluate("document.getElementById('pq_r').value=\"au ventre, dans la fosse iliaque droite\";document.getElementById('ventreBtn').click();document.getElementById('ventreBtn').click()")
    verifier("Région du ventre dictée : le bouton « Ventre » la reprend dans les choix écrits ; la consigne de la dictée donne les neuf formules",
             [pt_.evaluate("one('ventreZ')"), "dans la fosse iliaque droite" in pt_.evaluate("dicConsigne(dicCases())")], ["fosse iliaque droite", True])
    pt_.evaluate("document.querySelector('#ventreZ .chip[data-v=\"fosse iliaque droite\"]').click()")
    pt_.wait_for_timeout(40)
    pt_.locator("#teteZ .chip[data-v='pariétale']").click()
    pt_.locator("#teteC .chip[data-v=gauche]").click()
    pt_.wait_for_timeout(30)
    pt_.locator("#les_t .chip[data-v=plaie]").click()
    pt_.fill("#pq_p", "coup de chaîne de vélo")
    pt_.locator("#pq_q .chip[data-v=pulsatile]").click()
    pt_.fill("#en", "4")
    pt_.evaluate("rendre()")
    verifier("Lésion cochée : elle prend le siège, la douleur ne le répète pas ; « provoquée par un coup… »",
             [pt_.evaluate("lesionTxt()"), pt_.evaluate("pqrstTxt(true)"), pt_.locator("#pqEtat").inner_text()],
             ["plaie à la tête, en région pariétale gauche", "Douleur pulsatile, cotée 4 sur 10, provoquée par un coup de chaîne de vélo.",
              "Plaie à la tête, en région pariétale gauche. Douleur pulsatile, cotée 4 sur 10, provoquée par un coup de chaîne de vélo."])
    for sig in ("haleine fortement alcoolisée", "propos incohérents", "perte d'équilibre"):
        pt_.evaluate("v=>[...document.querySelectorAll('#ipmSig .chip')].find(c=>c.dataset.v===v).click()", sig)
    pt_.evaluate("document.querySelector('#tutelle .chip').click();document.querySelector('#rlPres .chip[data-v=presents]').click()")
    pt_.evaluate("[...document.querySelectorAll('#surlieux .chip')].find(c=>c.dataset.v===\"forces de l'ordre\").click()")
    pt_.evaluate("document.querySelector('#delaic .chip[data-v=\"30\"]').click()")
    for cid, v in (("spo2", "98"), ("fc", "80"), ("fr", "16"), ("pas", "120"), ("pad", "75")):
        pt_.fill("#" + cid, v)
    pt_.evaluate("[...document.querySelectorAll('#dem .chip')].find(c=>/Orientation/.test(c.textContent)).click();document.getElementById('demdet').value='transport vers un hôpital';rendre()")
    pt_.wait_for_timeout(30)
    verifier("Le cas du 9 décembre : motif, lésion, douleur, signes d'ivresse, constantes, entourage, demande ; « transport » dit une seule fois",
             pt_.evaluate("bAnnonce()"),
             "Je suis le VSAV 1 Cognac, j'interviens à Cognac. Adolescente de 17 ans, pour chute, depuis 30 minutes. Plaie à la tête, en région pariétale gauche. "
             "Douleur pulsatile, cotée 4 sur 10, provoquée par un coup de chaîne de vélo. Signes d'ivresse : haleine fortement alcoolisée, propos incohérents et perte d'équilibre. "
             "Constantes conservées. Victime mineure sous tutelle, représentants légaux présents, forces de l'ordre sur place. "
             "Je demande votre orientation et l'autorisation de transport vers un hôpital.")
    verifier("FSI cochées dans l'ambiance : l'écran ivresse a déjà sa réponse ; l'annonce traduit les régions de la tête",
             [pt_.evaluate("one('ipmFsiQ')"), "région pariétale : le dessus de la tête" in pt_.locator("#scr .glose").inner_text()], ["oui", True])
    pt_.fill("#pas", "85")
    pt_.fill("#pad", "50")
    pt_.evaluate("rendre()")
    verifier("Constante anormale : elle passe avant la lésion, le normal reste en dernier",
             [pt_.evaluate("bAnnonce()").index("Hypotendue") < pt_.evaluate("bAnnonce()").index("Plaie à la tête"),
              "Autres constantes conservées. Victime mineure" in pt_.evaluate("bAnnonce()")], [True, True])
    pt_.fill("#pas", "120")
    pt_.fill("#pad", "75")
    pt_.evaluate("document.getElementById('demdet').value='vers le CH de Cognac';rendre()")
    verifier("Précision de demande sans redite : ajoutée telle quelle", "Je demande votre orientation et l'autorisation de transport vers le CH de Cognac." in pt_.evaluate("bAnnonce()"), True)
    verifier("Réserve et histoire détaillée : la lésion y figure",
             [pt_.evaluate("reserve().find(x=>x.q==='Lésion constatée').r"), "plaie à la tête, en région pariétale gauche" in pt_.evaluate("histoire()")],
             ["Plaie à la tête, en région pariétale gauche", True])
    pt_.locator("#les_t .chip[data-v='plaie qui saigne']").click()
    verifier("« Plaie » et « plaie qui saigne » cochées ensemble : dit une seule fois", pt_.evaluate("lesionTxt()"), "plaie qui saigne à la tête, en région pariétale gauche")
    pt_.wait_for_timeout(400)
    pt_.reload()
    pt_.wait_for_selector("#ngrid button", state="attached")
    verifier("Après rechargement : lésion, zone et côté retrouvés", pt_.evaluate("[multi('les_t').join('+'),one('teteZ'),one('teteC'),raw('pq_r')]"),
             ["plaie+plaie qui saigne", "pariétale", "gauche", "à la tête, en région pariétale gauche"])
    pt_.evaluate("reinitialiser();rendre()")
    verifier("Nouvelle intervention : tout est vidé", pt_.evaluate("multi('les_t').length+one('teteZ')+one('teteC')+raw('pq_r')"), "0")
    dict2 = pt_.evaluate("""(()=>{dicProp=dicLire(JSON.stringify({cases:{sexe:"Femme",age:17,nature:NATS.find(x=>x[1]==='trauma')[0],lesion:["plaie"],
      douleur_region:"à la tête, en région occipitale droite",sur_les_lieux:["forces de l'ordre"]}}),dicCases());dicAfficher();
      const l=[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent);dicReporter();return l;})()""")
    pt_.wait_for_timeout(50)
    pt_.locator(".carte[data-e=samu]").click()
    pt_.evaluate("document.getElementById('sPQ').open=true")
    pt_.locator("#teteBtn").click()
    verifier("Dictée : la lésion et la zone de la tête sont rangées ; le bouton « Tête » reprend la zone dictée ; les FSI dictées répondent à l'écran ivresse",
             [[x for x in dict2 if x.startswith(("Lésion", "Région"))], pt_.evaluate("lesionTxt()"), pt_.evaluate("one('teteZ')+' '+one('teteC')"), pt_.evaluate("one('ipmFsiQ')"),
              '"lesion"' in pt_.evaluate("dicConsigne(dicCases())")],
             [["Région de la douleur ou de la lésion = à la tête, en région occipitale droite", "Lésion constatée = Plaie"], "plaie à la tête, en région occipitale droite",
              "occipitale droite", "oui", True])
    verifier("Lésion et tête : aucune erreur JavaScript", json.dumps(et), "[]")
    pt_.close()

    # ── dictée : plusieurs victimes (accident à deux voitures et trois victimes du 9 décembre)
    ctxv = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pv = ctxv.new_page()
    ev = []
    pv.on("pageerror", lambda e: ev.append(str(e)))
    pv.goto(V2)
    pv.wait_for_selector("#ngrid button", state="attached")
    dictee_v = """(j=>{dicProp=dicLire(JSON.stringify(j),dicCases());dicAfficher();
      const l=[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent);
      const non=dicProp.non.slice();dicReporter();return {l,non};})"""
    r1 = pv.evaluate(dictee_v, {"cases": {"accident_route": True, "nature": "Accident de la route", "commune": "Cognac", "vehicule": "un véhicule léger",
                                          "antagoniste": "un véhicule léger", "categorie": "UR",
                                          "autres_victimes": [{"categorie": "impliquée"}, {"categorie": "UR", "sexe": "femme", "age": 60}, {"sexe": "homme"}]}})
    pv.locator(".carte[data-e=ambiance]").click()
    verifier("Dictée, trois victimes dans deux voitures : la première dans ses cases, les deux autres ajoutées ; une victime sans catégorie n'est pas inventée",
             [[x for x in r1["l"] if x.startswith(("Catégorie", "Autres"))], [x for x in r1["non"] if x.startswith("Autres")],
              pv.evaluate("[S.type,S.rX.length,S.rX.map(b=>[b.sexe,b.age,b.etat].join('/')).join(' ')]")],
             [["Catégorie de la victime = UR · urgence relative", "Autres victimes = deuxième victime : impliquée ; troisième victime : femme, 60 ans, UR"],
              ['Autres victimes : {"sexe":"homme"} — catégorie non dictée (impliquée, UR, UA, décédée)'],
              ["ROUTIER", 2, "//IMP féminin/60/UR"]])
    verifier("Message d'ambiance : les trois victimes sont au bilan humain", "Bilan humain provisoire : 3 victimes, soit 2 UR et 1 impliquée" in pv.input_value("#out"), True)
    verifier("Une victime dictée sans son sexe n'est pas affichée « Masculin »",
             pv.evaluate("[...document.querySelectorAll('#xv select[data-xk=sexe]')].map(e=>e.options[e.selectedIndex].text)"), ["Sexe", "Féminin"])
    pv.locator("#aHome").click()
    pv.evaluate(dictee_v, {"cases": {"categorie": "UR", "autres_victimes": [{"categorie": "IMP", "sexe": "Homme", "age": 35, "incarceree": True},
                                                                              {"categorie": "UR", "sexe": "Femme", "age": 60}]}})
    verifier("Deuxième dictée des mêmes victimes : aucune en double, les précisions complètent la victime déjà notée",
             pv.evaluate("[S.rX.length,S.rX.map(b=>[b.sexe,b.age,b.etat,b.inc].join('/')).join(' ')]"), [2, "masculin/35/IMP/true féminin/60/UR/false"])
    pv.evaluate(dictee_v, {"cases": {"autres_victimes": [{"categorie": "UA", "sexe": "Homme"}]}})
    pv.locator(".carte[data-e=ambiance]").click()
    verifier("Troisième dictée, une victime de plus : elle s'ajoute", [pv.evaluate("S.rX.length"),
             "Bilan humain provisoire : 4 victimes, soit 1 UA, 2 UR et 1 impliquée" in pv.input_value("#out")], [3, True])
    pv.locator("#aHome").click()
    pv.evaluate("reinitialiser();applyType('SAP',true);rendre()")
    pv.evaluate(dictee_v, {"cases": {"sexe": "Homme", "age": 50, "nature": "Malaise", "categorie": "UR",
                                     "autres_victimes": [{"categorie": "UR", "sexe": "Femme", "age": 48, "constat": "des nausées"}]}})
    verifier("Secours à personne : l'autre victime dictée rejoint la liste des autres victimes, avec ce qu'elle présente",
             pv.evaluate("[S.type,S.sapX.length,S.sapX.map(b=>[b.nb,b.gravite,b.sexe,b.age,b.pb].join('/')).join(' ')]"), ["SAP", 1, "1/UR/féminin/48/des nausées"])
    verifier("Consigne de la dictée : la case des autres victimes et la règle de comptage y figurent",
             ['"autres_victimes"' in pv.evaluate("dicConsigne(dicCases())"), "trois victimes dictées" in pv.evaluate("dicConsigne(dicCases())")], [True, True])
    verifier("Dictée à plusieurs victimes : aucune erreur JavaScript", json.dumps(ev), "[]")
    pv.close()

    # ── dictée du 9 décembre, deuxième essai : engin dicté, deux victimes, message d'ambiance plus lisible, écran allumé
    ctxg = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pg = ctxg.new_page()
    eg = []
    pg.on("pageerror", lambda e: eg.append(str(e)))
    pg.goto(V2)
    pg.wait_for_selector("#ngrid button", state="attached")
    lire_g = """(a=>{dicProp=dicLire(JSON.stringify(a.j),dicCases(),a.t);dicAfficher();
      const l=[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent);
      const d=dicProp.doutes.slice();dicReporter();return {l,d};})"""
    cas = {"engin": "VSAV2", "accident_route": True, "nature": "Accident de la route", "commune": "Cognac", "adresse_indiquee": True,
           "vehicule": "un véhicule léger", "antagoniste": "un véhicule lourd", "cinetique": "forte", "categorie": "UR",
           "autres_victimes": [{"categorie": "impliquée"}], "demande_codis": ["SMUR", "Chef de Groupe", "VPA"], "sur_les_lieux": ["forces de l'ordre"]}
    rg = pg.evaluate(lire_g, {"j": {"cases": cas}, "t": "nous sommes le VSAV 2, deux victimes, une UR, l'autre impliquée"})
    pg.locator(".carte[data-e=ambiance]").click()
    verifier("Dictée : l'engin dicté (« VSAV2 ») est rangé et devient l'indicatif",
             [[x for x in rg["l"] if x.startswith("Engin")], pg.evaluate("raw('engin')"), '"engin"' in pg.evaluate("dicConsigne(dicCases())")],
             [["Engin = VSAV 2"], "VSAV 2", True])
    verifier("Message d'ambiance routier : la cinétique suit la demande dans la même phrase, la collision non précisée ne fait plus de phrase bancale, "
             "les deux victimes sont comptées, et aucune mention entre crochets ne traîne quand aucune action n'est cochée",
             pg.input_value("#out"),
             "CODIS 16 de VSAV 2 Cognac\nJe demande : SMUR, Chef de Groupe et VPA, pour un accident à forte cinétique\n"
             "Opération de secours sur la commune de Cognac à l'adresse indiquée\n"
             "Nous sommes confrontés à un accident de la circulation mettant en cause un véhicule léger contre un véhicule lourd\n"
             "Bilan humain provisoire : 2 victimes, soit 1 UR et 1 impliquée\nSur les lieux : forces de l'ordre")
    verifier("Action manquante : dite par le contrôle orange, plus dans le message",
             ["Aucune action dans le « je fais »." in pg.evaluate("[...document.querySelectorAll('#wC .w')].map(e=>e.textContent)"), "[" in pg.input_value("#out")], [True, False])
    verifier("À l'écrit : même règle, pas de crochets",
             pg.evaluate("(()=>{applySup('ecrit');rendre();const t=document.getElementById('out').value;applySup('radio');rendre();return t;})()"),
             "Opération de secours sur la commune de COGNAC.\nSecours routier pour un accident de la circulation à forte cinétique mettant en cause un véhicule léger contre un véhicule lourd.\n"
             "Bilan humain provisoire : 2 victimes, soit 1 UR et 1 impliquée.\nSur les lieux : forces de l'ordre.\nJe demande : SMUR, Chef de Groupe et VPA.")
    pg.evaluate("S.renf.ROUTIER=[NO_NEED];renderRenf();rendre()")
    verifier("Sans demande de renfort : la cinétique garde sa ligne après « Secours suffisants »",
             pg.input_value("#out").split("\n")[1:3], ["Secours suffisants", "Accident à forte cinétique"])
    pg.locator("#aHome").click()
    pg.evaluate("reinitialiser();applyType('SAP',true);rendre()")
    rg2 = pg.evaluate(lire_g, {"j": {"cases": {"sexe": "Homme", "age": 40, "nature": "Malaise", "categorie": "UR"}}, "t": "deux victimes, un homme de 40 ans UR et l'autre impliquée"})
    verifier("Plusieurs victimes dictées mais une seule rangée : le tableau de contrôle le signale",
             [x for x in rg2["d"] if x.startswith("Plusieurs")],
             ["Plusieurs victimes semblent dictées, une seule est rangée : ajoutez les autres avec « + Ajouter une victime », dans l'ambiance."])
    pg.locator(".carte[data-e=ambiance]").click()
    verifier("Secours à personne sans action cochée : pas de crochets non plus, à la radio ni à l'écrit",
             ["[action" in pg.input_value("#out"), "[action" in pg.evaluate("(()=>{applySup('ecrit');rendre();const t=document.getElementById('out').value;applySup('radio');rendre();return t;})()"),
              pg.evaluate("raw('engin')")], [False, False, "VSAV 2"])
    pg.locator("#aHome").click()
    pg.locator("#dicBtn").click()
    pg.wait_for_function("!!veille")
    etat_v = [pg.locator("#dicVeille").inner_text(), pg.evaluate("veille.type")]
    pg.locator("#aHome").click()
    pg.wait_for_function("!veille")
    verifier("Écran de dictée : le programme demande au téléphone de rester allumé, et le libère dès qu'on quitte la dictée",
             etat_v + [pg.evaluate("!!veille")], ["Écran maintenu allumé tant que vous êtes sur la dictée.", "screen", False])
    verifier("Deuxième essai de dictée : aucune erreur JavaScript", json.dumps(eg), "[]")
    pg.close()

    # ── ambiance à plusieurs victimes : elle reste courte ; chef de groupe « pour action » dicté
    ctxh = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    ph = ctxh.new_page()
    eh = []
    ph.on("pageerror", lambda e: eh.append(str(e)))
    ph.goto(V2)
    ph.wait_for_selector("#ngrid button", state="attached")
    lire_h = """(j=>{dicProp=dicLire(JSON.stringify(j),dicCases(),"");dicAfficher();
      const l=[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent);
      const n=dicProp.non.slice();dicReporter();return {l,n};})"""
    deux = {"engin": "VSAV 2", "sexe": "Homme", "age": 30, "nature": "Traumatisme", "categorie": "UR", "commune": "Cognac", "adresse_indiquee": True,
            "constat": "une plaie temporale gauche d'environ 4 cm et une plaie de l'arcade droite d'environ 2 cm",
            "autres_victimes": [{"categorie": "UR", "sexe": "Homme", "age": 25, "constat": "une coupure à l'abdomen d'environ 5 cm"}],
            "demande_codis": ["Forces de l'ordre", "Chef de Groupe pour action", "VSAV supplémentaire"], "actions": ["en cours de bilan"]}
    rh = ph.evaluate(lire_h, {"cases": deux})
    verifier("Dictée : « chef de groupe pour action » dicté d'un bloc est rangé en deux cases, la demande et son mode",
             [[x for x in rh["l"] if x.startswith(("Demande", "Chef"))], rh["n"], ph.evaluate("one('cdgMode')"), '"chef_de_groupe"' in ph.evaluate("dicConsigne(dicCases())")],
             [["Demande au CODIS = Forces de l'ordre (FSI), Chef de Groupe, VSAV supplémentaire", "Chef de groupe demandé = Chef de groupe : pour action"], [], "action", True])
    ph.locator(".carte[data-e=ambiance]").click()
    verifier("Ambiance radio à deux victimes : la nature, le bilan humain, une ligne par victime (sexe, âge, catégorie), l'action ; les lésions bénignes ne sont pas décrites",
             ph.input_value("#out"),
             "CODIS 16 de VSAV 2 Cognac\nJe demande : Forces de l'ordre, Chef de Groupe pour action et VSAV supplémentaire\n"
             "Opération de secours sur la commune de Cognac à l'adresse indiquée\nNous sommes confrontés à un traumatisme\n"
             "Bilan humain provisoire : 2 victimes UR\n"
             "Première victime : homme de 30 ans, UR\nDeuxième victime : homme de 25 ans, UR\nEn cours de bilan")
    verifier("Ambiance écrite à deux victimes : même concision",
             ph.evaluate("(()=>{applySup('ecrit');rendre();const t=document.getElementById('out').value;applySup('radio');rendre();return t;})()"),
             "Opération de secours sur la commune de COGNAC.\nSecours à 2 victimes pour un traumatisme, bilan et régulation en cours.\n"
             "Bilan humain provisoire : 2 victimes UR.\n"
             "Première victime : homme de 30 ans, UR. Deuxième victime : homme de 25 ans, UR.\nJe demande : Forces de l'ordre, Chef de Groupe pour action et VSAV supplémentaire.")
    ph.locator("#aHome").click()
    ph.locator(".carte[data-e=cr]").click()
    verifier("Compte rendu : chaque victime reste décrite, comme avant",
             ["La première victime est un homme UR de 30 ans, présentant une plaie temporale gauche" in ph.input_value("#out"),
              "La deuxième victime est un homme UR de 25 ans, présentant une coupure à l'abdomen" in ph.input_value("#out"),
              "Bilan humain définitif : 2 victimes UR" in ph.input_value("#out")], [True, True, True])
    ph.locator("#aHome").click()
    ph.evaluate("S.natLibre=false;document.querySelectorAll('#titrec .chip').forEach(c=>c.setAttribute('aria-pressed','false'));S.sapX.push({nb:2,qualif:'',gravite:'IMP'});renderXV();rendre()")
    ph.locator(".carte[data-e=ambiance]").click()
    verifier("Plusieurs victimes sans nature choisie : leur nombre, puis le bilan humain",
             [x for x in ph.input_value("#out").split("\n") if x.startswith(("Nous", "Bilan"))],
             ["Nous sommes confrontés à 4 victimes", "Bilan humain provisoire : 4 victimes, soit 2 UR et 2 impliquées"])
    ph.evaluate("S.sapX=[];renderXV();rendre()")
    verifier("Une seule victime : l'ambiance la décrit toujours (sexe, âge, ce qu'elle présente)",
             "chez un homme de 30 ans" in ph.input_value("#out") and "plaie temporale gauche" in ph.input_value("#out"), True)
    ph.locator("#aHome").click()
    rh2 = ph.evaluate(lire_h, {"cases": {"demande_codis": ["Chef de Groupe"], "chef_de_groupe": "pour info"}})
    verifier("Dictée : « pour info » vaut « pour information », et remplace le mode déjà choisi",
             [[x for x in rh2["l"] if x.startswith("Chef")], ph.evaluate("one('cdgMode')")], [["Chef de groupe demandé = Chef de groupe : pour information"], "information"])
    # éléments de gravité : l'opérateur du CODIS doit comprendre ce qui est grave, sans que le message redevienne long
    base_g = {"sexe": "Homme", "age": 30, "nature": "Traumatisme", "nature_precision": "par agression", "categorie": "UR", "commune": "Cognac",
              "adresse_indiquee": True, "constat": "une plaie temporale gauche d'environ 4 cm"}
    def ambiance_g(extra):
        ph.evaluate("reinitialiser();applyType('SAP',true);rendre();ecranV2('accueil')")
        c = dict(base_g)
        c.update(extra)
        ph.evaluate(lire_h, {"cases": c})
        ph.locator(".carte[data-e=ambiance]").click()
        return [x for x in ph.input_value("#out").split("\n") if "victime" in x or x.startswith("Nous")]
    orange_g = "[...document.querySelectorAll('#wC .w.am')].map(e=>e.textContent).filter(t=>/SMUR demandé/.test(t)).length"
    AG = "Nous sommes confrontés à un traumatisme par agression"
    verifier("Deux victimes UR, rien de grave : la circonstance reste dans la nature, chaque victime a son sexe, son âge et sa catégorie, aucune lésion n'est citée",
             ambiance_g({"autres_victimes": [{"categorie": "UR", "sexe": "Homme", "age": 25, "constat": "une coupure à l'abdomen d'environ 5 cm"}], "demande_codis": ["Forces de l'ordre"]}),
             [AG, "Bilan humain provisoire : 2 victimes UR", "Première victime : homme de 30 ans, UR", "Deuxième victime : homme de 25 ans, UR"])
    verifier("« Plaie grave » dictée : elle est dite sur la ligne de sa victime, et seulement elle",
             ambiance_g({"autres_victimes": [{"categorie": "UR", "sexe": "Femme", "age": 40, "constat": "une plaie grave de l'abdomen"}], "demande_codis": ["SMUR"]}) + [ph.evaluate(orange_g)],
             [AG, "Bilan humain provisoire : 2 victimes UR", "Première victime : homme de 30 ans, UR", "Deuxième victime : femme de 40 ans, UR, une plaie grave de l'abdomen", 0])
    verifier("Victime classée UA dictée en second : elle passe en première, ce qu'elle présente explique sa gravité ; le bilan humain donne le total puis la répartition",
             ambiance_g({"autres_victimes": [{"categorie": "UA", "constat": "une plaie de l'abdomen"}]})[1:],
             ["Bilan humain provisoire : 2 victimes, soit 1 UA et 1 UR", "Première victime : UA, une plaie de l'abdomen", "Deuxième victime : homme de 30 ans, UR"])
    verifier("SMUR demandé pour des plaies non qualifiées de graves : elles ne sont pas citées, une ligne orange le signale sans rien bloquer",
             [ambiance_g({"autres_victimes": [{"categorie": "UR", "constat": "une coupure à l'abdomen"}], "demande_codis": ["SMUR"]})[2:4], ph.evaluate(orange_g), ph.locator("#wGrav").inner_text()],
             [["Première victime : homme de 30 ans, UR", "Deuxième victime : UR"], 1,
              "SMUR demandé sans élément de gravité dans le message. Cochez l'état d'une victime ou notez ce qu'elle présente."])
    verifier("Victime UA inconsciente : la gravité passe avant les lésions, sa plaie n'est pas citée ; accord au masculin",
             ambiance_g({"etat": ["victime inconsciente", "avec hémorragie active"], "categorie": "UA", "douleur": 8,
                         "autres_victimes": [{"categorie": "IMP", "sexe": "Femme", "age": 8}, {"categorie": "DCD", "sexe": "Homme", "age": 70}], "demande_codis": ["SMUR"]}) + [ph.evaluate(orange_g)],
             [AG, "Bilan humain provisoire : 3 victimes, soit 1 décédée, 1 UA et 1 impliquée",
              "Première victime : homme de 30 ans, UA, inconscient, hémorragie active, douleur cotée 8 sur 10", "Deuxième victime : fille de 8 ans, impliquée",
              "Troisième victime : homme de 70 ans, décédé", 0])
    verifier("Douleur : dite à partir de 7, pas à 6",
             [ambiance_g({"douleur": 7, "autres_victimes": [{"categorie": "UR"}]})[2], ambiance_g({"douleur": 6, "autres_victimes": [{"categorie": "UR"}]})[2]],
             ["Première victime : homme de 30 ans, UR, douleur cotée 7 sur 10", "Première victime : homme de 30 ans, UR"])
    verifier("Arrêt cardiaque : dit sur la ligne de la victime, alors qu'il ne figure pas au bilan humain",
             ambiance_g({"etat": ["en ACR"], "categorie": "UA", "constat": "", "sexe": "Femme", "autres_victimes": [{"categorie": "UR"}]})[1:],
             ["Bilan humain provisoire : 2 victimes, soit 1 UA et 1 UR", "Première victime : femme de 30 ans, UA, en ACR", "Deuxième victime : UR"])
    verifier("Victime UA d'un SMUR demandé : pas de ligne orange, la catégorie suffit à expliquer la demande",
             [ambiance_g({"constat": "", "categorie": "UA", "autres_victimes": [{"categorie": "UR"}], "demande_codis": ["SMUR"]})[2], ph.evaluate(orange_g)],
             ["Première victime : homme de 30 ans, UA", 0])
    ambiance_g({"autres_victimes": [{"categorie": "UA", "sexe": "Homme", "age": 25, "constat": "une plaie de l'abdomen"}], "demande_codis": ["SMUR"]})
    verifier("À l'écrit : le bilan humain suit le secours, puis les victimes ; la demande et le reste du message ne changent pas",
             ph.evaluate("(()=>{applySup('ecrit');rendre();const t=document.getElementById('out').value;applySup('radio');rendre();return t;})()"),
             "Opération de secours sur la commune de COGNAC.\nSecours à 2 victimes pour un traumatisme par agression.\n"
             "Bilan humain provisoire : 2 victimes, soit 1 UA et 1 UR.\n"
             "Première victime : homme de 25 ans, UA, une plaie de l'abdomen. Deuxième victime : homme de 30 ans, UR.\nJe demande : SMUR.")
    ph.locator("#aHome").click()
    ph.locator(".carte[data-e=cr]").click()
    verifier("Compte rendu : le bilan humain y donne aussi le total puis la répartition",
             "Bilan humain définitif : 2 victimes, soit 1 UA et 1 UR" in ph.input_value("#out"), True)
    verifier("Consigne de la dictée : la circonstance (agression, rixe) et les mots de gravité y figurent",
             ["par agression" in ph.evaluate("dicConsigne(dicCases())"), "mots de gravité" in ph.evaluate("dicConsigne(dicCases())")], [True, True])
    verifier("Ambiance courte et chef de groupe dicté : aucune erreur JavaScript", json.dumps(eh), "[]")
    ph.close()

    # ── bibliothèque des notes de service : fiche réflexe, date, note complète gardée sur le téléphone ; rappels en couleur
    def pdf_essai(pages=2):
        """Un petit PDF valide, sans police : un rectangle bleu par page."""
        objs = ["<< /Type /Catalog /Pages 2 0 R >>",
                "<< /Type /Pages /Count %d /Kids [%s] >>" % (pages, " ".join("%d 0 R" % (3 + 2 * i) for i in range(pages)))]
        for i in range(pages):
            objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R >>" % (4 + 2 * i))
            flux = "0 0 1 rg 60 500 300 200 re f"
            objs.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(flux), flux))
        out, pos = b"%PDF-1.4\n", []
        for n, o in enumerate(objs, 1):
            pos.append(len(out))
            out += ("%d 0 obj\n%s\nendobj\n" % (n, o)).encode()
        x = len(out)
        out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode() + b"".join(("%010d 00000 n \n" % p).encode() for p in pos)
        out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)).encode()
        return out
    import tempfile as _tmp, struct as _st, zlib as _z
    dos = Path(_tmp.mkdtemp())
    note_sa = dos / "CO_2023_06_05_procedure_prise_en_charge_un_sans_abri_2023-70.pdf"
    note_sa.write_bytes(pdf_essai(2))
    autre = dos / "document_sans_rapport.pdf"
    autre.write_bytes(pdf_essai(1))
    def png_essai(larg, haut):
        ligne = b"\x00" + b"\x20\x60\xc0" * larg
        def bl(tp, d):
            return _st.pack(">I", len(d)) + tp + d + _st.pack(">I", _z.crc32(tp + d) & 0xffffffff)
        return b"\x89PNG\r\n\x1a\n" + bl(b"IHDR", _st.pack(">IIBBBBB", larg, haut, 8, 2, 0, 0, 0)) + bl(b"IDAT", _z.compress(ligne * haut)) + bl(b"IEND", b"")
    photo_note = dos / "photo_de_la_fiche.png"
    photo_note.write_bytes(png_essai(300, 400))
    ctxb = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pb = ctxb.new_page()
    eb = []
    pb.on("pageerror", lambda e: eb.append(str(e)))
    pb.clock.install(time="2026-12-09T10:00:00")
    pb.goto(V2)
    pb.wait_for_selector("#ngrid button", state="attached")
    verifier("Accueil : un bouton « Bibliothèque », les quatre messages inchangés",
             [pb.locator(".acc-bib button").inner_text().split("\n")[0], pb.locator(".carte:not(.ipmc) .ct b").all_inner_texts()],
             ["Bibliothèque", ["Ambiance", "Complément", "Bilan SAMU", "Compte rendu"]])
    pb.locator(".acc-bib button").click()
    pb.wait_for_function("document.querySelectorAll('.fi').length>0")
    verifier("Bibliothèque : onze fiches, chacune avec le numéro et la date de sa note",
             [pb.locator(".brand b").inner_text(), pb.locator(".fi summary b").all_inner_texts(), [x for x in pb.locator(".fi summary em").all_inner_texts() if x.startswith("Consigne")][:5], pb.locator(".fi[data-f=srfeu] summary em").inner_text()],
             ["BIBLIOTHÈQUE", ["Ivresse publique manifeste", "Mineur ou personne sous tutelle", "Accident de la route, la nuit", "Accident de la route : protection et balisage",
                               "Secours routier : véhicule et sortie de la victime", "Feu de véhicule, électrique ou non", "Personne sans abri",
                               "Nombre de personnes dans le VSAV", "Victime de plus de 150 kg", "Troubles psychiatriques, soins sans consentement", "Victime perfusée"],
              ["Consigne 2026-19 · 8 décembre 2026", "Consigne CO SAP 05 · avril 2018", "Consigne 2023-61 · 15 mars 2023", "Consigne 2023-70 · 5 juin 2023",
               "Consigne 2023-18 · 25 janvier 2023"], "Secours routier : règles SDIS 16 et compléments nationaux · 15 décembre 2026"])
    verifier("Bibliothèque : l'écran tient dans la largeur du téléphone", pb.evaluate("document.documentElement.scrollWidth"), 390)
    verifier("Chaque fiche : ce qu'il faut faire sur le terrain, puis la note complète avec son âge",
             pb.evaluate("""NOTES.every(n=>n.faire.length>=2&&n.docs.length>=1)&&document.querySelectorAll('.fi h3').length>=16
               &&[...document.querySelectorAll('.fi[data-f=perfusee] .fdoc')].map(e=>e.firstChild.textContent).join('')"""),
             "Consigne opérationnelle 15-33 · 27 octobre 2015 · il y a 11 ans")
    verifier("Fiche ivresse : les actions sont rangées par situation, à l'impératif, dans l'ordre de la consigne",
             [pb.evaluate("[...document.querySelectorAll('.fi[data-f=ipm] h4')].map(e=>e.textContent)"),
              pb.evaluate("[...document.querySelectorAll('.fi[data-f=ipm] h4+ol>li:first-child, .fi[data-f=ipm] h4+ul>li:first-child')].map(e=>e.textContent.split(/[ ,:]/)[0])"),
              pb.evaluate("document.querySelectorAll('.fi[data-f=ipm] ol>li, .fi[data-f=ipm] .fb>ul:not(:last-of-type)>li').length>=11"),
              pb.evaluate("NOTES.find(n=>n.id==='ipm').faire.length"), pb.evaluate("NOTES.filter(n=>!n.blocs).length")],
             [["Dans tous les cas", "Ensuite, selon sa décision", "Dix minutes après votre demande, si aucune FSI n'est sur place", "Si la personne est mineure"],
              ["Faites", "Transport", "Passez", "Restez"], True, 11, 0])
    verifier("Les onze fiches sont rangées par situation : chaque situation a un titre et au moins une action, et chaque action est une phrase complète",
             pb.evaluate("""[NOTES.length,NOTES.every(n=>n.blocs.every(b=>b.t&&b.l.length>=1)),
               NOTES.flatMap(n=>n.blocs.flatMap(b=>b.l)).filter(x=>!/^[A-ZÉÀ]/.test(x)||!/[.»]$/.test(x)),
               [...document.querySelectorAll('.fi[data-f=sansabri] h4')].map(e=>e.textContent)]"""),
             [11, True, [], ["Dans tous les cas", "Elle doit être transportée et l'accepte", "Elle refuse le transport alors qu'elle semble en danger",
                            "Elle accepte un hébergement, sans maraude disponible", "Elle n'est pas mise à l'abri, par choix ou faute de place"]])
    verifier("Âge des notes : calculé à la date du jour ; une note sans date le dit",
             pb.evaluate("[bibDate('2026-12-08'),bibDate('2018-04'),bibDate('2023-12-10'),bibDate('')]"),
             ["8 décembre 2026 · moins d'un an", "avril 2018 · il y a 8 ans", "10 décembre 2023 · il y a 2 ans", "non datée"])
    verifier("Points douteux signalés en orange dans la fiche, sans rien bloquer",
             [pb.locator(".fi[data-f=sansabri] .fv").text_content()[:11], pb.locator(".fi[data-f=bariatrique] .fv").count(), pb.locator(".fi .fv").count()],
             ["À vérifier.", 1, 5])
    pb.fill("#bibQ", "grimp")
    verifier("Recherche : un mot suffit, sans les accents", [pb.locator(".fi summary b").all_inner_texts(),
             pb.evaluate("(()=>{const q=document.getElementById('bibQ');q.value='ebriete';majBiblio();const a=document.querySelectorAll('.fi').length;q.value='tutelle ecole';majBiblio();const b=[...document.querySelectorAll('.fi summary b')].map(e=>e.textContent);q.value='';majBiblio();return [a,b]})()")],
             [["Victime de plus de 150 kg"], [0, ["Mineur ou personne sous tutelle"]]])
    verifier("Aucune note complète au départ : le programme n'en contient pas, elles s'ajoutent sur le téléphone",
             [pb.locator("#bibEtat .mini").inner_text(), pb.locator(".fi[data-f=sansabri] .fdoc button").text_content(),
              pb.evaluate("document.documentElement.outerHTML.includes('%PDF')")],
             ["0 note complète sur 12 sur ce téléphone.", "Note complète : l'ajouter sur ce téléphone", False])
    pb.set_input_files("#bibFile", [str(note_sa), str(autre)])
    pb.wait_for_function("bibStock&&bibStock['2023-70']")
    verifier("Ajout de plusieurs fichiers : la note est reconnue à son nom, le fichier inconnu est signalé",
             [pb.evaluate("Object.keys(bibStock)"), pb.locator("#toast").inner_text(), pb.locator("#bibEtat .mini").inner_text(),
              pb.locator(".fi[data-f=sansabri] .fdoc button").inner_text(), pb.evaluate("document.querySelector('.fi[data-f=sansabri]').open")],
             [["2023-70"], "1 note ajoutée · 1 fichier non reconnu : à ajouter depuis sa fiche", "1 note complète sur 12 sur ce téléphone.", "Lire la note complète", True])
    pb.locator(".fi[data-f=sansabri] .fdoc button").click()
    pb.wait_for_function("document.querySelectorAll('#bibPages canvas').length===2", timeout=15000)
    pb.wait_for_timeout(300)
    verifier("Lecture : la note s'ouvre dans le programme, toutes ses pages dessinées",
             [visible(pb, "#bibVue"), pb.locator("#bibTitre").inner_text(), pb.locator("#bibPages canvas").count(),
              pb.evaluate("(()=>{const c=document.querySelector('#bibPages canvas'),w=c.width,h=c.height,d=c.getContext('2d').getImageData(Math.round(w*0.3),Math.round(h*0.3),1,1).data;return d[2]>200&&d[0]<50})()")],
             [True, "Consigne opérationnelle 2023-70", 2, True])
    pb.locator("#bibPlus").click()
    larg1 = pb.evaluate("document.querySelector('#bibPages canvas').style.width")
    pb.locator("#bibTour").click()
    pb.wait_for_function("(()=>{const c=document.querySelector('#bibPages canvas');return c&&c.width>c.height})()", timeout=15000)
    verifier("Lecteur : agrandir, tourner d'un quart de tour, fermer",
             [larg1, pb.evaluate("(()=>{const c=document.querySelector('#bibPages canvas');return c.width>c.height})()"),
              pb.evaluate("(()=>{document.getElementById('bibFermer').click();return [document.getElementById('bibVue').hidden,document.querySelectorAll('#bibPages canvas').length]})()")],
             ["150%", True, [True, 0]])
    with pb.expect_file_chooser() as choix_b:
        pb.evaluate("(()=>{const f=document.querySelector('.fi[data-f=mineur]');f.open=true;f.querySelector('.fdoc button').click()})()")
    choix_b.value.set_files(str(photo_note))
    pb.wait_for_function("bibStock&&bibStock['sap05']")
    pb.evaluate("bibLire('sap05')")
    pb.wait_for_function("document.querySelectorAll('#bibPages canvas').length===1", timeout=15000)
    verifier("Depuis une fiche : le fichier choisi devient la note de cette fiche, quel que soit son nom ; une photo se lit aussi",
             [pb.evaluate("bibStock.sap05.nom"), pb.evaluate("(()=>{const c=document.querySelector('#bibPages canvas');const d=c.getContext('2d').getImageData(5,5,1,1).data;return d[2]>150})()")],
             ["photo_de_la_fiche.png", True])
    pb.evaluate("document.getElementById('bibFermer').click()")
    pb.reload()
    pb.wait_for_selector("#ngrid button", state="attached")
    pb.locator(".acc-bib button").click()
    pb.wait_for_function("bibStock&&Object.keys(bibStock).length===2")
    verifier("Après rechargement : les notes ajoutées sont toujours sur le téléphone ; la recherche n'est pas une saisie de l'intervention",
             [pb.locator("#bibEtat .mini").inner_text(), "bibQ" in pb.evaluate("Object.keys(JSON.parse(localStorage.getItem('msgops.v1')).v)")],
             ["2 notes complètes sur 12 sur ce téléphone.", False])
    pb.evaluate("reinitialiser();rendre()")
    pb.evaluate("document.querySelector('[data-br=\"2023-70\"]').click()")
    pb.wait_for_function("bibStock&&!bibStock['2023-70']")
    verifier("Nouvelle intervention : les notes restent ; « Retirer » enlève celle qu'on choisit",
             [pb.evaluate("Object.keys(bibStock)"), pb.locator(".fi[data-f=sansabri] .fdoc button").text_content()], [["sap05"], "Note complète : l'ajouter sur ce téléphone"])
    pb.evaluate("document.querySelector('.fi[data-f=ipm]').open=true")
    pb.locator(".fi[data-f=ipm] [data-be=ipm]").click()
    verifier("Fiche ivresse : un bouton mène à l'écran dédié", [pb.locator(".brand b").inner_text(), visible(pb, "#v-ipm")], ["IVRESSE PUBLIQUE", True])
    pb.locator("#aHome").click()
    # rappels en couleur
    rap = "[...document.querySelectorAll('%s .w.note')].map(e=>e.textContent.replace(/\\s*Fiche$/,''))"
    pb.evaluate("document.getElementById('sexe').value='Homme';document.getElementById('age').value='50';choisirNature('1');rendre()")
    pb.locator(".carte[data-e=samu]").click()
    verifier("Sans rien de particulier : aucun rappel", [pb.evaluate(rap % "#notesBox"), pb.evaluate(rap % "#wC")], [[], []])
    pb.evaluate("document.getElementById('poids').value='160';[...document.querySelectorAll('#vie .chip')].find(c=>c.dataset.v==='sans abri').click();document.getElementById('histlibre').value='Victime déjà perfusée par son infirmière, agitation';rendre()")
    attendus = ["Plus de 150 kg : brancard bariatrique à faire demander par le COS, charge limite 290 kg.",
                "Victime perfusée : transport seulement après autorisation du médecin régulateur.",
                "Personne sans abri : tout passe par le CTA. Refus : décharge devant témoin, information des FSI et de l'élu.",
                "Troubles psychiatriques : aucune contrainte par les sapeurs-pompiers. Sangler seulement sous le contrôle des FSI."]
    verifier("Rappels bleus sur l'écran du bilan : poids, perfusion, sans abri, troubles psychiatriques ; l'annonce au SAMU n'est pas modifiée",
             [pb.evaluate(rap % "#notesBox"), pb.evaluate("document.querySelector('#notesBox .w').className"), "brancard" in pb.evaluate("bAnnonce()")],
             [attendus, "w in note", False])
    pb.locator("#aHome").click()
    pb.locator(".carte[data-e=cr]").click()
    verifier("Les mêmes rappels sous le compte rendu, après les contrôles habituels, sans toucher au message",
             [pb.evaluate(rap % "#wC"), "brancard" in pb.input_value("#out")], [attendus, False])
    pb.locator("#wC .w.note [data-fiche=bariatrique]").click()
    pb.wait_for_function("(()=>{const f=document.querySelector('.fi[data-f=bariatrique]');return f&&f.open})()")
    verifier("« Fiche » : le rappel ouvre la bonne fiche de la bibliothèque", [pb.locator(".brand b").inner_text(), pb.evaluate("document.querySelector('.fi[data-f=bariatrique]').open")],
             ["BIBLIOTHÈQUE", True])
    pb.locator("#aHome").click()
    pb.evaluate("reinitialiser();applyType('ROUTIER',true);rendre()")
    pb.locator(".carte[data-e=ambiance]").click()
    verifier("Accident de la route à 10 heures : pas de rappel de nuit", [pb.evaluate(rap % "#wC"), pb.evaluate("faitNuit()")], [[], False])
    pb.clock.set_fixed_time("2026-12-09T22:15:00")
    pb.evaluate("rendre()")
    verifier("Accident de la route à 22 h 15 : rappel du départ type de nuit, dans l'ambiance seulement",
             [pb.evaluate(rap % "#wC"), pb.evaluate("faitNuit()")],
             [["Accident de nuit : départ type VSAV + VSR ou VPA + VLCG. Zone éclairée ou sécurisée par les FSI : le COS peut annuler."], True])
    verifier("Hauteur du soleil à Cognac : 68 degrés au solstice d'été à midi solaire, sous l'horizon à 18 heures en décembre, levé à 21 heures en juin",
             pb.evaluate("[Math.round(soleilHaut(new Date('2026-06-21T12:02:00Z'))),soleilHaut(new Date('2026-12-09T17:00:00Z'))<-0.83,soleilHaut(new Date('2026-06-21T19:00:00Z'))>0]"),
             [68, True, True])
    pb.evaluate("applyType('SAP',true);document.getElementById('age').value='9';document.getElementById('sexe').value='Femme';choisirNature('1');rendre()")
    pb.evaluate("document.querySelector('#rlAcc .chip[data-v=etab]').click();document.querySelector('#rlPlace .chip[data-v=cellule]').click()")
    verifier("Mineure transportée avec un accompagnant : rappel du nombre de places",
             pb.evaluate(rap % "#wC"), ["Places dans le VSAV : 4 personnes au plus en plus de la victime dans les VSAV des centres mixtes, toutes ceinturées."])
    verifier("Bibliothèque et rappels : aucune erreur JavaScript", json.dumps(eb), "[]")
    pb.close()

    # ── photo d'ordonnance : le programme interroge Claude lui-même (le service est simulé, aucun appel réel)
    import base64, struct, zlib, tempfile
    def png(larg, haut):
        ligne = b"\x00" + b"\xff\xff\xff" * larg
        def bloc(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
        return (b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", larg, haut, 8, 2, 0, 0, 0))
                + bloc(b"IDAT", zlib.compress(ligne * haut)) + bloc(b"IEND", b""))
    photo = Path(tempfile.mkdtemp()) / "ordonnance.png"
    photo.write_bytes(png(2400, 1200))
    SYNTHESE = ("TRAITEMENT : riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg.\n\n"
                "LIGNE PAR LIGNE\n— Rilutek (riluzole) 50 mg, matin et soir : neuroprotecteur\n— ligne illisible, à faire préciser\n\n"
                "CE QUE CE TRAITEMENT ÉVOQUE\nTraitement évocateur d'une sclérose latérale amyotrophique, à faire confirmer.\n\n"
                "ANTICOAGULANT OU ANTIAGRÉGANT : aucun repéré")
    ctx3 = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pc = ctx3.new_page()
    ec, appels, reponse = [], [], {"mode": "ok"}
    pc.on("pageerror", lambda e: ec.append(str(e)))
    CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "POST, OPTIONS"}
    def service(route):
        rq = route.request
        if rq.method == "OPTIONS":
            return route.fulfill(status=204, headers=CORS)
        appels.append({"url": rq.url, "methode": rq.method, "entetes": rq.headers, "corps": json.loads(rq.post_data)})
        m = reponse["mode"]
        if m == "coupure":
            return route.abort()
        if m == "refus":
            return route.fulfill(status=401, headers=CORS, content_type="application/json",
                                 body=json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}))
        texte = "L'image n'est pas lisible." if m == "illisible" else "**" + SYNTHESE
        route.fulfill(status=200, headers=CORS, content_type="application/json",
                      body=json.dumps({"type": "message", "role": "assistant", "stop_reason": "end_turn",
                                       "content": [{"type": "thinking", "thinking": "réflexion à ne pas afficher", "signature": "x"},
                                                   {"type": "text", "text": texte}]}))
    pc.route("https://api.anthropic.com/**", service)
    pc.add_init_script("window.__copie=null;try{navigator.clipboard.writeText=t=>{window.__copie=t;return Promise.resolve();};}catch(e){}")
    pc.goto(V2)
    pc.wait_for_selector("#ngrid button", state="attached")
    pc.locator(".carte[data-e=samu]").click()
    ouvrir_photo = "(()=>{const e=document.getElementById('s9');e.open=true;for(let p=e.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;})()"
    pc.evaluate(ouvrir_photo)
    verifier("Photo : plus de point d'accès à saisir, la clé est dans les réglages",
             [pc.locator("#phurl").count(), pc.locator("#s10 #phcle").count(), pc.get_attribute("#phcle", "type")], [0, 1, "password"])
    pc.locator("#phgo").click()
    verifier("Photo sans clé : le programme le dit et propose la consigne pour l'application Claude",
             [pc.locator("#phout").inner_text()[:36], "err" in pc.get_attribute("#phout", "class"), visible(pc, "#phcons"),
              pc.get_attribute("#phouvre", "href"), len(appels)],
             ["Aucune clé d'accès à Claude dans les", True, True, "https://claude.ai/new", 0])
    pc.locator("#phcons").click()
    copie = pc.evaluate("window.__copie") or ""
    verifier("Photo sans clé : la consigne copiée demande une synthèse et la ligne des traitements",
             [copie[:28], "TRAITEMENT :" in copie, "synthèse" in copie, copie.endswith("La photo est jointe à ce message.")],
             ["Tu aides un sapeur-pompier e", True, True, True])
    # la clé se saisit dans les réglages
    pc.locator("#aHome").click()
    pc.locator(".acc-outils button[data-e=reglages]").click()
    pc.locator("#s10 summary").click()
    pc.fill("#phcle", "sk-ant-essai-123")
    pc.locator("#aHome").click()
    pc.locator(".carte[data-e=samu]").click()
    pc.evaluate(ouvrir_photo)
    pc.locator("#phgo").click()
    verifier("Photo avec clé, sans image : rien n'est envoyé", [pc.locator("#phout").inner_text(), len(appels)], ["Aucune image sélectionnée.", 0])
    pc.set_input_files("#phfile", str(photo))
    pc.wait_for_selector("#phprev img")
    pc.locator("#phgo").click()
    verifier("Photo sans la confirmation : rien n'est envoyé",
             [pc.locator("#phout").inner_text(), len(appels)], ["Confirmation de non-identification requise avant tout envoi.", 0])
    pc.check("#phrgpd")
    pc.locator("#phgo").click()
    pc.wait_for_selector("#phins")
    a = appels[-1] if appels else {"url": "", "methode": "", "entetes": {}, "corps": {"messages": [{"content": [{}, {}]}]}}
    c = a["corps"]
    img = c["messages"][0]["content"][0]
    verifier("Photo : l'appel part chez Claude avec la clé et les en-têtes attendus",
             [a["url"], a["methode"], a["entetes"].get("x-api-key"), a["entetes"].get("anthropic-version"),
              a["entetes"].get("anthropic-dangerous-direct-browser-access"), len(appels)],
             ["https://api.anthropic.com/v1/messages", "POST", "sk-ant-essai-123", "2023-06-01", "true", 1])
    verifier("Photo : modèle, consigne de synthèse et image en JPEG, sans réglage que le modèle refuse",
             [c.get("model"), c.get("max_tokens"), "synthèse" in c.get("system", ""), sorted(k for k in c if k in ("temperature", "top_p", "top_k", "thinking")),
              img.get("type"), img.get("source", {}).get("type"), img.get("source", {}).get("media_type"),
              base64.b64decode(img.get("source", {}).get("data", "")[:8])[:3] == b"\xff\xd8\xff", c["messages"][0]["content"][1].get("type")],
             ["claude-sonnet-5-5", 8000, True, [], "image", "base64", "image/jpeg", True, "text"])
    verifier("Photo : l'image est réduite à 1600 points de large avant l'envoi",
             pc.evaluate("(()=>{const i=document.querySelector('#phprev img');return [i.naturalWidth,i.naturalHeight];})()"), [1600, 800])
    verifier("Photo : la synthèse s'affiche, sans la réflexion ni les astérisques",
             [pc.locator("#phout").inner_text(), "err" in pc.get_attribute("#phout", "class")], [SYNTHESE, False])
    pc.locator("#phins").click()
    pc.locator("#phins").click()
    verifier("Photo : seule la ligne des traitements est reportée dans les réponses prêtes pour le régulateur, une seule fois",
             [pc.input_value("#ttt"), pc.evaluate("reserve().filter(x=>x.q==='Traitement').map(x=>x.r)"), pc.locator("#phact button").count()],
             ["riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg", ["riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg"], 1])
    reponse["mode"] = "illisible"
    pc.locator("#phgo").click()
    pc.wait_for_function("document.querySelector('#phout').textContent.startsWith(\"L'image\")")
    verifier("Photo illisible : la phrase s'affiche, rien à reporter", [pc.locator("#phout").inner_text(), pc.locator("#phins").count()], ["L'image n'est pas lisible.", 0])
    reponse["mode"] = "refus"
    pc.locator("#phgo").click()
    pc.wait_for_selector("#phout.err")
    verifier("Photo : clé refusée, le message le dit",
             [pc.locator("#phout").inner_text(), pc.locator("#phins").count(), pc.locator("#phgo").inner_text().lower(), pc.locator("#phgo").is_enabled()],
             ["Analyse impossible : clé d'accès refusée. La vérifier dans les réglages. La trame manuelle reste disponible.", 0, "analyser l'image", True])
    reponse["mode"] = "coupure"
    pc.evaluate("phOut('',false)")
    pc.locator("#phgo").click()
    pc.wait_for_selector("#phout.err")
    verifier("Photo : sans réseau, le message le dit", pc.locator("#phout").inner_text(),
             "Analyse impossible : service injoignable, vérifier la connexion. La trame manuelle reste disponible.")
    # lésion : une autre consigne, la description va dans l'examen
    reponse["mode"] = "ok"
    pc.locator("#phmode .chip[data-v=lesion]").click()
    pc.locator("#phgo").click()
    pc.wait_for_selector("#phins")
    verifier("Photo d'une lésion : consigne de description, sans avis sur la conduite à tenir",
             ["Décris la lésion" in appels[-1]["corps"]["system"], "aucune conduite à tenir" in appels[-1]["corps"]["system"], pc.locator("#phins").inner_text().lower()],
             [True, True, "insérer dans l'examen"])
    # consigne : conséquences pour l'intervention, médicament non lu annoncé, ligne des traitements sans renvoi
    consigne = pc.evaluate("CONSIGNES.ordo")
    verifier("Consigne d'ordonnance : conséquences pour l'intervention des sapeurs-pompiers, sans acte médical ; médicament non lu annoncé",
             ["CONSÉQUENCES POUR L'INTERVENTION" in consigne, "À SURVEILLER" in consigne, "et un médicament non lu" in consigne,
              "Aucun acte médical" in consigne, "écran de téléphone" in consigne, "avec ce niveau de précision" in consigne],
             [True, False, True, True, False, True])
    verifier("Ligne des traitements : le renvoi entre parenthèses est retiré, « et un médicament non lu » est gardé",
             pc.evaluate("""[
               "TRAITEMENT : riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg (4e ligne non incluse, voir plus bas)\\n\\nLIGNE PAR LIGNE",
               "TRAITEMENT : riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg, et un médicament non lu.\\n\\nLIGNE PAR LIGNE",
               "TRAITEMENT : morphine (LP) 30 mg, paracétamol 1 g\\nLIGNE PAR LIGNE",
               "L'image n'est pas lisible."].map(phTraitement)"""),
             ["riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg", "riluzole 50 mg, fluoxétine 20 mg, dantrolène 100 mg, et un médicament non lu",
              "morphine (LP) 30 mg, paracétamol 1 g", ""])
    # photothèque : une deuxième entrée pour la même image, sans passer par l'appareil photo
    verifier("Photo : deux boutons, appareil photo et photothèque ; les champs de fichier ne se voient plus",
             [pc.locator("#phcam").inner_text(), pc.locator("#phpick").inner_text(), pc.get_attribute("#phfile", "capture"),
              pc.get_attribute("#phlib", "capture"), pc.get_attribute("#phlib", "accept"),
              pc.evaluate("['phfile','phlib'].map(i=>getComputedStyle(document.getElementById(i)).opacity)")],
             ["Prendre une photo", "Photothèque", "environment", None, "image/*", ["0", "0"]])
    with pc.expect_file_chooser() as choix:
        pc.locator("#phpick").click()
    verifier("Photo : « Photothèque » ouvre le choix d'image sans imposer l'appareil photo",
             pc.evaluate("e=>e.id", choix.value.element), "phlib")
    with pc.expect_file_chooser() as choix:
        pc.locator("#phcam").click()
    verifier("Photo : « Prendre une photo » ouvre l'appareil photo", pc.evaluate("e=>e.id", choix.value.element), "phfile")
    photo2 = photo.parent / "phototheque.png"
    photo2.write_bytes(png(900, 1300))
    pc.locator("#phmode .chip[data-v=ordo]").click()
    avant = len(appels)
    pc.set_input_files("#phlib", str(photo2))
    pc.wait_for_function("(()=>{const i=document.querySelector('#phprev img');return i&&i.naturalWidth===900;})()")
    verifier("Photothèque : l'image choisie remplace la précédente, la synthèse et la confirmation repartent de zéro",
             [pc.evaluate("(()=>{const i=document.querySelector('#phprev img');return [i.naturalWidth,i.naturalHeight];})()"),
              pc.locator("#phout").inner_text(), pc.locator("#phins").count(), pc.is_checked("#phrgpd")],
             [[900, 1300], "", 0, False])
    pc.check("#phrgpd")
    pc.locator("#phgo").click()
    pc.wait_for_selector("#phins")
    verifier("Photothèque : l'image choisie est analysée comme une photo prise",
             [len(appels) - avant, appels[-1]["corps"]["messages"][0]["content"][0]["source"]["media_type"], pc.locator("#phout").inner_text()[:24]],
             [1, "image/jpeg", "TRAITEMENT : riluzole 50"])
    pc.set_input_files("#phlib", str(photo2))
    pc.wait_for_function("document.querySelector('#phout').textContent===''")
    verifier("Photothèque : la même image peut être choisie une deuxième fois",
             [pc.locator("#phprev img").count(), pc.is_checked("#phrgpd")], [1, False])
    mauvais = photo.parent / "abimee.png"
    mauvais.write_bytes(b"ceci n'est pas une image")
    pc.set_input_files("#phlib", str(mauvais))
    pc.wait_for_selector("#phout.err")
    verifier("Photothèque : une image illisible est signalée, rien à envoyer",
             [pc.locator("#phout").inner_text(), pc.locator("#phprev img").count(), pc.evaluate("phData")],
             ["Image illisible par le téléphone. En choisir une autre ou la reprendre en photo.", 0, None])
    # depuis les traitements du bilan : photographier ou prendre dans la photothèque
    pc.evaluate("document.getElementById('s9').open=false;document.querySelector('#phmode .chip[data-v=lesion]').click()")
    pc.evaluate("(()=>{for(let p=document.getElementById('phOrdoLib').parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;})()")
    with pc.expect_file_chooser() as choix:
        pc.locator("#phOrdoLib").click()
    verifier("Traitements : le bouton « Photothèque » ouvre la rubrique Photo en mode ordonnance et le choix d'image",
             [pc.evaluate("e=>e.id", choix.value.element), pc.evaluate("document.getElementById('s9').open"), pc.evaluate("phm()"),
              pc.locator("#phOrdo").inner_text(), pc.locator("#phOrdoLib").inner_text()],
             ["phlib", True, "ordo", "Photographier l'ordonnance", "Photothèque"])
    # la clé reste un réglage : gardée d'une intervention à l'autre, jamais dans les messages ni l'historique
    pc.evaluate("document.querySelector('#age').value='60';sauver()")
    pc.locator("#aHome").click()
    pc.evaluate("archiver();reinitialiser();afficherHist();sauver()")
    pc.reload()
    pc.wait_for_selector("#ngrid button", state="attached")
    verifier("Clé : gardée après une nouvelle intervention et un rechargement ; la photo et la synthèse sont effacées",
             [pc.input_value("#phcle"), pc.input_value("#ttt"), pc.locator("#phout").inner_text(), pc.locator("#phprev img").count(),
              "sk-ant" in pc.evaluate("localStorage.getItem('msgops.v1.hist')||''")],
             ["sk-ant-essai-123", "", "", 0, False])
    verifier("Photo : aucune erreur JavaScript", json.dumps(ec), "[]")
    pc.close()

    # ── secours routier, version du 15 décembre : règles de la déclinaison SDIS 16 du guide national
    ctxs = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    ps = ctxs.new_page()
    es = []
    ps.on("pageerror", lambda e: es.append(str(e)))
    ps.clock.install(time="2026-12-15T10:00:00")
    ps.goto(V2)
    ps.wait_for_selector("#ngrid button", state="attached")
    ps.locator("#typeSeg button[data-t=ROUTIER]").click()
    ps.locator(".carte[data-e=ambiance]").click()
    verifier("Dans le véhicule : accessible, incarcérée, éjectée ; « piégée » n'est plus proposée, la légende le dit",
             [ps.locator("#vsit .chip").all_inner_texts(), "« Piégée » ne s'emploie plus." in ps.locator("#vsitBox .mini").inner_text()],
             [["Incarcérée", "Accessible", "Éjectée", "Restée à bord", "Sortie seule"], True])
    verifier("Axes : les sens de la RN 141 et de la RN 10 tels que le SDIS 16 les nomme, et le choix de la voie",
             [ps.locator("#axeBox .pk button").all_inner_texts(), ps.locator("#voieR .chip").all_inner_texts()],
             [["RN 141, sens Saintes – Limoges", "RN 141, sens Limoges – Saintes", "RN 10, sens Bordeaux – Poitiers", "RN 10, sens Poitiers – Bordeaux"],
              ["Voie lente (droite)", "Voie rapide (gauche)"]])
    verifier("Contexte : « chaussées séparées » remplace « voie rapide », réservé à la voie de gauche",
             ps.locator("#ctxlieu .chip").all_inner_texts(),
             ["Voie publique", "En agglomération", "Hors agglomération", "Chaussées séparées", "Intersection", "Giratoire", "Parking", "Voie privée"])
    verifier("Collision : choc arrière, retournement et carambolage s'ajoutent ; la cinétique a sa rubrique, avec ses trois critères",
             [ps.evaluate("[...document.querySelectorAll('#collision option')].map(o=>o.textContent)"),
              ps.locator("#cinC .chip").all_inner_texts() == ["Faible\ncarrosserie", "Moyenne\n+ airbag déclenché", "Forte\n+ cellule de survie"]],
             [["Collision : à choisir", "Frontale", "Latérale", "Fronto-latérale", "Arrière", "Contre un obstacle fixe", "En sortie de route", "Retournement (tonneau)",
               "Carambolage (3 véhicules ou plus)", "Contre un piéton", "Contre un deux-roues", "Chute seul, sans tiers (deux-roues)", "Perte de contrôle seul, sans tiers"], True])
    verifier("Énergie : le gaz et l'hydrogène s'ajoutent à l'électrique et à l'hybride",
             ps.locator("#energ .chip").all_inner_texts(), ["Électrique", "Hybride", "Gaz (GPL, GNV)", "Hydrogène"])
    # cinétique : verrou sans blocage
    ps.fill("#commune", "Cognac")
    ps.evaluate("document.querySelector('#vehicA').value='un véhicule léger';S.renf.ROUTIER=['SMUR'];renderRenf();rendre()")
    verifier("Cinétique non choisie : la rubrique est rouge, hors de la section repliable Accident, et le message le montre entre crochets après la demande",
             [ps.evaluate("document.querySelector('#cinBox').classList.contains('manque')"), visible(ps, "#cinManque"),
              ps.evaluate("!document.querySelector('#cinBox').closest('details')&&document.querySelector('#cinBox').nextElementSibling.id"), ps.input_value("#out").split("\n")[1:3],
              ps.evaluate("[...document.querySelectorAll('#wC .w.rd')].map(e=>e.textContent)")],
             [True, True, "vsitBox", ["Je demande : SMUR", "[Cinétique à préciser : faible, moyenne ou forte]"],
              ["Cinétique à choisir : faible, moyenne ou forte. Elle fait comprendre l'urgence à l'opérateur."]])
    verifier("Cinétique non choisie, à l'écrit : le manque est à la place où elle se dit ; rien n'est bloqué, le message se copie",
             [ps.evaluate("(()=>{S.sup='ecrit';const t=buildCodis();S.sup='radio';rendre();return t})()").split("\n")[1], ps.locator("#out").is_enabled()],
             ["Secours routier pour un accident de la circulation [cinétique à préciser : faible, moyenne ou forte] mettant en cause un véhicule léger.", True])
    ps.locator("#cinC .chip", has_text="Forte").click()
    verifier("Un appui sur « Forte » : la rubrique n'est plus rouge, la cinétique suit la demande, l'alerte disparaît",
             [ps.evaluate("document.querySelector('#cinBox').classList.contains('manque')"), ps.evaluate("raw('cinetique')"), ps.input_value("#out").split("\n")[1],
              ps.locator("#wC .w.rd").count()],
             [False, "forte", "Je demande : SMUR, pour un accident à forte cinétique", 0])
    ps.locator("#cinC .chip", has_text="Forte").click()
    ps.reload()
    ps.wait_for_selector("#ngrid button", state="attached")
    ps.locator(".carte[data-e=ambiance]").click()
    verifier("Un second appui retire le choix ; après rechargement la rubrique est de nouveau rouge et visible, section Accident repliée ou non",
             [ps.evaluate("raw('cinetique')"), ps.evaluate("document.querySelector('#cinBox').classList.contains('manque')"), visible(ps, "#cinC")], ["", True, True])
    ps.locator("#cinC .chip", has_text="Moyenne").click()
    ps.reload()
    ps.wait_for_selector("#ngrid button", state="attached")
    ps.locator(".carte[data-e=ambiance]").click()
    verifier("Le choix est gardé après rechargement", [ps.evaluate("raw('cinetique')"), ps.evaluate("document.querySelector('#cinC .chip[aria-pressed=true]').dataset.cin")], ["moyenne", "moyenne"])
    # une seule victime
    ps.locator("#axeBox .pk button", has_text="RN 141, sens Limoges – Saintes").click()
    ps.locator("#voieR .chip", has_text="Voie rapide").click()
    ps.fill("#hautR", "de Jarnac")
    ps.locator("#etat .chip[data-v=UA]").click()
    ps.locator("#vsit .chip", has_text="Incarcérée").click()
    ps.evaluate("""(()=>{document.querySelector('#vehicA').value='un véhicule léger';document.querySelector('#antag').value='un poids lourd';
      document.querySelector('#collision').value='frontale';document.querySelector('#cinetique').value='forte';
      S.renf.ROUTIER=['SMUR','VSR'];renderRenf();document.querySelector('#actR .chip[data-v=pec]').click();rendre();})()""")
    radio = lambda: ps.evaluate("(()=>{S.sup='radio';S.msg='ambiance';rendre();return buildCodis()})()").split("\n")
    ecrit = lambda: ps.evaluate("(()=>{S.sup='ecrit';S.msg='ambiance';const t=buildCodis();S.sup='radio';rendre();return t})()").split("\n")
    verifier("Lieu : le sens puis la voie puis le repère",
             radio()[2], "Opération de secours sur la commune de Cognac à l'adresse : RN 141, sens Limoges – Saintes, voie rapide, à la hauteur de Jarnac")
    verifier("Une victime dont on ne sait encore rien : la catégorie et la situation, sans phrase à part",
             radio()[3:5], ["Nous sommes confrontés à un accident de la circulation mettant en cause un véhicule léger dans une collision frontale contre un poids lourd",
                            "Bilan humain provisoire : 1 victime UA, incarcérée"])
    ps.fill("#age", "40")
    verifier("Une victime dont on connaît l'âge", radio()[4], "Bilan humain provisoire : 1 victime de 40 ans, UA, incarcérée")
    ps.locator("#sxSeg button[data-s=Homme]").click()
    ps.locator("#aggrav .chip", has_text="Inconsciente").click()
    ps.fill("#aggravlib", "une plaie du cuir chevelu")
    verifier("Une victime : sexe, âge, état, situation et gravité, accordés ; la plaie bénigne n'est pas citée",
             [radio()[4], ecrit()[2]],
             ["Bilan humain provisoire : 1 victime, un homme de 40 ans, UA, incarcéré, inconscient",
              "Bilan humain provisoire : une victime de sexe masculin, âgée de 40 ans, UA, incarcérée, inconsciente."])
    # plusieurs victimes : une ligne chacune
    ps.locator("#addxv").click()
    ps.locator("#addxv").click()
    ps.locator("#addxv").click()
    verifier("Fiche d'une autre victime : la liste « Dans le véhicule » et le constat grave remplacent la case « Incarcérée »",
             [ps.evaluate("[...document.querySelectorAll('#xv .rc:first-child select[data-xk=sit] option')].map(o=>o.textContent)"),
              ps.locator("#xv input[type=checkbox]").count(), ps.locator("#xv input[data-xk=pb]").count()],
             [["Dans le véhicule", "Incarcérée", "Accessible", "Éjectée", "Restée à bord", "Sortie seule"], 0, 3])
    ps.evaluate("""(()=>{const f=(i,k,v)=>{const e=document.querySelector('#xv [data-xi="'+i+'"][data-xk="'+k+'"]');e.value=v;e.dispatchEvent(new Event(e.tagName==='SELECT'?'change':'input',{bubbles:true}));};
      f(0,'sexe','féminin');f(0,'age','35');f(0,'etat','UR');f(0,'sit','accessible');
      f(1,'sexe','masculin');f(1,'age','8');f(1,'etat','IMP');f(1,'sit','sortie seule');
      f(2,'sexe','');f(2,'etat','UA');f(2,'sit','éjectée');f(2,'pb','inconsciente');rendre();})()""")
    verifier("Plusieurs victimes, à la radio : le total, sa répartition, puis une ligne par victime, la plus grave d'abord, avec sexe, âge, état et situation",
             "\n".join(radio()[4:9]),
             "Bilan humain provisoire : 4 victimes, soit 2 UA, 1 UR et 1 impliquée\n"
             "Première victime : homme de 40 ans, UA, incarcéré, inconscient\n"
             "Deuxième victime : UA, éjectée, inconsciente\n"
             "Troisième victime : femme de 35 ans, UR, accessible\n"
             "Quatrième victime : garçon de 8 ans, impliqué, sorti seul")
    verifier("Plusieurs victimes, à l'écrit : les mêmes lignes ; la situation n'est plus une phrase à part",
             ["\n".join(ecrit()[2:7]), ecrit()[1]],
             ["Bilan humain provisoire : 4 victimes, soit 2 UA, 1 UR et 1 impliquée.\nPremière victime : homme de 40 ans, UA, incarcéré, inconscient.\n"
              "Deuxième victime : UA, éjectée, inconsciente.\nTroisième victime : femme de 35 ans, UR, accessible.\nQuatrième victime : garçon de 8 ans, impliqué, sorti seul.",
              "Secours routier pour un accident de la circulation à forte cinétique mettant en cause un véhicule léger dans une collision frontale contre un poids lourd."])
    verifier("L'écran tient dans la largeur du téléphone avec quatre victimes", ps.evaluate("document.documentElement.scrollWidth"), 390)
    ps.evaluate("S.rX.forEach(b=>{b.sexe='';b.age='';b.sit='';b.pb='';});document.querySelector('#sxSeg button[data-s=Homme]').click();document.querySelector('#age').value='';"
                "document.querySelector('#aggravlib').value='';[...document.querySelectorAll('#vsit .chip,#aggrav .chip')].filter(c=>c.getAttribute('aria-pressed')==='true').forEach(c=>c.click());rendre()")
    verifier("Rien de connu sur les victimes : le bilan chiffré seul, sans lignes vides",
             [x for x in radio() if "ictime" in x], ["Bilan humain provisoire : 4 victimes, soit 2 UA, 1 UR et 1 impliquée", "Nous sommes en cours de prise en charge des victimes"])
    ps.evaluate("S.rX=[{sexe:'féminin',age:'60',etat:'UR',inc:true,vecteur:'',ch:''}];renderXV();rendre()")
    verifier("Fiche enregistrée avant le 15 décembre avec la case « Incarcérée » : la victime reste incarcérée",
             [ps.evaluate("document.querySelector('#xv select[data-xk=sit]').value"), radio()[6]], ["incarcérée", "Deuxième victime : femme de 60 ans, UR, incarcérée"])
    # collisions et énergie dans la phrase
    ps.evaluate("document.querySelector('#vehicA').value='quatre véhicules légers';document.querySelector('#collision').value='carambolage';document.querySelector('#antag').value='';"
                "[...document.querySelectorAll('#energ .chip')][3].click();rendre()")
    verifier("Carambolage et énergie : dits dans la phrase de l'accident",
             radio()[3], "Nous sommes confrontés à un accident de la circulation mettant en cause quatre véhicules légers à hydrogène dans un carambolage")
    ps.evaluate("document.querySelector('#vehicA').value='un véhicule léger';document.querySelector('#collision').value='arrière';document.querySelector('#antag').value='un poids lourd';"
                "[...document.querySelectorAll('#energ .chip')][0].click();[...document.querySelectorAll('#ctxlieu .chip')][3].click();rendre()")
    verifier("Choc arrière sur chaussées séparées, véhicule électrique",
             radio()[3], "Nous sommes confrontés à un accident de la circulation sur une route à chaussées séparées mettant en cause un véhicule léger électrique dans une collision arrière contre un poids lourd")
    rap_s = "[...document.querySelectorAll('#wC .w.note')].map(e=>e.textContent.replace(/\\s*Fiche$/,''))"
    verifier("Rappels bleus de l'ambiance : le balisage sur chaussées séparées, la fiche d'aide à la décision pour l'énergie",
             ps.evaluate(rap_s),
             ["Chaussées séparées : biseau, 4 cônes au minimum. RN 10 et RN 141 : voie lente à droite, voie rapide à gauche.",
              "Véhicule électrique : lisez la FAD (Rescue Code sur le TIE). Désincarcération : marquez l'énergie sur le véhicule."])
    ps.locator("#wC .w.note [data-fiche=srbalisage]").click()
    ps.wait_for_function("(()=>{const f=document.querySelector('.fi[data-f=srbalisage]');return f&&f.open})()")
    verifier("Le rappel ouvre la fiche « protection et balisage », rangée par situation",
             ps.evaluate("[...document.querySelectorAll('.fi[data-f=srbalisage] h4')].map(e=>e.textContent)"),
             ["En arrivant", "Baliser", "Sur la chaussée", "Placer les engins, dans le sens de la circulation", "Dans vos messages, sur la RN 10 et la RN 141", "Avant de repartir"])
    verifier("Fiche « véhicule et sortie de la victime » : l'ordre du secours routier, puis chaque geste",
             [ps.evaluate("[...document.querySelectorAll('.fi[data-f=srvehicule] h4')].map(e=>e.textContent)"),
              ps.evaluate("[...document.querySelectorAll('.fi[data-f=srvehicule] h4+ol')][0].children.length")],
             [["Dans l'ordre", "Sécuriser le véhicule : les 5 « i »", "Caler avant d'entrer", "Airbags", "Couper l'électricité", "Marquer le véhicule", "Pare-brise", "Sortir la victime"], 5])
    verifier("Fiche « feu de véhicule » : le logigramme en sept étapes, le message imposé, le point à clarifier en orange",
             [ps.evaluate("[...document.querySelectorAll('.fi[data-f=srfeu] h4')].map(e=>e.textContent)"),
              ps.evaluate("[...document.querySelectorAll('.fi[data-f=srfeu] h4+ol')][1].children.length"),
              "« Énergie du véhicule identifiée. Dépanneur et FSI informés du risque de ré-ignition. »" in ps.locator(".fi[data-f=srfeu]").text_content(),
              ps.locator(".fi[data-f=srfeu] .fv").text_content()[:44]],
             [["Tout feu de véhicule", "Quand l'attaque ne se justifie pas", "Véhicule électrique : le logigramme SDIS 16", "Pendant l'extinction d'un véhicule électrique",
               "Interdit sur le pack batterie", "Après l'extinction", "Véhicule au gaz", "En tunnel"], 7, True, "À vérifier. Le logigramme prévoit aussi une "])
    ps.fill("#bibQ", "biseau")
    verifier("Recherche « biseau » : la fiche du balisage", ps.locator(".fi summary b").all_inner_texts(), ["Accident de la route : protection et balisage"])
    ps.fill("#bibQ", "")
    synth = dos / "Secours routier — règles SDIS 16 et compléments nationaux.pdf"
    synth.write_bytes(pdf_essai(2))
    ps.set_input_files("#bibFile", str(synth))
    ps.wait_for_function("bibStock&&bibStock['sr-2026']")
    verifier("La synthèse ajoutée une fois sert aux trois fiches et ne compte que pour une note",
             [ps.locator(".fi .fdoc button", has_text="Lire la note complète").count(), ps.locator("#bibEtat .mini").inner_text()],
             [3, "1 note complète sur 12 sur ce téléphone."])
    ps.locator("#aHome").click()
    # compte rendu
    ps.evaluate("S.rX=[{sexe:'féminin',age:'35',etat:'UR',sit:'éjectée',pb:'',vecteur:'VSAV 2',ch:'CH Cognac'}];renderXV();"
                "document.querySelector('#vsit .chip').click();document.querySelector('#age').value='40';rendre()")
    ps.locator(".carte[data-e=cr]").click()
    ps.evaluate("[...document.querySelectorAll('#rFin .chip')].filter((c,i)=>i===0||i===3).forEach(c=>c.click());"
                "[...document.querySelectorAll('#finInter .chip')][0].click();rendre()")
    crr = ps.evaluate("(()=>{S.sup='radio';S.msg='cr';rendre();return buildCodis()})()").split("\n")
    cre = ps.evaluate("(()=>{S.sup='ecrit';S.msg='cr';const t=buildCodis();S.sup='radio';rendre();return t})()")
    verifier("Compte rendu radio : les situations comptées, plus de « , : » devant le devenir manquant",
             [crr[2].split(". ")[-1], crr[3]],
             ["1 victime incarcérée et 1 victime éjectée", "La première victime, âgée de 40 ans, UA : devenir à préciser"])
    verifier("Compte rendu : l'état du site et le message imposé après un feu sont dits à la radio comme à l'écrit",
             [[x for x in crr if x.startswith(("Site", "Énergie"))],
              "Site laissé à la responsabilité des forces de l'ordre. Énergie du véhicule identifiée. Dépanneur et FSI informés du risque de ré-ignition." in cre],
             [["Site laissé à la responsabilité des forces de l'ordre", "Énergie du véhicule identifiée. Dépanneur et FSI informés du risque de ré-ignition"], True])
    verifier("Message de ré-ignition coché : le rappel bleu disparaît", ps.evaluate(rap_s), [])
    ps.evaluate("[...document.querySelectorAll('#rFin .chip')][3].click();rendre()")
    verifier("Véhicule électrique, message non coché : rappel bleu au compte rendu, sans rien bloquer",
             ps.evaluate(rap_s), ["Véhicule électrique : après un feu, informez le dépanneur et les FSI du risque de ré-ignition, puis cochez-le dans « État du site au départ »."])
    ps.locator("#aHome").click()
    # dictée
    ps.evaluate("reinitialiser();rendre()")
    rs = ps.evaluate(dictee_v, {"cases": {"accident_route": True, "nature": "Accident de la route", "commune": "Cognac", "vehicule": "un véhicule léger", "categorie": "UR",
                                          "dans_vehicule": "piégée", "voie": "voie lente", "collision": "carambolage", "energie": "au gaz",
                                          "autres_victimes": [{"categorie": "UA", "sexe": "homme", "age": 30, "dans_vehicule": "éjecté", "constat": "inconscient"},
                                                              {"categorie": "UR", "sexe": "femme", "age": 50, "incarceree": True}]}})
    verifier("Dictée : la UA éjectée dictée en second passe en première ; « piégée » reste à choisir ; la voie, le carambolage et l'énergie sont rangés",
             [[x for x in rs["l"] if x.startswith(("Dans", "Voie", "Collision", "Énergie", "Autres"))], rs["non"],
              ps.evaluate("[one('vsit'),one('voieR'),raw('collision'),one('energ'),S.rX.map(b=>[b.etat,b.sit,b.pb,b.inc].join('/')).join(' ')]")],
             [["Autres victimes = deuxième victime : UR, dans le véhicule : à choisir ; troisième victime : femme, 50 ans, UR, incarcérée",
               "Collision = carambolage", "Dans le véhicule = Éjectée", "Voie de circulation = Voie lente (droite)", "Énergie du véhicule = Gaz (GPL, GNV)"], [],
              ["éjectée", "voie lente", "carambolage", "au gaz", "UR/?//false UR/incarcérée//true"]])
    verifier("Consigne de dictée : les trois catégories de victimes, la voie et le carambolage sont demandés",
             [x in ps.evaluate("dicConsigne(dicCases())") for x in ('"voie"', "« Coincé », « bloqué » ou « piégé » ne disent pas", "« carambolage »", "numéro de place",
                                                                 "la plus grave, quel que soit l'ordre dans lequel elles sont dictées")], [True] * 5)
    verifier("Lexique : les nouveaux termes du secours routier",
             ps.evaluate("LEX_CODIS[1][1].map(x=>x[0])"),
             ["Cinétique", "Transmission des victimes", "IMP — impliqué", "Victime accessible", "Victime incarcérée", "Victime éjectée", "Carambolage",
              "Voie lente, voie rapide", "Sortie de la victime", "Je fais", "Énergie du véhicule"])
    verifier("Secours routier : aucune erreur JavaScript", json.dumps(es), "[]")
    ps.close()

    # ── plusieurs victimes, essai du 15 décembre : une adolescente impliquée dictée en premier, puis un homme UR « coincé »
    ctxm = nav.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    pm = ctxm.new_page()
    em = []
    pm.on("pageerror", lambda e: em.append(str(e)))
    pm.clock.install(time="2026-12-15T10:00:00")
    pm.goto(V2)
    pm.wait_for_selector("#ngrid button", state="attached")
    dictee_m = """(j=>{dicProp=dicLire(JSON.stringify(j),dicCases());dicAfficher();
      const l=[...document.querySelectorAll('#dicCtl .dci')].map(x=>x.querySelector('b').textContent+' = '+x.querySelector('span').childNodes[1].textContent);
      const r={l,non:dicProp.non.slice(),doutes:dicProp.doutes.slice()};dicReporter();return r;})"""
    essai_m = {"accident_route": True, "nature": "Accident de la route", "commune": "Cognac", "vehicule": "un véhicule léger", "cinetique": "moyenne",
               "sexe": "Femme", "age": 14, "categorie": "IMP", "dans_vehicule": "sortie seule",
               "autres_victimes": [{"categorie": "UR", "sexe": "homme", "age": 45, "constat": "une fracture de la cuisse", "dans_vehicule": "coincé"}],
               "demande_codis": ["VSR"]}
    rm = pm.evaluate(dictee_m, {"cases": essai_m})
    verifier("Dictée, la moins grave dictée en premier : l'homme UR tient les cases principales, l'adolescente impliquée devient la deuxième victime",
             [[x for x in rm["l"] if x.startswith(("Sexe", "Âge", "Catégorie", "Constat", "Dans", "Autres"))], rm["non"],
              pm.evaluate("[raw('sexe'),raw('age'),one('etat'),raw('aggravlib'),one('vsit'),!!S.sitDoute,S.rX.map(b=>[b.sexe,b.age,b.etat,b.sit].join('/')).join(' ')]")],
             [["Sexe = Homme", "Âge = 45 ans", "Catégorie de la victime = UR · urgence relative",
               "Autres victimes = deuxième victime : femme, 14 ans, impliquée, sortie seule", "Constat = une fracture de la cuisse", "Dans le véhicule = À choisir : incarcérée ou accessible ?"], [],
              ["Homme", "45", "UR", "une fracture de la cuisse", "", True, "féminin/14/IMP/sortie seule"]])
    verifier("Tableau de contrôle : le changement d'ordre et le mot « coincé » sont signalés",
             [any(d.startswith("La victime la plus grave a été placée en première") for d in rm["doutes"]),
              any(d.startswith("« Coincé » ne dit pas si la victime est incarcérée ou accessible") for d in rm["doutes"])], [True, True])
    pm.locator(".carte[data-e=ambiance]").click()
    lignes_m = lambda: [x for x in pm.input_value("#out").split("\n") if "ictime" in x and not x.startswith("Nous")]
    verifier("Message d'ambiance : la plus grave en premier, chaque victime avec son sexe, son âge, son état et sa situation ; « coincé » reste à trancher, entre crochets",
             lignes_m(),
             ["Bilan humain provisoire : 2 victimes, soit 1 UR et 1 impliquée", "Première victime : homme de 45 ans, UR, [incarcéré ou accessible ?]",
              "Deuxième victime : fille de 14 ans, impliquée, sortie seule"])
    verifier("« Dans le véhicule » est encadré en rouge, une alerte rouge le rappelle, rien n'est bloqué",
             [pm.evaluate("document.querySelector('#vsitBox').classList.contains('manque')"), visible(pm, "#vsitManque"),
              pm.evaluate("[...document.querySelectorAll('#wC .w.rd')].map(e=>e.textContent)"), pm.locator("#out").is_enabled()],
             [True, True, ["Dans le véhicule : à choisir, incarcérée ou accessible ? « Coincé » ne le dit pas."], True])
    pm.locator("#vsit .chip", has_text="Incarcérée").click()
    verifier("Un appui sur « Incarcérée » : le rouge disparaît, l'équipage du VSR sait ce qu'il aura à traiter",
             [lignes_m()[1], pm.evaluate("document.querySelector('#vsitBox').classList.contains('manque')"), pm.locator("#wC .w.rd").count(), pm.input_value("#out").split("\n")[1]],
             ["Première victime : homme de 45 ans, UR, incarcéré", False, 0, "Je demande : VSR, pour un accident à moyenne cinétique"])
    verifier("Sous les victimes, l'ordre du message est annoncé",
             pm.locator("#xvHint").inner_text(),
             "Dans le message, la plus grave d'abord : 1. homme de 45 ans, UR · 2. fille de 14 ans, impliquée. Jamais le numéro de place dans le véhicule.")
    # la réponse est déjà dans le bon ordre : rien n'est échangé
    pm.locator("#aHome").click()
    pm.evaluate("reinitialiser();rendre()")
    bon = dict(essai_m, sexe="Homme", age=45, categorie="UR", dans_vehicule="incarcérée", constat="une fracture de la cuisse",
               autres_victimes=[{"categorie": "IMP", "sexe": "femme", "age": 14, "dans_vehicule": "sortie seule"}])
    rb = pm.evaluate(dictee_m, {"cases": bon})
    verifier("Réponse déjà rangée la plus grave en premier : aucun échange, aucun signalement",
             [pm.evaluate("[raw('sexe'),one('etat'),one('vsit'),!!S.sitDoute,S.rX.map(b=>[b.sexe,b.etat,b.sit].join('/')).join(' ')]"),
              [d for d in rb["doutes"] if "plus grave" in d or "Coincé" in d]],
             [["Homme", "UR", "incarcérée", False, "féminin/IMP/sortie seule"], []])
    # gravité égale : la première dictée reste la première ; une autre victime « coincée » a sa liste en rouge
    pm.evaluate("reinitialiser();rendre()")
    egal = dict(essai_m, categorie="UR", autres_victimes=[{"categorie": "UR", "sexe": "homme", "age": 45, "dans_vehicule": "bloqué"}, {"categorie": "UA", "sexe": "femme", "age": 70}])
    re_ = pm.evaluate(dictee_m, {"cases": egal})
    verifier("Trois victimes, la UA dictée en dernier : elle tient les cases principales ; les deux UR gardent leur ordre",
             pm.evaluate("[raw('sexe'),raw('age'),one('etat'),S.rX.map(b=>[b.sexe,b.age,b.etat,b.sit].join('/')).join(' ')]"),
             ["Femme", "70", "UA", "masculin/45/UR/? féminin/14/UR/sortie seule"])
    pm.locator(".carte[data-e=ambiance]").click()
    verifier("Autre victime « bloquée » : sa liste est rouge avec « À choisir », le message le montre, l'alerte aussi",
             [pm.evaluate("(()=>{const e=document.querySelector('#xv select[data-xk=sit]');return [e.classList.contains('manque'),e.selectedOptions[0].textContent]})()"),
              lignes_m()[1:], pm.locator("#wC .w.rd").count()],
             [[True, "À choisir : coincée ?"], ["Première victime : femme de 70 ans, UA", "Deuxième victime : homme de 45 ans, UR, [incarcéré ou accessible ?]",
                                                "Troisième victime : fille de 14 ans, UR, sortie seule"], 1])
    pm.evaluate("""(()=>{const e=document.querySelector('#xv select[data-xk=sit]');e.value='accessible';e.dispatchEvent(new Event('change',{bubbles:true}));rendre();})()""")
    verifier("Le choix fait dans la liste : plus de rouge, la ligne est complète",
             [pm.evaluate("document.querySelector('#xv select[data-xk=sit]').classList.contains('manque')"), lignes_m()[2], pm.locator("#wC .w.rd").count()],
             [False, "Deuxième victime : homme de 45 ans, UR, accessible", 0])
    # saisie à la main : la victime principale est la moins grave, le message la classe quand même après
    pm.locator("#aHome").click()
    pm.evaluate("reinitialiser();applyType('ROUTIER',true);rendre()")
    pm.locator(".carte[data-e=ambiance]").click()
    pm.evaluate("""(()=>{document.querySelector('#commune').value='Cognac';document.querySelector('#age').value='14';document.querySelector('#sxSeg button[data-s=Femme]').click();
      document.querySelector('#etat .chip[data-v=IMP]').click();document.querySelector('#cinetique').value='forte';
      S.rX=[{sexe:'masculin',age:'70',etat:'DCD',sit:'',pb:'',vecteur:'',ch:''},{sexe:'masculin',age:'45',etat:'UA',sit:'incarcérée',pb:'inconscient',vecteur:'SMUR',ch:'CH Angoulême'}];
      renderXV();rendre();})()""")
    verifier("Saisie à la main : dans le message, les vivantes d'abord, de la plus grave à la moins grave, puis la victime décédée, quel que soit l'ordre de saisie",
             lignes_m(),
             ["Bilan humain provisoire : 3 victimes, soit 1 décédée, 1 UA et 1 impliquée", "Première victime : homme de 45 ans, UA, incarcéré, inconscient",
              "Deuxième victime : fille de 14 ans, impliquée", "Troisième victime : homme de 70 ans, décédé"])
    crm = pm.evaluate("(()=>{S.msg='cr';const t=buildCodis();S.msg='ambiance';rendre();return t})()").split("\n")
    verifier("Compte rendu : les mêmes numéros de victime que dans l'ambiance",
             [x.split(",")[0] + " …" + x.split(",")[-1] for x in crm if x.startswith("La ")],
             ["La première victime … est transportée par SMUR sur CH Angoulême", "La deuxième victime … impliquée : devenir à préciser", "La troisième victime … décédée : devenir à préciser"])
    verifier("Mode d'essai : l'ordre de saisie est conservé, les scénarios de référence ne changent pas",
             pm.evaluate("(()=>{essai=true;const t=devenirR().map(x=>x.split(',')[0]+x.split(',').slice(-2,-1));essai=false;return victimesR().map(v=>v.etat).join(' ')+' | '+parGravite(victimesR()).map(v=>v.etat).join(' ')})()"),
             "IMP DCD UA | UA IMP DCD")

    # ── secours à personne : l'ordre de gravité s'applique aussi, même quand la victime principale saisie n'est pas la plus grave
    pm.locator("#aHome").click()
    pm.evaluate("reinitialiser();applyType('SAP',true);rendre()")
    pm.locator(".carte[data-e=ambiance]").click()
    pm.evaluate("""(()=>{document.querySelector('#ngrid button[data-i="9"]').click();
      document.querySelector('#commune').value='Cognac';document.querySelector('#adresse').value='12 rue des Vignes';
      document.querySelector('#age').value='9';document.querySelector('#sxSeg button[data-s=Femme]').click();
      document.querySelector('#etat .chip[data-v=UR]').click();document.querySelector('#aggravlib').value='une déformation du poignet gauche';
      S.sapX=[{nb:1,qualif:'',gravite:'IMP',sexe:'féminin',age:'40',pb:'',vecteur:'',ch:'',devenir:'reste sur place'},
              {nb:1,qualif:'',gravite:'UA',sexe:'masculin',age:'73',pb:'une douleur à la poitrine',vecteur:'SMUR',ch:'CH Angoulême'},
              {nb:2,qualif:'',gravite:'UR',sexe:'',age:'',pb:'',vecteur:'VSAV 2',ch:'CH Cognac'}];
      document.querySelector('#vect').value='VSAV 1';document.querySelector('#dest').value='CH Cognac';renderXV();rendre();})()""")
    msg_s = lambda sup, m: pm.evaluate("(([a,b])=>{const s0=S.sup,m0=S.msg;S.sup=a;S.msg=b;const t=buildCodis();S.sup=s0;S.msg=m0;rendre();return t})", [sup, m]).split("\n")
    verifier("Secours à personne, ambiance : les lignes suivent la gravité, la victime principale saisie en premier passe deuxième ; un groupe garde ses rangs",
             msg_s("radio", "ambiance")[4:9],
             ["Bilan humain provisoire : 5 victimes, soit 1 UA, 3 UR et 1 impliquée", "Première victime : homme de 73 ans, UA, une douleur à la poitrine",
              "Deuxième victime : fille de 9 ans, UR", "2 autres victimes : UR", "Cinquième victime : femme de 40 ans, impliquée"])
    crs = msg_s("radio", "cr")
    verifier("Secours à personne, compte rendu radio : chaque victime décrite à son rang, puis son devenir dans le même ordre ; « victime mineure » reste devant la victime concernée",
             [crs[2], crs[4:9]],
             ["Nous sommes confrontés à un traumatisme. La première victime est un homme UA de 73 ans, présentant une douleur à la poitrine. "
              "La deuxième victime est une fille UR de 9 ans, présentant une déformation du poignet gauche. La cinquième victime est une femme impliquée de 40 ans",
              ["La première victime, de sexe masculin, UA, est transportée par SMUR sur CH Angoulême", "Victime mineure",
               "La deuxième victime, de sexe féminin, UR, est transportée par VSAV 1 sur CH Cognac", "2 victimes UR sont transportées par VSAV 2 sur CH Cognac",
               "La cinquième victime, de sexe féminin, impliquée, reste sur place"]])
    cres = msg_s("ecrit", "cr")
    verifier("Secours à personne, compte rendu écrit : le rang de la victime principale est dit quand elle n'est pas la plus grave ; mêmes numéros qu'à la radio",
             [cres[1], cres[3]],
             ["À notre arrivée, nous sommes confrontés à une victime blessée de sexe féminin, UR, âgée de 9 ans, présentant un traumatisme, avec une déformation du poignet gauche (deuxième victime). "
              "La première victime est de sexe masculin, UA, âgée de 73 ans, présentant une douleur à la poitrine. La cinquième victime est de sexe féminin, impliquée, âgée de 40 ans.",
              "La première victime, de sexe masculin, UA, est transportée par SMUR sur CH Angoulême. Victime mineure. La deuxième victime, de sexe féminin, UR, est transportée par VSAV 1 sur CH Cognac. "
              "2 victimes UR sont transportées par VSAV 2 sur CH Cognac. La cinquième victime, de sexe féminin, impliquée, reste sur place."])
    pm.evaluate("document.querySelector('#etat .chip[data-v=UA]').click();rendre()")
    verifier("La victime principale est la plus grave : rien ne change dans la rédaction habituelle, pas de mention de rang",
             [msg_s("ecrit", "cr")[1].split(". ")[0], msg_s("radio", "ambiance")[5:7], pm.locator("#xvHint").inner_text()],
             ["À notre arrivée, nous sommes confrontés à une victime blessée de sexe féminin, UA, âgée de 9 ans, présentant un traumatisme, avec une déformation du poignet gauche",
              ["Première victime : fille de 9 ans, UA, une déformation du poignet gauche", "Deuxième victime : homme de 73 ans, UA, une douleur à la poitrine"],
              "Nombre et catégorie. Comptées dans le bilan humain : impliqué, UR, UA, décédé. Dans le message, la plus grave d'abord."])
    verifier("Consigne de dictée : une case de classement ne se déduit pas, elle reste vide si le terme attendu n'est pas dit",
             [x in pm.evaluate("dicConsigne(dicCases())") for x in ("ne les déduis jamais d'une description", "Si le terme attendu n'est pas dit, omets la case", "seulement si le terme lui-même est dit")],
             [True, True, True])
    verifier("Plusieurs victimes du 15 décembre : aucune erreur JavaScript", json.dumps(em), "[]")
    pm.close()
    nav.close()

print()
print("%d vérification(s) en échec" % len(echecs) if echecs else "Toutes les vérifications passent")
sys.exit(1 if echecs else 0)
