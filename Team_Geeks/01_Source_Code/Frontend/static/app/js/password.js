/* The same blocking rules as the server, for the change and reset screens. Only mistakes are shown. */
function pwProblems(p, names) {
  var W = { en: ['Use at least 8 characters.', 'This password is too common.', 'Don’t use your name or username in the password.'],
    hi: ['कम से कम 8 अक्षर रखें।', 'यह पासवर्ड बहुत आम है।', 'पासवर्ड में अपना नाम या उपयोगकर्ता नाम न रखें।'],
    mr: ['किमान 8 अक्षरे वापरा.', 'हा पासवर्ड फार सामान्य आहे.', 'पासवर्डमध्ये तुमचे नाव किंवा वापरकर्तानाव वापरू नका.'] };
  var t = W[document.documentElement.lang] || W.mr, low = p.toLowerCase(), out = [];
  if (p.length < 8) out.push(t[0]);
  if (/^(password1?|password123|passw0rd|p@ssw0rd|12345678|123456789|qwerty123|abcd1234|iloveyou|welcome123)$/.test(low) || /^(.)\1+$/.test(low)) out.push(t[1]);
  var words = [];
  (names || []).forEach(function (n) { words = words.concat(String(n || '').toLowerCase().split(/\s+/)); });
  if (words.some(function (w) { return w.length > 2 && low.indexOf(w) > -1; })) out.push(t[2]);
  return out.join('\n');
}
