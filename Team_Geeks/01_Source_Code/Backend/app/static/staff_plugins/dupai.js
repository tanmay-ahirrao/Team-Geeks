/* AI duplicate suggestions on a case. Built with textContent only. Hidden when the feature is off. */
window.DupAiUI = (() => {
  const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || '', textContent: text || '' });
  const btn = (text, cls, fn) => {
    const b = el('button', 'btn btn-sm me-2 mt-1 ' + cls, text);
    b.type = 'button';
    b.onclick = async () => { b.disabled = true; try { await fn(); } catch (e) { toast(e.message, 'danger'); } b.disabled = false; };
    return b;
  };
  async function caseView(ref, panel) {
    const base = '/dup-ai/cases/' + encodeURIComponent(ref);
    try { if (!(await api(base)).borderline) return; } catch (e) { return; }
    if (QS.sel !== ref || $('dupAiBox')) return;
    const box = el('div', 'border rounded-3 p-2 mb-3 small'), out = el('div');
    box.id = 'dupAiBox';
    const decide = async (other, same) => {
      if (same && !confirm('Group these two cases? Both citizens are notified.')) return;
      await api(base + '/decide', { method: 'POST', json: { other, same } });
      loadDetail(ref);
    };
    box.append(btn('Check for possible duplicates (AI)', 'btn-outline-primary', async () => {
      const r = await api(base + '/check', { method: 'POST' });
      out.replaceChildren(...r.suggestions.map(s => {
        const row = el('div', 'mt-2'), quotes = el('div', 'text-muted', `“${s.quote_this}” / “${s.quote_other}”`);
        quotes.setAttribute('translate', 'no');
        row.append(el('strong', '', s.reference_no), quotes,
          btn('Same problem: group them', 'btn-action', () => decide(s.reference_no, true)),
          btn('Not the same', 'btn-outline-secondary', () => decide(s.reference_no, false)));
        return row;
      }));
      if (!r.available) out.append(el('div', 'mt-1', 'AI is unavailable. Normal grouping still works.'));
      else if (!r.suggestions.length) out.append(el('div', 'mt-1', 'No duplicate suggested.'));
    }), out);
    panel.prepend(box);
  }
  return { caseView };
})();
