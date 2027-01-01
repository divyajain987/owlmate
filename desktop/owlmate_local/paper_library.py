"""Tasks a practice test can include that are not single questions from the question bank: unseen passages, writing
tasks (letters, stories, notices, essays), map work and diagrams.

These are original and written by hand for Grade 6. Each has a stable id, so a stored test always rebuilds the same way,
and an optional chapter number (map work and diagrams follow the chosen chapters; passages and writing are general).
`marks_each` on a writing, map or diagram section is the marks for one task; the marking points are scaled to it.
"""

from __future__ import annotations

from typing import Any

from .paper_library_hindi import HINDI_LONG

# ---- how each kind appears ------------------------------------------------------------------------

KINDS = {
    "passage": {"title": "Reading: unseen passage", "subjects": ("english", "hindi", "sanskrit")},
    "writing": {"title": "Writing", "subjects": ("english", "hindi", "sanskrit")},
    "map": {"title": "Map work", "subjects": ("social-science",)},
    "diagram": {"title": "Diagrams", "subjects": ("science",)},
    "own": {"title": "Your own questions", "subjects": None},  # any subject
}
WRITING_TOPICS = {
    "letter": "Letter writing", "story": "Story writing", "notice": "Notice writing",
    "essay": "Paragraph or essay", "dialogue": "Dialogue", "sentences": "Sentences on a topic",
}


def kinds_for(subject: str) -> list[str]:
    return [k for k, v in KINDS.items() if v["subjects"] is None or subject in v["subjects"]]


def rubric(points: list[tuple[str, float]], total: float) -> list[dict[str, Any]]:
    """Marking points with weights, scaled so they add up to `total` marks."""
    weight = sum(w for _, w in points) or 1
    return [{"point": p, "marks": round(total * w / weight * 2) / 2 or 0.5} for p, w in points]


def _p(pid: str, text: str, parts: list[dict[str, Any]], title: str = "") -> dict[str, Any]:
    return {"id": pid, "kind": "passage", "title": title, "text": text, "parts": parts}


def _mc(stem: str, options: list[str], answer: str, marks: float = 1) -> dict[str, Any]:
    return {"stem": stem, "options": [{"key": k, "text": t} for k, t in zip("ABCD", options)], "answer": answer, "marks": marks}


def _sa(stem: str, answer: str, marks: float = 1) -> dict[str, Any]:
    return {"stem": stem, "options": [], "answer": answer, "marks": marks}


# ---- unseen passages --------------------------------------------------------------------------------

PASSAGES: list[dict[str, Any]] = [
    _p("lib:english:passage:1",
       "At the edge of our village stands an old banyan tree. Its roots hang down from the branches like long ropes, and when they "
       "touch the ground they grow into new trunks. In the afternoon, children play in its cool shade and farmers rest there after "
       "work. Birds build nests among its thick leaves, and squirrels run along its branches. When it rains, the tree gives shelter "
       "to many small animals. The villagers say that it is more than two hundred years old.",
       [_mc("Where does the banyan tree stand?", ["at the edge of the village", "beside a river", "in a school", "in a field"], "A"),
        _mc("What do the hanging roots become when they touch the ground?", ["flowers", "new trunks", "nests", "ropes"], "B"),
        _sa("Name two ways in which the tree helps people or animals.", "It gives cool shade to children and farmers; birds build nests in it; "
            "it shelters small animals in the rain (any two).", 2),
        _sa("Find a word in the passage that means 'a safe place from rain or danger'.", "shelter")], "The old banyan tree"),
    _p("lib:english:passage:2",
       "Meera was walking home from school when she heard a soft cry from a bush. She looked carefully and found a tiny kitten with a "
       "hurt paw. She wrapped it in her scarf and carried it home. Her mother cleaned the paw and gave the kitten some warm milk. "
       "Meera made a small bed for it in a box. After a week the kitten could walk again. Meera named it Moti, and the two soon "
       "became the best of friends.",
       [_mc("What did Meera hear on her way home?", ["a bell", "a soft cry", "a song", "thunder"], "B"),
        _mc("How did Meera carry the kitten home?", ["in a bag", "in her hands only", "wrapped in her scarf", "in a box"], "C"),
        _sa("What did Meera's mother do to help the kitten?", "She cleaned its paw and gave it warm milk.", 2),
        _sa("What is the kitten's name?", "Moti")], "Meera and the kitten"),
    _p("lib:english:passage:3",
       "Water is one of the most precious things on Earth, yet many people waste it. A dripping tap can waste hundreds of litres in a "
       "month. We can save water in simple ways. We should turn off the tap while brushing our teeth, collect rainwater for plants, "
       "and fix leaking pipes quickly. If everyone saves a little water each day, there will be enough for all people, animals and "
       "plants. Remember: every drop counts.",
       [_mc("According to the passage, what can a dripping tap waste?", ["a few drops", "hundreds of litres in a month", "a bucket a year", "nothing"], "B"),
        _mc("Which of these is a way to save water?", ["leaving taps running", "turning off the tap while brushing", "washing the car daily", "ignoring leaks"], "B"),
        _sa("Write one way of saving water that is not mentioned for brushing teeth.", "Collect rainwater for plants, or fix leaking pipes quickly.", 2),
        _sa("Which sentence tells us that saving even a little water matters?", "'Every drop counts.' (or: If everyone saves a little water each day, there will be enough for all.)")],
       "Save water"),
    _p("lib:hindi:passage:1",
       "सुबह का समय था। रवि अपने दादाजी के साथ बगीचे में टहलने गया। बगीचे में रंग-बिरंगे फूल खिले थे और पक्षी चहक रहे थे। "
       "दादाजी ने रवि से कहा, \"सुबह की ताज़ी हवा हमें स्वस्थ रखती है।\" रवि ने एक सूखा पौधा देखा। उसने उसमें पानी डाला। "
       "दादाजी मुस्कुराए और बोले, \"पौधों की देखभाल करना हमारा कर्तव्य है।\"",
       [_mc("रवि किसके साथ बगीचे में गया?", ["पिताजी के", "दादाजी के", "मित्र के", "अकेले"], "B"),
        _mc("दादाजी के अनुसार ताज़ी हवा हमें कैसा रखती है?", ["बीमार", "स्वस्थ", "थका हुआ", "आलसी"], "B"),
        _sa("रवि ने सूखे पौधे के लिए क्या किया?", "उसने सूखे पौधे में पानी डाला।", 2),
        _sa("'चहक रहे थे' शब्द किसके लिए आया है?", "पक्षियों के लिए")], "अपठित गद्यांश: सुबह की सैर"),
    _p("lib:hindi:passage:2",
       "एक गाँव में रामू नाम का किसान रहता था। वह बहुत मेहनती और ईमानदार था। एक दिन उसे खेत में काम करते समय एक थैली मिली। "
       "थैली में सोने के सिक्के थे। रामू ने सोचा कि यह किसी का खोया हुआ धन होगा। वह थैली लेकर गाँव के मुखिया के पास गया और उसे "
       "सौंप दी। मुखिया ने रामू की ईमानदारी की बहुत प्रशंसा की। कुछ दिन बाद थैली के मालिक को उसका धन वापस मिल गया।",
       [_mc("रामू कौन था?", ["व्यापारी", "किसान", "शिक्षक", "मुखिया"], "B"),
        _mc("रामू को खेत में क्या मिला?", ["फल", "औज़ार", "सिक्कों से भरी थैली", "पुस्तक"], "C"),
        _sa("रामू ने थैली का क्या किया?", "उसने थैली गाँव के मुखिया को सौंप दी।", 2),
        _sa("इस गद्यांश से हमें क्या सीख मिलती है?", "हमें ईमानदार होना चाहिए।")], "अपठित गद्यांश: ईमानदार किसान"),
    _p("lib:sanskrit:passage:1",
       "एकः बालकः अस्ति। तस्य नाम रामः अस्ति। सः प्रतिदिनं विद्यालयं गच्छति। विद्यालये सः पठति। सायं सः क्रीडति। रात्रौ सः शयनं करोति।",
       [_mc("बालकस्य नाम किम् अस्ति?", ["मोहनः", "रामः", "श्यामः", "गोपालः"], "B"),
        _mc("सः प्रतिदिनं कुत्र गच्छति?", ["उद्यानम्", "गृहम्", "विद्यालयम्", "ग्रामम्"], "C"),
        _sa("सः सायं किं करोति?", "सः सायं क्रीडति।", 1),
        _sa("रात्रौ सः किं करोति?", "रात्रौ सः शयनं करोति।", 1)], "अपठितांशः"),
    _p("lib:sanskrit:passage:2",
       "गङ्गा भारतस्य पवित्रा नदी अस्ति। सा हिमालयात् निर्गच्छति। बहवः जनाः तस्याः जलं पिबन्ति। कृषकाः क्षेत्रेषु तस्याः जलेन सस्यानि वर्धयन्ति।",
       [_mc("गङ्गा कीदृशी नदी अस्ति?", ["पवित्रा", "लघ्वी", "शुष्का", "कृष्णा"], "A"),
        _mc("गङ्गा कस्मात् निर्गच्छति?", ["समुद्रात्", "हिमालयात्", "ग्रामात्", "वनात्"], "B"),
        _sa("कृषकाः गङ्गायाः जलेन किं वर्धयन्ति?", "कृषकाः गङ्गायाः जलेन सस्यानि वर्धयन्ति।", 1),
        _sa("जनाः गङ्गायाः जलं किं कुर्वन्ति?", "जनाः गङ्गायाः जलं पिबन्ति।", 1)], "अपठितांशः"),
]

# ---- writing tasks ------------------------------------------------------------------------------------

def _w(wid: str, subject: str, topic: str, prompt: str, points: list[tuple[str, float]], lines: int = 10) -> dict[str, Any]:
    return {"id": wid, "kind": "writing", "subject": subject, "topic": topic, "stem": prompt, "points": points, "lines": lines}


LETTER_POINTS = [("Correct format: address, date, salutation, closing and name", 1), ("Content: all the points asked for, in order", 1.5),
                 ("Language: sentences, spelling and punctuation", 1)]
STORY_POINTS = [("A clear beginning, middle and end", 1.5), ("Interesting events and a suitable title or moral", 1), ("Language, spelling and punctuation", 1)]
NOTICE_POINTS = [("Format: heading, date, body, name and designation of the writer", 1.5), ("Content: what, when, where and who", 1.5), ("Short, clear language", 1)]
ESSAY_POINTS = [("Ideas relevant to the topic", 1.5), ("Order of the ideas and an opening and closing sentence", 1), ("Language, spelling and punctuation", 1)]
DIALOGUE_POINTS = [("Both speakers take turns, with names marked", 1), ("Ideas follow the situation", 1.5), ("Language and punctuation of speech", 1)]
SENT_POINTS = [("Each sentence is about the topic", 1.5), ("Correct sentences and spelling", 1.5)]

WRITING: list[dict[str, Any]] = [
    _w("lib:english:writing:letter:1", "english", "letter", "Write a letter to your friend inviting them to your birthday party. Tell them the date, the time and the place.", LETTER_POINTS),
    _w("lib:english:writing:letter:2", "english", "letter", "Write a letter to your Principal asking for two days' leave because you have a fever.", LETTER_POINTS),
    _w("lib:english:writing:letter:3", "english", "letter", "Write a letter to your grandmother telling her about the sports day at your school.", LETTER_POINTS),
    _w("lib:english:writing:letter:4", "english", "letter", "Write a letter to your friend telling them about a book you enjoyed reading and why they should read it.", LETTER_POINTS),
    _w("lib:english:writing:story:1", "english", "story", "Write a short story that ends with the words: \"And from that day, they were the best of friends.\"", STORY_POINTS, 14),
    _w("lib:english:writing:story:2", "english", "story", "One morning you find a magic pencil under your pillow. Write a story about what happens.", STORY_POINTS, 14),
    _w("lib:english:writing:story:3", "english", "story", "Write a story about a child who helped someone in need. Give your story a title and end it with a moral.", STORY_POINTS, 14),
    _w("lib:english:writing:story:4", "english", "story", "Write a story about a clever crow and a pot of water. Tell it in your own words.", STORY_POINTS, 14),
    _w("lib:english:writing:notice:1", "english", "notice", "Your school will hold its Annual Sports Day next month. Write a notice for the school notice board. Give the date, the time and the place.", NOTICE_POINTS, 8),
    _w("lib:english:writing:notice:2", "english", "notice", "You have lost your water bottle in the school playground. Write a notice for the notice board asking anyone who finds it to return it.", NOTICE_POINTS, 8),
    _w("lib:english:writing:notice:3", "english", "notice", "Your class is going on a trip to a science museum. Write a notice inviting students to give their names to the class teacher.", NOTICE_POINTS, 8),
    _w("lib:english:writing:essay:1", "english", "essay", "Write a paragraph of about 80 words on \"My Favourite Festival\".", ESSAY_POINTS),
    _w("lib:english:writing:essay:2", "english", "essay", "Write a paragraph of about 80 words on \"The Importance of Trees\".", ESSAY_POINTS),
    _w("lib:english:writing:essay:3", "english", "essay", "Write a paragraph of about 80 words on \"A Rainy Day\".", ESSAY_POINTS),
    _w("lib:english:writing:essay:4", "english", "essay", "Write a paragraph of about 80 words on \"My School\".", ESSAY_POINTS),
    _w("lib:english:writing:dialogue:1", "english", "dialogue", "Write a dialogue between two friends who are planning a picnic.", DIALOGUE_POINTS),
    _w("lib:english:writing:dialogue:2", "english", "dialogue", "Write a dialogue between a shopkeeper and a customer who wants to buy a notebook and some pencils.", DIALOGUE_POINTS),
    _w("lib:hindi:writing:letter:1", "hindi", "letter", "अपने मित्र को उसके जन्मदिन पर बधाई देते हुए पत्र लिखिए।", LETTER_POINTS),
    _w("lib:hindi:writing:letter:2", "hindi", "letter", "अपने प्रधानाचार्य को बुखार के कारण दो दिन के अवकाश के लिए प्रार्थना-पत्र लिखिए।", LETTER_POINTS),
    _w("lib:hindi:writing:letter:3", "hindi", "letter", "अपनी दादी जी को अपने विद्यालय के वार्षिकोत्सव के बारे में पत्र लिखिए।", LETTER_POINTS),
    _w("lib:hindi:writing:essay:1", "hindi", "essay", "\"मेरा प्रिय त्योहार\" पर लगभग 80 शब्दों में अनुच्छेद लिखिए।", ESSAY_POINTS),
    _w("lib:hindi:writing:essay:2", "hindi", "essay", "\"वृक्षों का महत्त्व\" पर लगभग 80 शब्दों में अनुच्छेद लिखिए।", ESSAY_POINTS),
    _w("lib:hindi:writing:essay:3", "hindi", "essay", "\"मेरा विद्यालय\" पर लगभग 80 शब्दों में अनुच्छेद लिखिए।", ESSAY_POINTS),
    _w("lib:hindi:writing:story:1", "hindi", "story", "\"ईमानदारी\" पर एक छोटी-सी कहानी लिखिए और उसका शीर्षक भी दीजिए।", STORY_POINTS, 14),
    _w("lib:hindi:writing:story:2", "hindi", "story", "\"एकता में बल है\" विषय पर एक कहानी अपने शब्दों में लिखिए।", STORY_POINTS, 14),
    _w("lib:hindi:writing:notice:1", "hindi", "notice", "विद्यालय में होने वाले वार्षिक खेल-दिवस की सूचना विद्यालय की सूचना-पट्टिका के लिए लिखिए।", NOTICE_POINTS, 8),
    _w("lib:sanskrit:writing:letter:1", "sanskrit", "letter", "मित्रं प्रति जन्मदिवस-आमन्त्रणार्थं पत्रं लिखत।", LETTER_POINTS),
    _w("lib:sanskrit:writing:letter:2", "sanskrit", "letter", "पितरं प्रति कुशलप्रश्नार्थं पत्रं लिखत।", LETTER_POINTS),
    _w("lib:sanskrit:writing:sentences:1", "sanskrit", "sentences", "\"मम विद्यालयः\" इति विषये पञ्च वाक्यानि लिखत।", SENT_POINTS, 6),
    _w("lib:sanskrit:writing:sentences:2", "sanskrit", "sentences", "\"मम परिवारः\" इति विषये पञ्च वाक्यानि लिखत।", SENT_POINTS, 6),
]

# ---- map work (Social Science) and diagrams (Science) ---------------------------------------------------

def _m(mid: str, chapter: int, stem: str, answer: str, points: list[tuple[str, float]], box: int = 70) -> dict[str, Any]:
    return {"id": mid, "kind": "map", "subject": "social-science", "chapter_no": chapter, "stem": stem, "answer": answer, "points": points, "box": box}


def _d(did: str, chapter: int, stem: str, answer: str, points: list[tuple[str, float]], box: int = 60) -> dict[str, Any]:
    return {"id": did, "kind": "diagram", "subject": "science", "chapter_no": chapter, "stem": stem, "answer": answer, "points": points, "box": box}


MAPS: list[dict[str, Any]] = [
    _m("lib:social-science:map:1", 2, "On the outline map of the world, mark and label the five oceans: Pacific, Atlantic, Indian, Southern and Arctic.",
       "All five oceans marked in the right place. The Pacific is the largest, followed by the Atlantic, the Indian, the Southern and the Arctic.",
       [("Pacific and Atlantic Oceans placed correctly", 2), ("Indian Ocean placed correctly", 1), ("Southern and Arctic Oceans placed correctly", 2)]),
    _m("lib:social-science:map:2", 2, "On the outline map of the world, mark and label any five continents.",
       "Any five of Asia, Africa, Europe, North America, South America, Australia and Antarctica, correctly placed and named.",
       [("Each continent correctly marked and labelled", 5)]),
    _m("lib:social-science:map:3", 3, "On the outline map of India, mark and label the Himalayas, the Deccan Plateau, the Thar Desert and the Ganga plain.",
       "Himalayas in the north; Deccan Plateau in central and south India; Thar Desert in the west (Rajasthan); Ganga plain in the north.",
       [("Himalayas", 1), ("Deccan Plateau", 1), ("Thar Desert", 1), ("Ganga plain", 1)]),
    _m("lib:social-science:map:4", 3, "On the outline map of India, draw and name the rivers Ganga and Yamuna, and show where they meet.",
       "Both rivers drawn from the north and named. The Yamuna is a tributary of the Ganga and they meet at Prayagraj.",
       [("Ganga drawn and named", 1.5), ("Yamuna drawn and named", 1.5), ("Meeting point shown", 1)]),
    _m("lib:social-science:map:5", 3, "On the outline map of the world, mark and name these mountains: Mount Everest, Mount Kilimanjaro, Mount Aconcagua and Mont Blanc.",
       "Mount Everest in Asia (the Himalayas); Mount Kilimanjaro in Africa; Mount Aconcagua in South America (the Andes); Mont Blanc in Europe (the Alps).",
       [("Each mountain correctly placed and named", 4)]),
    _m("lib:social-science:map:6", 1, "On the outline map of India, mark your own State and its capital, and draw an arrow to show the North direction.",
       "The State and its capital are correctly marked, and the North arrow is shown.",
       [("State marked", 1.5), ("Capital marked", 1.5), ("North direction shown", 1)]),
    _m("lib:social-science:map:7", 6, "On the outline map of the Indian subcontinent, mark any four sites of the Indus–Sarasvati civilisation: Harappa, Mohenjo-daro, Dholavira, Lothal and Rakhigarhi.",
       "Any four correctly marked: Harappa and Mohenjo-daro in the Indus region (modern Pakistan); Dholavira and Lothal in Gujarat; Rakhigarhi in Haryana.",
       [("Each site correctly marked and named", 4)]),
    _m("lib:social-science:map:8", 2, "On the outline map of the world, mark and name Greenland (the largest island) and the continent of Antarctica.",
       "Greenland near the North Pole, north-east of North America; Antarctica around the South Pole.",
       [("Greenland", 2), ("Antarctica", 2)]),
]
DIAGRAMS: list[dict[str, Any]] = [
    _d("lib:science:diagram:1", 4, "Draw a neat diagram of a bar magnet and label its North pole and South pole.",
       "A bar magnet with the two ends labelled N (North-seeking) and S (South-seeking).",
       [("Neat bar magnet drawn", 1), ("North pole labelled", 1), ("South pole labelled", 1)]),
    _d("lib:science:diagram:2", 4, "Draw a magnetic compass and label the needle and the dial with its directions.",
       "A circular box with a needle pivoted at the centre and the dial marked N, E, S and W.",
       [("Compass box and needle drawn", 1.5), ("Needle labelled", 1), ("Dial with directions labelled", 1.5)]),
    _d("lib:science:diagram:3", 7, "Draw a laboratory thermometer and label the bulb, the liquid column and the scale.",
       "A thin glass tube with a bulb at the bottom, a narrow liquid column and a Celsius scale along the tube.",
       [("Neat thermometer drawn", 1), ("Bulb labelled", 1), ("Liquid column labelled", 1), ("Scale labelled", 1)]),
    _d("lib:science:diagram:4", 8, "Draw and label the water cycle. Show evaporation, condensation and rain.",
       "The Sun heats water in seas and rivers (evaporation); water vapour rises and cools into clouds (condensation); rain falls back to the Earth.",
       [("Evaporation shown and labelled", 1.5), ("Clouds and condensation shown", 1.5), ("Rain or snow falling shown", 1), ("Neat, complete diagram", 1)], 70),
    _d("lib:science:diagram:5", 10, "Draw and label the stages in the life cycle of a frog: spawn, tadpole, froglet and adult frog.",
       "Four stages in order: spawn (eggs), tadpole, froglet (with legs) and the adult frog.",
       [("Each stage drawn and labelled, in the right order", 4)], 60),
    _d("lib:science:diagram:6", 2, "Draw a leaf with reticulate venation and a leaf with parallel venation. Label each.",
       "One leaf with a net-like pattern of veins (reticulate) and one with veins running side by side (parallel).",
       [("Reticulate venation drawn and labelled", 2), ("Parallel venation drawn and labelled", 2)]),
    _d("lib:science:diagram:7", 10, "Draw a seed that has begun to grow and label the seed coat, the root and the shoot.",
       "A germinating seed: the seed coat split open, a root growing downwards and a shoot growing upwards.",
       [("Seed coat labelled", 1), ("Root labelled", 1), ("Shoot labelled", 1), ("Neat diagram", 1)]),
    _d("lib:science:diagram:8", 12, "Draw the Earth going around the Sun. Show its rotation about its axis and its revolution around the Sun.",
       "The Sun in the centre, the Earth on a circular path around it (revolution), and an arrow showing the Earth spinning on its axis (rotation).",
       [("Sun and Earth drawn", 1), ("Revolution shown with the path", 1.5), ("Rotation shown with an arrow on the axis", 1.5)]),
]

# The first two Hindi passages are short (about 60 words). They stay, so tests already made still rebuild, but new tests use the long ones.
for _old in PASSAGES:
    if _old["id"] in ("lib:hindi:passage:1", "lib:hindi:passage:2"):
        _old["legacy"] = True
PASSAGES.extend(HINDI_LONG)

# Language papers have no multiple choice: a passage's choice questions are asked as written questions (the right option is the model answer).
for _p_ in PASSAGES:
    if _p_["id"].split(":")[1] in ("english", "hindi", "sanskrit"):
        _p_["parts"] = [
            {**x, "options": [], "answer": next((o["text"] for o in x["options"] if o["key"] == x["answer"]), x["answer"])} if x["options"] else x
            for x in _p_["parts"]
        ]

ALL: dict[str, dict[str, Any]] = {e["id"]: e for e in [*PASSAGES, *WRITING, *MAPS, *DIAGRAMS]}


def get(entry_id: str) -> dict[str, Any] | None:
    return ALL.get(entry_id)


def candidates(kind: str, subject: str, chapter_nos: set[int], topic: str = "") -> list[dict[str, Any]]:
    """The tasks of a kind for a subject. Map work and diagrams follow the chosen chapters; passages and writing do not."""
    if kind == "passage":
        return [p for p in PASSAGES if p["id"].startswith(f"lib:{subject}:") and not p.get("legacy")]
    if kind == "writing":
        return [w for w in WRITING if w["subject"] == subject and (not topic or w["topic"] == topic)]
    if kind == "map":
        return [m for m in MAPS if m["subject"] == subject and m["chapter_no"] in chapter_nos]
    if kind == "diagram":
        return [d for d in DIAGRAMS if d["subject"] == subject and d["chapter_no"] in chapter_nos]
    return []


def writing_topics(subject: str) -> list[dict[str, str]]:
    """The kinds of writing task there are for a subject, for the choice in the section."""
    seen = []
    for w in WRITING:
        if w["subject"] == subject and w["topic"] not in seen:
            seen.append(w["topic"])
    return [{"key": t, "label": WRITING_TOPICS[t]} for t in seen]
