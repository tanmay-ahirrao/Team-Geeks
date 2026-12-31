/* v3 home page: hero, How It Works, laptop header and the chat / quick form choice. */
(function () {
  var W = {
    en: { badge: 'Public Grievance Redressal Portal', h: 'Speak Up.\nWe Take Action.', p: 'Raise your concerns, follow their progress, and connect with the right authorities for timely and transparent action.', reg: 'Register a Grievance', trk: 'Track My Complaint', how: 'How It Works', sub: 'Simple 3-step process to redress your grievance', steps: [['Submit', 'File your grievance with chat or a form, with photo and location.'], ['Track', 'Get updates and track progress.'], ['Resolve', 'See the resolution and give your feedback.']], nav: ['Home', 'My Complaints', 'Reports', 'Settings'], pick: 'How would you like to register?', chat: 'Chat with assistant', form: 'Fill quick form', close: 'Close' },
    hi: { badge: 'सार्वजनिक शिकायत निवारण पोर्टल', h: 'आवाज़ उठाएँ।\nहम कार्रवाई करेंगे।', p: 'अपनी समस्या बताएँ, उसकी प्रगति देखें और समय पर पारदर्शी कार्रवाई के लिए सही अधिकारियों से जुड़ें।', reg: 'शिकायत दर्ज करें', trk: 'मेरी शिकायत देखें', how: 'यह कैसे काम करता है', sub: 'शिकायत निवारण के 3 आसान चरण', steps: [['दर्ज करें', 'चैट या फ़ॉर्म से फ़ोटो और स्थान के साथ शिकायत दर्ज करें।'], ['निगरानी करें', 'अपडेट पाएँ और प्रगति देखें।'], ['समाधान', 'समाधान देखें और अपनी राय दें।']], nav: ['मुख्य पृष्ठ', 'मेरी शिकायतें', 'रिपोर्ट', 'सेटिंग्स'], pick: 'शिकायत कैसे दर्ज करना चाहेंगे?', chat: 'सहायक से चैट करें', form: 'त्वरित फ़ॉर्म भरें', close: 'बंद करें' },
    mr: { badge: 'सार्वजनिक तक्रार निवारण पोर्टल', h: 'आवाज उठवा.\nआम्ही कार्यवाही करू.', p: 'तुमची समस्या मांडा, तिची प्रगती पाहा आणि वेळेत पारदर्शक कार्यवाहीसाठी योग्य अधिकाऱ्यांशी जोडले जा.', reg: 'तक्रार नोंदवा', trk: 'माझी तक्रार पहा', how: 'हे कसे काम करते', sub: 'तक्रार निवारणाचे 3 सोपे टप्पे', steps: [['नोंदवा', 'चॅट किंवा फॉर्मद्वारे फोटो आणि ठिकाणासह तक्रार नोंदवा.'], ['पाठपुरावा', 'अपडेट मिळवा आणि प्रगती पाहा.'], ['निवारण', 'निवारण पाहा आणि तुमचा अभिप्राय द्या.']], nav: ['मुख्यपृष्ठ', 'माझ्या तक्रारी', 'अहवाल', 'सेटिंग्ज'], pick: 'तक्रार कशी नोंदवायची?', chat: 'सहाय्यकाशी चॅट करा', form: 'झटपट फॉर्म भरा', close: 'बंद करा' }
  };
  var d = document, $id = function (i) { return d.getElementById(i); };
  var IC = ['<path d="M9 5h16l6 6v24H9zM14 16h12M14 22h12M14 28h7"/>', '<path d="M8 10h18a6 6 0 010 12H14a6 6 0 000 12h8"/><circle cx="30" cy="30" r="5"/><path d="M34 34l4 4"/>', '<path d="M6 16L20 7l14 9M9 18v13M17 18v13M25 18v13M6 34h28"/>'];
  function make(tag, props) { var e = d.createElement(tag); for (var k in props) e[k] = props[k]; return e; }
  var top = $id('top'), brand = make('div', { className: 'hm-brand' }), links = make('div', { className: 'hm-links' }), reg = make('button', { id: 'hmReg', type: 'button' });
  brand.innerHTML = '<img alt="" src="/static/app/icons/icon-192.png"><span>Shikayat Sarathi</span>';
  [0, 1, 2, 3].forEach(function (i) { links.appendChild(make('button', { type: 'button', onclick: function () { go(i); } })); });
  var about = make('a', { id: 'hmAbout', href: '/about' }); links.appendChild(about); top.insertBefore(links, top.firstChild); top.insertBefore(brand, links); top.appendChild(reg);
  var pick = make('dialog', { id: 'hmPick' });
  pick.innerHTML = '<h3></h3><button type="button" data-p="chat"></button><button type="button" data-p="form"></button><button type="button" data-p="close"></button>';
  d.body.appendChild(pick);
  pick.onclick = function (e) { var p = e.target.getAttribute('data-p'); if (!p) return; pick.close(); if (p === 'chat') openChat(); if (p === 'form') openQF(); };
  d.addEventListener('click', function (e) {
    if (e.target.closest('#bReg,#hmReg')) { e.preventDefault(); e.stopImmediatePropagation(); pick.showModal(); }
    else setTimeout(state, 0);
  }, true);
  function state() {
    var on = $id('v0').classList.contains('on'); d.body.classList.toggle('hm-on', on);
    links.querySelectorAll('button').forEach(function (b, i) { if (d.querySelectorAll('.view')[i].classList.contains('on')) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
  }
  function paint() {
    var t = W[d.documentElement.lang] || W.mr;
    $id('hmBadge').textContent = t.badge; $id('hmH').textContent = t.h; $id('hmP').textContent = t.p;
    $id('bReg').textContent = t.reg + ' →'; $id('bTrk').textContent = t.trk; reg.textContent = t.reg;
    about.textContent = { en: 'About Us', hi: 'हमारे बारे में', mr: 'आमच्याबद्दल' }[d.documentElement.lang] || 'आमच्याबद्दल'; about.href = '/about?lang=' + (d.documentElement.lang || 'mr'); $id('hmHow').textContent = t.how; $id('hmSub').textContent = t.sub;
    $id('hmSteps').innerHTML = t.steps.map(function (s, i) { return '<li><svg viewBox="0 0 40 40" aria-hidden="true">' + IC[i] + '</svg><b>0' + (i + 1) + '. ' + s[0] + '</b><span>' + s[1] + '</span></li>'; }).join('');
    links.querySelectorAll('button').forEach(function (b, i) { b.textContent = t.nav[i]; });
    pick.querySelector('h3').textContent = t.pick;
    pick.querySelectorAll('button').forEach(function (b) { b.textContent = t[b.getAttribute('data-p')]; });
    state();
  }
  new MutationObserver(paint).observe(d.documentElement, { attributes: true, attributeFilter: ['lang'] });
  d.querySelectorAll('.view').forEach(function (v) { new MutationObserver(state).observe(v, { attributes: true, attributeFilter: ['class'] }); });
  paint(); setTimeout(paint, 600);
})();
