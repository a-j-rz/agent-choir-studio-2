"""Reproduce the pinned Stage A classifier, settle the six labels, and render clean works.
No network or model calls. Stage A classification is deliberately unchanged.
"""
import sys, re, json, hashlib
from pathlib import Path
from collections import Counter
from bisect import bisect_right
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[1]))
from corpus_kit.source import load_pinned, envelope
from corpus_kit.spans import Ledger, nc, unique, balanced
PINS = {1041: ('Sonnets',
        '4a3a5466591e30ca93b2c19daeb24770bb08833b57b1616c972b97246e23580f',
        119936,
        27,
        2655),
 1503: ('King Richard III',
        '8e11eb22f09dbac1b5fd390c7ab353b5b294e6f8074db21fa76e03b4c17592a2',
        204082,
        27,
        6509),
 1513: ('Romeo and Juliet',
        '5a2037a19e60cccb67b3f5fc93a12cb65c58694ce6a1dc61d0d67d0d2502b3b4',
        169504,
        27,
        5301),
 1521: ('King Henry V',
        'e660d11f3eb5fabbbe86dd0c3181a8d8062052bee6a32b8def9c20bf79f4ebf1',
        179604,
        27,
        4968),
 1522: ('Julius Caesar',
        '795e5480b3ce816a78657aefddad4cfb624882c5b7034de26ea65db02a2766cf',
        142215,
        27,
        4683),
 1524: ('Hamlet',
        '31584c19795779431b5933499a45b9cecb03e8c246b6ea7e245a2b6d65e8e784',
        206895,
        27,
        6732),
 1530: ('Measure for Measure',
        '4cb1c7409307098fae6251e8cec1516c7a247872784f9d9f6d98027f9da78600',
        152104,
        27,
        4918),
 1531: ('Othello',
        '340a08eb95d6404c0834906eb7b899ec6503c609ca76eb5b7430bb100cd1e462',
        182304,
        27,
        6316),
 1532: ('King Lear',
        'b4f8145ac519fcea19ce1fe0f7a87eb18738a6f89c1a73b5fb6491244204ba20',
        183459,
        27,
        6143),
 1533: ('Macbeth',
        '1371a47e68246197f7f57017a83386fed75dbfebfd0ff51b4524921a3b38ff5e',
        130331,
        27,
        4199),
 1540: ('The Tempest',
        '500a4fa31397ff257c957ed60ac56c1852ac1a1fafe9997fe1a5e57808bc6993',
        124051,
        27,
        3857)}
EXCEPTIONS = {1503: [(3356, 3356, 'label', 'VAUGHAN'), (3359, 3359, 'label', 'RATCLIFFE')],
 1513: [(5107,
         5107,
         'inline_label',
         'THIRD WATCH. Here is a Friar that trembles, sighs, and weeps.')],
 1521: [(1124, 1124, 'label', 'GREY, SCROOP.')],
 1522: [(3769, 3769, 'label', 'TITINIUS and MESSALA.'),
        (3922, 3922, 'label', 'VARRO. CLAUDIUS.'),
        (3939, 3939, 'label', 'VARRO. CLAUDIUS.')],
 1524: [(487, 487, 'label', 'CORNELIUS and VOLTEMAND.'),
        (787, 787, 'label', 'MARCELLUS and BARNARDO.'),
        (838, 838, 'label', 'MARCELLUS and BARNARDO.'),
        (1434, 1434, 'label', 'HORATIO and MARCELLUS.'),
        (1479, 1479, 'label', 'HORATIO and MARCELLUS.'),
        (1524, 1524, 'label', 'HORATIO and MARCELLUS.'),
        (2300, 2300, 'label', 'ROSENCRANTZ and GUILDENSTERN.'),
        (3132, 3132, 'label', 'ROSENCRANTZ and GUILDENSTERN.'),
        (3805, 3805, 'label', 'ROSENCRANTZ and GUILDENSTERN.'),
        (4362, 4362, 'label', 'ROSENCRANTZ and GUILDENSTERN.'),
        (6584, 6584, 'label', 'OSRIC and LORDS.'),
        (236, 236, 'label', 'BARNARDO'),
        (3294,
         3303,
         'dumb_show',
         '_Enter a King and a Queen very lovingly; the Queen embracing him and '
         'he\n'
         'her. She kneels, and makes show of protestation unto him. He takes '
         'her\n'
         'up, and declines his head upon her neck. Lays him down upon a bank '
         'of\n'
         'flowers. She, seeing him asleep, leaves him. Anon comes in a '
         'fellow,\n'
         'takes off his crown, kisses it, pours poison in the King’s ears, '
         'and\n'
         'exits. The Queen returns, finds the King dead, and makes passionate\n'
         'action. The Poisoner with some three or four Mutes, comes in again,\n'
         'seeming to lament with her. The dead body is carried away. The '
         'Poisoner\n'
         'woos the Queen with gifts. She seems loth and unwilling awhile, but '
         'in\n'
         'the end accepts his love._')],
 1530: [(3975, 3975, 'label', 'ANGELO and ESCALUS.')],
 1531: [(715, 715, 'label', 'DUKE and SENATORS.'),
        (6056, 6056, 'label', 'OTHELLO'),
        (1980, 1980, 'S1', '[_Cry within_: “Help! help!”]')],
 1532: [(385, 385, 'label', 'ALBANY and CORNWALL.')],
 1533: [(1384, 1384, 'label', 'MACBETH, LENNOX.')],
 1540: [(3066, 3066, 'label', 'FERDINAND, MIRANDA.'),
        (3401, 3401, 'label', 'ARIEL'),
        (227,
         229,
         'S2',
         '_A confused noise within: _“Mercy on us!”—\n'
         '“We split, we split!”—“Farewell, my wife and children!”—\n'
         '“Farewell, brother!”—“We split, we split, we split!”'),
        (919,
         924,
         'S3',
         '    Burden dispersedly. _Bow-wow.\n'
         'The watch dogs bark._\n'
         '    [Burden dispersedly.] _Bow-wow.\n'
         'Hark, hark! I hear\n'
         'The strain of strutting chanticleer\n'
         '    Cry cock-a-diddle-dow._'),
        (97,
         98,
         'scene_wrap',
         'SCENE I. On a ship at sea; a tempestuous noise of thunder and '
         'lightning\n'
         'heard.')]}
MECHANICAL = {1503: [(2709,
         2710,
         'extra_bare',
         'The trumpets sound. Enter young Prince Edward, Richard, Buckingham,\n'
         'Cardinal Bourchier, Catesby and others.'),
        (4327,
         4328,
         'extra_bare',
         'The trumpets sound a sennet. Enter Richard in pomp, Buckingham,\n'
         'Catesby, Ratcliffe, Lovell, a Page and others.'),
        (6232, 6232, 'extra_bare', 'His oration to his soldiers.'),
        (6353, 6353, 'extra_bare', 'His oration to his army.')],
 1513: [(1144, 1144, 'extra_bare', ' Musicians waiting. Enter Servants.'),
        (1530, 1530, 'extra_bare', ' Juliet appears above at a window.'),
        (124, 124, 'extra_bare', ' Enter Chorus.'),
        (2288,
         2288,
         'inline_label',
         'ROMEO. Nurse, commend me to thy lady and mistress. I protest unto')],
 1521: [(140, 140, 'extra_bare', ' Enter Chorus.'),
        (1859,
         1860,
         'extra_bare',
         ' The Governor and some citizens on the walls; the English forces '
         'below.\n'
         ' Enter King Henry and his train.'),
        (2315, 2315, 'extra_bare', ' Tucket. Enter Montjoy.'),
        (3436, 3436, 'extra_bare', ' Tucket. Enter Montjoy.'),
        (4945, 4945, 'extra_bare', ' Enter Chorus.')],
 1522: [(1946,
         1948,
         'extra_bare',
         'A crowd of people in the street leading to the Capitol. Flourish. '
         'Enter\n'
         'Caesar, Brutus, Cassius, Casca, Decius, Metellus, Trebonius, Cinna,\n'
         'Antony, Lepidus, Artemidorus, Publius, Popilius and the Soothsayer.'),
        (1983,
         1983,
         'extra_bare',
         'Caesar enters the Capitol, the rest following. All the Senators '
         'rise.')],
 1524: [(3195,
         3196,
         'extra_bare',
         'Danish march. A flourish. Enter King, Queen, Polonius, Ophelia,\n'
         'Rosencrantz, Guildenstern and others.'),
        (3896, 3896, 'extra_bare', 'The King rises and advances.'),
        (793, 793, 'label', 'Both.'),
        (3528, 3528, 'label', 'All.'),
        (4880, 4880, 'label', 'Danes.'),
        (5902, 5902, 'label', 'All.')],
 1530: [(3332, 3332, 'extra_bare', 'Provost returns.')],
 1531: [(214, 214, 'extra_bare', 'Brabantio appears above at a window.'),
        (594,
         594,
         'extra_bare',
         'The Duke and Senators sitting at a table; Officers attending.'),
        (5494, 5494, 'extra_bare', 'Desdemona in bed asleep; a light burning.'),
        (607, 607, 'label', 'SECOND SENATOR')],
 1532: [(964,
         965,
         'extra_bare',
         ' Horns within. Enter King\nLear, Knights and Attendants.'),
        (2853,
         2854,
         'extra_bare',
         ' A storm with thunder and lightning. Enter Kent and a Gentleman,\n'
         'severally.'),
        (2940, 2941, 'extra_bare', ' Storm continues. Enter Lear\nand Fool.'),
        (3112,
         3113,
         'extra_bare',
         ' Storm continues. Enter Lear,\nKent and Fool.'),
        (5050,
         5052,
         'extra_bare',
         'Lear on a bed, asleep, soft\n'
         'music playing; Physician, Gentleman and others\n'
         'attending.'),
        (5358,
         5358,
         'extra_bare',
         ' As they are going out, enter Edgar disguised.'),
        (5693,
         5694,
         'extra_bare',
         ' Third trumpet. Trumpet answers within. Enter Edgar, armed, preceded '
         'by\n'
         ' a trumpet.'),
        (5927,
         5928,
         'extra_bare',
         ' The bodies of Goneril and\nRegan are brought in.')],
 1533: [(794, 794, 'extra_bare', ' Hautboys. Servants of Macbeth attending.'),
        (856,
         857,
         'extra_bare',
         ' Hautboys and torches. Enter, and pass over, a Sewer and divers\n'
         ' Servants with dishes and service. Then enter Macbeth.'),
        (1690,
         1691,
         'extra_bare',
         ' Sennet sounded. Enter Macbeth as King, Lady Macbeth as Queen; '
         'Lennox,\n'
         ' Ross, Lords, and Attendants.'),
        (2107,
         2108,
         'extra_bare',
         ' A banquet prepared. Enter Macbeth, Lady Macbeth, Ross, Lennox, '
         'Lords\n'
         ' and Attendants.'),
        (2184,
         2184,
         'extra_bare',
         ' The Ghost of Banquo rises, and sits in Macbeth’s place.'),
        (2297, 2297, 'extra_bare', ' Ghost rises again.'),
        (3968, 3968, 'extra_bare', ' Alarums. Enter Macbeth.'),
        (4011, 4011, 'extra_bare', ' Alarums. Enter Macduff.'),
        (4112,
         4113,
         'extra_bare',
         ' Retreat. Flourish. Enter, with drum and colours, Malcolm, old '
         'Siward,\n'
         ' Ross, Thanes and Soldiers.')],
 1540: [(1774, 1774, 'extra_bare', ' Music. Re-enter Ariel, invisible.'),
        (2620,
         2622,
         'extra_bare',
         ' Solemn and strange music: and Prospero above, invisible. Enter '
         'several\n'
         ' strange Shapes, bringing in a banquet: they dance about it with '
         'gentle\n'
         ' actions of salutation; and inviting the King &c., to eat, they '
         'depart.'),
        (2900, 2900, 'extra_bare', ' A Masque. Enter Iris.'),
        (3130,
         3131,
         'extra_bare',
         ' Prospero and Ariel remain invisible. Enter Caliban, Stephano and\n'
         ' Trinculo all wet.'),
        (3236,
         3237,
         'extra_bare',
         ' A noise of hunters heard. Enter divers Spirits, in shape of dogs '
         'and\n'
         ' hounds, and hunt them about; Prospero and Ariel setting them on.'),
        (3399,
         3399,
         'extra_bare',
         ' Ariel re-enters, singing, and helps to attire Prospero.'),
        (3538,
         3538,
         'extra_bare',
         'Here Prospero discovers Ferdinand and Miranda playing at chess.')]}
# Addendum: exact-marker whole directions containing words.
EXCEPTIONS[1522].append((4596, 4596, 'direction_with_speech', '[_Alarums. Cry within, “Fly, fly, fly!”._]'))
EXCEPTIONS[1533].extend([
    (2444, 2444, 'direction_with_speech', ' [_Music and song within, “Come away, come away” &c._]'),
    (2604, 2604, 'direction_with_speech', ' [_Music and a song: “Black Spirits,” &c._]'),
    (3033, 3034, 'direction_with_speech', ' [_Dies. Exit Lady Macduff, crying “Murder!” and pursued by the\n Murderers._]'),
])
EXCEPTIONS[1531].extend([
    (1291, 1291, 'within_conditional', '[_Within._] A sail, a sail, a sail!'),
    (1380, 1380, 'within_conditional', '[_Within._] A sail, a sail!'),
])
# Additional mixed direction found during review; the standing strip rule applies.
MECHANICAL[1513].append((1414,1414,'direction_with_speech',' [_One calls within, ‘Juliet’._]'))
# Previously found label exceptions have now been explicitly authorised.
for number, entries in MECHANICAL.items():
    accepted = [e for e in entries if e[2] in ('label', 'inline_label')]
    EXCEPTIONS.setdefault(number, []).extend(accepted)
    MECHANICAL[number] = [e for e in entries if e not in accepted]
BARE_WORDS = frozenset('Enter Re-enter Exit Exeunt Manent Flourish Alarum Alarums Sennet Tucket Trumpets Trumpet Drum Drums Thunder Music Hautboys Retreat Noise Shout Knocking Storm'.split())
def first_word(text):
    m = re.match(r'[A-Za-z]+(?:-[A-Za-z]+)?', text.lstrip(' _'))
    return m.group() if m else ''
# Non-lexicon words are allowed only at the already recorded exact markers,
# never globally (e.g. The, A, His are also ordinary speech words).
SCOPED_EXTENSIONS = sorted({first_word(e[3]) for entries in MECHANICAL.values() for e in entries if e[2]=='extra_bare'} - BARE_WORDS)
EXACT_CONTEXT = {(1513, 1414): ('\n [_One calls within, ‘Juliet’._]\n', 1),
 (1503, 2709): ('\n'
                'The trumpets sound. Enter young Prince Edward, Richard, Buckingham,\n'
                'Cardinal Bourchier, Catesby and others.\n',
                1),
 (1503, 3356): ('\nVAUGHAN\n', 1),
 (1503, 3359): ('\nRATCLIFFE\n', 1),
 (1503, 4327): ('\n'
                'The trumpets sound a sennet. Enter Richard in pomp, Buckingham,\n'
                'Catesby, Ratcliffe, Lovell, a Page and others.\n',
                1),
 (1503, 6232): ('\nHis oration to his soldiers.\n', 1),
 (1503, 6353): ('\nHis oration to his army.\n', 1),
 (1513, 124): ('\nTHE PROLOGUE\n\n\n Enter Chorus.\n\nCHORUS.\nTwo households, both alike in dignity,\n', 16),
 (1513, 1144): ('\n Musicians waiting. Enter Servants.\n', 1),
 (1513, 1430): ('\n\nCHORUS.\nNow old desire doth in his deathbed lie,\n', 2),
 (1513, 1530): ('\n Juliet appears above at a window.\n', 1),
 (1513, 2288): ('\nROMEO. Nurse, commend me to thy lady and mistress. I protest unto\n', 1),
 (1513, 5107): ('\nTHIRD WATCH. Here is a Friar that trembles, sighs, and weeps.\n', 1),
 (1521, 140): ('\nPROLOGUE.\n\n Enter Chorus.\n\nCHORUS.\n', 12),
 (1521, 734): ('\n\nCHORUS.\nNow all the youth of England are on fire,\n', 2),
 (1521, 1124): ('\nGREY, SCROOP.\n', 1),
 (1521, 1573): ('\n\nCHORUS.\nThus with imagin’d wing our swift scene flies,\n', 2),
 (1521, 1859): ('\n'
                ' The Governor and some citizens on the walls; the English forces below.\n'
                ' Enter King Henry and his train.\n',
                1),
 (1521, 2315): ('\n'
                'cruelty play for a kingdom, the gentler gamester is the soonest winner.\n'
                '\n'
                ' Tucket. Enter Montjoy.\n'
                '\n'
                'MONTJOY.\n',
                74),
 (1521, 2683): ('\n\nCHORUS.\nNow entertain conjecture of a time\n', 2),
 (1521, 3436): ('\nYou know your places. God be with you all!\n\n Tucket. Enter Montjoy.\n\nMONTJOY.\n', 45),
 (1521, 4261): ('\n\nCHORUS.\nVouchsafe to those that have not read the story,\n', 2),
 (1521, 4945): ('\nEPILOGUE.\n\n Enter Chorus.\n\nCHORUS.\n', 12),
 (1522, 1946): ('\n'
                'A crowd of people in the street leading to the Capitol. Flourish. Enter\n'
                'Caesar, Brutus, Cassius, Casca, Decius, Metellus, Trebonius, Cinna,\n'
                'Antony, Lepidus, Artemidorus, Publius, Popilius and the Soothsayer.\n',
                1),
 (1522, 1983): ('\nCaesar enters the Capitol, the rest following. All the Senators rise.\n', 1),
 (1522, 3769): ('\nTITINIUS and MESSALA.\n', 1),
 (1522, 3922): ('\n\nVARRO. CLAUDIUS.\nDid we, my lord?\n', 2),
 (1522, 3939): ('\n\nVARRO. CLAUDIUS.\nIt shall be done, my lord.\n', 2),
 (1522, 4596): ('\n[_Alarums. Cry within, “Fly, fly, fly!”._]\n', 1),
 (1524, 236): ('\nBARNARDO\n', 1),
 (1524, 487): ('\nCORNELIUS and VOLTEMAND.\n', 1),
 (1524, 787): ('\n\nMARCELLUS and BARNARDO.\nWe do, my lord.\n', 2),
 (1524, 793): ('\nBoth.\n', 1),
 (1524, 838): ('\n\nMARCELLUS and BARNARDO.\nLonger, longer.\n', 2),
 (1524, 1434): ('\n\nHORATIO and MARCELLUS.\n[_Within._] My lord, my lord.\n', 2),
 (1524, 1479): ('\n\nHORATIO and MARCELLUS.\nAy, by heaven, my lord.\n', 2),
 (1524, 1524): ('\n\nHORATIO and MARCELLUS.\nMy lord, we will not.\n', 2),
 (1524, 2300): ('\n\nROSENCRANTZ and GUILDENSTERN.\nWe’ll wait upon you.\n', 2),
 (1524, 3132): ('\n\nROSENCRANTZ and GUILDENSTERN.\nWe will, my lord.\n', 2),
 (1524, 3195): ('\n'
                'Danish march. A flourish. Enter King, Queen, Polonius, Ophelia,\n'
                'Rosencrantz, Guildenstern and others.\n',
                1),
 (1524, 3294): ('\n'
                '_Enter a King and a Queen very lovingly; the Queen embracing him and he\n'
                'her. She kneels, and makes show of protestation unto him. He takes her\n'
                'up, and declines his head upon her neck. Lays him down upon a bank of\n'
                'flowers. She, seeing him asleep, leaves him. Anon comes in a fellow,\n'
                'takes off his crown, kisses it, pours poison in the King’s ears, and\n'
                'exits. The Queen returns, finds the King dead, and makes passionate\n'
                'action. The Poisoner with some three or four Mutes, comes in again,\n'
                'seeming to lament with her. The dead body is carried away. The Poisoner\n'
                'woos the Queen with gifts. She seems loth and unwilling awhile, but in\n'
                'the end accepts his love._\n',
                1),
 (1524, 3528): ('\n\nAll.\nLights, lights, lights.\n', 2),
 (1524, 3805): ('\n\nROSENCRANTZ and GUILDENSTERN.\nWe will haste us.\n', 2),
 (1524, 3896): ('\nThe King rises and advances.\n', 1),
 (1524, 4362): ('\n\nROSENCRANTZ and GUILDENSTERN.\n[_Within._] Hamlet! Lord Hamlet!\n', 2),
 (1524, 4880): ('\nDanes.\n', 1),
 (1524, 5902): ('\n\nAll.\nGentlemen!\n', 2),
 (1524, 6584): ('\nOSRIC and LORDS.\n', 1),
 (1530, 3332): ('\nProvost returns.\n', 1),
 (1530, 3975): ('\nANGELO and ESCALUS.\n', 1),
 (1531, 214): ('\nBrabantio appears above at a window.\n', 1),
 (1531, 594): ('\nThe Duke and Senators sitting at a table; Officers attending.\n', 1),
 (1531, 607): ('\nSECOND SENATOR\n', 1),
 (1531, 715): ('\nDUKE and SENATORS.\n', 1),
 (1531, 1291): ('\n[_Within._] A sail, a sail, a sail!\n', 1),
 (1531, 1380): ('\n[_Within._] A sail, a sail!\n', 1),
 (1531, 1980): ('\n[_Cry within_: “Help! help!”]\n', 1),
 (1531, 5494): ('\nDesdemona in bed asleep; a light burning.\n', 1),
 (1531, 6056): ('\nOTHELLO\n', 1),
 (1532, 385): ('\nALBANY and CORNWALL.\n', 1),
 (1532, 964): ('\n Horns within. Enter King\nLear, Knights and Attendants.\n', 1),
 (1532, 2853): ('\n A storm with thunder and lightning. Enter Kent and a Gentleman,\nseverally.\n', 1),
 (1532, 2940): ('\n Storm continues. Enter Lear\nand Fool.\n', 1),
 (1532, 3112): ('\n Storm continues. Enter Lear,\nKent and Fool.\n', 1),
 (1532, 5050): ('\nLear on a bed, asleep, soft\nmusic playing; Physician, Gentleman and others\nattending.\n',
                1),
 (1532, 5358): ('\n As they are going out, enter Edgar disguised.\n', 1),
 (1532, 5693): ('\n Third trumpet. Trumpet answers within. Enter Edgar, armed, preceded by\n a trumpet.\n', 1),
 (1532, 5927): ('\n The bodies of Goneril and\nRegan are brought in.\n', 1),
 (1533, 794): ('\n Hautboys. Servants of Macbeth attending.\n', 1),
 (1533, 856): ('\n'
               ' Hautboys and torches. Enter, and pass over, a Sewer and divers\n'
               ' Servants with dishes and service. Then enter Macbeth.\n',
               1),
 (1533, 1384): ('\nMACBETH, LENNOX.\n', 1),
 (1533, 1690): ('\n'
                ' Sennet sounded. Enter Macbeth as King, Lady Macbeth as Queen; Lennox,\n'
                ' Ross, Lords, and Attendants.\n',
                1),
 (1533, 2107): ('\n A banquet prepared. Enter Macbeth, Lady Macbeth, Ross, Lennox, Lords\n and Attendants.\n',
                1),
 (1533, 2184): ('\n The Ghost of Banquo rises, and sits in Macbeth’s place.\n', 1),
 (1533, 2297): ('\n Ghost rises again.\n', 1),
 (1533, 2444): ('\n [_Music and song within, “Come away, come away” &c._]\n', 1),
 (1533, 2604): ('\n [_Music and a song: “Black Spirits,” &c._]\n', 1),
 (1533, 3033): ('\n [_Dies. Exit Lady Macduff, crying “Murder!” and pursued by the\n Murderers._]\n', 1),
 (1533, 3968): ('\n Alarums. Enter Macbeth.\n', 1),
 (1533, 4011): ('\n Alarums. Enter Macduff.\n', 1),
 (1533, 4112): ('\n'
                ' Retreat. Flourish. Enter, with drum and colours, Malcolm, old Siward,\n'
                ' Ross, Thanes and Soldiers.\n',
                1),
 (1540, 97): ('\nSCENE I. On a ship at sea; a tempestuous noise of thunder and lightning\nheard.\n', 1),
 (1540, 227): ('\n'
               '_A confused noise within: _“Mercy on us!”—\n'
               '“We split, we split!”—“Farewell, my wife and children!”—\n'
               '“Farewell, brother!”—“We split, we split, we split!”\n',
               1),
 (1540, 909): ('\nARIEL’S SONG.\n', 1),
 (1540, 919): ('\n'
               '    Burden dispersedly. _Bow-wow.\n'
               'The watch dogs bark._\n'
               '    [Burden dispersedly.] _Bow-wow.\n'
               'Hark, hark! I hear\n'
               'The strain of strutting chanticleer\n'
               '    Cry cock-a-diddle-dow._\n',
               1),
 (1540, 1774): ('\n Music. Re-enter Ariel, invisible.\n', 1),
 (1540, 2620): ('\n'
                ' Solemn and strange music: and Prospero above, invisible. Enter several\n'
                ' strange Shapes, bringing in a banquet: they dance about it with gentle\n'
                ' actions of salutation; and inviting the King &c., to eat, they depart.\n',
                1),
 (1540, 2900): ('\n A Masque. Enter Iris.\n', 1),
 (1540, 3066): ('\nFERDINAND, MIRANDA.\n', 1),
 (1540, 3130): ('\n Prospero and Ariel remain invisible. Enter Caliban, Stephano and\n Trinculo all wet.\n', 1),
 (1540, 3236): ('\n'
                ' A noise of hunters heard. Enter divers Spirits, in shape of dogs and\n'
                ' hounds, and hunt them about; Prospero and Ariel setting them on.\n',
                1),
 (1540, 3399): ('\n Ariel re-enters, singing, and helps to attire Prospero.\n', 1),
 (1540, 3401): ('\nARIEL\n', 1),
 (1540, 3538): ('\nHere Prospero discovers Ferdinand and Miranda playing at chess.\n', 1)}

CLASSES = ('front_matter','act_heading','scene_heading','section_heading','speaker_label','speech','direction_bracketed','direction_bare','song_heading','sonnet_heading','sonnet_line','back_matter','direction_with_speech','orphan')
KEEP = {'speaker_label','speech','sonnet_line'}
LABEL = re.compile(r"[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ ’'.-]*\.")
ACT = re.compile(r'ACT ([IVX]+)')
SCENE = re.compile(r' ?SCENE ([IVX]+)\. .+')
def roman(n):
    out=''
    for v,c in ((100,'C'),(90,'XC'),(50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')):
        q,n=divmod(n,v); out+=c*q
    return out

def classify(n,pin):
    work,h,size,start,end=pin
    path=BASE/f'data/raw/pg{n}.txt'; raw=path.read_bytes()
    if len(raw)!=size or raw.count(b'\r\n')!=raw.count(b'\n'): raise ValueError(f'{n}: byte size or CRLF')
    s=load_pinned(path,h,BASE/'fetch.sh'); lo,hi=envelope(s)
    ls=s.split('\n'); offsets=[0]
    for line in ls[:-1]: offsets.append(offsets[-1]+len(line)+1)
    def line_at(p): return bisect_right(offsets,p)
    if (line_at(lo),line_at(hi))!=(start,end): raise ValueError(f'{n}: envelope lines')
    def block(a,b): return '\n'.join(ls[a-1:b])
    def record(a,b,**kw): return dict(lines=[a,b],text=block(a,b),**kw)
    def locate(a,b,marker):
        context, delta = EXACT_CONTEXT[n,a]
        p=unique(s,context)+delta
        if p!=offsets[a-1] or s[p:p+len(marker)]!=marker or block(a,b)!=marker:
            raise ValueError(f'{n}:{a}: marker mismatch')
        return p
    ledger=Ledger(s); ledger.add(0,lo,'gutenberg_header'); ledger.add(hi,len(s),'gutenberg_footer')
    overrides={}; exceptions=[]; special=[]
    for a,b,k,marker in EXCEPTIONS.get(n,[])+MECHANICAL.get(n,[]):
        p=locate(a,b,marker); exceptions.append(record(a,b,exception=k,exact_context=EXACT_CONTEXT[n,a][0],status='PENDING' if (a,b,k,marker) in MECHANICAL.get(n,[]) else 'authorised'))
        if k in ('S1','S2','dumb_show','extra_bare','direction_with_speech','within_conditional'):
            if k=='within_conditional':
                # Both pinned occurrences start a new block after a blank.
                # If that layout changes, fail rather than assume attribution.
                if ls[a-2].strip(): raise ValueError(f'{n}:{a}: conditional layout changed')
                exceptions[-1]['decision']='whole line stripped; not inside labelled speech block'
            cat='direction_with_speech' if k in ('S1','S2','direction_with_speech','within_conditional') else 'direction_bare'
            ledger.add(p,p+len(marker),cat); special.append((p,p+len(marker)))
            for i in range(a,b+1): overrides[i]=cat
        elif k=='scene_wrap': overrides[b]='scene_heading'
        elif k=='label': overrides[a]='speaker_label'
        elif k=='inline_label': overrides[a]='inline_label'
        elif k=='S3':
            for i in (a,a+2):
                text=ls[i-1]; marker2='Burden dispersedly.' if i==a else '[Burden dispersedly.]'
                q=unique(text,marker2)+offsets[i-1]; ledger.add(q,q+len(marker2),'direction_bare' if i==a else 'direction_bracketed'); special.append((q,q+len(marker2)))
            for i in range(a,b+1): overrides[i]='speech'
    # Standalone chorus sections have a printed voice-bearing heading, not a
    # repeated speaker label. The named Ariel song has a printed voice too.
    section_voice_lines={1513:[1430],1521:[734,1573,2683,4261]}.get(n,[])
    for i in section_voice_lines:
        locate(i,i,'CHORUS.')
        exceptions.append(record(i,i,exception='section_voice',status='authorised_by_section_keep_rule',speaker='CHORUS.'))
    if n==1540:
        locate(909,909,'ARIEL’S SONG.')
        exceptions.append(record(909,909,exception='named_song_voice',status='authorised_by_S3',speaker='ARIEL.'))
    # Headings / front matter first, independently of block parser.
    if n==1041:
        first=line_at(unique(s,'\nI\n',lo,hi)+1)
        if first!=35: raise ValueError('sonnet start line')
    else:
        dp=[i for i in range(start+1,end) if ls[i-1].strip()=='Dramatis Personæ']
        if len(dp)!=1: raise ValueError(f'{n}: cast marker')
        first=next(i for i in range(dp[0]+1,end) if ACT.fullmatch(ls[i-1]) or ls[i-1] in ('THE PROLOGUE','PROLOGUE.'))
    byline=line_at(unique(s,'\nby William Shakespeare\n',lo,hi)+1)
    if n!=1041:
        contents=line_at(unique(s,'\nContents\n',lo,hi)+1)
        cast=dp[0]
        settings=[i for i in range(cast+1,first) if re.match(r'SCENE[.:]',ls[i-1])]
        if len(settings)!=1: raise ValueError(f'{n}: setting marker')
        setting=settings[0]
    def front_category(i):
        if n==1041 or i<contents: return 'byline' if i==byline else 'title'
        if i<cast: return 'contents'
        if i==cast: return 'dramatis_personae'
        return 'cast_list' if i<setting else 'setting'
    classes={}; parts={}; headings=[]; scene_headings=[]; acts={}; act=None; scene=None; speaker=None; labels=Counter(); detached=[]; inline=[]; unknown=[]; sonnets={}; sonnet_headings=[]; sonnet=0
    # Balanced scan with source offsets, excluding authorised whole blocks and S3 spans.
    brackets=[]; p=offsets[first-1]
    while p<hi:
        if s[p]=='[':
            if any(a<=p<b for a,b in special): p=next(b for a,b in special if a<=p<b); continue
            b=balanced(s,p,'[',']',hi); brackets.append((p,b)); ledger.add(p,b,'direction_bracketed')
            if not (s[p:b].startswith('[_') and s[p:b].endswith(('_]','_.]'))): unknown.append(record(line_at(p),line_at(b-1),reason='nonstandard bracket span',span=s[p:b]))
            p=b
        else: p+=1
    masked={}
    for a,b in brackets+special:
        for i in range(line_at(a),line_at(b-1)+1): masked.setdefault(i,[]).append((max(a,offsets[i-1])-offsets[i-1],min(b,offsets[i-1]+len(ls[i-1]))-offsets[i-1]))
    def residual(i):
        t=ls[i-1]; mask=masked.get(i,[])
        return ''.join(c for j,c in enumerate(t) if not any(a<=j<b for a,b in mask))
    def strip_line(i,cat):
        t=ls[i-1]; a=offsets[i-1]; pos=0
        for x,y in sorted(masked.get(i,[]))+[(len(t),len(t))]:
            if x>pos: ledger.add(a+pos,a+x,cat)
            pos=max(pos,y)
    def setclass(i,c):
        classes[i]=c
        if c not in KEEP and c not in ('direction_with_speech','direction_bracketed'): strip_line(i,c)
    direct=False; in_block=False; section=None; bare_block=False; detached_active=False; song=False; continuations=[]; credits={}; orphan_blocks=[]; detached_kind=None; section_text=[]; heading_voice=False
    for i in range(start+1,end):
        t=ls[i-1]; v=residual(i); z=t.strip()
        if not z:
            if in_block:
                song=False
                if detached_kind=='section_verse': heading_voice=False
            direct=False; in_block=False; bare_block=False; detached_active=False; detached_kind=None
            continue
        if i<first:
            classes[i]='front_matter'; strip_line(i,front_category(i)); continue
        if n==1041:
            if re.fullmatch('[IVXLC]+',z):
                sonnet+=1
                if z!=roman(sonnet): raise ValueError(f'{n}:{i}: sonnet order')
                sonnets[sonnet]=0; sonnet_headings.append(record(i,i,number=sonnet)); setclass(i,'sonnet_heading')
            else: sonnets[sonnet]+=1; setclass(i,'sonnet_line')
            continue
        k=overrides.get(i); a=ACT.fullmatch(t); sc=SCENE.fullmatch(t)
        if a:
            act=a[1]; acts[act]=[]; scene=None; speaker=None; section=None; heading_voice=False; song=False; setclass(i,'act_heading'); direct=False; in_block=False; bare_block=False; continue
        if sc or k=='scene_heading':
            if sc:
                scene=sc[1]; acts[act].append(scene); speaker=None; section=None; heading_voice=False; song=False
                scene_headings.append(record(i,i+1 if overrides.get(i+1)=='scene_heading' else i,act=act,scene=scene))
            setclass(i,'scene_heading'); direct=False; continue
        if z in ('THE PROLOGUE','PROLOGUE.','EPILOGUE','EPILOGUE.') and not (n==1524 and i==3332) or z=='CHORUS.' and scene is None and section is None:
            scene=None; section=z; headings.append(record(i,i,act=act)); heading_voice=i in section_voice_lines; speaker='CHORUS.' if heading_voice else None; song=False; setclass(i,'section_heading'); direct=False; in_block=False; bare_block=False; continue
        if z in ('SONG','ARIEL’S SONG.'):
            setclass(i,'song_heading'); direct=False; in_block=False; song=True
            if n==1540 and i==909: speaker='ARIEL.'
            continue
        if k in ('direction_with_speech','direction_bare'): setclass(i,k); direct=False; in_block=False; detached_active=False; detached_kind=None; continue
        if not v.strip(): setclass(i,'direction_bracketed'); direct=False; in_block=False; detached_active=False; detached_kind=None; continue
        if k in ('speaker_label','inline_label') or (LABEL.fullmatch(t) and not in_block):
            label=t.split('. ',1)[0]+'.' if k=='inline_label' else t
            speaker=label; song=False; heading_voice=False; bare_block=False; detached_active=False; detached_kind=None; labels[label]+=1; setclass(i,'speaker_label'); direct=True; in_block=True
            if k=='inline_label':
                parts[i]=[dict(classification='speaker_label',text=label),dict(classification='speech',text=t[len(label):],speaker=label)]
                if ''.join(part['text'] for part in parts[i])!=t: raise ValueError(f'{n}:{i}: inline label loss')
            continue
        # Only classify a lexicon direction at the start of a detached block.
        if not direct and not in_block and not bare_block and first_word(t) in BARE_WORDS and not song and k!='speech':
            bare_block=True
        if bare_block:
            setclass(i,'direction_bare'); continue
        if not direct and not in_block:
            detached_active=True
            detached_kind='section_verse' if heading_voice else ('song_or_letter' if (song or t.startswith('  ') or z.startswith('_') or k=='speech') else 'continuation')
        credit=speaker or 'ORPHAN'
        if k=='speech' and n==1540:
            if speaker!='ARIEL.': raise ValueError(f'{n}:{i}: S3 speaker mismatch')
        if detached_active and detached_kind=='continuation' and not speaker:
            setclass(i,'orphan')
            if orphan_blocks and orphan_blocks[-1]['lines'][1]==i-1:
                orphan_blocks[-1]=record(orphan_blocks[-1]['lines'][0],i,speaker='ORPHAN')
            else: orphan_blocks.append(record(i,i,speaker='ORPHAN'))
        else:
            setclass(i,'speech'); credits[i]=credit
        if detached_active:
            target=detached if detached_kind=='song_or_letter' else section_text if detached_kind=='section_verse' else continuations
            if target and target[-1]['lines'][1]==i-1 and target[-1]['speaker']==credit:
                target[-1]=record(target[-1]['lines'][0],i,speaker=credit)
            else: target.append(record(i,i,speaker=credit))
        in_block=True
    if n!=1041 and (list(acts)!=['I','II','III','IV','V'] or any(v!=[roman(i) for i in range(1,len(v)+1)] for v in acts.values())): raise ValueError(f'{n}: act/scene sequence')
    if n==1041 and (len(sonnets)!=154 or any(v!={99:15,126:12}.get(k,14) for k,v in sonnets.items())): raise ValueError('sonnet counts')
    for a,b in brackets:
        if any(classes.get(i)=='speech' for i in range(line_at(a),line_at(b-1)+1)): inline.append(dict(lines=[line_at(a),line_at(b-1)],text=s[a:b]))
    if n==1540: inline.append(dict(lines=[921,921],text='[Burden dispersedly.]')); inline.sort(key=lambda x:x['lines'])
    bare=[]
    for i,c in classes.items():
        if c=='direction_bare':
            if bare and bare[-1]['lines'][1]==i-1: bare[-1]=record(bare[-1]['lines'][0],i)
            else: bare.append(record(i,i))
    if n==1540: bare.append(dict(lines=[919,919],text='Burden dispersedly.',inline=True)); bare.sort(key=lambda x:x['lines'])
    for entry in bare: entry['first_word']=first_word(entry['text'])
    whole_directions=[dict(e,category='direction_with_speech') for e in exceptions if e['exception'] in ('S1','S2','direction_with_speech','within_conditional')]
    # Review lexical direction candidates inside labelled/retained speech. No
    # speculative stripping: the design chat can inspect the exact source line.
    for i,c in classes.items():
        if c=='speech' and first_word(residual(i)) in BARE_WORDS:
            unknown.append(record(i,i,reason='direction lexicon word inside speech; retained, review',speaker=credits.get(i)))

    # An indented signature or italic passage may appear after the first line
    # of a detached block. Register the whole block with the letters/songs.
    late_detached=[e for e in continuations if any(t.startswith('  ') or t.lstrip().startswith('_') for t in e['text'].split('\n'))]
    detached.extend(late_detached); detached.sort(key=lambda e:e['lines'])
    continuations=[e for e in continuations if e not in late_detached]
    for entry in continuations:
        entry['first_15_words']=' '.join(' '.join(residual(i) for i in range(entry['lines'][0],entry['lines'][1]+1)).split()[:15])
        del entry['text']
    unknown.extend(dict(e,reason='ORPHAN continuation; withheld pending decision') for e in orphan_blocks)
    for entry in detached:
        if entry['speaker']=='ORPHAN': unknown.append(dict(entry,reason='ORPHAN song/letter; text retained provisionally, attribution unresolved'))
    for a,b in brackets:
        if any(q in s[a:b] for q in ('“','”','‘','"')): unknown.append(record(line_at(a),line_at(b-1),reason='quoted words inside bracketed direction; review',span=s[a:b]))

    if set(classes)!={i for i in range(start+1,end) if ls[i-1].strip()}: raise ValueError('coverage')
    ledger.check_overlap(); stripped=sum(nc(s[a:b]) for a,b,r in ledger if lo<=a and b<=hi)
    kept=sum(nc(residual(i)) for i,c in classes.items() if c in KEEP)
    total=nc(s[lo:hi]); diff=total-kept-stripped
    if diff: raise ValueError(f'{n}: conservation {diff}')
    return dict(work=work,source_sha256=h,counts={c:sum(v==c for v in classes.values()) for c in CLASSES},acts=acts,scene_headings=scene_headings,section_headings=headings,speaker_labels=dict(labels),named_speakers={label:re.split(r' and |, |\. ',label.rstrip('.')) for label in labels},direction_bare=bare,direction_with_speech=whole_directions,section_verse=section_text,detached_text=detached,inline_brackets=inline,inline_count=len(inline),inline_first_20=inline[:20],exceptions=exceptions,review=unknown,periodless_and_varro=[e for e in exceptions if e['exception']=='label' and (not e['text'].endswith('.') or e['text']=='VARRO. CLAUDIUS.')],sonnet_headings=sonnet_headings,sonnet_line_counts=sonnets,continuations=continuations,continuation_count=len(continuations),orphan_blocks=orphan_blocks,bare_lexicon=sorted(BARE_WORDS),scoped_lexicon_extensions=SCOPED_EXTENSIONS,scenes_per_act={a:len(v) for a,v in acts.items()},continuation_orphan_count=len(orphan_blocks),conservation=dict(envelope=total,kept=kept,stripped=stripped,difference=diff),lines=[dict(line=i,classification=c,**({'parts':parts[i]} if i in parts else {}),**({'speaker':credits[i]} if i in credits else {})) for i,c in classes.items()],ledger=[dict(r,start=a,end=b) for a,b,r in ledger])

# Stage B: the classifier above is frozen. Its serialised result must reproduce
# the reviewed Stage A register before any settlement is permitted.
BASELINE_SHA = '3deebbbd382066da3b805f4586b99ec3d70beaae6cd7a3c2d7b5022dae744dc2'
ORDER = (1524,1533,1531,1532,1522,1503,1521,1530,1513,1540,1041)
SETTLEMENTS = {
    1513: {1430: ('section_heading','CHORUS.','CHORUS')},
    1521: {i: ('section_heading','CHORUS.','CHORUS') for i in (734,1573,2683,4261)},
    1540: {909: ('song_heading','ARIEL’S SONG.','ARIEL')},
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def payload(obj):
    return (json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def norm(text):
    return ' '.join(text.split())


def slug(work):
    return work.lower().replace(' ','_')


def residual_lines(source, ledger):
    """Return raw LF lines with the exact registered spans removed.

    Use source offsets, not the spelling of a stage direction. Identical words
    in a different source position are not removed by this operation.
    """
    lines=source.split('\n'); offset=0; j=0; out={}
    for i,line in enumerate(lines,1):
        end=offset+len(line)
        while j<len(ledger) and ledger[j]['end']<=offset:
            j+=1
        cursor=offset; k=j; pieces=[]
        while k<len(ledger) and ledger[k]['start']<end:
            entry=ledger[k]
            a=max(cursor,entry['start']); b=min(end,entry['end'])
            if cursor<a: pieces.append(source[cursor:a])
            cursor=max(cursor,b); k+=1
        if cursor<end: pieces.append(source[cursor:end])
        out[i]=''.join(pieces)
        offset=end+1
    return out


def settle(n,r,source):
    """Exactly six printed headings become retained labels; no other span changes."""
    changes=[]; old_counts=r['counts'].copy(); old_conservation=r['conservation'].copy()
    old_ledger=list(r['ledger']); old_residual=residual_lines(source,old_ledger)
    old_lines={x['line']:x['classification'] for x in r['lines']}
    expected_counts=old_counts.copy()
    for i,(category,marker,name) in SETTLEMENTS.get(n,{}).items():
        context,delta=EXACT_CONTEXT[n,i]
        p=unique(source,context)+delta
        require(source[p:p+len(marker)]==marker and source.count('\n',0,p)+1==i,
                f'{n}:{i}: settlement marker mismatch')
        matches=[e for e in r['ledger'] if e['start']==p and e['end']==p+len(marker) and e['category']==category]
        require(len(matches)==1 and old_lines[i]==category, f'{n}:{i}: settlement ledger/class mismatch')
        r['ledger'].remove(matches[0])
        row=next(x for x in r['lines'] if x['line']==i)
        row['classification']='speaker_label'
        r['speaker_labels'][marker]=r['speaker_labels'].get(marker,0)+1
        r['named_speakers'][marker]=[name]
        expected_counts[category]-=1; expected_counts['speaker_label']+=1
        changes.append(dict(line=i,text=marker,old_class=category,new_class='speaker_label',
                            named_speakers=[name],removed_ledger_span=matches[0]))
    r['counts']={c:sum(x['classification']==c for x in r['lines']) for c in CLASSES}
    require(r['counts']==expected_counts,f'{n}: unauthorised class delta')
    require(sum(r['speaker_labels'].values())==r['counts']['speaker_label'],f'{n}: speaker label census')
    require([e for e in old_ledger if e not in [c['removed_ledger_span'] for c in changes]]==r['ledger'],
            f'{n}: unexpected ledger delta')
    residual=residual_lines(source,r['ledger'])
    changed={i for i in old_residual if old_residual[i]!=residual[i]}
    require(changed==set(SETTLEMENTS.get(n,{})),f'{n}: additional retained lines changed: {changed}')
    for c in changes:
        i=c['line']; require(not old_residual[i].strip() and residual[i]==c['text'],f'{n}:{i}: not a pure label addition')
    new_chars=sum(nc(c['text']) for c in changes)
    lo,hi=envelope(source)
    stripped=sum(e['non_whitespace_chars'] for e in r['ledger'] if lo<=e['start'] and e['end']<=hi)
    kept=sum(nc(residual[x['line']]) for x in r['lines'] if x['classification'] in KEEP)
    total=nc(source[lo:hi]); diff=total-kept-stripped
    require((total,kept,stripped,diff)==(old_conservation['envelope'],old_conservation['kept']+new_chars,
            old_conservation['stripped']-new_chars,0),f'{n}: settlement conservation')
    r['conservation']=dict(envelope=total,kept=kept,stripped=stripped,difference=diff)
    r['settlements']=changes
    for e in r['exceptions']:
        if e['status']=='PENDING': e['status']='authorised_by_stage_b'
    # This is a metadata-only settlement: no printed label is invented.
    for row in r['lines']:
        if row.get('speaker')=='ORPHAN':
            require(n==1530 and 3013<=row['line']<=3020,f'{n}:{row["line"]}: unexpected orphan')
            row['speaker']=None
    for e in r['detached_text']:
        if e['speaker']=='ORPHAN':
            require(n==1530 and e['lines']==[3013,3020],'unexpected orphan block')
            e['speaker']=None
    for e in r['review']:
        if e.get('speaker')=='ORPHAN':
            e['speaker']=None; e['decision']='retain without a speaker; authorised Stage B'
        else:
            e['decision']='retain as registered; authorised Stage B'
    return residual


def render(n,r,source,residual):
    """Render units and speeches; all speech continuation lines join their label."""
    work=r['work']; units=[]; unit=None; para=None; act=None
    boundaries={}
    for h in r['scene_headings']:
        num=next(k for k in range(1,30) if roman(k)==h['scene'])
        boundaries[h['lines'][0]]=(f'{h["act"]}.{num}',h['act'],str(num),'scene')
    for h in r['section_headings']:
        label='Prologue' if 'PROLOGUE' in h['text'] else 'Epilogue' if 'EPILOGUE' in h['text'] else f'Act {h["act"]}, Chorus'
        boundaries[h['lines'][0]]=(label,None,label,'section')
    for h in r['sonnet_headings']:
        boundaries[h['lines'][0]]=(str(h['number']),None,str(h['number']),'sonnet')
    expected_units=len(boundaries)
    for row in r['lines']:
        i=row['line']; c=row['classification']; text=residual[i]
        if c=='act_heading': unit=None; para=None
        if i in boundaries:
            label,book,section,kind=boundaries[i]
            unit=dict(unit_id=f'{slug(work)}-{len(units)+1:03d}',label=label,book=book,section=section,kind=kind,paragraphs=[])
            units.append(unit); para=None
        if c not in KEEP:
            require(not text.strip(),f'{n}:{i}: excluded line survived ledger')
            continue
        require(unit is not None and text.strip(),f'{n}:{i}: retained line without unit or text')
        if c=='speaker_label':
            label=row['parts'][0]['text'] if 'parts' in row else text.strip()
            require(label in r['named_speakers'],f'{n}:{i}: label not in register: {label}')
            if 'parts' in row:
                require(''.join(p['text'] for p in row['parts'])==text,f'{n}:{i}: inline label lost text')
                body=[label,row['parts'][1]['text'].lstrip()]
            else: body=[text]
            para=dict(label=label,named_speakers=r['named_speakers'][label],lines=[i],body=body)
            unit['paragraphs'].append(para)
        elif c=='sonnet_line':
            require(n==1041,f'{n}:{i}: sonnet line in play')
            if para is None:
                para=dict(label=None,named_speakers=[],lines=[],body=[]); unit['paragraphs'].append(para)
            para['lines'].append(i); para['body'].append(text)
        else:
            credit=row.get('speaker')
            if credit is None:
                require(n==1530 and 3013<=i<=3020,f'{n}:{i}: uncredited speech')
                if para is None or para['label'] is not None:
                    para=dict(label=None,named_speakers=[],lines=[],body=[]); unit['paragraphs'].append(para)
            else:
                require(para is not None and para['label'] is not None,f'{n}:{i}: speech without printed label ({credit})')
                expected='ARIEL.' if para['label']=='ARIEL’S SONG.' else para['label']
                require(credit==expected,f'{n}:{i}: credit mismatch {credit} vs {expected}')
            para['lines'].append(i); para['body'].append(text)
    require(len(units)==expected_units and all(u['paragraphs'] for u in units),f'{n}: unit coverage')
    bodies=[]; clean_units=[]; unit_report=[]; orphan_count=0
    for u in units:
        rendered=[]; paragraphs=[]
        for j,p in enumerate(u['paragraphs'],1):
            body='\n'.join(p['body']).strip('\n')
            require(body.strip() and '\n\n' not in body,f'{n}: empty or nested paragraph {u["label"]}:{j}')
            if n!=1041:
                if p['label'] is None:
                    require(n==1530 and p['lines']==list(range(3013,3021)) and u['label']=='IV.1','orphan song boundary')
                    orphan_count+=1
                else: require(body.split('\n',1)[0].strip()==p['label'],f'{n}: missing printed label')
            else: require(len(p['body'])=={99:15,126:12}.get(int(u['section']),14),'sonnet line count')
            bodies.append(body); rendered.append(f'[[paragraph {j}]]\n'+body)
            paragraphs.append(dict(number=j,label=p['label'],named_speakers=p['named_speakers'],source_lines=p['lines'],words=len(body.split())))
        locator=f'{work}, {u["label"]}'
        clean_units.append(f'[[unit {u["unit_id"]} | {locator}]]\n\n'+'\n\n'.join(rendered))
        unit_report.append(dict(unit_id=u['unit_id'],label=u['label'],book=u['book'],section=u['section'],kind=u['kind'],paragraphs=paragraphs,words=sum(p['words'] for p in paragraphs)))
    require(orphan_count==(1 if n==1530 else 0),f'{n}: orphan count')
    clean='\n\n'.join(clean_units)+'\n'; body='\n\n'.join(bodies)
    # Compare against settled Stage A line stream, independently of paragraph grouping.
    kept='\n'.join(residual[x['line']] for x in r['lines'] if x['classification'] in KEEP)
    require(norm(kept)==norm(body),f'{n}: text changed by rendering')
    require(nc(body)==r['conservation']['kept'],f'{n}: rendered character count')
    # Independent ledger-complement check: every non-whitespace character in the
    # source is either in an excluded span or in the body, in source order.
    cursor=0; complement=[]; category_counts=Counter(); category_chars=Counter()
    for e in r['ledger']:
        a,b=e['start'],e['end']; require(cursor<=a<b<=len(source),f'{n}: ledger overlap/bounds')
        require(nc(source[a:b])==e['non_whitespace_chars'],f'{n}: ledger character count')
        complement.append(source[cursor:a]); cursor=b
        category_counts[e['category']]+=1; category_chars[e['category']]+=e['non_whitespace_chars']
    complement.append(source[cursor:]); full_stripped=sum(category_chars.values())
    require(''.join(c for c in ''.join(complement) if not c.isspace())==''.join(c for c in body if not c.isspace()),f'{n}: ledger complement mismatch')
    require(nc(source)==nc(body)+full_stripped,f'{n}: whole-source conservation')
    # Directions are exact lines, with whitespace normalised for the gate.
    forbidden={norm(t) for e in r['direction_bare']+r['direction_with_speech'] for t in e['text'].splitlines() if t.strip()}
    # Also check standalone bracketed direction lines and each category's
    # unambiguous source markers. Repeated strings (e.g. CHORUS. as both
    # heading and label) are guarded by the ledger-complement proof instead.
    forbidden.update(norm(source[e['start']:e['end']]) for e in r['ledger'] if e['category']=='direction_bracketed')
    body_lines={norm(t) for t in body.splitlines() if t.strip()}
    collisions=sorted(forbidden & body_lines)
    require(not collisions,f'{n}: retained direction text {collisions}')
    require(not ('[' in body or ']' in body),f'{n}: retained bracket')
    # Every strip category has a textual contamination gate. Choose exact
    # normalised line terms from its ledger, excluding strings already present
    # in the SETTLED source line stream (e.g. a cast name also spoken in the
    # play). This reference stream is independent of the rendered body. The
    # ledger-complement check above guards all positions, including repeated
    # strings that cannot safely be tested as global text terms.
    reference_lines={norm(t) for t in kept.splitlines() if t.strip()}
    for row in r['lines']:
        for part in row.get('parts',[]):
            if part['text'].strip(): reference_lines.add(norm(part['text']))
    terms_by_category={cat:set() for cat in category_counts}
    for e in r['ledger']:
        terms_by_category[e['category']].update(norm(t) for t in source[e['start']:e['end']].splitlines() if t.strip())
    category_gates={}
    for cat,terms in terms_by_category.items():
        safe=terms-reference_lines
        require(bool(safe),f'{n}: no unambiguous contamination term for {cat}')
        hits=sorted(safe & body_lines)
        require(not hits,f'{n}: {cat} contamination: {hits}')
        category_gates[cat]=dict(term_count=len(safe),example_term=sorted(safe)[0],
                                 legitimate_repeat_terms=len(terms & reference_lines),hits=hits)

    structural_markers=('*** START OF THE PROJECT GUTENBERG EBOOK','*** END OF THE PROJECT GUTENBERG EBOOK')
    require(not any(t in body for t in structural_markers) and not any(t in body_lines for t in ('Contents','Dramatis Personæ','by William Shakespeare')),
            f'{n}: retained front matter or envelope')
    require(not any(ACT.fullmatch(t) or SCENE.fullmatch(t) for t in body.splitlines()),f'{n}: retained structural heading')
    return clean,dict(work=work,source_sha256=r['source_sha256'],counts=r['counts'],units=unit_report,
                      ledger_counts=dict(category_counts),ledger_non_whitespace_chars=dict(category_chars),
                      conservation=dict(r['conservation'],structural_non_whitespace_chars=nc(clean)-nc(body)),
                      whole_source_conservation=dict(source=nc(source),kept=nc(body),stripped=full_stripped,difference=0),
                      contamination=dict(direction_line_hits=collisions,brackets=0,front_matter_markers=0,structural_heading_hits=0,
                                         ledger_complement_passed=True,category_gates=category_gates),
                      words=len(body.split()),paragraphs=len(bodies),clean_sha256=digest(clean.encode('utf-8')))


def main():
    result={str(n):classify(n,pin) for n,pin in PINS.items()}
    baseline=payload(result); baseline_sha=digest(baseline)
    require(baseline_sha==BASELINE_SHA,f'Stage A register drift: {baseline_sha}')
    require(sum(e['status']=='PENDING' for r in result.values() for e in r['exceptions'])==45,'Stage A pending count')
    require(sum(len(r['direction_bare']) for r in result.values())==688,'bare direction count')
    require(sum(len(r['continuations']) for r in result.values())==323,'continuation count')
    require(sum(len(r['direction_with_speech']) for r in result.values())==9,'direction-with-speech count')
    print('Stage A register SHA-256:',baseline_sha)
    reports={}; clean_files={}
    for n in ORDER:
        r=result[str(n)]; source=load_pinned(BASE/f'data/raw/pg{n}.txt',PINS[n][1],BASE/'fetch.sh')
        residual=settle(n,r,source); clean,report=render(n,r,source,residual)
        reports[str(n)]=report; clean_files[slug(r['work'])]=clean.encode('utf-8')
    totals={k:sum(r['conservation'][k] for r in reports.values()) for k in ('envelope','kept','stripped','difference')}
    require(totals==dict(envelope=1216432,kept=1150270,stripped=66162,difference=0),f'Aggregate conservation: {totals}')
    require(sum(len(r['settlements']) for r in result.values())==6,'settled label count')
    require(sum(len(r['units']) for r in reports.values())==368,'unit count (205 scenes + 9 sections + 154 sonnets)')
    require(sum(e['status']=='PENDING' for r in result.values() for e in r['exceptions'])==0,'unsettled exceptions')
    data=BASE/'data'; (data/'clean').mkdir(parents=True,exist_ok=True)
    for name,content in clean_files.items(): (data/'clean'/f'{name}.txt').write_bytes(content)
    (data/'stage_a_register.json').write_bytes(baseline)
    settled=payload(result); (data/'register.json').write_bytes(settled)
    report=dict(schema_version=1,stage_a_register_sha256=baseline_sha,settled_register_sha256=digest(settled),
                authorised_pending_exceptions=45,settled_label_count=6,bare_directions=688,continuations=323,
                direction_with_speech=9,conservation=totals,per_work=reports)
    (data/'strip_report.json').write_bytes(payload(report))
    print('Settled register SHA-256:',digest(settled))
    for n in ORDER:
        r=reports[str(n)]; print(f'{n} {r["work"]}: units={len(r["units"])} paragraphs={r["paragraphs"]} words={r["words"]} conservation={r["conservation"]} clean SHA-256={r["clean_sha256"]}')
    print('Conservation:',totals)
    print('Settled labels: 6; authorised pending exceptions: 45; bare directions: 688; continuations: 323; direction_with_speech: 9')

if __name__=='__main__': main()
