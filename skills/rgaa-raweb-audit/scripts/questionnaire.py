#!/usr/bin/env python3
"""questionnaire.py — questions to send to the organisation for the RAWeb criteria no page analysis can decide.

  python3 questionnaire.py --lang fr > questionnaire.md       # topics 14 to 17 of RAWeb 1.1 (23 criteria)
  python3 questionnaire.py --lang en --topics 14,16

RAWeb topics 14 (documentation and accessibility features), 15 (editing tools), 16 (support services) and 17
(real-time communication) are about the organisation and its tools, not about the markup of a page. In audits
they stay "not tested" unless someone asks. This prints a questionnaire: one screening question per topic (a "no"
makes the topic's criteria not applicable), then for each criterion its official wording, a plain question, the
evidence to attach and how the answer maps to a status.

An answer is a declaration, not a test: the auditor checks the evidence (opens the documentation, calls the support
service, tries the editor) before recording C, and records what was checked. Criteria titles come from the bundled
RAWeb data; the questions are this skill's wording, not the standard's.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "references", "data")

T = {
    "fr": {
        "title": "Questionnaire à l'organisme — critères RAWeb 1.1 des thématiques 14 à 17",
        "intro": "Ces critères portent sur la documentation, les outils d'édition, les services d'assistance et la communication en temps réel. L'analyse des pages ne permet pas de les évaluer : merci de répondre aux questions ci-dessous et de joindre les éléments demandés. Une réponse est une déclaration ; l'auditeur vérifie les éléments fournis avant de retenir « conforme ».",
        "screen": "Question préalable", "no_na": "Si la réponse est non : critères {ids} non applicables (NA).",
        "official": "Critère", "ask": "Question", "evidence": "Éléments à joindre", "status": "Statut",
        "map": "oui, vérifié par l'auditeur → C ; non → NC ; sans objet → NA ; pas de réponse → NT",
        "answer": "Réponse", "topic": "Thématique", "site": "Site", "date": "Date", "by": "Répondu par",
        "notice": "Document produit avec une aide automatisée ; il ne remplace pas l'évaluation de ces critères par un auditeur.",
    },
    "en": {
        "title": "Questionnaire for the organisation — RAWeb 1.1 criteria of topics 14 to 17",
        "intro": "These criteria concern documentation, editing tools, support services and real-time communication. Page analysis cannot assess them: please answer the questions below and attach the items requested. An answer is a declaration; the auditor checks the items provided before recording \"compliant\".",
        "screen": "Screening question", "no_na": "If the answer is no: criteria {ids} are not applicable (NA).",
        "official": "Criterion", "ask": "Question", "evidence": "Items to attach", "status": "Status",
        "map": "yes, verified by the auditor → C; no → NC; not relevant → NA; no answer → NT",
        "answer": "Answer", "topic": "Topic", "site": "Site", "date": "Date", "by": "Answered by",
        "notice": "Document produced with an automated aid; it does not replace the assessment of these criteria by an auditor.",
    },
}

SCREEN = {
    14: {"fr": "Le site propose-t-il une documentation destinée aux utilisateurs (pages d'aide, guide d'utilisation, FAQ, page ou déclaration d'accessibilité décrivant des fonctionnalités) ?",
         "en": "Does the site offer documentation for its users (help pages, user guide, FAQ, an accessibility page or statement that describes features)?"},
    15: {"fr": "Le site, dans le périmètre audité, permet-il à des utilisateurs de créer ou de modifier des contenus (éditeur de texte enrichi, commentaires mis en forme, générateur de documents ou de formulaires, interface de contribution) ?",
         "en": "Within the audited scope, does the site let users create or edit content (rich-text editor, formatted comments, document or form generator, contribution interface)?"},
    16: {"fr": "L'organisme propose-t-il un service d'assistance pour ce site (guichet, centre d'appels, adresse de support, messagerie instantanée, formulaire d'aide) ?",
         "en": "Does the organisation offer a support service for this site (help desk, call centre, support address, live chat, help form)?"},
    17: {"fr": "Le site intègre-t-il une communication en temps réel entre personnes : appel audio ou vidéo bidirectionnel, ou messagerie écrite en temps réel ?",
         "en": "Does the site include real-time communication between people: two-way audio or video calls, or real-time text?"},
}

# criterion id → (question fr, evidence fr, question en, evidence en)
Q = {
    "14.1": ("La documentation décrit-elle les fonctionnalités d'accessibilité du site, comment les utiliser, les contenus non conformes et les composants incompatibles avec les technologies d'assistance ?",
             "Adresse de la documentation ; passages correspondant à chacun des quatre points.",
             "Does the documentation describe the site's accessibility features, how to use them, the non-compliant content and the components that are incompatible with assistive technologies?",
             "Address of the documentation; the passages that cover each of the four points."),
    "14.2": ("Chaque fonctionnalité d'accessibilité décrite (par exemple contrastes renforcés, taille du texte, version simplifiée) peut-elle être activée par les personnes qui en ont besoin, sans dépendre de la capacité qu'elle compense ?",
             "Liste des fonctionnalités et de la manière de les activer (clavier, lecteur d'écran, sans vision des couleurs).",
             "Can each accessibility feature described (for example high contrast, text size, simplified version) be switched on by the people who need it, without relying on the ability it compensates for?",
             "List of the features and how each is switched on (keyboard, screen reader, without colour vision)."),
    "14.3": ("La documentation elle-même est-elle accessible, dans chaque format où elle est proposée (pages web, PDF, autre) ?",
             "Formats proposés ; pour un PDF ou un autre document, le fichier ou son adresse.",
             "Is the documentation itself accessible, in every format it is offered in (web pages, PDF, other)?",
             "Formats offered; for a PDF or another document, the file or its address."),
    "15.1": ("L'outil d'édition permet-il de saisir les informations d'accessibilité nécessaires : alternative des images, niveaux de titres, listes, en-têtes de tableaux, langue d'un passage, intitulés de liens ?",
             "Nom et version de l'outil ; captures de l'interface d'édition montrant ces champs ; formats produits (web, PDF, autre, application mobile).",
             "Does the editing tool let authors enter the accessibility information needed: image alternatives, heading levels, lists, table headers, language of a passage, link names?",
             "Name and version of the tool; screenshots of the editing interface showing these fields; formats produced (web, PDF, other, mobile app)."),
    "15.2": ("L'outil d'édition aide-t-il les auteurs à produire des contenus accessibles (rappel de l'alternative à l'ajout d'une image, styles de titres proposés, vérificateur intégré, aide en ligne) ?",
             "Description ou captures de ces aides.",
             "Does the editing tool help authors produce accessible content (prompt for an alternative when an image is added, heading styles offered, built-in checker, online help)?",
             "Description or screenshots of these aids."),
    "15.3": ("Lorsque l'outil transforme un contenu (export PDF, conversion de format, copier-coller, redimensionnement d'images), les informations d'accessibilité sont-elles conservées dans le résultat ?",
             "Liste des transformations proposées ; un exemple de résultat pour chacune.",
             "When the tool transforms content (PDF export, format conversion, copy and paste, image resizing), is the accessibility information kept in the result?",
             "List of the transformations offered; one sample result for each."),
    "15.4": ("Si l'outil comporte un test d'accessibilité automatique ou semi-automatique, propose-t-il une correction pour chaque erreur relevée ? (Sans objet s'il n'a pas de tel test.)",
             "Capture d'un rapport d'erreurs de l'outil avec les suggestions.",
             "If the tool includes an automatic or semi-automatic accessibility check, does it suggest a repair for each error found? (Not relevant if it has no such check.)",
             "Screenshot of an error report of the tool with its suggestions."),
    "15.5": ("Si l'outil propose des gabarits ou modèles, au moins un gabarit de chaque ensemble permet-il de produire un contenu accessible ? (Sans objet s'il n'y a pas de gabarits.)",
             "Liste des ensembles de gabarits ; le gabarit accessible de chacun.",
             "If the tool offers templates, does at least one template of each set make it possible to produce accessible content? (Not relevant if there are no templates.)",
             "List of the template sets; the accessible template of each."),
    "15.6": ("Les gabarits accessibles sont-ils signalés comme tels aux auteurs (nom, mention, pictogramme avec alternative) ?",
             "Capture de la liste des gabarits telle que les auteurs la voient.",
             "Are the accessible templates identified as such to authors (name, label, icon with an alternative)?",
             "Screenshot of the template list as authors see it."),
    "16.1": ("Le service d'assistance sait-il renseigner sur les fonctionnalités d'accessibilité du site et sur sa compatibilité avec les technologies d'assistance, telles que la documentation les décrit ?",
             "Consignes ou base de connaissances du service sur l'accessibilité ; ou réponse obtenue lors d'un essai.",
             "Can the support service give information on the site's accessibility features and on its compatibility with assistive technologies, as the documentation describes them?",
             "The service's instructions or knowledge base on accessibility; or the answer obtained in a trial."),
    "16.2": ("Le service d'assistance peut-il être joint par des personnes sourdes, malentendantes, aveugles ou ayant des difficultés d'élocution : plusieurs canaux (écrit et oral), ou un service de relais ?",
             "Canaux de contact proposés et horaires ; service de relais utilisé le cas échéant.",
             "Can the support service be reached by people who are deaf, hard of hearing, blind or who have speech difficulties: several channels (written and spoken), or a relay service?",
             "Contact channels offered and opening hours; relay service used, if any."),
    "16.3": ("Les documents que le service d'assistance envoie ou met à disposition (guides, réponses types, formulaires) sont-ils accessibles ?",
             "Exemples de documents fournis par le service.",
             "Are the documents the support service sends or provides (guides, standard answers, forms) accessible?",
             "Samples of documents provided by the service."),
    "17.1": ("L'application d'appel encode-t-elle et décode-t-elle la voix avec une bande de fréquences allant au moins jusqu'à 7 000 Hz (audio large bande) ?",
             "Codec audio utilisé et sa documentation.",
             "Does the calling application encode and decode voice with a frequency range reaching at least 7,000 Hz (wideband audio)?",
             "Audio codec used and its documentation."),
    "17.2": ("L'application d'appel propose-t-elle aussi une communication écrite en temps réel ?",
             "Description ou capture de la fonction de texte en temps réel.",
             "Does the calling application also offer real-time text communication?",
             "Description or screenshot of the real-time text function."),
    "17.3": ("La voix et le texte en temps réel peuvent-ils être utilisés en même temps pendant un appel ?",
             "Description du fonctionnement pendant un appel.",
             "Can voice and real-time text be used at the same time during a call?",
             "Description of how this works during a call."),
    "17.4": ("Dans le texte en temps réel, les messages envoyés et reçus sont-ils distingués à l'écran et restitués comme tels aux technologies d'assistance ?",
             "Capture de la conversation ; résultat d'un essai au lecteur d'écran s'il existe.",
             "In real-time text, are sent and received messages distinguished on screen and exposed as such to assistive technologies?",
             "Screenshot of the conversation; result of a screen-reader trial if there is one."),
    "17.5": ("Pendant un appel, un indicateur visuel montre-t-il qui est en train de parler ?",
             "Capture de l'indicateur.",
             "During a call, does a visual indicator show who is speaking?",
             "Screenshot of the indicator."),
    "17.6": ("Si le texte en temps réel échange avec d'autres applications de texte en temps réel, respecte-t-il les règles d'interopérabilité en vigueur ? (Sans objet s'il n'échange avec aucune autre application.)",
             "Protocole ou norme utilisés.",
             "If the real-time text exchanges with other real-time text applications, does it follow the interoperability rules in force? (Not relevant if it exchanges with no other application.)",
             "Protocol or standard used."),
    "17.7": ("Le texte en temps réel est-il transmis au plus tard 500 ms après chaque saisie ?",
             "Mesure ou documentation du délai de transmission.",
             "Is real-time text transmitted within 500 ms of each input?",
             "Measurement or documentation of the transmission delay."),
    "17.8": ("L'identité de la personne qui appelle est-elle présentée sous une forme accessible (texte lisible par les technologies d'assistance, pas seulement un son ou une image) ?",
             "Capture de la présentation d'un appel entrant.",
             "Is the caller's identity presented in an accessible form (text that assistive technologies can read, not only a sound or a picture)?",
             "Screenshot of how an incoming call is presented."),
    "17.9": ("Si l'application indique qui parle, permet-elle aussi d'indiquer qu'une personne s'exprime en langue des signes ? (Sans objet si elle n'indique pas qui parle.)",
             "Description de la fonction.",
             "If the application shows who is speaking, can it also show that a person is signing? (Not relevant if it does not show who is speaking.)",
             "Description of the function."),
    "17.10": ("Les fonctions vocales de l'application (messagerie vocale, serveur vocal, enregistrement) sont-elles utilisables sans écouter ni parler ? (Sans objet si elle n'en a pas.)",
              "Liste des fonctions vocales et de leur alternative.",
              "Can the application's voice functions (voicemail, voice menu, recording) be used without listening or speaking? (Not relevant if it has none.)",
              "List of the voice functions and their alternative."),
    "17.11": ("Si l'application propose la vidéo en temps réel, sa qualité est-elle suffisante pour la langue des signes et la lecture labiale (résolution, fluidité, synchronisation avec le son) ? (Sans objet sans vidéo.)",
              "Caractéristiques de la vidéo : résolution, images par seconde, décalage avec le son.",
              "If the application offers real-time video, is its quality sufficient for sign language and lip-reading (resolution, frame rate, synchronisation with sound)? (Not relevant without video.)",
              "Video characteristics: resolution, frames per second, offset from sound."),
}


def plain(s):
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"<[^>]+>", "", s))


def build(lang, topics):
    t = T[lang]
    c_ = " :" if lang == "fr" else ":"          # French typography puts a space before the colon
    std = json.load(open(os.path.join(DATA, f"raweb-1.1-{lang}.json"), encoding="utf-8"))
    out = [f"# {t['title']}", "", f"> {t['notice']}", "", t["intro"], "",
           f"- {t['site']}{c_}", f"- {t['date']}{c_}", f"- {t['by']}{c_}", ""]
    count = 0
    for topic in std["topics"]:
        n = topic["number"]
        if n not in topics or n not in SCREEN:
            continue
        ids = [c["id"] for c in topic["criteria"]]
        out += [f"## {t['topic']} {n} — {plain(topic['title'])}", "",
                f"**{t['screen']}.** {SCREEN[n][lang]}", "",
                t["no_na"].format(ids=f"{ids[0]} – {ids[-1]}"), "", f"{t['answer']}{c_}", ""]
        for c in topic["criteria"]:
            q = Q.get(c["id"])
            if not q:
                continue
            ask, ev = (q[0], q[1]) if lang == "fr" else (q[2], q[3])
            out += [f"### {c['id']} [{c['level']}]", "",
                    f"- **{t['official']}**{c_} {plain(c['title'])}",
                    f"- **{t['ask']}**{c_} {ask}",
                    f"- **{t['evidence']}**{c_} {ev}",
                    f"- **{t['answer']}**{c_}",
                    f"- **{t['status']}** ({t['map']}){c_}", ""]
            count += 1
    return "\n".join(out), count


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", choices=["fr", "en"], default="fr")
    ap.add_argument("--topics", default="14,15,16,17", help="comma-separated topic numbers among 14, 15, 16, 17")
    ap.add_argument("--out", help="write to this file instead of stdout")
    a = ap.parse_args()
    try:
        topics = {int(x) for x in a.topics.split(",") if x.strip()}
    except ValueError:
        ap.error("--topics takes numbers, e.g. 14,16")
    if not topics <= set(SCREEN):
        ap.error("--topics accepts only 14, 15, 16 and 17 (the RAWeb topics about the organisation and its tools)")
    text, count = build(a.lang, topics)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text + "\n")
        print(f"wrote {a.out} ({count} criteria)", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
