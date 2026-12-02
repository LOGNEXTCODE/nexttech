/*
 * editions-nav.js · Navegación entre ediciones en el FOOTER de NextTech.
 * Repuebla la columna «Ediciones» del footer desde /editions.json, con enlaces
 * a TODAS las ediciones publicadas y marcando la edición actual (leída del
 * <meta name="edicion">). Auto-actualizable: al publicar una edición nueva basta
 * con regenerar el manifiesto; ninguna edición ya publicada reescribe su HTML.
 * Si el manifiesto no carga o no encuentra la columna, se deja el footer estático.
 *
 * Idioma: las etiquetas de editions.json vienen en español ("Junio 2026"); aquí se
 * traducen el mes y «próximamente» al idioma de la página (ES/EN/FR). Todas las
 * ediciones fijan <html lang> en applyLang(), así que se observa ese atributo y se
 * repinta la lista al cambiar de idioma, sin tocar el HTML de ninguna edición.
 * Separador «·» (regla «sin rayas», 29-sep-2026).
 */
(function () {
  var meta = document.querySelector('meta[name="edicion"]');
  var current = meta ? (meta.getAttribute('content') || '').trim() : '';

  var MESES_ES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
                  'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];
  var MESES = {
    es: MESES_ES,
    en: ['January', 'February', 'March', 'April', 'May', 'June', 'July',
         'August', 'September', 'October', 'November', 'December'],
    fr: ['Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet',
         'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre']
  };
  var SOON = { es: 'próximamente', en: 'coming soon', fr: 'prochainement' };

  function lang() {
    var l = (document.documentElement.getAttribute('lang') || 'es').slice(0, 2).toLowerCase();
    return MESES[l] ? l : 'es';
  }

  // "Junio 2026" → "June 2026" / "Juin 2026". Solo traduce el formato exacto «Mes Año»
  // con un mes conocido; cualquier otra etiqueta se muestra tal cual, sin traducir.
  function label(es, l) {
    var s = String(es);
    var m = /^(\S+) (\d{4})$/.exec(s.trim());
    var i = m ? MESES_ES.indexOf(m[1]) : -1;
    return i < 0 ? s : MESES[l][i] + ' ' + m[2];
  }

  function findList() {
    // La clave i18n del título varía entre ediciones: guion (01) o guion bajo (02).
    var title = document.querySelector('[data-i18n="footer_col_editions"], [data-i18n="footer-col-editions"]');
    if (!title || !title.parentElement) return null;
    return title.parentElement.querySelector('.footer-links-list');
  }

  function pad2(n) { return ('0' + n).slice(-2); }

  var NOW_BADGE = '<span style="display:inline-flex;align-items:center;gap:5px;margin-left:6px;background:rgba(250,60,15,0.15);border:1px solid rgba(250,60,15,0.4);padding:1px 7px;font-size:9px;letter-spacing:1.5px;color:var(--red);vertical-align:middle;"><span style="width:5px;height:5px;border-radius:50%;background:var(--red);display:inline-block;animation:pulse 1.5s ease-in-out infinite;"></span>NOW</span>';

  function render(ul, eds) {
    var l = lang();
    var latest = String(eds[eds.length - 1].n); // edición del mes en curso (la más alta)
    var html = '';
    eds.forEach(function (e) {
      var isCur = String(e.n) === current;      // la edición que estás viendo → resaltada
      var isLatest = String(e.n) === latest;    // la edición del mes → badge NOW
      var txt = e.label ? ' · ' + label(e.label, l) : '';
      html += '<li><a href="' + e.url + '"' + (isCur ? ' class="ed-foot-cur" aria-current="page"' : '') + '>#' + e.n + txt + (isLatest ? NOW_BADGE : '') + '</a></li>';
    });
    // Teaser de las 2 próximas ediciones aún no publicadas.
    var maxN = parseInt(latest, 10);
    for (var d = 1; d <= 2; d++) {
      html += '<li><span class="ed-foot-soon">→ #' + pad2(maxN + d) + ' · ' + SOON[l] + '</span></li>';
    }
    ul.innerHTML = html;
  }

  fetch('/editions.json', { cache: 'no-cache' })
    .then(function (r) { return r.json(); })
    .then(function (eds) {
      if (!Array.isArray(eds) || !eds.length) return;
      var ul = findList();
      if (!ul) return;
      eds.sort(function (a, b) { return String(a.n).localeCompare(String(b.n)); });
      injectStyle();
      render(ul, eds);
      // Repintar al cambiar de idioma (applyLang cambia <html lang>).
      if (window.MutationObserver) {
        new MutationObserver(function () { render(ul, eds); })
          .observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
      }
    })
    .catch(function () { /* sin manifiesto: se deja el footer estático */ });

  function injectStyle() {
    if (document.getElementById('ed-foot-style')) return;
    var st = document.createElement('style');
    st.id = 'ed-foot-style';
    st.textContent =
      ".ed-foot-cur{font-weight:700;opacity:1;}" +
      ".ed-foot-soon{opacity:0.28;font-size:13px;font-family:'JetBrains Mono',monospace;letter-spacing:0.5px;color:var(--grey);}" +
      /* Modo claro: var(--grey) es un gris claro fijo (#E1E1E8) pensado para
         fondo oscuro; sin este override el teaser es ilegible en claro. */
      "body.light .ed-foot-soon{color:#555570;opacity:0.75;}";
    document.head.appendChild(st);
  }
})();
