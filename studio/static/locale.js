/* Resolve before rendering, so there is no Chinese flash in an English system. */
(() => {
  'use strict';
  const key = 'abs:ui-language', fontKey = 'abs:ui-font';
  const fonts = ['harmony','noto'];
  const choices = ['system','zh-CN','en'];
  const params = new URL(location.href).searchParams;
  // Presentation only; this marker grants no desktop capabilities.
  if(params.get('native')==='1')document.documentElement.dataset.nativeWindow='true';
  const fromUrl = params.get('uiLang');
  let font = params.get('uiFont');
  if (!fonts.includes(font)) { try { font=localStorage.getItem(fontKey); } catch {} }
  if (!fonts.includes(font)) font='harmony';
  let choice = fromUrl;
  if (!choices.includes(choice)) {
    try { choice=localStorage.getItem(key); } catch {}
  }
  if (!choices.includes(choice)) choice='system';
  const fromSystem=()=>/^zh(?:-|$)/i.test(navigator.languages?.[0] || navigator.language || 'en')?'zh-CN':'en';
  const selected=choice==='system'?fromSystem():choice;
  window.studioLanguage=selected;
  window.studioT=(zh,en)=>selected==='en'?(en ?? zh):zh;
  document.documentElement.lang=selected;
  document.documentElement.dataset.uiFont=font;
  window.studioLocale=Object.freeze({preference:choice, font, select(next,nextFont) {
    if (!choices.includes(next) || !fonts.includes(nextFont)) return;
    const url=new URL(location.href);
    try {
      localStorage.setItem(key,next);localStorage.setItem(fontKey,nextFont);
      url.searchParams.delete('uiLang');url.searchParams.delete('uiFont');
    } catch { url.searchParams.set('uiLang',next);url.searchParams.set('uiFont',nextFont); }
    // Use reload for same-URL changes. Navigating to the current hash alone
    // would not reinitialize the rendering code.
    if (url.href===location.href) location.reload(); else location.replace(url.href);
  }});
  window.addEventListener('languagechange',()=>{
    if(choice==='system' && selected!==fromSystem() && !window.studioLocaleBusy?.()) location.reload();
  });
})();
