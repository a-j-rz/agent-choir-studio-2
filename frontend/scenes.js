// Phase 10d. The working cards' pictures and the figures' one-line bios. Display only: the bios are
// written by hand from general knowledge, not from the corpora, and reach no prompt and no trace.
// Needs AV (avatars.js). All motion is CSS, so prefers-reduced-motion stills it.
//   SC.host() SC.researcher() SC.oracle(figureId) SC.editor()
//   SC.detective({rows, cols, at}): the run in miniature, a column per seat and a row per round;
//   at {row, col}, counted from 0, settles the glass on that turn; without it the glass roams.
//   rest: true lays the glass down on the last turn, with no mark: the work is over.
//   SC.css: put once in a <style>.   BIO[figureId]
const BIO = {
  marcus_aurelius: "Emperor of Rome. Writes notes to self.",
  plato: "Founder, the Academy. Trained under Socrates.",
  frederick_douglass: "Editor, The North Star. Abolitionist, usually on tour.",
  charles_darwin: "Naturalist. Back from the Beagle, busy with barnacles.",
  sun_tzu: "General. Prefers to win without the battle.",
  william_shakespeare: "Playwright. Part-owner of the Globe.",
  carl_jung: "Psychiatrist. Will ask about your dreams.",
  aristotle: "Founder, the Lyceum. Former tutor to Alexander.",
  john_stuart_mill: "MP for Westminster. Started Greek at three.",
  mary_wollstonecraft: "Author. Former governess, with notes.",
  jane_austen: "Novelist. Published as “A Lady”.",
  david_hume: "Historian and sceptic. Good company at dinner.",
  confucius: "Teacher. Available to the right ruler.",
  saint_paul: "Tentmaker. Travels a lot, writes letters.",
  karl_marx: "Journalist. Find him in the British Museum reading room.",
  adam_smith: "Professor of moral philosophy. Later, customs commissioner.",
  rene_descartes: "Mathematician. Works from bed.",
  john_locke: "Physician and philosopher. Starts with a blank sheet.",
  immanuel_kant: "Professor, Königsberg. Daily walk, same time.",
  friedrich_nietzsche: "Former professor of philology. Working from the Alps.",
  niccolo_machiavelli: "Former secretary, Florence. Open to work.",
  thomas_hobbes: "Tutor and translator. Plans for the worst.",
  benjamin_franklin: "Printer, postmaster, diplomat. Flies kites.",
  william_james: "Professor of psychology, Harvard. Goes with what works.",
  florence_nightingale: "Superintendent of nurses, Scutari. Brings the statistics.",
  emma_goldman: "Editor, Mother Earth. Lecturer, often in custody.",
  maria_montessori: "Physician. Opened a school in a Roman tenement.",
  murasaki_shikibu: "Lady-in-waiting to the Empress. Writing a very long novel.",
};
const SC = (() => {
const svg=(bg,i)=>`<svg class="scene" aria-hidden="true" viewBox="0 0 300 260" preserveAspectRatio="xMidYMid slice"><rect width="300" height="260" fill="${bg}"/>${i}</svg>`;
const inner=r=>AV.role(r).replace(/<svg[^>]*>/,'').replace('</svg>','').replace(/<rect width="100" height="100"[^>]*>|<rect x="0" y="0" width="100" height="100"[^>]*>/,'');
const host=()=>svg('#f3c9bd',[0,.6,1.2].map(d=>`<circle class="wv" style="animation-delay:${d}s" cx="150" cy="130" r="95" fill="none" stroke="#c0392f" stroke-width="5"/>`).join('')+`<g transform="translate(70 50) scale(1.6)">${inner('H')}</g>`);
const researcher=()=>svg('#141d4a',Array.from({length:34},(_,i)=>`<circle class="tw" style="animation-delay:${i%7*.25}s" cx="${(i*83)%300}" cy="${(i*47)%190}" r="${1+i%3*.7}" fill="#fff3c4"/>`).join('')+`<path d="M0 215Q150 180 300 215V260H0Z" fill="#0a1030"/><g class="tele"><path d="M150 170L270 10L340 90Z" fill="#ffe08a" opacity=".16"/><g transform="translate(150 178) rotate(-38)"><rect x="-58" y="-11" width="40" height="22" fill="#8a5a2b" stroke="#2b1d1a" stroke-width="4"/><rect x="-20" y="-15" width="46" height="30" fill="#c8963e" stroke="#2b1d1a" stroke-width="4"/><rect x="24" y="-20" width="50" height="40" rx="3" fill="#e8bd5f" stroke="#2b1d1a" stroke-width="4"/></g></g><path d="M150 182L118 246M150 182V248M150 182L182 246" stroke="#b07a45" stroke-width="6" stroke-linecap="round"/>`);
const oracle=f=>svg('#4b2f6b',`<path d="M0 90Q150 30 300 90V180H0Z" fill="#e0856a"/><circle class="sun" cx="215" cy="125" r="46" fill="#ffe3a1"/><ellipse cx="150" cy="226" rx="190" ry="52" fill="#55703f"/><g transform="translate(150 78) scale(1.3)">${inner('O').replace(/<path d="M0 0H100V58H0Z"[^>]*>|<path d="M0 34[^>]*>|<ellipse[^>]*>|<circle[^>]*>/g,'')}</g><svg x="22" y="118" width="84" height="84">${AV.person(f)}</svg><g class="msgo"><rect x="84" y="104" width="44" height="30" rx="4" fill="#fffaf0" stroke="#2b1d1a" stroke-width="3"/><path d="M84 106L106 122L128 106" fill="none" stroke="#2b1d1a" stroke-width="3"/></g>`);
const editor=()=>svg('#dfe6d2',`<rect x="36" y="46" width="228" height="180" rx="6" fill="#fffdf7" stroke="#b9c2a8" stroke-width="3"/><g class="ink" fill="none" stroke="#2b3a67" stroke-width="5" stroke-linecap="round"><path d="M60 92Q90 80 120 92T180 92T238 90"/><path d="M60 130Q90 118 120 130T180 130T238 128"/><path d="M60 168Q90 156 120 168T180 168T238 166"/></g><g class="quill"><g transform="translate(38 40) scale(1.05)">${inner('E').replace(/<path d="M14 86[^>]*>/,'')}</g></g>`);
let made = 0;
function detective({rows = 1, cols = 4, at = null, rest = false} = {}) {
  const C = ['#1f4fa3', '#b07a1a', '#0c6b6b', '#6a3fb0'], n = `sc${++made}`;
  const pw = 264 / cols, ph = Math.min(58, 232 / rows), w = pw - 10, hh = ph - 10, top = 130 - rows * ph / 2 + 5;
  const X = c => 23 + c * pw, Y = r => top + r * ph;
  let page = '';
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const x = X(c), y = Y(r), hit = at && at.row === r && at.col === c;
    page += `<rect x="${x}" y="${y}" width="${w}" height="${hh}" rx="5" fill="#fffdf7"/><rect x="${x + 5}" y="${y + 6}" width="10" height="10" rx="3" fill="${C[c % 4]}"/>`
      + [0, 1, 2].map(l => `<rect x="${x + (l ? 5 : 19)}" y="${y + (l ? 12 + l * 10 : 9)}" width="${(w - (l ? 10 : 26)) * (1 - (r * 7 + c * 5 + l * 11) % 5 / 14)}" height="4" rx="2" fill="#b9a99a"/>`).join('')
      + (hit ? `<path d="M${x + 5} ${y + hh - 8}q4 -6 8 0t8 0t8 0t8 0" fill="none" stroke="#d2380f" stroke-width="3"/>` : '');
  }
  const mid = (r, c) => [X(c) + w / 2, Y(r) + hh / 2];
  const still = at || rest;
  const stops = at ? [mid(at.row, at.col)] : rest ? [mid(rows - 1, cols - 1)] : Array.from({length: rows}, (_, r) => Array.from({length: cols}, (_, c) => mid(r, r % 2 ? cols - 1 - c : c))).flat();
  if (!still) stops.push(stops[0]);
  const frames = f => stops.map((p, i) => `${stops.length > 1 ? (100 * i / (stops.length - 1)).toFixed(2) : 0}%{transform:${f(p)}}`).join('');
  const lens = ([x, y]) => `translate(${x}px,${y}px)`, big = ([x, y]) => `scale(1.7) translate(${-x}px,${-y}px)`;
  const time = `${Math.max(6, stops.length * 1.1)}s linear infinite`, move = k => still ? '' : `animation:${n}${k} ${time}`;
  return svg('#f2dda6', `<style>@keyframes ${n}l{${frames(lens)}}@keyframes ${n}b{${frames(big)}}</style><defs><clipPath id="${n}"><circle r="36"/></clipPath></defs>${page}`
    + `<g style="transform:${lens(stops[0])};${move('l')}"><path d="M27 27L62 62" stroke="#2b1d1a" stroke-width="15" stroke-linecap="round"/><path d="M27 27L62 62" stroke="#8a4a2e" stroke-width="9" stroke-linecap="round"/><circle r="36" fill="#f2dda6"/><g clip-path="url(#${n})"><g style="transform:${big(stops[0])};${move('b')}">${page}</g></g><circle r="38" fill="none" stroke="#2b1d1a" stroke-width="9"/><circle r="38" fill="none" stroke="#b8862f" stroke-width="5"/><path d="M-22 -10Q-18 -24 -4 -26" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/></g>`);
}
const css = `.scene{display:block;width:100%;height:100%}
.scene .wv{animation:sc-wv 1.9s infinite;transform-origin:150px 130px}@keyframes sc-wv{from{opacity:.9;scale:.6}to{opacity:0;scale:1.5}}.scene .tele{animation:sc-te 5s ease-in-out infinite alternate;transform-origin:150px 190px}@keyframes sc-te{from{rotate:-16deg}to{rotate:15deg}}.scene .tw{animation:sc-tw 1.6s infinite alternate}@keyframes sc-tw{to{opacity:.15}}
.scene .msgo{animation:sc-go 4.5s infinite}@keyframes sc-go{0%{translate:0 0;opacity:0}12%{opacity:1}42%{translate:128px -14px;opacity:1}50%,60%{translate:128px -14px;opacity:0}68%{opacity:1}96%{translate:0 0;opacity:1}100%{opacity:0;translate:0 0}}.scene .sun{animation:sc-su 4.5s infinite}@keyframes sc-su{0%,35%{opacity:.25}55%{opacity:1}85%,100%{opacity:.25}}
.scene .ink path{stroke-dasharray:230;stroke-dashoffset:230;animation:sc-ik 6s infinite}.scene .ink path:nth-child(2){animation-delay:1.2s}.scene .ink path:nth-child(3){animation-delay:2.4s}@keyframes sc-ik{25%,90%{stroke-dashoffset:0}100%{stroke-dashoffset:0;opacity:0}}.scene .quill{animation:sc-qu 1.2s infinite}@keyframes sc-qu{0%{translate:0 0}25%{translate:60px -5px}50%{translate:120px 2px}75%{translate:180px -5px}100%{translate:0 0}}
`;
return {host, researcher, oracle, editor, detective, css};
})();
