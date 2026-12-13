"""Verify Franklin's pinned sources and strip only what is not his. Run from the repository root:

    python corpora/benjamin_franklin/acquire.py

Reads data/raw/pg{148,48136,48137,48138}.txt (fetched by hand with fetch.sh), writes data/clean/<name>.txt and
data/strip_report.json.

pg148    The Autobiography (Harvard Classics, Bigelow's text from the manuscript): Parts I-IV; the title page,
         navigation, Eliot's Introductory Note, the letters of Abel James and Benjamin Vaughan, every note, the
         editor's "[Unfinished]", the Chief Events, the transcriber's quotations and notes stripped.
pg48136  Complete Works (London, 1806), vol. I: Letters and Papers on Electricity, his pieces only; the title
         pages, Advertisement, contents, plates, errata, the Life, the Appendix, the index, every other writer's
         letter or paper, and the letters the edition prints translated back from French, stripped.
pg48137  vol. II: Letters and Papers on Philosophical Subjects; Papers on Subjects of General Politics (as above).
pg48138  vol. III: Papers on American Subjects; Papers descriptive of America; Papers on Moral Subjects and the
         Economy of Life; Appendix No. I (as above; Appendix No. II stripped).

Each source is tiled, inside its envelope, by pinned segments in order: a kept unit or a stripped piece, each from
its pinned first line to its pinned last line, separated only by whitespace. Inside a unit, its heading paragraphs,
pinned literal strips, and notes, markers, illustrations and marks found by shape are stripped. Every span is a
literal or a shape; never a line number.

Two passes, written separately: the strip pass builds the ledger; the region pass finds every region that is not
Franklin's from its own landmarks and shapes and never reads the ledger. The kit's leak guard (G1) and
site-exactness guard (G2) compare them.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import (Ledger, complement, contamination, join_guard, leak_guard, nc,  # noqa: E402
                              numeric_guard, site_exact, unique)

BASE = Path('corpora/benjamin_franklin')
AUTO, V1, V2, V3 = 148, 48136, 48137, 48138
ORDER = (AUTO, V1, V2, V3)
SHA = {AUTO: '32b5b6ba76ad51ec1f5630836a5da2f733e893d885772f846bd62f2111ec6eae',
       V1: 'eb63bc112c4f72768516b997b8cf3c36cccf41775f6584251c1405c83bbebbbf',
       V2: '82328701049d2ba4da1ad75689fe42f93260a46208f7ef135a6ab0e69dd1dd4f',
       V3: 'ebc593682cb77ed13ca8dd72feedb046b3807f2f7a45b7315928cf15a598820b'}
BYTES = {AUTO: 404717, V1: 855975, V2: 904117, V3: 1062383}
NAME = {AUTO: 'autobiography', V1: 'works_vol1', V2: 'works_vol2', V3: 'works_vol3'}
EDITION = {AUTO: 'The Harvard Classics, ed. C. W. Eliot (1909), Bigelow\'s text from the manuscript',
           V1: 'The Complete Works in Philosophy, Politics, and Morals (London, 1806), vol. I',
           V2: 'The Complete Works in Philosophy, Politics, and Morals (London, 1806), vol. II',
           V3: 'The Complete Works in Philosophy, Politics, and Morals (London, 1806), vol. III'}

# ───────────────────────── Units ─────────────────────────
# Unit id: (title after the work's name, date or None for PENDING, the kept literal that shows the date or None).
# The work is the 1806 section the piece stands in (the Autobiography for pg148). Dates: the dateline, as written
# (the brief; rule 13, O58), the year only; None is PENDING (no dateline).
U = {
    'bf-auto-1': ('Part I', '1771', "Twyford, at the Bishop of St. Asaph's,"),
    'bf-auto-2': ('Part II', '1784', '[Thus far written at Passy, 1784.]'),
    'bf-auto-3': ('Part III', '1788', '["I am now about to write at home, August, 1788'),
    'bf-auto-4': ('Part IV', None, None),
    'bf-elec-01': ('Introductory Letter, to Peter Collinson', '1747', '_Philadelphia, March 28, 1747._'),
    'bf-elec-02': ('Wonderful Effect of Points, to Peter Collinson', '1747', '_Philadelphia, July 11, 1747._'),
    'bf-elec-03': ('Observations on the Leyden Bottle, to Peter Collinson', '1747', '_Philadelphia, Sept. 1, 1747._'),
    'bf-elec-04': ('Farther Experiments confirming the preceding Observations, to Peter Collinson', '1748',
                   '_Philadelphia, 1748._'),
    'bf-elec-05': ('Observations and Suppositions, towards forming a new Hypothesis, for explaining the several '
                   'Phenomena of Thunder-Gusts, to Peter Collinson', None, None),
    'bf-elec-06': ('Introductory Letter to some additional Papers, to Peter Collinson', '1750',
                   '_Philadelphia, July 29, 1750._'),
    'bf-elec-07': ('Opinions and Conjectures, concerning the Properties and Effects of the electrical Matter', None,
                   None),
    'bf-elec-08': ('Additional Experiments', None, None),
    'bf-elec-09': ('Accumulation of the electrical Fire proved to be in the electrified Glass, to Peter Collinson',
                   '1750', '_Philadelphia, July 27, 1750._'),
    'bf-elec-10': ('Unlimited Nature of the electric Force, to C. C. at New York', '1751', '_Philadelphia, 1751._'),
    'bf-elec-11': ('Queries and Answers referred to in the foregoing Letter', None, None),
    'bf-elec-12': ('Mistake, that only Metals and Water were Conductors, rectified, to C. C. at New York', '1752',
                   '_Philadelphia, April 23, 1752._'),
    'bf-elec-13': ('Probable Cause of the Different Attractions and Repulsions of the two electrified Globes, '
                   'to E. Kinnersley', '1752', '_Philadelphia, March 2, 1752._'),
    'bf-elec-14': ('Reasons for supposing, that the glass Globe charges positively, and the Sulphur negatively, '
                   'to E. Kinnersley', '1752', '_Philadelphia, March 16, 1752._'),
    'bf-elec-15': ('Electrical Kite, to Peter Collinson', '1752', '_Philadelphia, Oct. 19, 1752._'),
    'bf-elec-16': ('Hypothesis, of the Sea being the grand Source of Lightning, retracted, to Peter Collinson',
                   '1753', '_Philadelphia, September, 1753._'),
    'bf-elec-17': ('Additional Proofs of the positive and negative State of Electricity in the Clouds, '
                   'to Peter Collinson', '1754', '_Philadelphia, April 18, 1754._'),
    'bf-elec-18': ("Experiments made in Pursuance of those made by Mr. Canton", '1755',
                   '_Philadelphia, March 14, 1755._'),
    'bf-elec-19': ('Differences in the Qualities of Glass, to Dr. L---- at Charles Town', '1755',
                   '_Philadelphia, March 18, 1755._'),
    'bf-elec-20': ("Beccaria's Work on Electricity, to Mons. Dalibard", '1755', '_Philadelphia, June 29, 1755._'),
    'bf-elec-21': ('Notice of another Packet of Letters, to Peter Collinson', '1753', '_Philadelphia, Nov. 23, 1753_.'),
    'bf-elec-22': ('Observations on the Subjects of the preceding Letter, to J. B. at Boston', '1752',
                   '_Philadelphia, Jan. 24, 1752._'),
    'bf-elec-23': ('Answer to the foregoing (on the Time taken up by an Electric Spark)', None, None),
    'bf-elec-24': ('Answer to some of the foregoing Subjects, to Mr. Kinnersley', '1762', '_London, Feb. 20, 1762._'),
    'bf-elec-25': ("Remarks by Benjamin Franklin (on William Maine's Account)", None, None),
    'bf-elec-26': ('On the Electricity of the Tourmalin, to Dr. H. at London', '1759', '_Craven-street, June 7, 1759._'),
    'bf-elec-27': ('Best Method of securing a Powder Magazine from Lightning, to Mr. P. F. Newport', None, None),
    'bf-elec-28': ('Of Lightning, and the Methods (now used in America) of securing Buildings and Persons from its '
                   'mischievous Effects', '1767', '_Paris, Sept. 1767._'),
    'bf-elec-29': ("Answer to the Above (on St. Bride's Steeple)", None, None),
    'bf-elec-30': ('Experiments, Observations, and Facts, tending to support the Opinion of the Utility of long '
                   'pointed Rods', '1772', '_Aug. 27, 1772._'),
    'bf-elec-31': ('On the Utility of Electrical Conductors, to Professor Landriani', '1787',
                   '_Philadelphia, Oct. 14, 1787._'),
    'bf-elec-32': ('On the Effects of Electricity in paralytic Cases, to John Pringle', '1757',
                   '_Craven-street, Dec. 21, 1757._'),
    'bf-elec-33': ('Electrical Experiments on Amber', '1762', '_Saturday, July 3, 1762._'),
    'bf-elec-34': ('Concerning the Leyden Bottle, to Miss Stephenson', '1762', '_London, March 22, 1762._'),
    'bf-phil-01': ('Physical and Meteorological Observations, Conjectures and Suppositions', None, None),
    'bf-phil-02': ('Water-Spouts and Whirlwinds compared, to Doctor ---- of Boston', '1753',
                   '_Philadelphia, Feb. 4, 1753._'),
    'bf-phil-03': ('Observations in Answer to the foregoing (on the Meteorological Paper)', None, None),
    'bf-phil-04': ('Answer to the foregoing Observations (of a Gentleman in New York)', None, None),
    'bf-phil-05': ('Account of a Whirlwind at Maryland, to Peter Collinson', '1755', '_Philadelphia, Aug. 25, 1755._'),
    'bf-phil-06': ('On the North-East Storms in North America, to Alexander Small', '1760', '_May 12, 1760._'),
    'bf-phil-07': ('Meteorological Imaginations and Conjectures', '1784', '_Passy, May 1784._'),
    'bf-phil-08': ('Suppositions and Conjectures towards forming an Hypothesis, for the Explanation of the Aurora '
                   'Borealis', None, None),
    'bf-phil-09': ('On Cold produced by Evaporation, to Dr. L. at Charles-Town', '1757', '_New-York, April_ 14, 1757.'),
    'bf-phil-10': ('To the Same on the Same Subject (Cold produced by Evaporation)', '1758', '_London, June 17, 1758._'),
    'bf-phil-11': ('On the Saltness of Sea-Water, to Mr. P. F. in Newport', '1760', '_London, May 7, 1760._'),
    'bf-phil-12': ('On the Effect of Air on the Barometer, and the Benefits derived from the Study of Insects, '
                   'to Miss Stephenson', '1760', '_Craven Street, June 11, 1760._'),
    'bf-phil-13': ('On the Bristol Waters, and the Tide in Rivers, to Miss Stephenson', '1760',
                   '_London, Sept. 13, 1760._'),
    'bf-phil-14': ('On the same Subject (the Tide in Rivers), to Miss Stephenson', '1761',
                   '_Craven-street, Monday, March 30, 1761._'),
    'bf-phil-15': ('Salt-Water rendered fresh by Distillation, to Miss Stephenson', '1761',
                   '_Craven-street, August 10, 1761._'),
    'bf-phil-16': ('Tendency of Rivers to the Sea, to Miss Stephenson', '1761', '_Sept. 20, 1761._'),
    'bf-phil-17': ('On the Vis Inertiæ of Matter, to Mr. Hopkinson', '1748', '_Philadelphia, 1748._'),
    'bf-phil-18': ('On the different Strata of the Earth, to John Pringle', '1758', '_Craven-Street, Jan. 6, 1758._'),
    'bf-phil-19': ('To the Abbe Soulavie (on the Theory of the Earth)', '1782', '_Passy, September 22, 1782._'),
    'bf-phil-20': ('New and curious Theory of Light and Heat, to David Rittenhouse', None, None),
    'bf-phil-21': ('Queries and Conjectures relating to Magnetism and the Theory of the Earth, to Mr. Bodoin', None,
                   None),
    'bf-phil-22': ('Effect of Vegetation on noxious Air, to Dr. Priestley', None, None),
    'bf-phil-23': ('On the Inflammability of the Surface of certain Rivers in America, to Dr. Priestley', '1774',
                   '_Craven-street, April 10, 1774._'),
    'bf-phil-24': ('On the different Quantities of Rain which fall at different Heights over the same Ground, '
                   'to Dr. Percival', None, None),
    'bf-phil-25': ('Proposing a slowly sensible Hygrometer for certain Purposes, to Mr. Nairne', '1780',
                   '_Passy, near Paris, Nov. 13, 1780._'),
    'bf-phil-26': ('Relating a curious Instance of the Effect of Oil on Water, to Dr. P. in London', '1762',
                   '_Philadelphia, Dec. 1, 1762._'),
    'bf-phil-27': ('Of the Stilling of Waves by Means of Oil, to Dr. Brownrigg', '1773', '_London Nov. 7, 1773._'),
    'bf-phil-28': ('On the Difference of Navigation in shoal and deep Water, to Sir John Pringle', '1768',
                   '_Craven-street, May 10, 1768._'),
    'bf-phil-29': ('Containing sundry Maritime Observations, to Alphonsus Le Roy', '1785', '_Aug. 1785._'),
    'bf-phil-30': ('Remarks upon the Navigation from Newfoundland to New-York, to avoid the Gulph Stream', None, None),
    'bf-phil-31': ('On the Art of Swimming, to Mr. O. N.', None, None),
    'bf-phil-32': ('In Answer to the preceding (on Deaths by Inoculation)', '1752', '_Philadelphia, Aug. 13, 1752._'),
    'bf-phil-33': ('On the Effects of Lead upon the human Constitution, to Benjamin Vaughan', '1786',
                   '_Philadelphia, July 31, 1786._'),
    'bf-phil-34': ('An Account of the new-invented Pensylvanian Fire-Places', None, None),
    'bf-phil-35': ('On the Causes and Cure of Smoky Chimnies, to Dr. Ingenhausz', '1785', '_At Sea, Aug., 28, 1785._'),
    'bf-phil-36': ('Description of a new Stove for burning of Pitcoal, and consuming all its smoke', '1785',
                   '_Written at Sea, 1785._'),
    'bf-phil-37': ('Method of Contracting Chimneys. Modesty in Disputation, to Miss Stephenson', None, None),
    'bf-phil-38': ('Respecting covering Houses with Copper, to Michael Hillegras', '1770', '_London, March 17, 1770._'),
    'bf-phil-39': ('On the same Subject (covering Houses with Copper), to Samuel Rhoads', '1770',
                   '_London, June 26, 1770._'),
    'bf-phil-40': ('Magical Square of Squares, to Peter Collinson', None, None),
    'bf-phil-41': ('Magical Circle, to Peter Collinson', None, None),
    'bf-phil-42': ('Describing a new musical Instrument composed of Glasses, to Father Beccaria', '1762',
                   '_London, July 13, 1762._'),
    'bf-phil-43': ('Respecting the best Mediums for conveying Sound, to a Friend', '1762', '_July 20, 1762._'),
    'bf-phil-44': ('On the Harmony and Melody of the old Scotch Tunes, to Lord Kaims', '1765', '_June 2, 1765._'),
    'bf-phil-45': ('On the Defects of Modern Music, to Peter Franklin', None, None),
    'bf-phil-46': ('On Modern Innovations in the English Language and in Printing, to Noah Webster', '1789',
                   '_Philadelphia, Dec_.26, 1789.'),
    'bf-phil-47': ('A Scheme for a New Alphabet and reformed Mode of Spelling', None, None),
    'bf-phil-48': ('Answer to Miss S**** (on the New Alphabet)', '1768', '_Kreven-striit, Sept. 28, 1768._'),
    'bf-phil-49': ('Rules for a Club formerly established in Philadelphia', None, None),
    'bf-phil-50': ('Advice to Youth in Reading, to Miss S----n', '1760', '_Craven-street, May 17, 1760._'),
    'bf-pol-01': ('Observations concerning the Increase of Mankind, peopling of Countries, &c.', '1751',
                  'Written in Pensylvania, 1751.'),
    'bf-pol-02': ('Concerning the Provision made in China against Famine, to Dr. Percival', None, None),
    'bf-pol-03': ('Positions to be examined, concerning national Wealth', '1769', '_April 4, 1769._'),
    'bf-pol-04': ('On the Price of Corn, and Management of the Poor', None, None),
    'bf-pol-05': ('On Luxury, Idleness, and Industry, to Benjamin Vaughan', '1784', 'Written in 1784.'),
    'bf-pol-06': ('On Smuggling, and its various Species', None, None),
    'bf-pol-07': ('Observations on War', None, None),
    'bf-pol-08': ("Notes in the margin of Judge Foster's argument in favour of the Impressing of Seamen", None, None),
    'bf-pol-09': ('On the criminal Laws, and the Practice of Privateering, to Benjamin Vaughan', '1785',
                  '_March 14, 1785._'),
    'bf-pol-10': ('A Parable against Persecution, in Imitation of Scripture Language', None, None),
    'bf-pol-11': ('A Letter concerning Persecution in former Ages, the Maintenance of the Clergy, American Bishops, '
                  'and the State of Toleration in Old England and New England compared', None, None),
    'bf-pol-12': ('On the Slave Trade', '1790', '_March 23, 1790._'),
    'bf-pol-13': ('Account of the highest Court of Judicature in Pensylvania, viz. The Court of the Press', None, None),
    'bf-am1-01': ('Albany Papers: Reasons and Motives, and the Plan of Union', None, None),
    'bf-am1-02': ('Albany Papers continued: I. Letter to Governor Shirley', None, None),
    'bf-am1-03': ('II. Letter to Governor Shirley', None, None),
    'bf-am1-04': ('III. Letter to Governor Shirley', '1754', '_Boston, Dec. 22, 1754._'),
    'bf-am1-11': ('Plan for settling two Western Colonies in North America, with Reasons for the Plan', None, None),
    'bf-am1-05': ('The Interest of Great Britain considered, with Regard to her Colonies, and the Acquisitions of '
                  'Canada and Guadaloupe', None, None),
    'bf-am1-06': ('Remarks and Facts relative to the American Paper-money', None, None),
    'bf-am1-07': ('To the Freemen of Pensylvania, on the Subject of a particular Militia-Bill', '1764',
                  '_Philadelphia, Sept. 28, 1764._'),
    'bf-am1-08': ('Preface to the Speech of Joseph Galloway', None, None),
    'bf-am1-09': ('Remarks on a late Protest against the Appointment of Mr. Franklin as Agent', '1764',
                  '_Philadelphia, Nov. 5, 1764._'),
    'bf-am1-10': ('Remarks on a Plan for the future Management of Indian Affairs', None, None),
    'bf-am2-01': ('Causes of the American Discontents before 1768', None, None),
    'bf-am2-02': ('Letter concerning the Gratitude of America, and the Repeal or Suspension of the Stamp-Act', '1766',
                  '_Jan. 6, 1766._'),
    'bf-am2-03': ("Minutes on the back of Governor Pownall's letter", None, None),
    'bf-am2-04': ('Attempts of Dr. Franklin for Conciliation of Great Britain with the Colonies', '1768',
                  '_London, Nov. 28, 1768._'),
    'bf-am2-05': ("Answer to the preceding Queries (of Mr. Strahan)", '1769', '_Craven Street, Nov. 29, 1769._'),
    'bf-am2-06': ("Remarks on Governor Pownall's State of the Constitution of the Colonies", None, None),
    'bf-am2-07': ('A Prussian Edict, assuming Claims over Britain', '1773', '_Dantzick, Sept. 5, 1773._'),
    'bf-am2-08': ('Preface by the British Editor to "The Votes and Proceedings of the Freeholders … of Boston"', None,
                  None),
    'bf-am2-09': ("To the Earl of Dartmouth (Governor Hutchinson's Letters)", '1773', '_London, Aug. 21, 1773._'),
    'bf-am2-10': ("To the Printer of the Public Advertiser (Governor Hutchinson's Letters)", '1773',
                  '_Craven Street, Dec. 25, 1773._'),
    'bf-am2-11': ('Rules for reducing a Great Empire to a small one', None, None),
    'bf-am2-12': ("State of America on Dr. Franklin's Arrival there", '1775', '_Philadelphia, May 16, 1775._'),
    'bf-am2-13': ("Reprobation of Mr. Strahan's parliamentary Conduct", '1775', '_Philadelphia, July 5, 1775._'),
    'bf-am2-14': ('Conciliation hopeless from the Conduct of Great Britain to America', '1775',
                  '_Philadelphia, July 7, 1775._'),
    'bf-am2-15': ('Account of the first Campaign made by the British Forces in America', '1775',
                  '_Philadelphia, Oct. 3, 1775._'),
    'bf-am2-16': ('Probability of a Separation', '1775', '_Philadelphia, Oct. 3, 1775._'),
    'bf-am2-17': ('Letter to Monsieur Dumas', '1775', '_Philadelphia, Dec. 9, 1775._'),
    'bf-am2-18': ("Dr. Franklin's Answer to Lord Howe", '1776', '_Philadelphia, July 30, 1776._'),
    'bf-am2-19': ('Comparison of Great Britain and America as to Credit, in 1777', None, None),
    'bf-amd-01': ('Remarks concerning the Savages of North-America', None, None),
    'bf-amd-02': ('The internal State of America', None, None),
    'bf-amd-03': ('Information to those who would remove to America', None, None),
    'bf-amd-04': ('Concerning new Settlements in America, to the Earl of Buchan', '1783', '_Passy, March 17, 1783._'),
    'bf-amd-05': ('A Comparison of the Conduct of the Ancient Jews, and of the Antifederalists', None, None),
    'bf-amd-06': ('Final Speech of Dr. Franklin in the late Federal Convention', None, None),
    'bf-mor-01': ('The Busy-Body, No. I', '1729', '1728,--9.'),
    'bf-mor-02': ('The Busy-Body, No. II', '1729', '1728,--9.'),
    'bf-mor-03': ('The Busy-Body, No. III', '1729', '1728,--9.'),
    'bf-mor-04': ('The Busy-Body, No. IV', '1729', '1728,--9.'),
    'bf-mor-05': ('The Busy-Body, No. V', '1729', '1728,--9.'),
    'bf-mor-06': ('The Busy-Body: Noli me tangere', None, None),
    'bf-mor-07': ('The Busy-Body, No. VIII', '1729', 'FROM TUESDAY, MARCH 20, TO THURSDAY, MARCH 27, 1729.'),
    'bf-mor-08': ('The Way to Wealth', '1758', None),
    'bf-mor-09': ('Advice to a Young Tradesman', '1748', 'Written Anno 1748.'),
    'bf-mor-10': ('Necessary Hints to those that would be Rich', '1736', 'Written Anno 1736.'),
    'bf-mor-11': ("The way to make Money Plenty in every Man's Pocket", None, None),
    'bf-mor-12': ('New Mode of Lending Money', '1784', '_Paris, April 22, 1784._'),
    'bf-mor-13': ('An Economical Project', None, None),
    'bf-mor-14': ('On early Marriages, to John Alleyne', '1768', '_Craven Street, Aug. 9, 1768_.'),
    'bf-mor-15': ('Effect of early Impressions on the Mind, to Doctor Mather', '1784', '_Passy, May 12, 1784._'),
    'bf-mor-16': ('The Whistle', '1779', '_Passy, Nov. 10, 1779._'),
    'bf-mor-17': ('A Petition to those who have the Superintendency of Education', None, None),
    'bf-mor-18': ('The handsome and deformed Leg', None, None),
    'bf-mor-19': ('Morals of Chess', None, None),
    'bf-mor-20': ('The Art of procuring Pleasant Dreams', None, None),
    'bf-mor-21': ('On the Death of Relatives, to Miss Hubbard', '1756', '_Philadelphia, Feb. 22, 1756._'),
    'bf-mor-22': ('The Ephemera an Emblem of human Life, to Madame Brilliant', None, None),
    'bf-app-01': ('Letter to Sir Hans Sloane', '1725', '_June 2, 1725._'),
    'bf-app-02': ('Letter to Michael Collinson', None, None),
    'bf-app-03': ('Letter respecting Captain Cook', '1779', '_At Passy, near Paris,\nthis 10th day of March, 1779._'),
    'bf-app-04': ('An Address to the Public, from the Pensylvania Society for promoting the Abolition of Slavery',
                  '1789', '_Philadelphia,\n9th of November, 1789._'),
    'bf-app-06': ('Plain Truth; or serious Considerations on the present State of the City of Philadelphia, and '
                  'Province of Pensylvania', '1747', None),
    'bf-app-07': ('Four Letters to George Whatley, Letter I', '1784', '_Passy, near Paris, Aug. 21, 1784._'),
    'bf-app-08': ('Four Letters to George Whatley, Letter II', '1785', '_Passy, May 19, 1785._'),
    'bf-app-09': ('Four Letters to George Whatley, Letter III', '1785', '_Passy, May 23, 1785._'),
    'bf-app-10': ('Four Letters to George Whatley, Letter IV', '1787', '_Philadelphia, May 18, 1787._'),
}
# The basis of each date that is not the unit's own dateline year, and of every PENDING date.
BASIS_SPECIAL = {
    'bf-auto-1': 'Begun at Twyford in 1771, as its dateline says; unpublished in his life, dated as written (O58).',
    'bf-auto-2': 'Written at Passy in 1784, as its heading (stripped to this title) and its closing memorandum '
                 '"[Thus far written at Passy, 1784.]" say; dated as written (O58).',
    'bf-auto-3': 'Written at home from August 1788, as its opening memorandum says; dated as written (O58).',
    'bf-auto-4': 'PENDING: the edition marks Part IV only by an editor\'s note (stripped), "written in the last year '
                 'of Dr. Franklin\'s life": 1789 or 1790; the edition does not settle the year.',
    'bf-mor-08': '1758: the preface to Poor Richard Improved for 1758 (the brief); the edition prints no dateline.',
    'bf-app-06': '1747 (the brief); the edition prints no dateline; its note (stripped) gives the second edition '
                 'of 1747, and Dr. Smith\'s 1744.',
    **{f'bf-mor-0{k}': 'The Busy-Body number\'s dateline, "1728,--9." (Old Style; February 1729 New Style), as '
                        'printed in the American Weekly Mercury.' for k in (1, 2, 3, 4, 5)},
}
SECTION = {'bf-auto': 'The Autobiography', 'bf-elec': 'Letters and Papers on Electricity',
           'bf-phil': 'Letters and Papers on Philosophical Subjects', 'bf-pol': 'Papers on Subjects of General Politics',
           'bf-am1': 'Papers on American Subjects before the Revolutionary Troubles',
           'bf-am2': 'Papers on American Subjects during the Revolutionary Troubles',
           'bf-amd': 'Papers Descriptive of America', 'bf-mor': 'Papers on Moral Subjects and the Economy of Life',
           'bf-app': 'Appendix No. I'}

# ───────────────────────── Pinned literals (generated once from the reviewed spec, then pinned) ─────────────────────────
# SEGMENTS: (kind, name, first literal, last literal, reason). UNIT_HEADS: each unit's heading paragraphs, exactly as
# printed. INNER: (category, first literal, last literal, next landmark or None, reason).
SEGMENTS = {
    148: [
        ('strip', 'title_block', 'THE AUTOBIOGRAPHY OF BENJAMIN FRANKLIN\n\nThe Harvard Classics', '1909', 'Harvard Classics title page (rule 1)'),
        ('strip', 'navigation', 'Navigation', "Chief events in Franklin's life.", "transcriber's navigation (rule 1)"),
        ('strip', 'introductory_note', 'INTRODUCTORY NOTE', 'acknowledged rank as one of the great autobiographies of the world.', "Eliot's Introductory Note (rule 1)"),
        ('unit', 'bf-auto-1', 'BENJAMIN FRANKLIN', "public. The affairs of the Revolution occasion'd the interruption.", None),
        ('strip', 'letter_to_him', 'Letter from Mr. Abel James,', 'such vast importance that I know nothing that can equal it."', "Abel James's letter to him, with its heading (rule 7)"),
        ('unit', 'bf-auto-2', 'The foregoing letter and the minutes accompanying it being shown to a', '[Thus far written at Passy, 1784.]', None),
        ('unit', 'bf-auto-3', '["I am now about to write at home, August, 1788, but can not have the', "Bigelow's edition of 1868.--Ed.", None),
        ('unit', 'bf-auto-4', 'As soon as I was settled in a lodging Mr. Charles had provided for me, I', 'execution.... [Unfinished].', None),
        ('strip', 'chief_events', "CHIEF EVENTS IN FRANKLIN'S LIFE.", 'streets, Philadelphia. Editor.]', "the editor's Chief Events (rule 1)"),
        ('strip', 'quotations', "On Franklin's Autobiography", 'Bliss Perry', "the transcriber's quotations (rule 1)"),
        ('strip', 'transcriber_note', "Transcriber's Notes", 'transcriber.', "transcriber's notes (rule 1)"),
    ],
    48136: [
        ('strip', 'transcriber_note', "TRANSCRIBER'S NOTE", 'More detail can be found at the end of the book.', ''),
        ('strip', 'title_block', '[Illustration: BENJAMIN FRANKLIN, L.L.D.', '1806.', 'portrait and title pages'),
        ('strip', 'advertisement', 'ADVERTISEMENT.', '_April 7, 1806._', 'the 1806 Advertisement'),
        ('strip', 'contents', 'CONTENTS.', 'Esq. of Philadelphia, on electricity.                              430', ''),
        ('strip', 'plates_list', 'LIST OF THE PLATES', 'PLATE IV.    Lightning Rod Experiments                             388', ''),
        ('strip', 'errata', '_ERRATA._', '264          2:                  for course read cause.', ''),
        ('strip', 'life', 'LIFE', 'and printed by Dr. Franklin. E.', "the Life: translated back from French, with Stuber's continuation (brief; rules 7, 12)"),
        ('strip', 'section_heading', 'LETTERS AND PAPERS', '_ELECTRICITY_.', ''),
        ('strip', 'editor_preface', '_It may not be improper to present the reader with the following', 'nature in general."_', "extract from Collinson's 1751 preface and Priestley's testimony"),
        ('strip', 'section_heading', '_LETTERS AND PAPERS_', '_ELECTRICITY._', ''),
        ('unit', 'bf-elec-01', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'other Papers, they are generally notes of the author.--EDITOR.', None),
        ('unit', 'bf-elec-02', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', "[24] This simple easily-made machine was a contrivance of Mr. Syng's.", None),
        ('unit', 'bf-elec-03', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'brought up from the common stock in the earth.', None),
        ('unit', 'bf-elec-04', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'passes.', None),
        ('unit', 'bf-elec-05', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'melted by Electricity, has had the same effect.', None),
        ('unit', 'bf-elec-06', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-07', '_Opinions and Conjectures, concerning the Properties and', 'body will communicate warmth more than sufficient for the purpose.', None),
        ('unit', 'bf-elec-08', 'ADDITIONAL EXPERIMENTS:', '[55] See _Further Experiments_, Sect. 15.', None),
        ('unit', 'bf-elec-09', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'turns were sufficient. 1753.', None),
        ('unit', 'bf-elec-10', 'TO C. C[58]. ESQ. AT NEW-YORK, COMMUNICATED TO MR. COLLINSON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-11', 'QUERIES AND ANSWERS REFERRED TO IN THE FOREGOING LETTER.', 'effect followed.', None),
        ('unit', 'bf-elec-12', 'TO C. C[62]. ESQ. AT NEW YORK.', 'the most common species of phytolacca. (Phytolacca decandra L.)"\n\n  _Editor._', None),
        ('strip', 'other_writer', 'MR. E. KINNERSLEY, AT BOSTON, TO BENJAMIN FRANKLIN, ESQ. AT', 'E. KINNERSLEY.', 'Kinnersley to Franklin'),
        ('unit', 'bf-elec-13', 'TO MR. E. KINNERSLEY, AT BOSTON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-14', 'TO MR. E. KINNERSLEY, AT BOSTON.', 'found transferred in the same manner.]', None),
        ('unit', 'bf-elec-15', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-16', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-17', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'B. FRANKLIN.', None),
        ('strip', 'other_writer', 'ELECTRICAL EXPERIMENTS,', 'upper part of the atmosphere, where the resistance is least?', "Canton's Electrical Experiments"),
        ('unit', 'bf-elec-18', 'EXPERIMENTS\n\n  _Made in Pursuance of those made by Mr. Canton, dated December 6,', 'be negatively electrised, as well as the lock of cotton so situated.', None),
        ('strip', 'other_writer', '_Turkey killed by Electricity_.--_Effect of a Shock on the Operator', 'Society, has been mislaid.', 'Turkey killed: a third-person report of his letter by another hand'),
        ('unit', 'bf-elec-19', 'TO DR. L----[65], AT CHARLES TOWN, SOUTH CAROLINA.', 'examination of the curious.', None),
        ('unit', 'bf-elec-20', 'TO MONS. DALIBARD, AT PARIS, INCLOSED IN A LETTER TO MR. PETER', '[69] These papers will be found in Vol II. _Editor._', None),
        ('unit', 'bf-elec-21', 'TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'other parts of the work. _Editor._', None),
        ('strip', 'other_writer', '_Extract of a Letter from a Gentleman in Boston[72], to Benjamin', 'some inches distance.', 'J. B. (Bowdoin) to Franklin'),
        ('unit', 'bf-elec-22', 'TO J. B. AT BOSTON.', 'B. FRANKLIN.', None),
        ('strip', 'other_writer', 'FROM J. B. ESQ. OF BOSTON, TO BENJAMIN FRANKLIN, ESQ. AT PHILADELPHIA.', 'but the particulars are not come to hand.', 'J. B. (Bowdoin) to Franklin'),
        ('strip', 'other_writer', '_Proposal of an Experiment to measure the Time taken up by an', 'fear it does, these experiments will not answer.', 'J. A. (Alexander), proposal'),
        ('unit', 'bf-elec-23', '_Answer to the foregoing_.', '[75] James Alexander. _Editor._', None),
        ('strip', 'other_writer', 'FROM MR. KINNERSLEY TO B. FRANKLIN, ESQ.', 'EBEN. KINNERSLEY.', 'Kinnersley to Franklin'),
        ('unit', 'bf-elec-24', 'TO MR. KINNERSLEY.', 'B. FRANKLIN.', None),
        ('strip', 'other_writer', '_Accounts from Carolina (mentioned in the foregoing Letter) of the', '[77] A more substantial conductor.', 'Accounts from Carolina, writer unnamed'),
        ('strip', 'other_writer', "_Mr. William Maine's Account of the Effects of the Lightning on his", 'that they could not bear it in hand."', "William Maine's account"),
        ('unit', 'bf-elec-25', 'REMARKS BY BENJAMIN FRANKLIN.', 'not have happened.', None),
        ('unit', 'bf-elec-26', 'TO DR. H[78]. AT LONDON.', '[78] Dr. Heberden. _Editor._', None),
        ('strip', 'other_writer', 'FROM PROFESSOR WINTHROP, TO B. FRANKLIN.', 'I am, Sir, &c.', 'Winthrop to Franklin'),
        ('strip', 'other_writer', 'FROM MR. A. S[79]. TO B. F.', '[79] Mr. Alexander Small. _Editor._', 'A. S. (Small) to Franklin'),
        ('unit', 'bf-elec-27', 'TO MR. P. F[80]. NEWPORT.', '[80] Peter Franklin. _Editor._', None),
        ('unit', 'bf-elec-28', '_Of Lightning, and the Methods (now used in America) of securing', '_Paris, Sept. 1767._', None),
        ('strip', 'other_writer', 'FROM J. W.[81] ESQ. PROFESSOR OF NATURAL PHILOSOPHY AT CAMBRIDGE, IN', 'of so much knowledge and free enquiry!"', 'J. W. (Winthrop) to Franklin'),
        ('unit', 'bf-elec-29', 'ANSWER TO THE ABOVE.', "sonnoient, &c. _Hist. du l'Ac. R. des Sci. 1719._", None),
        ('unit', 'bf-elec-30', '_Experiments, Observations, and Facts, tending to support the', 'instances valuable historical records. _Editor._', None),
        ('unit', 'bf-elec-31', 'TO PROFESSOR LANDRIANI, OF ITALY.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-32', 'TO JOHN PRINGLE, M. D. AND F. R. S.', 'B. FRANKLIN.', None),
        ('unit', 'bf-elec-33', '_Electrical Experiments on Amber._', 'B. FRANKLIN.', None),
        ('strip', 'translated', 'TO THOMAS RONAYNE, ESQ. AT CORKE[91].', 'one to Miss Stephenson excepted. _Editor._', 'to Ronayne: translated from the French edition (note [91])'),
        ('strip', 'translated', '_Mode of ascertaining, whether the Power, giving a Shock to those', 'bottles, will be alternately attracted and repelled by them.', 'Surinam eel / torpedo: translated (note [91])'),
        ('strip', 'translated', 'TO M. DUBOURG.', 'B. FRANKLIN.', 'to Dubourg, magnetism: translated (note [91])'),
        ('strip', 'translated', "TO MESSRS. DUBOURG AND D'ALIBARD[92].", 'dated May 1, 1773. _Editor._', "to Dubourg and D'Alibard, meat: translated (note [91])"),
        ('strip', 'translated', 'TO M. DUBOURG.', 'B. FRANKLIN.', 'to Dubourg, glass: translated (note [91])'),
        ('unit', 'bf-elec-34', 'TO MISS STEPHENSON.', 'B. FRANKLIN.', None),
        ('strip', 'appendix', 'APPENDIX.', 'relating experiments, as the Abbé has done.', "Appendix: Mazeas, D'Alibard, Watson, D. Colden (brief)"),
        ('strip', 'printer_line', 'END OF VOLUME THE FIRST.', 'IVY-LANE.', ''),
        ('strip', 'index', 'INDEX.', '_Wyndham_, sir William, applies to Franklin to teach his sons swimming,\n               i. 69.', ''),
        ('strip', 'transcriber_note', "TRANSCRIBER'S NOTE", 'pages 542 and 543 in Vol iii.', ''),
    ],
    48137: [
        ('strip', 'transcriber_note', "TRANSCRIBER'S NOTE", 'More detail can be found at the end of the book.', ''),
        ('strip', 'title_block', 'The\n  WORKS', 'LONDON', ''),
        ('strip', 'contents', 'CONTENTS.', 'The court of the press                                            463', ''),
        ('strip', 'plates_list', 'LIST OF THE PLATES', 'PLATE XII.    A Magic Circle of Circles                           328', ''),
        ('strip', 'errata', '_ERRATA._', '326         5:       for Plate XI, read Plate V. Fig. 3.', ''),
        ('strip', 'section_heading', 'LETTERS AND PAPERS', 'ON\n\nPHILOSOPHICAL SUBJECTS.', ''),
        ('unit', 'bf-phil-01', '_Physical and Meteorological Observations, Conjectures and', '[2] In Pensylvania.', None),
        ('strip', 'other_writer', 'DOCTOR ----[3] OF BOSTON, TO BENJAMIN FRANKLIN, ESQ. AT PHILADELPHIA.', 'not be interrupted. _Editor._', 'Perkins to Franklin'),
        ('strip', 'other_writer', 'DR. PERKINS OF BOSTON, TO BENJAMIN FRANKLIN, ESQ. AT PHILADELPHIA.', '[5] Water-Spouts.', 'Perkins to Franklin'),
        ('unit', 'bf-phil-02', 'TO DOCTOR ----[6], OF BOSTON.', '[6] Perkins. _Editor._', None),
        ('strip', 'other_writer', 'DOCTOR M----[7], TO BENJAMIN FRANKLIN, ESQ. AT PHILADELPHIA.', 'northern colonies. B. F.', 'Mercer to Franklin'),
        ('strip', 'other_writer', 'DOCTOR ----[9], OF BOSTON, TO BENJAMIN FRANKLIN, ESQ. AT PHILADELPHIA.', '[9] Dr. Perkins. _Editor._', 'Perkins to Franklin'),
        ('strip', 'other_writer', '_A subsequent Paper from the same._', 'happen, nor, indeed, in any other.', 'Perkins, a subsequent paper'),
        ('strip', 'other_writer', '_Observations on the Meteorological Paper; by a Gentleman in', 'its motion from west to east, and that of the equatorial air.', 'a gentleman in Connecticut'),
        ('unit', 'bf-phil-03', '_Observations in Answer to the foregoing, by B. Franklin._', 'from the southern latitudes to the equator.', None),
        ('strip', 'other_writer', '_Observations on the Meteorological Paper; sent by a Gentleman[10]', '[10] Mr. Cadwallader Colden. _Editor._', 'a gentleman in New York (Colden)'),
        ('unit', 'bf-phil-04', '_Answer to the foregoing Observations, by B. Franklin._', 'and third from Vol. III. p. 182 and 223.]', None),
        ('strip', 'other_writer', '_Gentleman of New York in Reply._', 'difficulty we have in conceiving it.', 'the gentleman of New York in reply'),
        ('unit', 'bf-phil-05', 'TO PETER COLLINSON, ESQ. LONDON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-06', 'TO MR. ALEXANDER SMALL, LONDON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-07', '_Meteorological Imaginations and Conjectures_[11].', 'communicated by Dr. Percival, and read December 22, 1784. _Editor._', None),
        ('unit', 'bf-phil-08', '_Suppositions and Conjectures towards forming an Hypothesis, for', '399 of Vol. I. _Editor._', None),
        ('unit', 'bf-phil-09', 'TO DR. L.[14] AT CHARLES-TOWN, SOUTH-CAROLINA.', '[14] Dr. Lining. _Editor_.', None),
        ('unit', 'bf-phil-10', 'TO THE SAME ON THE SAME SUBJECT.', 'is nearly at the highest.', None),
        ('strip', 'other_writer', 'J. B.[16] ESQ. IN BOSTON, TO B. FRANKLIN.', '[16] I. Badoin. _Editor._', 'J. B. (Bowdoin) to Franklin'),
        ('unit', 'bf-phil-11', 'TO MR. P. F.[17] IN NEWPORT.', '[17] Peter Franklin. _Editor._', None),
        ('unit', 'bf-phil-12', 'TO MISS STEPHENSON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-13', 'TO THE SAME.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-14', 'TO THE SAME.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-15', 'TO THE SAME.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-16', 'TO THE SAME.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-17', 'TO MR. HOPKINSON.', '[19] Philadelphia market, in which Dr. Franklin lived. B. V.', None),
        ('unit', 'bf-phil-18', 'TO JOHN PRINGLE, M. D. AND F. R. S.', 'Transactions_.', None),
        ('unit', 'bf-phil-19', 'TO THE ABBE SOULAVIE.', 'and the other Jan. 15, 1790. _Editor._', None),
        ('unit', 'bf-phil-20', 'TO DAVID RITTENHOUSE, ESQ.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-21', 'TO MR. BODOIN.', 'B. FRANKLIN.', None),
        ('strip', 'translated', 'TO M. DUBOURG.', '_Editor._', 'to Dubourg, sea coal: retranslated (note [22])'),
        ('unit', 'bf-phil-22', 'TO DR. PRIESTLEY[23].', 'flourishing state, in jars of highly noxious air. _Editor._', None),
        ('unit', 'bf-phil-23', 'TO THE SAME[24].', '[24] From his Experiments on Air, Vol. I. page 321. _Editor._', None),
        ('unit', 'bf-phil-24', 'TO DR. PERCIVAL[25].', 'Percival on the same subject. _Editor._', None),
        ('unit', 'bf-phil-25', 'TO MR. NAIRNE, OF LONDON[26].', '_Editor._', None),
        ('unit', 'bf-phil-26', 'TO DR. P.[27] IN LONDON.', '[27] Dr. Pringle. _Editor._', None),
        ('unit', 'bf-phil-27', '_Of the Stilling of Waves by Means of Oil. Extracted from Sundry', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-28', 'TO SIR JOHN PRINGLE, BART.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-29', 'TO MR. ALPHONSUS LE ROY, MEMBER OF SEVERAL ACADEMIES AT PARIS.[30]', '_GULPH STREAM_.\n\n_Published as the Act directs, April 1, 1806, by Longman, Hurst, Rees\n& Orme, Paternoster Row._]', None),
        ('unit', 'bf-phil-30', '_Remarks upon the Navigation from Newfoundland to New-York, in', 'stream to get out of it as soon as possible.\n\n  B. FRANKLIN.', None),
        ('strip', 'table', "OBSERVATIONS _of the Warmth of the_ SEA-WATER, &c. _by Fahrenheit's", '|  28 |    | do.| 54 |  56 |    |      |     |     |     |  Bellisle.    |\n   ------------------------------------------------------------------------', 'thermometer observations, tables only (rule 5)'),
        ('strip', 'other_writer', '_A Journal of a Voyage from the Channel between France and England', 'experiments with great exactness._', 'journal kept by J. Williams, tables and observations (rules 5, 7, 15)'),
        ('unit', 'bf-phil-31', 'TO MR. O. N[36].', '[36] Oliver Neale. _Editor._', None),
        ('strip', 'translated', 'ON THE SAME SUBJECT,', '_Editor._', 'to Dubourg, swimming: re-translated (note [37])'),
        ('strip', 'translated', 'TO M. DUBOURG.', 'B. FRANKLIN.', 'to Dubourg, free use of air: re-translated (note [37])'),
        ('strip', 'translated', '_On the Causes of Colds._', 'B. FRANKLIN.', 'causes of colds: re-translated (note [37])'),
        ('strip', 'translated', '_Dr. Stark_[38].', 'B. FRANKLIN.', 'Dr. Stark: re-translated (note [37])'),
        ('strip', 'translated', '_Dr. Lettsom._', 'B. FRANKLIN.', 'Dr. Lettsom: re-translated (note [37])'),
        ('strip', 'other_writer', 'FROM DR. ----[39] OF BOSTON, TO BENJAMIN FRANKLIN, ESQ. OF', 'greatly increased.', 'Perkins to Franklin'),
        ('unit', 'bf-phil-32', 'FROM BENJAMIN FRANKLIN, ESQ. OF PHILADELPHIA.', 'volume. _Editor._', None),
        ('unit', 'bf-phil-33', 'TO BENJAMIN VAUGHAN, ESQ.', '_Observations on the Diseases of the Army_. _Editor._', None),
        ('strip', 'translated', 'TO M. DUBOURG[43].', 'answer is dated 15th April, 1773.', 'to Dubourg, life and death: translated (note [43])'),
        ('unit', 'bf-phil-34', '_An Account of the new-invented Pensylvanian Fire-Places: wherein', 'in this closing.', None),
        ('unit', 'bf-phil-35', 'TO DR. INGENHAUSZ, PHYSICIAN TO THE EMPEROR, AT VIENNA[51].', 'STOVE FOR BURNING PIT-COAL.\n\n_Published as the Act directs, April 1, 1806, by Longman, Hurst, Rees\n& Orme, Paternoster Row._]', None),
        ('unit', 'bf-phil-36', '_Description of a new Stove for burning of Pitcoal, and consuming', 'which it was read January 28, 1786. _Editor._', None),
        ('unit', 'bf-phil-37', 'TO MISS STEPHENSON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-38', 'TO MICHAEL HILLEGRAS ESQ.', 'authenticity. _Editor._', None),
        ('unit', 'bf-phil-39', 'TO SAMUEL RHOADS, ESQ.', 'B. FRANKLIN.', None),
        ('strip', 'other_writer', '_Paper referred to in the preceding Letter._', 'is rather above half as much more as the price of doing it well with\nlead.', 'paper by an unnamed civil engineer, enclosed'),
        ('unit', 'bf-phil-40', 'TO PETER COLLINSON, ESQ. AT LONDON.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-41', 'TO THE SAME.', 'as different as the engraver could well make them.', None),
        ('unit', 'bf-phil-42', 'TO THE REV. FATHER BECCARIA.', 'B. FRANKLIN.', None),
        ('unit', 'bf-phil-43', 'TO A FRIEND[63].', '[63] Mr. Oliver Neave. _Editor._', None),
        ('unit', 'bf-phil-44', 'TO LORD KAIMS, AT EDINBURGH.', 'l\'art, & à la musique vraiment naturelle."', None),
        ('unit', 'bf-phil-45', 'TO MR. PETER FRANKLIN, NEWPORT, NEW ENGLAND.', 'natural hair dressed to look like wigs.', None),
        ('strip', 'doubted', '_Description of the Process to be observed in making large Sheets', 'Society, in which it was read, June 20, 1788. _Editor._', 'Chinese paper: "Communicated by Dr. Franklin" only (note [65]; rule 15)'),
        ('unit', 'bf-phil-46', 'TO NOAH WEBSTER, JUN. ESQ. AT HARTFORD[66].', 'entitled the Columbian Magazine. _Editor._', None),
        ('unit', 'bf-phil-47', '_A Scheme for a New Alphabet and reformed Mode of Spelling; with', 'Dr. Franklin.', None),
        ('unit', 'bf-phil-48', 'ANSWER TO MISS S****.', '[71] Chinese.', None),
        ('unit', 'bf-phil-49', '_Rules for a Club formerly established in Philadelphia[72]._', '[73] Queries No. 7 and 8 follow here, in the original. B. V.', None),
        ('strip', 'doubted', '_Questions discussed by the Junto forming the preceding Club[74]._', '_Editor._', 'Junto questions, selected by Dr. Smith (note [74]; rule 15)'),
        ('strip', 'doubted', '_Sketch of an English School; for the Consideration of the Trustees', 'author, is taken from the American Museum, Vol. V. p. 473. _Editor._', 'Sketch of an English School: "we believe" (note [75]; rule 15)'),
        ('unit', 'bf-phil-50', 'TO MISS S----N[76], AT WANSTEAD.', '[76] Stevenson. _Editor._', None),
        ('strip', 'section_heading', 'PAPERS', '_SUBJECTS OF GENERAL POLITICS_.\n\n\n\n\nPAPERS\n\nON\n\n_SUBJECTS OF GENERAL POLITICS_.', ''),
        ('unit', 'bf-pol-01', '_Observations concerning the Increase of Mankind, peopling of', '[79] A water insect, well-known to naturalists.', None),
        ('strip', 'other_writer', 'R. J.[80] ESQ. OF LONDON, TO BENJAMIN FRANKLIN, ESQ. AT PHILADELPHIA.', 'volume. _Editor._', 'R. J. (Richard Jackson) to Franklin'),
        ('strip', 'joint', '_Plan, by Messieurs Franklin and Dalrymple, for benefitting distant', 'and Mr. Dalrymple are easily distinguished. B. V.', 'Plan by Franklin and Dalrymple: joint (note [82]; rule 15)'),
        ('unit', 'bf-pol-02', 'TO DR. PERCIVAL.', 'population in Manchester and other adjacent places. B. V.', None),
        ('unit', 'bf-pol-03', '_Positions to be examined, concerning national Wealth[84]._', 'Papers on Agriculture, Arts, and Manufactures. Vol. I, p. 350. B. V.', None),
        ('strip', 'doubted', '_Political Fragments, supposed either to be written by Dr.', 'to. B. V.', 'Political Fragments: "supposed either to be written by Dr. Franklin, or …" (brief; rule 15)'),
        ('unit', 'bf-pol-04', '_On the Price of Corn, and Management of the Poor[86]._', 'measure with a success which might justify its adoption here. B. V.', None),
        ('unit', 'bf-pol-05', 'TO BENJAMIN VAUGHAN, ESQ[89].', 'communicated by the person to whom it is addressed. _Editor._', None),
        ('unit', 'bf-pol-06', '_On Smuggling, and its various Species[90]._', '24, 1767, and is addressed to the printer of that newspaper. B. V.', None),
        ('unit', 'bf-pol-07', '_Observations on War[91]._', '[91] From the American Museum, Vol. VII. p. 101. _Editor._', None),
        ('unit', 'bf-pol-08', "_Notes copied from Dr. Franklin's writing in pencil in the margin", 'in p. 424 of the present Vol. _Editor._', None),
        ('unit', 'bf-pol-09', 'TO BENJAMIN VAUGHAN, ESQ[93].', 'take or destroy such trading vessels, or interrupt such commerce.', None),
        ('unit', 'bf-pol-10', '_A Parable against Persecution, in Imitation of Scripture', 'Genesis. B. V.', None),
        ('unit', 'bf-pol-11', '_A Letter concerning Persecution in former Ages, the Maintenance of', 'infidelity, popery, and idolatry. B. V.', None),
        ('unit', 'bf-pol-12', '_On the Slave Trade[101]._', '[101] American Museum, Vol. IX. p. 336. _Editor._', None),
        ('unit', 'bf-pol-13', '_Account of the highest Court of Judicature in Pensylvania, viz.', '[102] Ut supra, Vol. VI. p. 295. _Editor._', None),
        ('strip', 'printer_line', 'END OF VOLUME THE SECOND.', '_Ivy-Lane, Paternoster-Row._', ''),
        ('strip', 'index', 'INDEX.', '_Wyndham_, sir William, applies to Franklin to teach his sons swimming,\n               i. 69.', ''),
        ('strip', 'transcriber_note', "TRANSCRIBER'S NOTE", 'pages 542 and 543 in Vol iii.', ''),
    ],
    48138: [
        ('strip', 'transcriber_note', "TRANSCRIBER'S NOTE", 'More detail can be found at the end of the book.', ''),
        ('strip', 'title_block', 'The\n  WORKS', 'LONDON.', ''),
        ('strip', 'contents', 'CONTENTS.', 'Letter from the late Dr. Joseph Priestly                          547', ''),
        ('strip', 'errata', '_ERRATA._', '449             7 from the bottom: for PLEIADS, read PLEIADES.', ''),
        ('strip', 'section_heading', 'PAPERS', '_REVOLUTIONARY TROUBLES_.', ''),
        ('strip', 'editor_note', '[_The papers under the present head, of American Politics before the', 'materials for history._]', "the editor's bracketed note on the arrangement"),
        ('strip', 'section_heading', 'PAPERS', '_REVOLUTIONARY TROUBLES_.', ''),
        ('unit', 'bf-am1-01', 'ALBANY PAPERS.', '_people_ in the colonies in order to give it to the _crown_. B. V.', None),
        ('unit', 'bf-am1-02', 'ALBANY PAPERS CONTINUED.', '"A LOVER OF BRITAIN." B. V.', None),
        ('unit', 'bf-am1-03', 'II. LETTER _to the same; concerning direct Taxes in the Colonies', 'B. FRANKLIN.', None),
        ('unit', 'bf-am1-04', 'III. LETTER _to the same, on the Subject of uniting the', 'B. FRANKLIN.', None),
        ('unit', 'bf-am1-11', '_Plan for settling two Western Colonies in North America, with', 'south of the Ohio. B. V.', None),
        ('strip', 'committee', '_Report of the Committee of Aggrievances of the Assembly of', 'entitled An historical Review, &c. _Editor._', "Report of the Committee of Aggrievances: a committee's report, his part unstated (rule 15)"),
        ('strip', 'fragment', '_An historical Review of the Constitution and Government of', 'under his name. _Editor._', 'An Historical Review: extracts only, dedication, introduction and contents (rule 11)'),
        ('unit', 'bf-am1-05', '_The Interest of Great Britain considered, with Regard to her', 'who was not willing to be named. B. V.', None),
        ('unit', 'bf-am1-06', '_Remarks and Facts relative to the American Paper-money._[55]', '199, and 208. B. V.', None),
        ('unit', 'bf-am1-07', '_To the Freemen of Pensylvania, on the Subject of a particular', 'settled by a mixture of German and English. B. V.', None),
        ('unit', 'bf-am1-08', '_Preface by a Member of the Pensylvanian Assembly (Dr. Franklin)', "[69] Mr. Galloway's speech is of course omitted here. _Editor._", None),
        ('unit', 'bf-am1-09', '_Remarks on a late Protest against the Appointment of Mr. Franklin', 'estimation, far above every other kind of recompence." _Votes_, 1763.', None),
        ('unit', 'bf-am1-10', '_Remarks on a Plan for the future Management of Indian Affairs[72]._', 'paying him a visit late this fall or in the spring.', None),
        ('strip', 'section_heading', 'PAPERS', '_REVOLUTIONARY TROUBLES_.\n\n\n\n\nPAPERS\n\nON\n\nAMERICAN SUBJECTS,\n\nDURING THE\n\n_REVOLUTIONARY TROUBLES_.', ''),
        ('unit', 'bf-am2-01', '_Causes of the American Discontents before 1768[75]._', 'new tax. See ib. vol. I.  B. V.', None),
        ('unit', 'bf-am2-02', '_Letter concerning the Gratitude of America, and the probability', '[81] It was however agreed to in the same year, viz. in 1766. B. V.', None),
        ('strip', 'other_writer', '_Letter from Governor Pownall to Dr. Franklin, concerning an equal', '_administration of the colonies_. B. V.', 'Pownall to Franklin'),
        ('unit', 'bf-am2-03', '_On the back of the foregoing letter of Governor Pownall, are the', '*       *       *       *       *', None),
        ('strip', 'transcript', '_The Examination of Dr. Benjamin Franklin before the English House', "Burke's speech, in 1774, p. 55. B. V.", "The Examination before the Commons: members' questions, his recorded answers (rules 7, 15)"),
        ('unit', 'bf-am2-04', '_Attempts of Dr. Franklin for Conciliation of Great Britain with', 'case there is a mistake in the date of the year. B. V.', None),
        ('strip', 'other_writer', '_Queries from Mr. Strahan._', '_them_ every thing to fear. B. V.', "Strahan's queries"),
        ('unit', 'bf-am2-05', '_Answer to the preceding Queries._', 'compliance with their wishes. B. V.', None),
        ('unit', 'bf-am2-06', '_State of the Constitution of the Colonies, by Governor', 'empire. B. V.', None),
        ('strip', 'translated', 'TO MR. DUBOURG.', '_Editor._', 'to Dubourg, dissentions: re-translated (note [115])'),
        ('unit', 'bf-am2-07', '_A Prussian Edict, assuming Claims over Britain._', '[117] _A tous presens et à venir._ ORIGINAL.', None),
        ('unit', 'bf-am2-08', '_Preface by the British Editor [Dr. Franklin] to "The Votes and', '[125] Seen in certain memorable mercantile failures in the year 1772.\nB. V.', None),
        ('strip', 'other_writer', "_Account of Governor Hutchinson's Letters[126]._", '(Signed) J. POWNALL.', "Hutchinson letters: the editor's title and J. Pownall's letter"),
        ('unit', 'bf-am2-09', 'TO THE RIGHT HON. THE EARL OF DARTMOUTH.', '_Agent for the House of Representatives_.', None),
        ('strip', 'other_writer', 'THE PETITION.', 'THOMAS CUSHING, _Speaker_.', 'the Massachusetts petition, signed Cushing'),
        ('strip', 'other_writer', "TO THE LORDS COMMITTEE OF HIS MAJESTY'S PRIVY COUNCIL FOR PLANTATION", "_Clement's Lane, Jan. 10, 1775._", "Mauduit's petition"),
        ('strip', 'transcript', '_The Examination of Dr. Franklin, at the Council Chamber, Jan. 17,', 'instant[128].', 'the examination at the Council Chamber (rules 7, 15)'),
        ('unit', 'bf-am2-10', '_To the Printer of the Public Advertiser._[129]', '1st, and 2d.', None),
        ('unit', 'bf-am2-11', '_Rules for reducing a Great Empire to a small one, presented to a', 'brought the heaviest calamities upon nations. B. V.', None),
        ('unit', 'bf-am2-12', "_State of America on Dr. Franklin's Arrival there._", 'dates, July 7, and Oct. 3, 1775. _Editor._', None),
        ('strip', 'committee', '_Proposed Vindication and Offer from Congress to Parliament, in', "[147] See Dr. Price's Appeal on the National Debt. B. V.", 'Proposed Vindication: drawn up in a committee of congress (note [142]; rule 15)'),
        ('unit', 'bf-am2-13', "_Reprobation of Mr. Strahan's parliamentary Conduct._[148]", 'Magazine. _Editor._', None),
        ('unit', 'bf-am2-14', '_Conciliation hopeless from the Conduct of Great Britain to', 'present volume. _Editor._', None),
        ('unit', 'bf-am2-15', '_Account of the first Campaign made by the British Forces in', 'effectually to continue the blockade. B. V.', None),
        ('unit', 'bf-am2-16', '_Probability of a Separation._', '_last_ petition.', None),
        ('unit', 'bf-am2-17', '_Letter to Monsieur Dumas, urging him to sound the several Courts', 'entitled The Port Folio, in which it appeared July 31, 1802. _Editor._', None),
        ('strip', 'other_writer', '_Letter from Lord Howe to Dr. Franklin[153]._', 'time. B. V.', 'Lord Howe to Franklin'),
        ('unit', 'bf-am2-18', "_Dr. Franklin's Answer to Lord Howe._", 'moderately executed.', None),
        ('unit', 'bf-am2-19', '_Comparison of Great Britain and America as to Credit, in', 'Britain.', None),
        ('strip', 'section_heading', 'PAPERS,', '_SUBSEQUENT TO THE REVOLUTION_.\n\n\n\n\n  PAPERS,\n\n  DESCRIPTIVE OF AMERICA,\n\n  OR\n\n  RELATING TO THAT COUNTRY,\n\n  WRITTEN\n\n  _SUBSEQUENT TO THE REVOLUTION_.', ''),
        ('unit', 'bf-amd-01', '_Remarks concerning the Savages of North-America[158]._', 'because of the cold."', None),
        ('unit', 'bf-amd-02', '_The internal State of America; being a true Description of the', 'will communicate to us fresh strength and vigour to renew the contest.', None),
        ('unit', 'bf-amd-03', '_Information to those who would remove to America._', 'Merely to eat up the corn. WATTS.', None),
        ('unit', 'bf-amd-04', 'TO THE EARL OF BUCHAN[161].', 'Simson, brother of the celebrated geometrician at Glasgow. B.', None),
        ('unit', 'bf-amd-05', '_A Comparison of the Conduct of the Ancient Jews, and of the', '[172] Numbers, chap. xvi.', None),
        ('unit', 'bf-amd-06', '_Final Speech of Dr. Franklin in the late Federal Convention[173]._', '[173] From the American Museum, vol. II. p. 558. _Editor._', None),
        ('strip', 'section_heading', 'PAPERS', '_THE ECONOMY OF LIFE_.\n\n\n\n\nPAPERS\n\nON\n\nMORAL SUBJECTS\n\nAND\n\n_THE ECONOMY OF LIFE_.', ''),
        ('unit', 'bf-mor-01', '_The Busy-Body._--No. I[174].', 'THE BUSY-BODY.', None),
        ('unit', 'bf-mor-02', '_The Busy-Body._--No. II.', 'attempt towards a panegyrick.', None),
        ('unit', 'bf-mor-03', '_The Busy-Body._--No. III.', 'N. B. Cretico lives in a neighbouring province.', None),
        ('unit', 'bf-mor-04', '_The Busy-Body._--No. IV.', 'The letter signed Would-be-something is come to hand.', None),
        ('unit', 'bf-mor-05', '_The Busy-Body._--No. V.', 'his said great book of Crudities from the flames, till further order.', None),
        ('unit', 'bf-mor-06', 'Noli me tangere', 'The lions complained of shall be muzzled.', None),
        ('unit', 'bf-mor-07', '_The Busy-Body._--No. VIII.', 'question. _Editor._', None),
        ('unit', 'bf-mor-08', '_The Way to Wealth, as clearly shown in the Preface of an old', 'preface, which his countrymen read with much avidity and profit. B. V.', None),
        ('unit', 'bf-mor-09', '_Advice to a Young Tradesman[176]._', '_Editor._', None),
        ('unit', 'bf-mor-10', '_Necessary Hints to those that would be Rich._', "A pin a day's a groat a year.", None),
        ('unit', 'bf-mor-11', "_The way to make Money Plenty in every Man's Pocket[177]._", '[177] From the American Museum, vol. II. p. 86. _Editor._', None),
        ('unit', 'bf-mor-12', '_New Mode of Lending Money[178]._', 'communicated by the gentleman who received it. _Editor._', None),
        ('unit', 'bf-mor-13', '_An Economical Project[179]._', 'letter. _Editor._', None),
        ('unit', 'bf-mor-14', 'TO JOHN ALLEYNE, ESQ.[180]', "[180] From the Gentleman's Magazine for May 1789. _Editor._", None),
        ('unit', 'bf-mor-15', 'TO DOCTOR MATHER OF BOSTON[181].', '[181] From the American Museum, Vol. VII. p. 100. _Editor._', None),
        ('unit', 'bf-mor-16', '_The Whistle[182]._', '_Editor._', None),
        ('unit', 'bf-mor-17', '_A Petition to those who have the Superintendency of', '[183] From the American Museum, Vol. VII. p. 265. _Editor._', None),
        ('unit', 'bf-mor-18', '_The handsome and deformed Leg[184]._', '[184] From the Columbian Magazine, Vol. I. p. 61. _Editor._', None),
        ('unit', 'bf-mor-19', '_Morals of Chess[185]._', 'authenticated. _Editor._', None),
        ('unit', 'bf-mor-20', '_The Art of procuring Pleasant Dreams[186]._', 'what we eat.', None),
        ('strip', 'doubted', '_Dialogue between Franklin and the Gout[188]._', 'also genuine. What we give is a translation. _Editor._', 'Dialogue with the Gout: "no authority for ascribing", and a translation (note [188])'),
        ('unit', 'bf-mor-21', 'TO MISS HUBBARD.', "[190] Dr. Franklin's brother, Mr. John Franklin.", None),
        ('unit', 'bf-mor-22', 'TO MADAME BRILLIANT.', 'This appears to be the original piece. _Editor._', None),
        ('strip', 'section_heading', 'APPENDIX:', 'VOLUMES.', ''),
        ('unit', 'bf-app-01', '_Letter to Sir Hans Sloane[192]._', 'different persons. _Editor._', None),
        ('unit', 'bf-app-02', '_Letter to Michael Collinson, Esq[193]._', '[193] From the London Magazine, for April, 1776. _Editor._', None),
        ('unit', 'bf-app-03', '_Letter respecting Captain Cook._', 'with the approbation of his majesty." _Editor._', None),
        ('unit', 'bf-app-04', '_An Address to the Public, from the Pensylvania Society for', 'induces us to give them a place here. _Editor._', None),
        ('strip', 'doubted', '_Plan for improving the Condition of the Free Blacks._', '26th October, 1789._', 'Plan for improving the Condition of the Free Blacks: unsigned, "ascribed to the pen of Dr. Franklin" only (note [195]; rule 15)'),
        ('strip', 'doubted', '_Paper: a Poem[196]._', 'we think it not right to omit it. _Editor._', 'Paper: a Poem: "We have been told, that this poem is not Franklin\'s" (note [196]; brief)'),
        ('unit', 'bf-app-06', '_Plain Truth; or serious Considerations on the present State of the', 'GENTEM, infestissimam nomini Romano, ad bellum arcessunt.\n\n  CAT. IN SALUST.', None),
        ('unit', 'bf-app-07', '_Four Letters[202] to George Whatley, Esq. Treasurer of the', 'B. FRANKLIN.', None),
        ('unit', 'bf-app-08', 'Letter II.', 'My grandson presents his most affectionate respects.', None),
        ('unit', 'bf-app-09', 'Letter III.', 'B. FRANKLIN.', None),
        ('unit', 'bf-app-10', 'Letter IV.', '_Editor._', None),
        ('strip', 'appendix', 'APPENDIX, No. II.', '[206] Answering to page [___] of the present volume. _Editor._', 'Appendix No. II: Price, Jefferson, Priestley (brief)'),
        ('strip', 'printer_line', 'FINIS.', '_Ivy Lane, Paternoster Row_.', ''),
        ('strip', 'index', 'INDEX.', '_Wyndham_, sir William, applies to Franklin to teach his sons swimming,\n               i. 69.', ''),
        ('strip', 'transcriber_note', "TRANSCRIBER'S NOTE", 'pages 542 and 543 in Vol iii.', ''),
    ],
}

UNIT_HEADS = {
    'bf-auto-1': ['BENJAMIN FRANKLIN', 'HIS AUTOBIOGRAPHY', '1706-1757'],
    'bf-auto-2': [],
    'bf-auto-3': [],
    'bf-auto-4': [],
    'bf-elec-01': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', 'INTRODUCTORY LETTER.'],
    'bf-elec-02': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Wonderful Effect of Points.--Positive and negative\n  Electricity.--Electrical Kiss.--Counterfeit Spider.--Simple and\n  commodious electrical Machine._'],
    'bf-elec-03': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Observations on the Leyden Bottle, with Experiments proving the\n  different electrical State of its different Surfaces._'],
    'bf-elec-04': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Farther Experiments confirming the preceding Observations.--Leyden\n  Bottle analysed.--Electrical Battery.--Magical Picture.--Electrical\n  Wheel or Jack.--Electrical Feast._'],
    'bf-elec-05': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Observations and Suppositions, towards forming a new Hypothesis,\n  for explaining the several Phenomena of Thunder-Gusts._[44]'],
    'bf-elec-06': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Introductory Letter to some additional Papers._'],
    'bf-elec-07': ['_Opinions and Conjectures, concerning the Properties and\n  Effects of the electrical Matter, and the Means of preserving\n  Buildings, Ships, &c. from Lightning, arising from Experiments and\n  Observations made at Philadelphia, 1749.--Golden Fish.--Extraction\n  of effluvial Virtues by Electricity impracticable._'],
    'bf-elec-08': ['ADDITIONAL EXPERIMENTS:', '_Proving that the Leyden Bottle has no more electrical Fire in\n  it when charged, than before: nor less when discharged: that, in\n  discharging, the Fire does not issue from the Wire and the Coating\n  at the same Time, as some have thought, but that the Coating always\n  receives what is discharged by the Wire, or an equal Quantity; the\n  outer Surface being always in a negative State of Electricity, when\n  the inner Surface is in a positive State._'],
    'bf-elec-09': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Accumulation of the electrical Fire proved to be in the\n  electrified Glass.--Effect of Lightning on the Needle of Compasses,\n  explained.--Gunpowder fired by the electric Flame._'],
    'bf-elec-10': ['TO C. C[58]. ESQ. AT NEW-YORK, COMMUNICATED TO MR. COLLINSON.', '_Unlimited Nature of the electric Force._'],
    'bf-elec-11': ['QUERIES AND ANSWERS REFERRED TO IN THE FOREGOING LETTER.', '_The Terms, electric per se, and non-electric, improper.--New\n  Relation between Metals and Water.--Effects of Air in electrical\n  Experiments.--Experiment for discovering more of the Qualities of\n  the electric Fluid._'],
    'bf-elec-12': ['TO C. C[62]. ESQ. AT NEW YORK.', '_Mistake, that only Metals and Water were Conductors,\n  rectified.--Supposition of a Region of electric Fire above our\n  Atmosphere.--Theorem concerning Light.--Poke-Weed a Cure for\n  Cancers._', 'Read at the Royal Society, Nov. 11, 1756.'],
    'bf-elec-13': ['TO MR. E. KINNERSLEY, AT BOSTON.', '_Probable Cause of the Different Attractions and Repulsions of the\n  two electrified Globes mentioned in the two preceding Letters._'],
    'bf-elec-14': ['TO MR. E. KINNERSLEY, AT BOSTON.', '_Reasons for supposing, that the glass Globe charges positively,\n  and the Sulphur negatively.--Hint respecting a leather Globe for\n  Experiments when travelling._'],
    'bf-elec-15': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Electrical Kite._'],
    'bf-elec-16': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Hypothesis, of the Sea being the grand Source of Lightning,\n  retracted. Positive, and sometimes negative, Electricity of the\n  Clouds discovered.--New Experiments and Conjectures in Support of\n  this Discovery.--Observations recommended for ascertaining the\n  Direction of the electric Fluid.--Size of Rods for Conductors to\n  Buildings.--Appearance of a Thunder-Cloud described._'],
    'bf-elec-17': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Additional Proofs of the positive and negative State of\n  Electricity in the Clouds.--New Method of ascertaining it._'],
    'bf-elec-18': ['EXPERIMENTS', '_Made in Pursuance of those made by Mr. Canton, dated December 6,\n  1753; with Explanations, by Mr. Benjamin Franklin._', 'Read at the Royal Society, Dec. 18, 1755.'],
    'bf-elec-19': ['TO DR. L----[65], AT CHARLES TOWN, SOUTH CAROLINA.', "_Differences in the Qualities of Glass.--Account of Domien, an\n  Electrician and Traveller.--Conjectures respecting the Pores of\n  Glass.--Origin of the Author's Idea of drawing down Lightning.--No\n  satisfactory Hypothesis respecting the Manner in which Clouds\n  become electrified.--Six Men knocked down at once by an electrical\n  Shock.--Reflections on the Spirit of Invention._"],
    'bf-elec-20': ['TO MONS. DALIBARD, AT PARIS, INCLOSED IN A LETTER TO MR. PETER\nCOLLINSON, F. R. S.', "_Beccaria's Work on Electricity.--Sentiments of Franklin on pointed\n  Rods, not fully understood in Europe.--Effect of Lightning on the\n  Church of Newbury, in New England.--Remarks on the Subject._", 'Read at the Royal Society, Dec. 18, 1755.'],
    'bf-elec-21': ['TO PETER COLLINSON, ESQ. F. R. S. LONDON.', '_Notice of another Packet of Letters._'],
    'bf-elec-22': ['TO J. B. AT BOSTON.', '_Observations on the Subjects of the preceding Letter.--Reasons for\n  supposing the Sea to be the grand source of Lightning.--Reasons for\n  doubting this hypothesis.--Improvement in a Globe for raising the\n  Electric Fire._', 'Read at the Royal Society, May 27, 1756.'],
    'bf-elec-23': ['_Answer to the foregoing_.', 'Read at the Royal Society, Dec. 25, 1756.'],
    'bf-elec-24': ['TO MR. KINNERSLEY.', '_Answer to some of the foregoing Subjects.--How long the Leyden\n  Bottle may be kept charged.--Heated Glass rendered permeable by the\n  electric Fluid.--Electrical Attraction and Repulsion.--Reply to\n  other Subjects in the preceding Paper.--Numerous Ways of kindling\n  Fire.--Explosion of Water.--Knobs and Points._'],
    'bf-elec-25': ['REMARKS BY BENJAMIN FRANKLIN.'],
    'bf-elec-26': ['TO DR. H[78]. AT LONDON.', '_On the Electricity of the Tourmalin._'],
    'bf-elec-27': ['TO MR. P. F[80]. NEWPORT.', '_Best Method of securing a Powder Magazine from Lightning._'],
    'bf-elec-28': ['_Of Lightning, and the Methods (now used in America) of securing\n  Buildings and Persons from its mischievous Effects._'],
    'bf-elec-29': ['ANSWER TO THE ABOVE.'],
    'bf-elec-30': ['_Experiments, Observations, and Facts, tending to support the\n  Opinion of the Utility of long pointed Rods, for securing Buildings\n  from Damage by Strokes of Lightning._', 'Read at the Committee appointed to consider the erecting Conductors\nto secure the Magazines at Purfleet, Aug. 27, 1772.'],
    'bf-elec-31': ['TO PROFESSOR LANDRIANI, OF ITALY.', '_On the Utility of Electrical Conductors._'],
    'bf-elec-32': ['TO JOHN PRINGLE, M. D. AND F. R. S.', '_On the Effects of Electricity in paralytic Cases._'],
    'bf-elec-33': ['_Electrical Experiments on Amber._'],
    'bf-elec-34': ['TO MISS STEPHENSON.', '_Concerning the Leyden Bottle._'],
    'bf-phil-01': ['_Physical and Meteorological Observations, Conjectures and\n  Suppositions._', 'Read at the Royal Society, June 3, 1756.'],
    'bf-phil-02': ['TO DOCTOR ----[6], OF BOSTON.', '_Water-Spouts and Whirlwinds compared._', 'Read at the Royal Society, June 24, 1756.'],
    'bf-phil-03': ['_Observations in Answer to the foregoing, by B. Franklin._', 'Read at the Royal Society, Nov. 4, 1756.'],
    'bf-phil-04': ['_Answer to the foregoing Observations, by B. Franklin._', 'Read at the Royal Society, NOV. 4, 1756.'],
    'bf-phil-05': ['TO PETER COLLINSON, ESQ. LONDON.', '_Account of a Whirlwind at Maryland._'],
    'bf-phil-06': ['TO MR. ALEXANDER SMALL, LONDON.', '_On the North-East Storms in North America._'],
    'bf-phil-07': ['_Meteorological Imaginations and Conjectures_[11].'],
    'bf-phil-08': ['_Suppositions and Conjectures towards forming an Hypothesis, for\n  the Explanation of the Aurora Borealis_[12].'],
    'bf-phil-09': ['TO DR. L.[14] AT CHARLES-TOWN, SOUTH-CAROLINA.', '_On Cold produced by Evaporation._'],
    'bf-phil-10': ['TO THE SAME ON THE SAME SUBJECT.'],
    'bf-phil-11': ['TO MR. P. F.[17] IN NEWPORT.', '_On the Saltness of Sea-Water._'],
    'bf-phil-12': ['TO MISS STEPHENSON.', '_On the Effect of Air on the Barometer, and the Benefits derived\n  from the Study of Insects._'],
    'bf-phil-13': ['TO THE SAME.', '_On the Bristol Waters, and the Tide in Rivers._'],
    'bf-phil-14': ['TO THE SAME.', '_On the same Subject._'],
    'bf-phil-15': ['TO THE SAME.', '_Salt-Water rendered fresh by Distillation.--Method of relieving\n  Thirst by Sea-Water._'],
    'bf-phil-16': ['TO THE SAME.', "_Tendency of Rivers to the Sea.--Effect of the Sun's Rays on Cloths\n  of different Colours._"],
    'bf-phil-17': ['TO MR. HOPKINSON.', '_On the Vis Inertiæ of Matter._'],
    'bf-phil-18': ['TO JOHN PRINGLE, M. D. AND F. R. S.', '_On the different Strata of the Earth._'],
    'bf-phil-19': ['TO THE ABBE SOULAVIE.'],
    'bf-phil-20': ['TO DAVID RITTENHOUSE, ESQ.', '_New and curious Theory of Light and Heat._'],
    'bf-phil-21': ['TO MR. BODOIN.', '_Queries and Conjectures relating to Magnetism and the Theory of\n  the Earth._'],
    'bf-phil-22': ['TO DR. PRIESTLEY[23].', '_Effect of Vegetation on noxious Air._'],
    'bf-phil-23': ['TO THE SAME[24].', '_On the Inflammability of the Surface of certain Rivers in America._'],
    'bf-phil-24': ['TO DR. PERCIVAL[25].', '_On the different Quantities of Rain which fall at different\n  Heights over the same Ground._'],
    'bf-phil-25': ['TO MR. NAIRNE, OF LONDON[26].', '_Proposing a slowly sensible Hygrometer for certain Purposes._'],
    'bf-phil-26': ['TO DR. P.[27] IN LONDON.', '_Relating a curious Instance of the Effect of Oil on Water._'],
    'bf-phil-27': ['_Of the Stilling of Waves by Means of Oil. Extracted from Sundry\n  Letters between Benjamin Franklin, L. L. D. F. R. S. William\n  Brownrigg, M. D. F. R. S. and the Rev. Mr. Farish._', 'Read at the Royal Society, June 2, 1774.'],
    'bf-phil-28': ['TO SIR JOHN PRINGLE, BART.', '_On the Difference of Navigation in shoal and deep Water._'],
    'bf-phil-29': ['TO MR. ALPHONSUS LE ROY, MEMBER OF SEVERAL ACADEMIES AT PARIS.[30]', '_Containing sundry Maritime Observations._'],
    'bf-phil-30': ["_Remarks upon the Navigation from Newfoundland to New-York, in\n  order to avoid the Gulph Stream on one hand, and on the other the\n  Shoals that lie to the Southward of Nantucket and of St. George's\n  Banks._"],
    'bf-phil-31': ['TO MR. O. N[36].', '_On the Art of Swimming._'],
    'bf-phil-32': ['FROM BENJAMIN FRANKLIN, ESQ. OF PHILADELPHIA.', '_In Answer to the preceding._'],
    'bf-phil-33': ['TO BENJAMIN VAUGHAN, ESQ.', '_On the Effects of Lead upon the human Constitution[42]._'],
    'bf-phil-34': ['_An Account of the new-invented Pensylvanian Fire-Places: wherein\n  their Construction and Manner of Operation is particularly\n  explained; their Advantages above every other Method of warming\n  Rooms demonstrated; and all Objections that have been raised\n  against the Use of them answered and obviated. With Directions for\n  putting them up, and for using them to the best Advantage. And a\n  Copper-Plate, in which the several parts of the Machine are exactly\n  laid down, from a Scale of Equal Parts._', 'BY B. FRANKLIN.', '(First printed at Philadelphia in 1745.)'],
    'bf-phil-35': ['TO DR. INGENHAUSZ, PHYSICIAN TO THE EMPEROR, AT VIENNA[51].', '_On the Causes and Cure of Smoky Chimnies._'],
    'bf-phil-36': ['_Description of a new Stove for burning of Pitcoal, and consuming\n  all its smoke._[60] _By Dr. B._ FRANKLIN.'],
    'bf-phil-37': ['TO MISS STEPHENSON.', '_Method of Contracting Chimneys. Modesty in Disputation._'],
    'bf-phil-38': ['TO MICHAEL HILLEGRAS ESQ.', '_Respecting covering Houses with Copper.[61]_'],
    'bf-phil-39': ['TO SAMUEL RHOADS, ESQ.', '_On the same Subject._'],
    'bf-phil-40': ['TO PETER COLLINSON, ESQ. AT LONDON.', '_Magical Square of Squares._'],
    'bf-phil-41': ['TO THE SAME.', '_Magical Circle._'],
    'bf-phil-42': ['TO THE REV. FATHER BECCARIA.', '_Describing a new musical Instrument composed of Glasses._'],
    'bf-phil-43': ['TO A FRIEND[63].', '_Respecting the best Mediums for conveying Sound._'],
    'bf-phil-44': ['TO LORD KAIMS, AT EDINBURGH.', '_On the Harmony and Melody of the old Scotch Tunes._'],
    'bf-phil-45': ['TO MR. PETER FRANKLIN, NEWPORT, NEW ENGLAND.', '_On the Defects of Modern Music._'],
    'bf-phil-46': ['TO NOAH WEBSTER, JUN. ESQ. AT HARTFORD[66].', '_On Modern Innovations in the English Language and in Printing._'],
    'bf-phil-47': ['_A Scheme for a New Alphabet and reformed Mode of Spelling; with\n  Remarks and Examples concerning the same; and an Enquiry into its\n  Uses, in a Correspondence between Miss S----[67] and Dr. Franklin,\n  written in the Characters of the Alphabet[68]._'],
    'bf-phil-48': ['ANSWER TO MISS S****.'],
    'bf-phil-49': ['_Rules for a Club formerly established in Philadelphia[72]._'],
    'bf-phil-50': ['TO MISS S----N[76], AT WANSTEAD.', '_Advice to Youth in Reading._'],
    'bf-pol-01': ['_Observations concerning the Increase of Mankind, peopling of\n  Countries, &c[77]._'],
    'bf-pol-02': ['TO DR. PERCIVAL.', '_Concerning the Provision made in China against Famine._'],
    'bf-pol-03': ['_Positions to be examined, concerning national Wealth[84]._'],
    'bf-pol-04': ['_On the Price of Corn, and Management of the Poor[86]._', 'TO MESSIEURS THE PUBLIC.'],
    'bf-pol-05': ['TO BENJAMIN VAUGHAN, ESQ[89].', '_On Luxury, Idleness, and Industry._'],
    'bf-pol-06': ['_On Smuggling, and its various Species[90]._'],
    'bf-pol-07': ['_Observations on War[91]._'],
    'bf-pol-08': ["_Notes copied from Dr. Franklin's writing in pencil in the margin\n  of Judge Foster's celebrated argument in favour of the Impressing\n  of Seamen (published in the folio edition of his works)[92]._"],
    'bf-pol-09': ['TO BENJAMIN VAUGHAN, ESQ[93].', '_On the criminal Laws, and the Practice of Privateering._'],
    'bf-pol-10': ['_A Parable against Persecution, in Imitation of Scripture\n  Language[95]._'],
    'bf-pol-11': ['_A Letter concerning Persecution in former Ages, the Maintenance of\n  the Clergy, American Bishops, and the State of Toleration in Old\n  England and New England compared[97]._'],
    'bf-pol-12': ['_On the Slave Trade[101]._'],
    'bf-pol-13': ['_Account of the highest Court of Judicature in Pensylvania, viz.\n  The Court of the Press[102]._'],
    'bf-am1-01': ['ALBANY PAPERS.', "_Containing_, I. _Reasons and Motives on which the_ PLAN _of_\n  UNION _for the_ COLONIES _was formed_;--II. _Reasons against\n  partial Unions_;--III. _And the Plan of Union drawn by B. F. and\n  unanimously agreed to by the Commissioners from New Hampshire,\n  Massachusett's Bay, Rhode Island, New Jersey, Maryland, and\n  Pensylvania[1], met in Congress at Albany, in July 1754, to\n  consider of the best Means of defending the King's Dominions in\n  America, &c. a War being then apprehended; with the Reasons or\n  Motives for each Article of the Plan._"],
    'bf-am1-02': ['ALBANY PAPERS CONTINUED.', 'I. LETTER _to Governor Shirley, concerning the Imposition of direct\n  Taxes upon the Colonies, without their Consent_.[10]'],
    'bf-am1-03': ['II. LETTER _to the same; concerning direct Taxes in the Colonies\n  imposed without Consent, indirect Taxes, and the Albany Plan of\n  Union_.'],
    'bf-am1-04': ['III. LETTER _to the same, on the Subject of uniting the\n  Colonies more intimately with Great Britain, by allowing them\n  Representatives in Parliament_.'],
    'bf-am1-11': ['_Plan for settling two Western Colonies in North America, with\n  Reasons for the Plan, 1754[11]._'],
    'bf-am1-05': ['_The Interest of Great Britain considered, with Regard to her\n  Colonies, and the Acquisitions of Canada and Guadaloupe[17]._'],
    'bf-am1-06': ['_Remarks and Facts relative to the American Paper-money._[55]'],
    'bf-am1-07': ["_To the Freemen of Pensylvania, on the Subject of a particular\n  Militia-Bill, rejected by the Proprietor's Deputy or Governor._"],
    'bf-am1-08': ['_Preface by a Member of the Pensylvanian Assembly (Dr. Franklin)\n  to the Speech of Joseph Galloway, Esq. one of the Members for\n  Philadelphia County; in Answer to the Speech of John Dickinson,\n  Esq.; delivered in the House of the Assembly of the Province of\n  Pensylvania, May 24, 1764, on Occasion of a Petition drawn up by\n  Order, and then under the Consideration of the House, praying his\n  Majesty for a Royal, in lieu of a Proprietary, Government_[59].'],
    'bf-am1-09': ['_Remarks on a late Protest against the Appointment of Mr. Franklin\n  as Agent for this Province_ [of Pensylvania].'],
    'bf-am1-10': ['_Remarks on a Plan for the future Management of Indian Affairs[72]._'],
    'bf-am2-01': ['_Causes of the American Discontents before 1768[75]._'],
    'bf-am2-02': ['_Letter concerning the Gratitude of America, and the probability\n  and effects of an Union with Great Britain; and concerning the\n  Repeal or Suspension of the Stamp-Act._[80]'],
    'bf-am2-03': ['_On the back of the foregoing letter of Governor Pownall, are the\n  following minutes, by Dr. Franklin._'],
    'bf-am2-04': ['_Attempts of Dr. Franklin for Conciliation of Great Britain with\n  the Colonies[96]._'],
    'bf-am2-05': ['_Answer to the preceding Queries._'],
    'bf-am2-06': ['_State of the Constitution of the Colonies, by Governor\n  Pownall[104]; with Remarks by Dr. Franklin._'],
    'bf-am2-07': ['_A Prussian Edict, assuming Claims over Britain._'],
    'bf-am2-08': ['_Preface by the British Editor [Dr. Franklin] to "The Votes and\n  Proceedings of the Freeholders, and other Inhabitants of the Town\n  of Boston, in Town-Meeting assembled according to Law (published by\n  Order of the Town), &c[118]._"'],
    'bf-am2-09': ['TO THE RIGHT HON. THE EARL OF DARTMOUTH.', '(Copy.)'],
    'bf-am2-10': ['_To the Printer of the Public Advertiser._[129]'],
    'bf-am2-11': ['_Rules for reducing a Great Empire to a small one, presented to a\n  late Minister, when he entered upon his Administration._[136]'],
    'bf-am2-12': ["_State of America on Dr. Franklin's Arrival there._"],
    'bf-am2-13': ["_Reprobation of Mr. Strahan's parliamentary Conduct._[148]"],
    'bf-am2-14': ['_Conciliation hopeless from the Conduct of Great Britain to\n  America._'],
    'bf-am2-15': ['_Account of the first Campaign made by the British Forces in\n  America[150]._'],
    'bf-am2-16': ['_Probability of a Separation._'],
    'bf-am2-17': ['_Letter to Monsieur Dumas, urging him to sound the several Courts\n  of Europe, by Means of their Ambassadors at the Hague, as to any\n  Assistance they may be disposed to afford America in her Struggle\n  for Independence[152]._'],
    'bf-am2-18': ["_Dr. Franklin's Answer to Lord Howe._"],
    'bf-am2-19': ['_Comparison of Great Britain and America as to Credit, in\n  1777[157]._'],
    'bf-amd-01': ['_Remarks concerning the Savages of North-America[158]._'],
    'bf-amd-02': ['_The internal State of America; being a true Description of the\n  Interest and Policy of that vast Continent._'],
    'bf-amd-03': ['_Information to those who would remove to America._'],
    'bf-amd-04': ['TO THE EARL OF BUCHAN[161].', '_Concerning new Settlements in America._'],
    'bf-amd-05': ['_A Comparison of the Conduct of the Ancient Jews, and of the\n  Antifederalists in the United States of America[163]._'],
    'bf-amd-06': ['_Final Speech of Dr. Franklin in the late Federal Convention[173]._'],
    'bf-mor-01': ['_The Busy-Body._--No. I[174].'],
    'bf-mor-02': ['_The Busy-Body._--No. II.'],
    'bf-mor-03': ['_The Busy-Body._--No. III.'],
    'bf-mor-04': ['_The Busy-Body._--No. IV.'],
    'bf-mor-05': ['_The Busy-Body._--No. V.'],
    'bf-mor-06': ['Noli me tangere'],
    'bf-mor-07': ['_The Busy-Body._--No. VIII.'],
    'bf-mor-08': ['_The Way to Wealth, as clearly shown in the Preface of an old\n  Pensylvania Almanack, intitled, Poor Richard Improved[175]._'],
    'bf-mor-09': ['_Advice to a Young Tradesman[176]._'],
    'bf-mor-10': ['_Necessary Hints to those that would be Rich._'],
    'bf-mor-11': ["_The way to make Money Plenty in every Man's Pocket[177]._"],
    'bf-mor-12': ['_New Mode of Lending Money[178]._'],
    'bf-mor-13': ['_An Economical Project[179]._', 'TO THE AUTHORS OF THE JOURNAL.'],
    'bf-mor-14': ['TO JOHN ALLEYNE, ESQ.[180]', '_On early Marriages._'],
    'bf-mor-15': ['TO DOCTOR MATHER OF BOSTON[181].', '_Effect of early Impressions on the Mind._'],
    'bf-mor-16': ['_The Whistle[182]._'],
    'bf-mor-17': ['_A Petition to those who have the Superintendency of\n  Education[183]._'],
    'bf-mor-18': ['_The handsome and deformed Leg[184]._'],
    'bf-mor-19': ['_Morals of Chess[185]._'],
    'bf-mor-20': ['_The Art of procuring Pleasant Dreams[186]._', 'INSCRIBED TO MISS ****,', 'Being written at her request.'],
    'bf-mor-21': ['TO MISS HUBBARD.', '_On the Death of Relatives[189]._'],
    'bf-mor-22': ['TO MADAME BRILLIANT.', '_The Ephemera an Emblem of human Life[191]._'],
    'bf-app-01': ['_Letter to Sir Hans Sloane[192]._'],
    'bf-app-02': ['_Letter to Michael Collinson, Esq[193]._'],
    'bf-app-03': ['_Letter respecting Captain Cook._'],
    'bf-app-04': ['_An Address to the Public, from the Pensylvania Society for\n  promoting the Abolition of Slavery, and the Relief of free Negroes,\n  unlawfully held in Bondage[195]._'],
    'bf-app-06': ['_Plain Truth; or serious Considerations on the present State of the\n  City of Philadelphia, and Province of Pensylvania:_', 'BY A TRADESMAN OF PHILADELPHIA[197].'],
    'bf-app-07': ['_Four Letters[202] to George Whatley, Esq. Treasurer of the\n  Foundling Hospital, London._', 'Letter I.'],
    'bf-app-08': ['Letter II.'],
    'bf-app-09': ['Letter III.'],
    'bf-app-10': ['Letter IV.'],
}

INNER = {
    'bf-auto-2': [
        ('letter_to_him', 'Letter from Mr. Benjamin Vaughan.', '"Signed,     Benj. Vaughan."', 'friend, I received from him the following:', 'Continuation of the Account of my Life, begun at Passy, near Paris,', "Vaughan's letter to him, with its heading (rule 7)"),
        ('inner_heading', 'Continuation of the Account of my Life, begun at Passy, near Paris,', 'Continuation of the Account of my Life, begun at Passy, near Paris,\n1784.', '"Signed,     Benj. Vaughan."', "It is some time since I receiv'd the above letters, but I have been too", 'Part II heading, carried in the unit title (rule 3)'),
        ('table', 'TEMPERANCE.', 'H.', 'Form of the pages.', "I determined to give a week's strict attention to each of the virtues", 'the virtue chart: page heading and grid of marks (rule 5)'),
        ('table', 'THE MORNING.         { 5}   Rise, wash, and address Powerful', '{ 4}', 'day:', "I enter'd upon the execution of this plan for self-examination, and", 'the scheme of the day, a table of hours (rule 5)'),
    ],
    'bf-auto-3': [
        ('table', '6 lbs. loaf sugar.            1 Gloucester cheese.', 'vinegar.', 'soon as the waggons. They consisted of twenty parcels, each containing', "These twenty parcels, well pack'd, were placed on as many horses, each", 'the stores in each parcel, a two-column list of quantities (rules 5, 15; owner, 2026-12-13)'),
    ],
    'bf-auto-4': [
        ('editor_mark', '[Unfinished].', '[Unfinished].', 'execution.... ', None, 'the editor\'s "[Unfinished]." (brief; rule 1)'),
    ],
    'bf-elec-14': [
        ('editor_note', "[In Mr. Collinson's edition, several papers followed here, by", 'found transferred in the same manner.]', 'made with this view.', None, "the editor's bracket on papers moved to the Appendix (rule 1)"),
    ],
    'bf-phil-04': [
        ('editor_note', "[In Mr. Collinson's edition, there followed here, several extracts,", 'and third from Vol. III. p. 182 and 223.]', 'refer you.', None, "the editor's bracket on Dampier's extracts (rule 1)"),
    ],
    'bf-phil-08': [
        ('editor_note', '[In the Philosophical Transactions for 1774, p. 122, is a letter from', 'reply, Dr. Franklin makes the following conjecture.]', 'when they have continued for some time.', 'The _Auroræ Boreales_, though visible almost every night of clear', "the editor's bracket introducing the reply to Winn (rule 1)"),
    ],
    'bf-phil-19': [
        ('endorsement', 'Occasioned by his sending me some notes he had taken of what I had', 'meaning.[21]', 'TO THE ABBE SOULAVIE.', '_Passy, September 22, 1782._', '"said to have been so endorsed in Dr. Franklin\'s hand" (note [21]; heading, rules 3, 15)'),
    ],
    'bf-phil-27': [
        ('other_writer', '_Extract of a Letter from Dr. Brownrigg to Dr. Franklin, dated', 'of another gentleman.', 'Read at the Royal Society, June 2, 1774.', '_Extract of a Letter from the Rev. Mr. Farish, to Dr. Brownrigg._', "Brownrigg's letter to him, with its heading (rule 7)"),
        ('other_writer', '_Extract of a Letter from the Rev. Mr. Farish, to Dr. Brownrigg._', 'only by throwing up a little vinegar into the air.', 'of another gentleman.', '_Extract of a Letter to Dr. Brownrigg from Dr. Franklin._', "Farish's letter to Brownrigg, with its heading (rule 7)"),
        ('inner_heading', '_Extract of a Letter to Dr. Brownrigg from Dr. Franklin._', '_Extract of a Letter to Dr. Brownrigg from Dr. Franklin._', 'only by throwing up a little vinegar into the air.', '_London Nov. 7, 1773._', "the editor's heading of Franklin's letter (rule 3)"),
        ('other_writer', '_Extract of a Letter from Mr. Tengnagel to Count Bentinck, dated at', 'this head, of which we made no difficulty."', '[29] See the preceding paper. _Editor._', 'On this occasion, I mentioned to Captain Bentinck, a thought', "Tengnagel's letter, printed under its own heading (rules 7, 15)"),
    ],
    'bf-phil-28': [
        ('table', 'Water 1½ inches deep.      2 inches.         4½ inches.', 'Medium 101           Medium 89          Medium 79', 'following are the results.', 'I made many other experiments, but the above are those in which I was', 'counts at three depths, a table of figures (rule 5)'),
    ],
    'bf-phil-30': [
        ('note', '_Note_, The Nantucket captains who are acquainted with this stream,', 'twenty to thirty days.', 'London, for the benefit of navigators, by\n\n  B. FRANKLIN.', 'A stranger may know when he is in the Gulph Stream, by the warmth', 'his own "_Note_, The Nantucket captains …" (rule 2; owner, 2026-12-13)'),
    ],
    'bf-phil-34': [
        ('unattributed', '_Soon after the foregoing piece was published, some persons in', 'intended to do, the entry of cold air through these crevices._', 'be as warm as you desire it.', 'FOOTNOTES:', 'an appended italic note naming "Mr. Franklin\'s invention" in the third person (rule 15)'),
    ],
    'bf-phil-35': [
        ('note', '_Notes for the Letter upon Chimneys._', 'spreading in the room, as it could not go up the chimney.', 'B. FRANKLIN.', 'FOOTNOTES:', 'his own "Notes for the Letter upon Chimneys", No. I-V and Miscellaneous Observations, appended to the letter (rule 2: every note, his own included)'),
        ('edition_reference', '(see the Plate, facing page\n238)', '(see the Plate, facing page\n238)', 'What is called the Staffordshire chimney, ', None, "the 1806 edition's reference to its own plate and page (rule 1)"),
    ],
    'bf-phil-36': [
        ('table', '_Feet._    _In._', '-----    of the flame hole at bottom,         0         2', '_Dimensions of the Parts._', '_To fix this Machine._', 'dimensions of the parts, a table of figures (rule 5)'),
    ],
    'bf-phil-47': [
        ('table', 'TABLE OF THE REFORMED ALPHABET', '|     |                       |     |  _e_ [here annexed] is sounding.     |\n  +-----+-----------------------+-----+--------------------------------------+', 'written in the Characters of the Alphabet[68]._', '* _N. B._ The six new letters are marked with an asterisk (*) to', 'the table of the reformed alphabet (rule 5)'),
        ('editor_note', '* _N. B._ The six new letters are marked with an asterisk (*) to', 'distinguish them, and show how few new characters are proposed. B. V.', '|     |                       |     |  _e_ [here annexed] is sounding.     |\n  +-----+-----------------------+-----+--------------------------------------+', '[Transcriber Note: The original text used italic styling on each', "B. V.'s N. B. (rule 1)"),
        ('transcriber_note', '[Transcriber Note: The original text used italic styling on each', 'styling (underscores) has been removed from the tables for clarity.]', 'distinguish them, and show how few new characters are proposed. B. V.', 'REMARKS [_on the Alphabetical Table_.]', "the transcriber's note (rule 1)"),
        ('table', '{ It is endeavoured to give the alphabet', '{ any vowel is sounding.', 'REMARKS [_on the Alphabetical Table_.]', 'In this alphabet _c_ is _omitted_ as unnecessary; _k_ supplying', 'the remarks set as a two-column table of letters and braces (rule 5)'),
        ('other_writer', 'EXAMPLES [_of writing in this Character_.]', 'Dr. Franklin.', 'more perhaps was intended to be added by our author. B. V.', None, "the Examples (verse, author unstated) and Miss Stevenson's letter (rules 7, 15)"),
    ],
    'bf-pol-02': [
        ('table', '-----------------\n  | Men,            |', '| Flesh, &c.      |\n   -----------------', 'somewhat in this manner:', 'All under sixteen are accounted children, and all above, men', 'the ruled board of words to be marked, with its rules of dashes (rule 5; owner, 2026-12-13)'),
    ],
    'bf-am1-01': [
        ('editor_note', 'B. F. was one of the four commissioners from Pensylvania[2].', 'B. F. was one of the four commissioners from Pensylvania[2].', 'Motives for each Article of the Plan._', 'I. _Reasons and Motives on which the Plan of Union was formed._', '"B. F. was one of the four commissioners …": the editor, in the third person (rule 1)'),
        ('editor_note', 'The remainder of this article is lost.', 'The remainder of this article is lost.', 'the *******', 'III. _Plan of a proposed Union of the several Colonies of', '"The remainder of this article is lost.": the editor (rule 1)'),
        ('table', "Massachussett's Bay                                       7", '48', 'to say,_', 'It was thought, that if the least colony was allowed two, and the', 'members per colony, a table of figures (rule 5)'),
    ],
    'bf-am1-11': [
        ('edition_reference', '(See the\nObservations on the Increase of Mankind, &c. Vol. II.)', '(See the\nObservations on the Increase of Mankind, &c. Vol. II.)', 'in proportion to their room and means of subsistence. ', None, "the 1806 edition's cross-reference to its own second volume (rule 1)"),
    ],
    'bf-am1-05': [
        ('editor_heading', '[1. _The security of a dominion, a justifiable and prudent ground', 'upon which to demand cessions from an enemy._]', 'to retain some of our conquests at the making of a peace; let us\nconsider,', '_Whether we are_ to confine ourselves to those possessions only', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[2. _Erecting forts in the back settlements, almost in no instance', 'while in our power._]', 'bloodshed.', 'But the remarker thinks _we shall be_ sufficiently _secure in', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[3. _The blood and treasure spent in the American wars, not spent', 'in the cause of the colonies alone._]', 'disagree with him widely upon another point.', 'I do not think, that our "blood and treasure has been expended," as', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[4. _Not necessary that the American colonies should_ cease being', 'West-Indian colonies stated_.]', 'that side the water more numerous than they now are on this; But,', '_I am far from entertaining on that account, any fears of their', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[5. _The American colonies_ not dangerous _in their nature to Great', 'Britain_.]', 'England, instead of being _makers_ of those goods.', 'Thus much to the apprehension of our colonies becoming useless to', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[6. _The French remaining in Canada, an encouragement to', '_that check of the most barbarous nature_.]', 'which teaches us, that', '_If the visionary danger of independence in our colonies is to be', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[7. _Canada easily peopled_, without draining Great Britain _of any', 'of its inhabitants_.]', 'exceptionable and less odious than the giving it up.', '_The objection I have often heard, that if we had Canada we could not', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
        ('editor_heading', '[8. _The merits of Guadaloupe to Great Britain_ over-valued; _yet', 'likely to be paid_ much dearer for, _than Canada_.]', 'both in language and manners.', '_In Guadaloupe the case is somewhat different_; and though I am far', "the editor's bracketed section heads (note [17]; rules 1, 9)"),
    ],
    'bf-am2-06': [
        ('other_writer', '[PRINCIPLES.]', 'other subject of the realm.', 'Pownall[104]; with Remarks by Dr. Franklin._', 'Remarks. _The settlers of colonies in America did not carry with them', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', '2. Therefore the _common law of England_, and all _such statutes_ as', 'at all times, the law of those colonies and plantations.', 'laws of England_. B. F.', 'Rem. _So far as they adopt it, by express laws or by practice._ B. F.', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', '3. Therefore all statutes, touching the _right of the succession_,', 'of them were born within the realm.', 'Rem. _So far as they adopt it, by express laws or by practice._ B. F.', 'Rem. _It is doubted, whether any settlement of the crown by', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', 'Observation in reply. _They are bound to the king and his successors,', 'and we know no succession but by act of parliament._ T. P.', 'family as long as they could._ B. F.', '4. All statutes enacted _since_ the establishment of colonies and', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', '4. All statutes enacted _since_ the establishment of colonies and', 'plantations, in which statutes the same _are specially named_.', 'and we know no succession but by act of parliament._ T. P.', 'Rem. _It is doubted, whether any act of parliament should_ of right', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', '5. Statutes and customs, which respect only the _special and local', 'or establishments exist.)', 'operate_. B. F.', 'Rem. _These laws have no force in America: not merely because local', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', '6. No statutes made _since_ the establishment of said colonies and', 'right, extend to and operate within said colonies and plantations?', 'brought over by acts of assembly or by practice in the courts._ B. F.', 'Answer. _No. The parliament has no such power. The charters cannot be', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', '[COROLLARIES FROM THE FOREGOING PRINCIPLES.]', 'British government, respecting the British subject within the realm.', 'altered but by consent of both parties--the king and the colonies._\nB. F.', 'Rem. _Right._ B. F.', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', 'Hence also it is, that the _rights of the subject_, as declared', 'within said colonies and plantations.', 'Rem. _Right._ B. F.', 'Rem. _Several of these rights are established by special colony laws.', "Pownall's State of the Constitution (brief; rule 7)"),
        ('other_writer', 'Hence it is, that the _freeholders_ within the precincts of these', 'and exercise of such commands and commissions would be illegal[114].', 'assent_ as of right. B. F.', 'Rem. _The king has the command of all military force in his', "Pownall's State of the Constitution (brief; rule 7)"),
    ],
    'bf-amd-06': [
        ('editor_note', '[The motion was then made for adding the last formula, viz.', 'to, and added accordingly.]', 'manifest our unanimity, put his name to this instrument.', 'FOOTNOTE:', "the editor's bracket on the convention's motion (rule 1)"),
    ],
    'bf-mor-01': [
        ('source_note', 'FROM THE AMERICAN WEEKLY MERCURY,', 'FROM THE AMERICAN WEEKLY MERCURY,', '_The Busy-Body._--No. I[174].', None, "the 1806 editor's note of his source, before the issue's own dateline (rules 1, 15)"),
    ],
    'bf-mor-09': [
        ('inner_heading', 'TO MY FRIEND A. B.', 'TO MY FRIEND A. B.', 'Written Anno 1748.', 'As you have desired it of me, I write the following hints, which have', 'the address heading "TO MY FRIEND A. B." (rule 6)'),
    ],
    'bf-mor-13': [
        ('table', 'Nights                                                   183', 'livres tournois                                 96,075,000', 'September, there are', 'An immense sum! that the city of Paris might save every year, by the', 'the candle reckoning, a table of figures (rule 5)'),
    ],
    'bf-app-03': [
        ('inner_heading', 'To all captains and commanders of armed ships, acting by commission', 'Great Britain.', '_Letter respecting Captain Cook._', 'GENTLEMEN,', "the passport's address heading (rule 6)"),
    ],
}


# ───────────────────────── Kept structure ─────────────────────────
# Run-in titles (rule 3): the subheadings inside a unit, kept as the first line of their section and joined to it by
# one line break; KEPT_SHORT: title-shaped paragraphs that are not titles (signatures in an assumed name, mottoes).
# Both generated once from the draft net and reviewed by hand (see the settlement file).
TITLES = {
    'bf-phil-47': [
        'REMARKS [_on the Alphabetical Table_.]',
    ],
    'bf-elec-03': [
        '_Experiments confirming the above._',
        'EXPERIMENT I.',
        'EXPERIMENT II.',
        'EXPERIMENT III.',
        'EXPERIMENT IV.',
        'EXPERIMENT V.',
        'EXPERIMENT VI.',
        'EXPERIMENT VII.',
        'EXPERIMENT VIII.',
        'EXPERIMENT IX.',
        'EXPERIMENT X.',
        'EXPERIMENT XI.',
    ],
    'bf-elec-11': [
        'AN EXPERIMENT TOWARDS DISCOVERING MORE OF THE QUALITIES OF THE ELECTRIC FLUID.',
    ],
    'bf-elec-18': [
        'PRINCIPLES.',
        'PREPARATION.',
        'EXPERIMENT I.',
        'EXPERIMENT II.',
        'EXPERIMENT III.',
    ],
    'bf-elec-30': [
        'EXPERIMENT I.',
        'OBSERVATION.',
        'EXPERIMENT II.',
        'OBSERVATION.',
        'EXPERIMENT III.',
        'OBSERVATION.',
        'EXPERIMENT IV.',
        'OBSERVATION.',
        'EXPERIMENT V.',
        'OBSERVATION.',
        'EXPERIMENT VI.',
        'OBSERVATION.',
    ],
    'bf-phil-34': [
        '_The Manner of using this Fire-Place._',
        '_The Advantages of this Fire-Place._',
        '_Objections answered._',
        '_Directions to the Bricklayer._',
    ],
    'bf-phil-36': [
        '_Description of the Parts._',
        '_Dimensions of the Parts._',
        '_To fix this Machine._',
        '_To use it._',
        '_The Advantages of this Stove._',
    ],
    'bf-pol-13': [
        '_Power of this Court._',
        '_Whose Favour, or for whose Emolument this Court is established._',
        '_Practice of this Court._',
        '_Foundation of its Authority._',
        '_By whom this Court is commissioned or constituted._',
        '_Of the natural Support of this Court._',
    ],
    'bf-am1-01': [
        'I. _Reasons and Motives on which the Plan of Union was formed._',
        'II. _Reasons against partial Unions._',
        "III. _Plan of a proposed Union of the several Colonies of Massachusett's Bay, New Hampshire, Connecticut, Rhode Island, New York, New Jersey, Pensylvania, Maryland, Virginia, North Carolina, and South Carolina, for their mutual Defence and Security, and for extending the British Settlements in North America, with the Reasons and Motives for each Article of the Plan [as far as could be remembered.]_",
        'PRESIDENT GENERAL, AND GRAND COUNCIL.',
        'ELECTION OF MEMBERS.',
        'PLACE OF FIRST MEETING.',
        'NEW ELECTION.',
        'PROPORTION OF MEMBERS AFTER THE FIRST THREE YEARS.',
        'MEETINGS OF THE GRAND COUNCIL, AND CALL.',
        'CONTINUANCE.',
        "MEMBERS' ALLOWANCE.",
        'ASSENT OF PRESIDENT GENERAL AND HIS DUTY.',
        'POWER OF PRESIDENT GENERAL AND GRAND COUNCIL. TREATIES OF PEACE AND WAR.',
        'INDIAN TRADE.',
        'INDIAN PURCHASES.',
        'NEW SETTLEMENTS.',
        'LAWS TO GOVERN THEM.',
        'RAISE SOLDIERS AND EQUIP VESSELS, &C.',
        'POWER TO MAKE LAWS, LAY DUTIES, &C.',
        'GENERAL TREASURER AND PARTICULAR TREASURER.',
        'MONEY HOW TO ISSUE.',
        'ACCOUNTS.',
        'QUORUM.',
        'LAWS TO BE TRANSMITTED.',
        'DEATH OF THE PRESIDENT GENERAL.',
        'OFFICERS HOW APPOINTED.',
        'VACANCIES HOW SUPPLIED.',
        'EACH COLONY MAY DEFEND ITSELF ON EMERGENCY, &C.',
    ],
    'bf-mor-04': [
        '_To the Busy-Body._',
        '_Advertisement._',
    ],
}
KEPT_SHORT = {
    'bf-auto-3': [
        'B. F."',
    ],
    'bf-elec-18': [
        '_Withdraw the tube, and they will close as much._',
        '_Withdraw it, and they will diverge as much._',
        '_Then withdraw the tube, and they will open again._',
        '_Withdraw it, and they will open again._',
        '_Bring the excited tube under the threads, and they will diverge more._',
    ],
    'bf-elec-21': [
        'DEAR FRIEND.',
    ],
    'bf-phil-36': [
        '"CHAP. VII.',
    ],
    'bf-phil-48': [
        '_ųi am, mųi diir frind,_',
        '_iurs afekԻųnetli,_',
    ],
    'bf-pol-04': [
        'ARATOR.',
    ],
    'bf-pol-06': [
        'F. B.',
    ],
    'bf-pol-11': [
        'A NEW-ENGLAND-MAN.',
    ],
    'bf-pol-12': [
        'HISTORICUS.',
    ],
    'bf-am1-07': [
        'VERITAS.',
    ],
    'bf-am2-01': [
        'PROV.',
        'F. S.',
    ],
    'bf-am2-07': [
        '"RECHTMÆSSIG, Sec."',
    ],
    'bf-am2-09': [
        '_Agent for the House of Representatives_.',
    ],
    'bf-am2-10': [
        "_Agent for the House of Representatives of the Massachusett's Bay_.",
    ],
    'bf-mor-01': [
        'FROM TUESDAY, JANUARY 28, TO TUESDAY, FEBRUARY 4, 1728,--9.',
        'THE BUSY-BODY.',
    ],
    'bf-mor-02': [
        'FROM TUESDAY, FEBRUARY 4, TO TUESDAY, FEBRUARY 11, 1728,--9.',
    ],
    'bf-mor-03': [
        'FROM TUESDAY, FEBRUARY 11, TO TUESDAY, FEBRUARY 18, 1728,--9.',
    ],
    'bf-mor-04': [
        'FROM TUESDAY, FEBRUARY 18, TO TUESDAY, FEBRUARY 25, 1728,--9.',
        '"PATIENCE."',
    ],
    'bf-mor-05': [
        'FROM TUESDAY, FEBRUARY 25, TO TUESDAY, MARCH 4, 1728,--9.',
    ],
    'bf-mor-07': [
        'FROM TUESDAY, MARCH 20, TO THURSDAY, MARCH 27, 1729.',
        '"TITAN PLEIADES."',
    ],
    'bf-mor-08': [
        'RICHARD SAUNDERS.',
    ],
    'bf-mor-09': [
        'AN OLD TRADESMAN.',
    ],
    'bf-mor-13': [
        'An ABONNE.',
    ],
    'bf-mor-17': [
        'THE LEFT HAND.',
    ],
    'bf-mor-20': [
        'A GOOD CONSCIENCE.',
    ],
    'bf-app-03': [
        '_At Passy, near Paris, this 10th day of March, 1779._',
    ],
    'bf-app-04': [
        'B. FRANKLIN, PRESIDENT.',
    ],
    'bf-app-06': [
        'M. POR. CAT. IN SALUST.',
    ],
    'bf-app-10': [
        '_Geo. Whatley, Esq._',
    ],
}
NUMERIC_KEPT = [  # (unit, flattened paragraph, reason): datelines, kept (rule 6), mostly figures
    ('bf-elec-30', '_Aug. 27, 1772._', 'a dateline (rule 6)'),
    ('bf-phil-06', '_May 12, 1760._', 'a dateline (rule 6)'),
    ('bf-phil-16', '_Sept. 20, 1761._', 'a dateline (rule 6)'),
    ('bf-phil-43', '_July 20, 1762._', 'a dateline (rule 6)'),
    ('bf-phil-44', '_June 2, 1765._', 'a dateline (rule 6)'),
    ('bf-phil-46', '_Philadelphia, Dec_.26, 1789.', 'a dateline (rule 6)'),
    ('bf-pol-03', '_April 4, 1769._', 'a dateline (rule 6)'),
    ('bf-pol-09', '_March 14, 1785._', 'a dateline (rule 6)'),
    ('bf-pol-12', '_March 23, 1790._', 'a dateline (rule 6)'),
    ('bf-am2-02', '_Jan. 6, 1766._', 'a dateline (rule 6)'),
    ('bf-app-01', '_June 2, 1725._', 'a dateline (rule 6)'),
]
STRUCTURE_DRAFT = False  # True only while drafting the lists above: dump the net instead of raising

EXPECTED_LEDGER = {
    148: {'envelope': 2, 'title_block': 1, 'navigation': 1, 'introductory_note': 1, 'heading': 3, 'note_marker': 15, 'note': 19, 'letter_to_him': 2, 'inner_heading': 1, 'table': 3, 'editor_mark': 1, 'chief_events': 1, 'quotations': 1, 'transcriber_note': 1},
    48136: {'envelope': 2, 'transcriber_note': 2, 'title_block': 1, 'advertisement': 1, 'contents': 1, 'plates_list': 1, 'errata': 1, 'life': 1, 'section_heading': 2, 'editor_preface': 1, 'heading': 67, 'note_marker': 59, 'footnotes': 18, 'illustration': 3, 'other_writer': 12, 'editor_note': 1, 'asterisk': 2, 'translated': 5, 'appendix': 1, 'printer_line': 1, 'index': 1},
    48137: {'envelope': 2, 'transcriber_note': 3, 'title_block': 1, 'contents': 1, 'plates_list': 1, 'errata': 1, 'section_heading': 2, 'heading': 110, 'illustration': 20, 'note_marker': 42, 'footnotes': 45, 'other_writer': 17, 'editor_note': 3, 'asterisk': 10, 'endorsement': 1, 'no_date': 5, 'translated': 7, 'inner_heading': 1, 'table': 6, 'note': 2, 'unattributed': 1, 'edition_reference': 1, 'doubted': 4, 'joint': 1, 'printer_line': 1, 'index': 1},
    48138: {'envelope': 2, 'transcriber_note': 2, 'title_block': 1, 'contents': 1, 'errata': 1, 'section_heading': 6, 'editor_note': 4, 'heading': 80, 'note_marker': 110, 'asterisk': 9, 'table': 2, 'footnotes': 51, 'edition_reference': 1, 'committee': 2, 'fragment': 1, 'editor_heading': 8, 'other_writer': 16, 'transcript': 2, 'translated': 1, 'source_note': 1, 'inner_heading': 2, 'doubted': 3, 'no_date': 1, 'appendix': 1, 'printer_line': 1, 'index': 1},
}
EXPECTED_REGIONS = {
    148: {'envelope': 2, 'title_block': 1, 'navigation': 1, 'introductory_note': 1, 'heading': 3, 'note_marker': 15, 'note': 19, 'letter_to_him': 2, 'inner_heading': 1, 'table': 3, 'editor_mark': 1, 'chief_events': 1, 'quotations': 1, 'transcriber_note': 1},
    48136: {'envelope': 2, 'transcriber_note': 2, 'title_block': 1, 'advertisement': 1, 'contents': 1, 'plates_list': 1, 'errata': 1, 'life': 1, 'section_heading': 2, 'editor_preface': 1, 'heading': 67, 'note_marker': 59, 'footnotes': 18, 'illustration': 3, 'other_writer': 12, 'editor_note': 1, 'asterisk': 2, 'translated': 5, 'appendix': 1, 'printer_line': 1, 'index': 1},
    48137: {'envelope': 2, 'transcriber_note': 3, 'title_block': 1, 'contents': 1, 'plates_list': 1, 'errata': 1, 'section_heading': 2, 'heading': 110, 'illustration': 20, 'note_marker': 42, 'footnotes': 45, 'other_writer': 17, 'editor_note': 3, 'asterisk': 10, 'endorsement': 1, 'no_date': 5, 'translated': 7, 'inner_heading': 1, 'table': 6, 'note': 2, 'unattributed': 1, 'edition_reference': 1, 'doubted': 4, 'joint': 1, 'printer_line': 1, 'index': 1},
    48138: {'envelope': 2, 'transcriber_note': 2, 'title_block': 1, 'contents': 1, 'errata': 1, 'section_heading': 6, 'editor_note': 4, 'heading': 80, 'note_marker': 110, 'asterisk': 9, 'table': 2, 'footnotes': 51, 'edition_reference': 1, 'committee': 2, 'fragment': 1, 'editor_heading': 8, 'other_writer': 16, 'transcript': 2, 'translated': 1, 'source_note': 1, 'inner_heading': 2, 'doubted': 3, 'no_date': 1, 'appendix': 1, 'printer_line': 1, 'index': 1},
}
EXPECTED_SITES = {
    148: {'title_block': 1, 'navigation': 1, 'introductory_note': 1, 'heading': 3, 'note_marker': 15, 'note': 19, 'letter_to_him': 2, 'inner_heading': 1, 'table': 3, 'editor_mark': 1, 'chief_events': 1, 'quotations': 1, 'transcriber_note': 1},
    48136: {'transcriber_note': 2, 'title_block': 1, 'advertisement': 1, 'contents': 1, 'plates_list': 1, 'errata': 1, 'life': 1, 'section_heading': 2, 'editor_preface': 1, 'heading': 67, 'note_marker': 59, 'footnotes': 18, 'illustration': 3, 'other_writer': 12, 'editor_note': 1, 'asterisk': 2, 'translated': 5, 'appendix': 1, 'printer_line': 1, 'index': 1},
    48137: {'transcriber_note': 3, 'title_block': 1, 'contents': 1, 'plates_list': 1, 'errata': 1, 'section_heading': 2, 'heading': 110, 'illustration': 20, 'note_marker': 42, 'footnotes': 45, 'other_writer': 17, 'editor_note': 3, 'asterisk': 10, 'endorsement': 1, 'no_date': 5, 'translated': 7, 'inner_heading': 1, 'table': 6, 'note': 2, 'unattributed': 1, 'edition_reference': 1, 'doubted': 4, 'joint': 1, 'printer_line': 1, 'index': 1},
    48138: {'transcriber_note': 2, 'title_block': 1, 'contents': 1, 'errata': 1, 'section_heading': 6, 'editor_note': 4, 'heading': 80, 'note_marker': 110, 'asterisk': 9, 'table': 2, 'footnotes': 51, 'edition_reference': 1, 'committee': 2, 'fragment': 1, 'editor_heading': 8, 'other_writer': 16, 'transcript': 2, 'translated': 1, 'source_note': 1, 'inner_heading': 2, 'doubted': 3, 'no_date': 1, 'appendix': 1, 'printer_line': 1, 'index': 1},
}
KEPT_BRACKETS = {148: 3, 48136: 2, 48137: 13, 48138: 41}  # square-bracketed passages kept as printed (rule 4)
CONTAMINATION_TERMS = {
    'envelope': ['Project Gutenberg', '*** START', '*** END'],
    'title_block': ['Harvard Classics', 'COLLIER', 'Longman, Hurst', 'IN THREE VOLUMES', 'NOW FIRST COLLECTED'],
    'navigation': ['Letter from Mr. Abel James.'], 'introductory_note': ['INTRODUCTORY NOTE', 'Mr. John Bigelow'],
    'letter_to_him': ['Abel James', 'Benj. Vaughan', 'Letter from Mr. Benjamin Vaughan', 'My Dearest Sir', 'thy own handwriting'],
    'inner_heading': ['Continuation of the Account of my Life', 'TO MY FRIEND A. B.', 'To all captains and commanders'],
    'table': ['eat not to dulness', '{ 5}', 'Medium 101', '_Feet._', '96,075,000', 'New Jerseys', 'TABLE OF THE REFORMED',
              'It is endeavoured to give the alphabet', 'Gloucester cheese', 'Rice, or Wheat, |'],
    'editor_mark': ['[Unfinished]'], 'chief_events': ['CHIEF EVENTS'], 'quotations': ['Woodrow Wilson', 'Bliss Perry'],
    'transcriber_note': ['Transcriber', 'TRANSCRIBER'], 'advertisement': ['ADVERTISEMENT.', 'Dr. Stuber'],
    'contents': ['CONTENTS.'], 'plates_list': ['LIST OF THE PLATES'], 'errata': ['ERRATA'],
    'life': ['MY DEAR SON,', 'Stuber', 'THE BODY'], 'section_heading': ['LETTERS AND PAPERS', 'REVOLUTIONARY TROUBLES'],
    'editor_preface': ['Franklinism', 'History of Electricity._'],
    'other_writer': ['KINNERSLEY.', 'J. POWNALL', 'MAUDUIT', 'THOMAS CUSHING', 'Superscribed', 'R.J.',
                     'Observation in reply', '[PRINCIPLES.]', 'Kensiŋtųn', 'dated Ormathwait', 'Rev. Mr. Farish, to',
                     'Near the islands Paul and Amsterdam', 'The carpentry of the roof', 'WILLIAM MAINE', 'W. S.'],
    'editor_note': ['B. V.', 'In Mr. Collinson', 'remainder of this article is lost', 'one of the four commissioners',
                    'The motion was then made', 'I. S. Winn'],
    'footnotes': ['FOOTNOTE', '_Editor._', '--EDITOR', 'B. V.'], 'illustration': ['Illustration', 'Act directs'],
    'asterisk': ['*       *', '**** ', ' ****\n'], 'translated': ['RONAYNE', 'Surinam', 'DUBOURG', 'Dubourg'],
    'appendix': ['MAZEAS', 'W. WATSON', 'RICHARD PRICE', 'PRIESTLEY.', 'Jefferson', 'EXTRAIT D'],
    'printer_line': ['CUNDEE', 'END OF VOLUME'], 'index': ['_Accent_, or emphasis'],
    'endorsement': ['Occasioned by his sending me'], 'no_date': ['[No date.]'],
    'unattributed': ["Mr. Franklin's invention"], 'doubted': ['Political Fragments', 'Laissez nous faire', 'Some wit of old',
                                                          'Gentleman of New York', 'English School'],
    'joint': ['Dalrymple'], 'committee': ['Committee of Aggrievances', 'Forasmuch as the enemies of America'],
    'fragment': ['An historical Review', 'THE EDITOR.'], 'editor_heading': ['[1. _The security'],
    'transcript': ['_Withdrew._', '_Q._', 'Mr. Wedderburn'], 'note': ['--B.', 'Marg. note', '--Ed.', 'W. T. F.', 'Notes for the Letter upon Chimneys', 'Miscellaneous Observations', 'Mr. Sparks informs us',
             'The Nantucket captains who are acquainted'],
    'source_note': ['AMERICAN WEEKLY MERCURY'], 'heading': [], 'note_marker': [],
}

# ───────────────────────── Shapes ─────────────────────────
NOTE_MARKER = re.compile(r'\[\d+\]')
SUPERSCRIPT = re.compile('[¹²³⁴⁵⁶⁷⁸⁹⁰]+')  # the Autobiography's one superscript note call and its body
MARKER_KEEP = {V3: ['in [6] hours']}  # a bracketed number that is not a note call (rule 4), by its literal context
ILLUSTRATION = re.compile(r'\[Illustration[^\]]*\]')
ASTERISK = re.compile(r'\*+(?:[ \t]*\n?[ \t]*\*+)*')
# Asterisks standing for a suppressed name or word inside a sentence: kept as printed, as the dashes are (rules 1,
# 4; owner, 2026-12-13), each by its literal context. Asterisk lines and the marks of an omission that open or close
# an extract are stripped (rule 9).
ASTERISK_KEEP = {V1: ['send to ****,'],
                 V3: ['conduct * * * to', 'friend * * *,', 'respects to * * * *,', 'whigs at * * * * *.']}
NO_DATE = '[No date.]'
NOTE_BODY_148 = re.compile(r'(?:\[\d+\]|[¹²³⁴⁵⁶⁷⁸⁹⁰]+) ')
FOOTNOTE_HEAD = ('FOOTNOTES:', 'FOOTNOTE:')
MARK_SHAPES = {'note_marker': re.compile(NOTE_MARKER.pattern + '|' + SUPERSCRIPT.pattern), 'illustration': ILLUSTRATION, 'asterisk': ASTERISK,
               'no_date': re.compile(re.escape(NO_DATE))}

# The region pass's own heading net: a unit's leading paragraphs (whitespace flattened) that fullmatch it, up to the
# first that does not or that lies in a literal region. A dateline is never a heading.
HEAD_NET = re.compile(
    r"(?:TO|FROM) (?!TUESDAY|THE AMERICAN WEEKLY)[A-Z].*|_(?!Query_|Power of this Court\._|Diir ).*|Read (?:at|Dec\.) .*|BY B\. FRANKLIN\.|"
    r"\(First printed .*\)|\(Copy\.\)|INTRODUCTORY LETTER\.|EXPERIMENTS|QUERIES AND ANSWERS .*|ADDITIONAL "
    r"EXPERIMENTS:|REMARKS BY BENJAMIN FRANKLIN\.|ANSWER TO .*|ALBANY PAPERS.*|I{1,3}\. LETTER _to .*|Letter "
    r"(?:I{1,3}|IV)\.|INSCRIBED TO .*|Being written at her request\.|Noli me tangere|BENJAMIN FRANKLIN|"
    r"HIS AUTOBIOGRAPHY|1706-1757|BY A TRADESMAN OF PHILADELPHIA.*")
DATELINE = re.compile(r"_(?:[A-Z][\w\-'. ]*?, |near Paris, )*(?:(?:Monday|Tuesday|Wednesday|Saturday)\b.*|"
                      r"(?:January|February|March|April|May|June|July|August|Sept|October|Oct|Nov|Dec|Jan|Feb|Aug)(?=[\W_]).*|"
                      r"Midnight.*|\d.*)")
BLANK = re.compile(r'\n[ \t]*\n')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(t):
    return ''.join(c for c in t if not c.isspace())


def flat(t):
    return ' '.join(t.split())


def lf(s, p):
    return s.count('\n', 0, p) + 1


def paragraphs(s, lo, hi):
    """[(x, y)] of every paragraph in s[lo:hi]: from its first to its last non-space character."""
    out, pos = [], lo
    for m in list(BLANK.finditer(s, lo, hi)) + [None]:
        y = m.start() if m else hi
        t = s[pos:y]
        if t.strip():
            out.append((pos + len(t) - len(t.lstrip()), pos + len(t.rstrip())))
        pos = m.end() if m else hi
    return out


def is_dateline(t):
    return len(t.split()) <= 12 and DATELINE.fullmatch(t) is not None


# ═════════════════════════ The strip pass: builds the ledger ═════════════════════════

def tile(n, s, start, end):
    """The pinned segments, each from its first literal to its last, in order, only whitespace between them.
    Returns [(kind, name, x, y, reason)]."""
    out, cursor = [], start
    for kind, name, first, last, reason in SEGMENTS[n]:
        x = cursor + len(s[cursor:end]) - len(s[cursor:end].lstrip())
        require(s.startswith(first, x), f'pg{n}: segment {name} does not begin where the last ended: {first[:50]!r}')
        p = s.find(last, x, end)
        require(p >= 0, f'pg{n}: segment {name}: last literal not found: {last[:50]!r}')
        y = p + len(last)
        require(s.count(last, x, y) == 1, f'pg{n}: segment {name}: last literal not unique in it')
        out.append((kind, name, x, y, reason))
        cursor = y
    require(not s[cursor:end].strip(), f'pg{n}: text after the last segment')
    return out


def strip_unit(n, s, uid, x, y, ledger, covered):
    """Every strip inside one unit; returns what the report records."""
    found = Counter()
    # Heads: consecutive heading paragraphs at the unit's start, exactly as pinned.
    paras = paragraphs(s, x, y)
    heads = UNIT_HEADS[uid]
    require([s[a:b] for a, b in paras[:len(heads)]] == heads, f'{uid}: heading paragraphs differ from the pinned')
    for a, b in paras[:len(heads)]:
        ledger.add(a, b, 'heading')
        found['heading'] += 1
    # Pinned literal strips inside the unit.
    for cat, first, last, _, _, _ in INNER.get(uid, []):
        a = unique(s, first, x, y)
        b = unique(s, last, a, y) + len(last)
        ledger.add(a, b, cat)
        found[cat] += 1
    # [No date.]
    for a, b in paras:
        if s[a:b] == NO_DATE and not covered(a, b):
            ledger.add(a, b, 'no_date')
            found['no_date'] += 1
    # Footnote blocks (the 1806 volumes): from the FOOTNOTES line through its notes, to a run of three or more blank
    # lines, an illustration, or the unit's end.
    if n != AUTO:
        i = 0
        while i < len(paras):
            a, b = paras[i]
            if s[a:b] in FOOTNOTE_HEAD and not covered(a, b):
                j = i
                while j + 1 < len(paras):
                    gap = s[paras[j][1]:paras[j + 1][0]]
                    if gap.count('\n') >= 4 or s.startswith('[Illustration', paras[j + 1][0]) or covered(*paras[j + 1]):
                        break
                    j += 1
                ledger.add(a, paras[j][1], 'footnotes')
                found['footnotes'] += 1
                i = j + 1
            else:
                i += 1
    # The Autobiography's note bodies: each a paragraph opening "[n] ".
    if n == AUTO:
        for a, b in paras:
            if NOTE_BODY_148.match(s, a) and s[a - 1] == '\n' and not covered(a, b):
                ledger.add(a, b, 'note')
                found['note'] += 1
    # Illustrations, note markers, asterisks: by shape, outside every strip so far.
    for m in ILLUSTRATION.finditer(s, x, y):
        if not covered(m.start(), m.end()):
            ledger.add(m.start(), m.end(), 'illustration')
            found['illustration'] += 1
    keep = [unique(s, lit, x, y) + lit.index('[') for lit in MARKER_KEEP.get(n, []) if s.find(lit, x, y) >= 0]
    found['marker_kept'] = len(keep)
    for m in list(NOTE_MARKER.finditer(s, x, y)) + list(SUPERSCRIPT.finditer(s, x, y)):
        if not covered(m.start(), m.end()) and m.start() not in keep:
            ledger.add(m.start(), m.end(), 'note_marker')
            found['note_marker'] += 1
    kept = [unique(s, lit, x, y) + lit.index('*') for lit in ASTERISK_KEEP.get(n, []) if s.find(lit, x, y) >= 0]
    found['asterisk_kept'] = len(kept)
    for m in ASTERISK.finditer(s, x, y):
        if not covered(m.start(), m.end()) and m.start() not in kept:
            ledger.add(m.start(), m.end(), 'asterisk')
            found['asterisk'] += 1
    return {k: v for k, v in found.items() if v}


# ═════════════════════════ The region pass: never reads the ledger ═════════════════════════

def find_regions(n, s, start, end):
    """Every region of s that is not Franklin's, each from its own landmark or shape: [(x, y, kind)], and the units'
    raw ranges [(uid, x, y)], each from its first literal to the next segment's first literal."""
    regions = [(0, start, 'envelope'), (end, len(s), 'envelope')]
    starts, cursor = [], start
    for kind, name, first, _, _ in SEGMENTS[n]:
        p = s.find(first, cursor, end)
        require(p >= 0, f'pg{n}: region pass: segment {name} not found')
        starts.append((kind, name, p))
        cursor = p + len(first)
    units = []
    for k, (kind, name, p) in enumerate(starts):
        q = starts[k + 1][2] if k + 1 < len(starts) else end
        q = p + len(s[p:q].rstrip())
        if kind == 'strip':
            regions.append((p, q, name))
        else:
            units.append((name, p, q))
    for uid, ux, uy in units:
        mine = []
        for cat, first, last, prev, land, _ in INNER.get(uid, []):
            # From just after the text before it (its own landmark, never the strip pass's first literal) to the next
            # landmark; with none, a one-literal strip is its own length, any other runs to the unit's end.
            p0 = unique(s, prev, ux, uy) + len(prev)
            a = p0 + len(s[p0:uy]) - len(s[p0:uy].lstrip())
            b = unique(s, land, a, uy) if land else (a + len(last) if first == last else uy)
            mine.append((a, a + len(s[a:b].rstrip()), cat))
        regions += mine

        def inside(a, b):
            return any(p <= a and b <= q for p, q, _ in regions)

        paras = paragraphs(s, ux, uy)
        for a, b in paras:
            t = flat(s[a:b])
            if inside(a, b) or not HEAD_NET.fullmatch(t) or is_dateline(t):
                break
            regions.append((a, b, 'heading'))
        for a, b in paras:
            if s[a:b] == NO_DATE and not inside(a, b):
                regions.append((a, b, 'no_date'))
        if n != AUTO:
            for m in re.finditer(r'(?m)^FOOTNOTES?:$', s[ux:uy]):
                a = ux + m.start()
                if inside(a, a + 1):
                    continue
                stop = re.compile(r'\n(?:[ \t]*\n){3,}(?=[ \t]*\S)|\n[ \t]*\n(?=[ \t]*\[Illustration)')
                k = stop.search(s, a, uy)
                b = k.start() if k else uy
                for p, q, _ in regions:  # a literal region after the block ends it
                    if a < p < b:
                        b = p
                regions.append((a, a + len(s[a:b].rstrip()), 'footnotes'))
        else:
            for m in re.finditer(r'(?m)^(?:\[\d+\]|[\u00b9\u00b2\u00b3\u2070\u2074-\u2079]+) .*(?:\n.+)*', s[ux:uy]):
                a, b = ux + m.start(), ux + m.start() + len(m[0].rstrip())
                if not inside(a, b):
                    regions.append((a, b, 'note'))
        for m in ILLUSTRATION.finditer(s, ux, uy):
            if not inside(m.start(), m.end()):
                regions.append((m.start(), m.end(), 'illustration'))
        keep = [s.find(lit, ux, uy) + lit.index('[') for lit in MARKER_KEEP.get(n, []) if s.find(lit, ux, uy) >= 0]
        for m in re.finditer(r'\[\d+\]|[\u00b9\u00b2\u00b3\u2070\u2074-\u2079]+', s[ux:uy]):
            a, b = ux + m.start(), ux + m.end()
            if not inside(a, b) and a not in keep:
                regions.append((a, b, 'note_marker'))
        named = [s.find(lit, ux, uy) + lit.index('*') for lit in ASTERISK_KEEP.get(n, []) if s.find(lit, ux, uy) >= 0]
        for m in ASTERISK.finditer(s, ux, uy):
            if not inside(m.start(), m.end()) and m.start() not in named:
                regions.append((m.start(), m.end(), 'asterisk'))
    return sorted(regions), units


# ═════════════════════════ Rendering one unit ═════════════════════════

def title_shaped(t):
    """A one-line paragraph that may be a run-in title: at most 12 words, not a salutation or closing (a final
    comma), not a dateline, not his signature; set in capitals, wholly in italics, or a bare number."""
    if len(t.split()) > 12 or t.endswith(',') or is_dateline(t) or SIGNATURE.fullmatch(t):
        return False
    letters = [c for c in t if c.isalpha()]
    caps = len(letters) >= 2 and sum(c.isupper() for c in letters) >= 0.8 * len(letters)
    italic = re.fullmatch(r'_[^_].*_[.:]?', t) is not None and t.count('_') == 2
    numbered = re.fullmatch(r'(?:No\. )?[IVXL]+\.', t) is not None
    return caps or italic or numbered


SIGNATURE = re.compile(r'(?:B\.? FRANKLIN|BENJ\. FRANKLIN|B\. F\.)[.,]?')
DRAFT = []


def render_unit(uid, retained):
    """(text, record): the unit's paragraphs flattened, its run-in titles each joined to the paragraph after it."""
    blocks = [flat(p) for p in BLANK.split(retained) if p.strip()]
    titles, kept = TITLES.get(uid, []), KEPT_SHORT.get(uid, [])
    found = Counter()
    kinds = []
    for t in blocks:
        if t in titles:
            kinds.append('title')
            found[('title', t)] += 1
        elif title_shaped(t):
            if t in kept:
                found[('kept', t)] += 1
            elif STRUCTURE_DRAFT:
                DRAFT.append((uid, t))
            else:
                raise ValueError(f'{uid}: a title-shaped paragraph no list classifies: {t[:80]!r}')
            kinds.append('p')
        else:
            kinds.append('p')
    if not STRUCTURE_DRAFT:
        want = Counter([('title', t) for t in titles] + [('kept', t) for t in kept])
        require(found == want, f'{uid}: classified paragraphs differ: missing {sorted(want - found)[:3]}, '
                               f'extra {sorted(found - want)[:3]}')
    out, i, title_lines = [], 0, []
    while i < len(blocks):
        if kinds[i] == 'title':
            j = i
            while j + 1 < len(blocks) and kinds[j + 1] == 'title':
                j += 1
            require(j + 1 < len(blocks), f'{uid}: a run-in title ends the unit')
            line = ' '.join(blocks[i:j + 1])
            title_lines.append(line)
            out.append(line + '\n' + blocks[j + 1])
            i = j + 2
        else:
            out.append(blocks[i])
            i += 1
    text = '\n\n'.join(out)
    require(compact(text) == compact(retained), f'{uid}: rendering changed text')
    return text, dict(run_in_titles=title_lines, kept_short=list(kept))


# ═════════════════════════ One source ═════════════════════════

KEPT_BRACKETS_NOTE_LIKE = re.compile(r'\[(?:See |Cf\.|Tr\.|Illustration|Transcriber|In Mr\. Collinson|In the Phil|'
                                     r'The motion|Note\.|No date|_Question|It was first printed)|B\. V\.\]|Editor\.?\]')


def strip_source(n, s):
    start, end = envelope(s)
    require('[[' not in s[start:end], 'Reserved structure marker in source')
    ledger = Ledger(s)
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')

    def covered(x, y=None):
        y = x + 1 if y is None else y
        return next((r['category'] for a, b, r in ledger if a < y and x < b), None)

    segs = tile(n, s, start, end)
    units, marks = [], {}
    for kind, name, x, y, reason in segs:
        if kind == 'strip':
            ledger.add(x, y, name)
        else:
            units.append((name, x, y))
    for uid, x, y in units:
        marks[uid] = strip_unit(n, s, uid, x, y, ledger, covered)
    ledger.check_overlap()
    for what, pinned in (('marker_kept', MARKER_KEEP), ('asterisk_kept', ASTERISK_KEEP)):
        k = sum(v.get(what, 0) for v in marks.values())
        require(k == len(pinned.get(n, [])), f'pg{n}: {what}: {k} found, {len(pinned.get(n, []))} pinned')
    require([u for u, _, _ in units] == [u for u in U if U_SOURCE[u] == n], f'pg{n}: unit order')

    clean, texts, unit_report, joins, paras = [], [], [], [], []
    for uid, x, y in units:
        retained, seams, unit_joins = complement(s, ledger, x, y)
        join_guard(retained, seams, s)
        joins += [dict(unit_id=uid, **j) for j in unit_joins]
        text, rec = render_unit(uid, retained)
        require(text, f'{uid}: empty')
        title, date, evidence = U[uid]
        work = SECTION[uid.rsplit('-', 1)[0]]
        full = f'{work}, {title}'
        locator = f'{work} ({date or "n.d."}), {title}'
        if evidence is not None:
            require(compact(evidence) in compact(text), f'{uid}: date evidence not in its kept text: {evidence!r}')
            require(date in evidence or uid in BASIS_SPECIAL, f'{uid}: date {date} not in its evidence {evidence!r}')
        basis = BASIS_SPECIAL.get(uid) or (f'Its dateline, as printed: "{flat(evidence)}"; dated as written (the brief).'
                                           if evidence else 'PENDING: the edition prints no dateline (the brief).')
        require((date is None) == basis.startswith('PENDING'), f'{uid}: a PENDING date without a PENDING basis')
        clean.extend([f'[[unit {uid} | {full}]]', text])
        texts.append(text)
        paras += [(uid, None, p) for p in text.split('\n\n')]
        unit_report.append(dict(unit_id=uid, work=work, title=full, locator=locator, date=date, basis=basis,
                                lf_line_range=[lf(s, x), lf(s, y - 1)], headings=UNIT_HEADS[uid],
                                word_count=len(text.split()), marks=marks[uid], **rec))
    body = '\n\n'.join(texts)
    payload = '\n\n'.join(clean) + '\n'
    if STRUCTURE_DRAFT:
        return payload, dict(units=unit_report)

    # The kit's guards.
    numeric = numeric_guard(paras, kept=NUMERIC_KEPT)
    regions, region_units = find_regions(n, s, start, end)
    require([(u, a) for u, a, _ in region_units] == [(u, a) for u, a, _ in units], f'pg{n}: region units differ')
    region_counts = dict(Counter(k for _, _, k in regions))
    require(region_counts == EXPECTED_REGIONS[n], f'pg{n}: regions {region_counts}')
    leak = leak_guard(s, [(a, b) for _, a, b in region_units], regions, texts)
    sites = site_exact(s, ledger, regions, body, shapes=MARK_SHAPES)
    require(sites == EXPECTED_SITES[n], f'pg{n}: strip sites {sites}')
    whole, _, _ = complement(s, ledger, 0, len(s))
    require(compact(body) == compact(whole), 'Whole-source complement mismatch')

    # Ledger counts and conservation.
    counts = Counter(r['category'] for _, _, r in ledger)
    require(dict(counts) == EXPECTED_LEDGER[n], f'pg{n} ledger counts {dict(counts)}')
    chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside, kept_chars = nc(s[start:end]), nc(body)
    stripped = sum(v for k, v in chars.items() if k != 'envelope')
    require(inside - kept_chars - stripped == 0, 'Conservation inside the envelope')
    require(nc(s) - kept_chars - sum(chars.values()) == 0, 'Whole-source conservation')
    structural = nc(payload) - kept_chars
    require(structural == sum(nc(c) for c in clean[::2]), 'Structural conservation')

    # Contamination: per-category terms, the marks' own shapes, and every stripped heading as a paragraph.
    terms = {k: v for k, v in CONTAMINATION_TERMS.items() if k in counts and v}
    bad = {cat: contamination(body, t) for cat, t in terms.items() if contamination(body, t)}
    stray = [m.group() for m in NOTE_MARKER.finditer(body) if m.group() not in ('[6]',)]
    stray += [m.group() for m in ILLUSTRATION.finditer(body)] + [m.group() for m in SUPERSCRIPT.finditer(body)]
    runs = [m.group() for m in ASTERISK.finditer(body)]  # only the pinned in-sentence runs may remain
    stray += runs if len(runs) != len(ASTERISK_KEEP.get(n, [])) else []
    stray += ['FOOTNOTE'] if 'FOOTNOTE' in body else []
    heading_terms = {flat(s[a:b]) for a, b, r in ledger if r['category'] == 'heading'}
    blocks = {flat(p) for p in re.split(r'\n\n|\n', body)}
    heading_hits = sorted(t for t in heading_terms if t in blocks)
    require(not bad and not stray and not heading_hits, f'pg{n} contamination {bad} {stray[:5]} {heading_hits}')

    # Brackets kept as printed (rule 4): counted, none reading as the edition's, every one balanced.
    kept_brackets = [flat(m.group()) for m in re.finditer(r'\[(?:[^\[\]]|\[[^\[\]]*\])*\]', body)]
    require(len(kept_brackets) == KEPT_BRACKETS[n] and body.count('[') == body.count(']'),
            f'pg{n}: kept brackets {len(kept_brackets)}: {kept_brackets}')
    note_like = [b for b in kept_brackets if KEPT_BRACKETS_NOTE_LIKE.search(b)]
    require(not note_like, f'pg{n}: kept brackets read as the edition\'s: {note_like}')

    # PENDING: producer defects kept as printed (rule 10).
    pending = []
    blanks = body.count('[___]')
    if blanks:
        pending.append(dict(file=f'pg{n}.txt', kind=f'blank placeholders "[___]" kept as printed: {blanks}'))
    italics = body.count('_')
    if italics:
        pending.append(dict(file=f'pg{n}.txt', kind=f'italic markup kept as printed (Smith\'s precedent): '
                                                    f'{italics} underscores'))
    return payload, dict(
        source_sha256=SHA[n], raw_bytes=BYTES[n], edition=EDITION[n], units=unit_report,
        stripped_spans=[dict(r, reason=REASON.get((n, r['first_60']), '')) for _, _, r in ledger],
        ledger_counts=dict(counts), category_non_whitespace_chars=dict(chars),
        guards=dict(leak=dict(regions=leak['regions'], shingles=leak['shingles'], set_aside=leak['set_aside']),
                    sites_exact=sites, numeric_paragraphs=len(numeric), join_spaces=len(joins)),
        kept_brackets=kept_brackets, word_join_spaces_inserted=joins, pending=pending,
        conservation=dict(source_non_whitespace_chars=nc(s), envelope_non_whitespace_chars=inside,
                          clean_non_whitespace_chars=kept_chars, inside_stripped_non_whitespace_chars=stripped,
                          all_stripped_non_whitespace_chars=sum(chars.values()),
                          difference=inside - kept_chars - stripped,
                          whole_source_difference=nc(s) - kept_chars - sum(chars.values()),
                          structural_non_whitespace_chars=structural),
        contamination=dict(passed=True, terms=terms, heading_terms=len(heading_terms)),
        word_count=len(body.split()), clean_sha256=sha(payload.encode('utf-8')))


REASON = {}
U_SOURCE = {}


def _index():
    """Each unit's source, and each stripped segment's reason by its first 60 characters, for the report."""
    for n, rows in SEGMENTS.items():
        for kind, name, first, _, reason in rows:
            if kind == 'unit':
                U_SOURCE[name] = n
            elif reason:
                REASON[(n, first[:60])] = reason
        for uid in [r[1] for r in rows if r[0] == 'unit']:
            for cat, first, _, _, _, reason in INNER.get(uid, []):
                REASON[(n, first[:60])] = reason


def main():
    _index()
    require(list(U) == [r[1] for n in ORDER for r in SEGMENTS[n] if r[0] == 'unit'], 'Unit list differs from segments')
    manifest = None
    if (BASE / 'manifest.json').exists():
        manifest = json.loads((BASE / 'manifest.json').read_bytes())
        require(manifest['figure_id'] == 'benjamin_franklin', 'Manifest figure mismatch')
        require([(p['gutenberg_number'], p['sha256']) for p in manifest['source_provenance']] ==
                [(n, SHA[n]) for n in ORDER], 'Manifest pins differ from recipe')
    elif not STRUCTURE_DRAFT:
        raise ValueError('manifest.json missing')
    results = {}
    for n in ORDER:
        path = BASE / f'data/raw/pg{n}.txt'
        s = load_pinned(path, SHA[n], str(BASE / 'fetch.sh'))
        raw = path.read_bytes()
        require(len(raw) == BYTES[n] and raw.count(b'\r\n') == raw.count(b'\n') and '\r' not in s, f'pg{n}: bytes/CRLF')
        results[NAME[n]] = strip_source(n, s)
    if STRUCTURE_DRAFT:
        for uid, t in DRAFT:
            print(f'{uid}\t{t}')
        return
    require(sum(len(r['units']) for _, r in results.values()) == len(U), 'Total units')
    expected = [f'{name}: {cat}: {k} spans' for name, (_, r) in results.items() for cat, k in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions differ from ledger: {expected}')
    chronology = [(u['unit_id'], u['date'], u['basis']) for _, r in results.values() for u in r['units']]
    require([(c['unit_id'], c.get('date'), c['basis']) for c in manifest['chronology']['units']] == chronology,
            'Manifest chronology differs')
    dest = BASE / 'data/clean'
    dest.mkdir(parents=True, exist_ok=True)
    for name, (clean, r) in results.items():
        (dest / f'{name}.txt').write_bytes(clean.encode('utf-8'))
        g = r['guards']
        print(f'{name}: units {len(r["units"])}; words {r["word_count"]}; ledger {r["ledger_counts"]}; conservation '
              f'diff {r["conservation"]["difference"]}/{r["conservation"]["whole_source_difference"]}; kept brackets '
              f'{len(r["kept_brackets"])}; PENDING {len(r["pending"])}; clean {r["clean_sha256"]}')
        print(f'  guards: leak regions {g["leak"]["regions"]}, shingles {g["leak"]["shingles"]}, set aside '
              f'{g["leak"]["set_aside"]}; sites exact {g["sites_exact"]}; numeric {g["numeric_paragraphs"]}; '
              f'join spaces {g["join_spaces"]}')
    out = (json.dumps({k: r for k, (_, r) in results.items()}, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    (BASE / 'data/strip_report.json').write_bytes(out)
    print(f'Total units {len(U)}; strip_report.json SHA-256 {sha(out)}')


if __name__ == '__main__':
    if '--draft' in sys.argv:
        STRUCTURE_DRAFT = True
    main()
