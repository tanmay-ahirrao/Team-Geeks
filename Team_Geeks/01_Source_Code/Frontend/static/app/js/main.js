/* Start-up. Runs last, when every other file has loaded: backend check, service worker, first draw.
   Signed-out visitors already see the welcome screen (welcome.js drew it first); signed-in ones see home straight away,
   and are sent back to the welcome screen if the server says the session has ended (see sync() and sessionEnded()). */
probe().then(b=>{if(!b){if(!tk){WL.down=true;wlBan()}return}if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});loadPub();if(tk)sync().then(()=>{if(!tk)return;render();flushPending();emLoad()});else{C={...EMPTY};render()}});
geo();render();sc();reveal();addEventListener('resize',()=>{pill();geo();sc()});document.fonts&&document.fonts.ready.then(()=>{geo();sc()});
