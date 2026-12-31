/* Cases grouped by department, then category, then incident. The server does all filtering, scoping and ordering. */
window.CaseViewUI = (() => {
  const S = { q: '', dept: '', area: '', category: '', from: '', to: '', serial: '', closed: false, off: 0 };
  const SIZE = 50;
  let latest = 0;   // a slow older reply must not overwrite a newer one

  const params = extra => {
    const p = new URLSearchParams(extra || {});
    const map = { q: S.q, area: S.area, category_id: S.category, date_from: S.from, date_to: S.to, serial: S.serial };
    Object.entries(map).forEach(([k, v]) => { if (v) p.set(k, v); });
    if (S.closed) p.set('include_closed', 'true');
    return p;
  };

  // Elements are built with DOM calls and textContent, so case data is never read as HTML.
  const el = (tag, props = {}, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids);
    return node;
  };
  const button = (text, cls, onclick, disabled = false) => el('button', { type: 'button', className: cls, textContent: text, onclick, disabled });

  async function load() {
    const mine = ++latest;
    try {
      // While searching, one request returns matches and sidebar from the same scan, across all departments by default.
      let r, depts;
      if (S.q) {
        r = await api('/case-view/cases?' + params({ department_id: S.dept, limit: SIZE, offset: S.off }));
        depts = r.departments;
      } else {
        depts = (await api('/case-view/departments?' + params())).departments;
        if (mine !== latest || !$('cvSide')) return;
        if (!depts.some(d => d.department_id === S.dept)) {
          S.dept = (depts.find(d => d.open) || depts[0] || {}).department_id || '';
        }
      }
      if (mine !== latest || !$('cvSide')) return;
      const pick = (id, name, note) => el('button', {
        type: 'button', className: 'btn btn-sm text-start border ' + (id === S.dept ? 'btn-trust' : ''),
        onclick: () => { S.dept = id; S.off = 0; load(); } },
        el('div', { className: 'fw-semibold', textContent: name }), el('div', { className: 'small', textContent: note }));
      $('cvSide').replaceChildren(...(S.q ? [pick('', 'All departments', 'every match')] : []),
        ...depts.map(d => pick(d.department_id, d.department_name, `${d.open} open · ${d.overdue} overdue · ${d.urgent} urgent`)));
      if (!S.q) r = await api('/case-view/cases?' + params({ department_id: S.dept, limit: SIZE, offset: S.off }));
      if (mine !== latest || !$('cvList')) return;
      render(r);
    } catch (e) { if (mine === latest && $('cvList')) $('cvList').textContent = e.message; }
  }

  function card(c) {
    const open = () => act(() => loadDetail(c.reference_no));
    const due = c.overdue ? 'Overdue' : c.due_date ? 'Due ' + new Date(c.due_date).toLocaleDateString() : '';
    return el('div', { className: 'queue-item p-2 mb-1' + (c.incident_id !== null ? ' ms-3' : ''), tabIndex: 0, role: 'button',
      onclick: open, onkeydown: e => { if (e.key === 'Enter') open(); } },
      el('div', { className: 'd-flex justify-content-between' },
        el('code', { className: 'small fw-bold', textContent: (c.sensitive ? '🔒 ' : '') + c.reference_no }),
        el('span', { className: 'badge badge-' + c.level, textContent: levelName(c.level) })),
      el('div', { className: 'small' }, el('code', { textContent: c.incident_token || '' })),
      el('div', { className: 'small', textContent: [c.locality, c.taluka].filter(Boolean).join(', ') }),
      el('div', { className: 'small ' + (c.overdue ? 'text-danger' : 'text-muted'), textContent: `${c.status} · ${due}` }),
      ...(c.match_reason ? [el('div', { className: 'small fst-italic', textContent: c.match_reason })] : []));
  }

  function summary(s) {
    const line = (title, rows) => el('div', { textContent: `${title}: ` + (rows.map(x => `${x.label} ${x.count}`).join(' · ') || 'none') });
    $('cvTotals').replaceChildren(el('div', { className: 'fw-bold', textContent: `Total: ${s.total}` }),
      line('Urgency', s.urgency), line('Status', s.status), line('Department', s.department));
  }

  function render(r) {
    summary(r.summary);
    let cat = null, inc = null, group = null;
    const nodes = [];
    if (r.unreadable) nodes.push(el('p', { className: 'text-danger small', textContent: `${r.unreadable} case(s) could not be decrypted: only their number and place were searched.` }));
    r.items.forEach(c => {
      if (c.match) {          // search results: two flat groups, best first
        if (c.match !== group) { group = c.match; nodes.push(el('h6', { className: 'fw-bold mt-3 mb-1', textContent: group === 'exact' ? `Exact matches (${r.exact})` : `Possibly related (${r.related})` })); }
        nodes.push(card(c));
        return;
      }
      if (c.category_name !== cat) { cat = c.category_name; inc = null; nodes.push(el('h6', { className: 'fw-bold mt-3 mb-1', textContent: cat })); }
      if (c.incident_id !== null && c.incident_id !== inc) {
        nodes.push(el('div', { className: 'small text-muted mt-2', textContent: `Incident #${c.incident_id}: ${c.incident_size} report(s) in this list` }));
      }
      inc = c.incident_id;
      nodes.push(card(c));
    });
    if (!nodes.length) nodes.push(el('p', { className: 'text-muted small mt-2', textContent: 'No cases match.' }));
    $('cvList').replaceChildren(...nodes);
    const last = r.offset + r.items.length, cls = 'btn btn-sm btn-outline-primary';
    $('cvPage').replaceChildren(
      button('Previous', cls, () => { S.off = Math.max(0, S.off - SIZE); load(); }, !r.offset),
      el('span', { className: 'small', textContent: `${r.items.length ? r.offset + 1 : 0}–${last} of ${r.total}` }),
      button('Next', cls, () => { S.off += SIZE; load(); }, last >= r.total));
  }

  const field = (id, label, control, width = 'col-md-2') => el('div', { className: 'col-6 ' + width },
    el('label', { className: 'small', htmlFor: id, textContent: label }), Object.assign(control, { id }));
  const input = (type, value) => el('input', { type, value, className: 'form-control form-control-sm' });

  async function tab() {
    const cats = await api('/categories');
    const select = el('select', { className: 'form-select form-select-sm' }, el('option', { value: '', textContent: 'All' }),
      ...cats.map(c => el('option', { value: c.category_id, textContent: c.subcategory })));
    select.value = S.category;
    const closed = el('input', { type: 'checkbox', checked: S.closed, className: 'form-check-input d-block' });
    const panel = (width, ...kids) => el('div', { className: width }, ...kids);
    $('mainPane').replaceChildren(
      el('div', { className: 'card-gov p-3 mb-3' }, el('div', { className: 'row g-2 align-items-end' },
        field('cvQ', 'Search words, reference number or token (press Enter)', Object.assign(input('search', S.q), { maxLength: 200 }), 'col-12'),
        field('cvArea', 'Area (taluka or locality)', input('text', S.area)),
        field('cvCat', 'Category', select, 'col-md-3'),
        field('cvFrom', 'Filed from', input('date', S.from)), field('cvTo', 'Filed to', input('date', S.to)),
        field('cvSerial', 'Serial number', input('number', S.serial)), field('cvClosed', 'Closed too', closed, 'col-md-1'))),
      el('div', { className: 'row g-3' },
        panel('col-lg-3', el('div', { className: 'd-flex flex-column gap-1 list-scroll', id: 'cvSide' })),
        panel('col-lg-4', el('div', { className: 'card-gov p-3' }, el('div', { className: 'list-scroll', id: 'cvList' }),
          el('div', { className: 'd-flex justify-content-between align-items-center mt-2', id: 'cvPage' }), el('div', { className: 'small border-top pt-2 mt-2', id: 'cvTotals' }),
          button('Download CSV', 'btn btn-sm btn-outline-secondary mt-2',
            () => dlCsv('/case-view/export.csv?' + params({ department_id: S.dept }), 'cases.csv')))),
        panel('col-lg-5', el('div', { className: 'card-gov p-3', id: 'detailPanel' },
          el('p', { className: 'text-muted small', textContent: 'Select a case to open it.' })))));
    Object.entries({ cvQ: 'q', cvArea: 'area', cvCat: 'category', cvFrom: 'from', cvTo: 'to', cvSerial: 'serial', cvClosed: 'closed' })
      .forEach(([id, key]) => { $(id).onchange = () => { S[key] = id === 'cvClosed' ? $(id).checked : $(id).value.trim(); if (id === 'cvQ') S.dept = ''; S.off = 0; load(); }; });
    await load();
  }
  return { tab };
})();
