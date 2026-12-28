/*!
 * Reto «Pon a prueba tu ojo» · motor v1 · NextTech (LOGNEXT)
 *
 * Motor reutilizable: no contiene ningún escenario. Los datos de cada edición
 * están en /retos/NN.json y la página solo lleva el contenedor:
 *
 *   <div class="reto" id="reto-ojo" data-src="/retos/08.json"></div>
 *
 * Idioma: sigue al atributo lang de <html> (lo cambia applyLang de la edición).
 * Tema:   sigue a la clase «light» de <body> (solo CSS, ver reto.css).
 * No envía nada a ningún servidor. Si la página define trackPhishing(), se usa
 * para la medición que ya existía (evento de GA4, sujeto al consentimiento).
 *
 * Esta carpeta lleva la versión en la ruta (v1). Una edición publicada no debe
 * cambiar de comportamiento: los cambios incompatibles van a una carpeta v2.
 */
(function () {
  'use strict';

  var UI = {
    es: {
      meta: '{t} situaciones · unos 3 minutos', empezar: 'Empezar el reto',
      situacion: 'Situación {n} de {t}', pasos: ['Observa', 'Decide', 'Aprende'],
      examina: 'Pulsa cada parte del mensaje para examinarla.',
      encontradasFraude: 'Señales de alerta encontradas: {n} de {t}',
      encontradasFiable: 'Detalles examinados que importan: {n} de {t}',
      nadaRaro: 'Aquí no hay nada llamativo.', decidir: 'Ya lo tengo: decidir',
      volverObservar: 'Volver a observar', pista: 'Pista', solucion: 'Ver solución',
      pregunta: '¿Qué haces?', acierto: 'Buena decisión.', fallo: 'No es la mejor opción.',
      aprender: 'Ver qué te llevas', siguiente: 'Siguiente situación', resultado: 'Ver resultado',
      reiniciar: 'Reiniciar', salir: 'Salir', claves: 'Las claves de este mensaje',
      habito: 'El hábito que te llevas', fin: 'Reto completado',
      nota: 'Has elegido bien a la primera en {n} de {t} situaciones.',
      habitos: 'Hábitos sencillos para el día a día',
      de: 'De', para: 'Para', asunto: 'Asunto', correo: 'Correo', chat: 'Chat', externo: 'Externo',
      qr: 'Código QR de ejemplo', qrDemo: 'DEMO', error: 'El reto no se ha podido cargar. Recarga la página.'
    },
    en: {
      meta: '{t} situations · about 3 minutes', empezar: 'Start the challenge',
      situacion: 'Situation {n} of {t}', pasos: ['Observe', 'Decide', 'Learn'],
      examina: 'Select each part of the message to examine it.',
      encontradasFraude: 'Warning signs found: {n} of {t}',
      encontradasFiable: 'Details that matter examined: {n} of {t}',
      nadaRaro: 'Nothing notable here.', decidir: 'Got it: decide',
      volverObservar: 'Back to observing', pista: 'Hint', solucion: 'Show solution',
      pregunta: 'What do you do?', acierto: 'Good decision.', fallo: 'Not the best option.',
      aprender: 'See your takeaway', siguiente: 'Next situation', resultado: 'See result',
      reiniciar: 'Restart', salir: 'Exit', claves: 'The keys to this message',
      habito: 'Your takeaway habit', fin: 'Challenge completed',
      nota: 'You chose well at the first attempt in {n} of {t} situations.',
      habitos: 'Simple habits for every day',
      de: 'From', para: 'To', asunto: 'Subject', correo: 'Mail', chat: 'Chat', externo: 'External',
      qr: 'Sample QR code', qrDemo: 'DEMO', error: 'The challenge could not be loaded. Reload the page.'
    },
    fr: {
      meta: '{t} situations · environ 3 minutes', empezar: 'Commencer le défi',
      situacion: 'Situation {n} sur {t}', pasos: ['Observez', 'Décidez', 'Retenez'],
      examina: 'Sélectionnez chaque partie du message pour l’examiner.',
      encontradasFraude: 'Signaux d’alerte trouvés\u202f: {n} sur {t}',
      encontradasFiable: 'Détails importants examinés\u202f: {n} sur {t}',
      nadaRaro: 'Rien de notable ici.', decidir: 'C’est clair\u202f: décider',
      volverObservar: 'Revenir à l’observation', pista: 'Indice', solucion: 'Voir la solution',
      pregunta: 'Que faites-vous\u202f?', acierto: 'Bonne décision.', fallo: 'Ce n’est pas la meilleure option.',
      aprender: 'Voir ce que vous retenez', siguiente: 'Situation suivante', resultado: 'Voir le résultat',
      reiniciar: 'Recommencer', salir: 'Quitter', claves: 'Les clés de ce message',
      habito: 'L’habitude à retenir', fin: 'Défi terminé',
      nota: 'Vous avez bien choisi du premier coup dans {n} situations sur {t}.',
      habitos: 'Des habitudes simples pour tous les jours',
      de: 'De', para: 'À', asunto: 'Objet', correo: 'Courrier', chat: 'Chat', externo: 'Externe',
      qr: 'Code QR d’exemple', qrDemo: 'DÉMO', error: 'Le défi n’a pas pu être chargé. Rechargez la page.'
    }
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmt(s, v) { return s.replace(/\{(\w+)\}/g, function (_, k) { return v[k]; }); }
  function iniciales(n) { return n.split(/\s+/).slice(0, 2).map(function (p) { return p.charAt(0); }).join('').toUpperCase(); }

  // QR de adorno. NO codifica ninguna dirección: la rejilla es de 23 × 23 módulos
  // (un QR real mide 21, 25, 29…), el relleno es pseudoaleatorio y el centro va
  // tapado, así que ningún lector puede interpretarlo.
  function qrFalso(etiqueta) {
    var N = 23, seed = 20270106, r = '';
    function rnd() { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; }
    function ojo(x, y) { return (x < 7 && y < 7) || (x >= N - 7 && y < 7) || (x < 7 && y >= N - 7); }
    for (var y = 0; y < N; y++) for (var x = 0; x < N; x++) {
      if (!ojo(x, y) && rnd() > 0.52) r += '<rect x="' + x + '" y="' + y + '" width="1" height="1"/>';
    }
    [[0, 0], [N - 7, 0], [0, N - 7]].forEach(function (p) {
      r += '<path d="M' + p[0] + ' ' + p[1] + 'h7v7h-7z M' + (p[0] + 1) + ' ' + (p[1] + 1) + 'v5h5v-5z" fill-rule="evenodd"/>' +
           '<rect x="' + (p[0] + 2) + '" y="' + (p[1] + 2) + '" width="3" height="3"/>';
    });
    return '<svg class="reto-qr" viewBox="-1 -1 ' + (N + 2) + ' ' + (N + 2) + '" aria-hidden="true" focusable="false">' +
      '<rect x="-1" y="-1" width="' + (N + 2) + '" height="' + (N + 2) + '" fill="#fff"/><g fill="#111">' + r + '</g>' +
      '<rect x="6.5" y="9" width="10" height="5" rx="0.6" fill="#fff" stroke="#111" stroke-width="0.3"/>' +
      '<text x="11.5" y="12.6" text-anchor="middle" font-size="3" font-family="Arial,sans-serif" font-weight="700" fill="#111">' + esc(etiqueta) + '</text></svg>';
  }

  function Reto(root, datos) {
    this.root = root; this.d = datos; this.total = datos.situaciones.length;
    this.reiniciar(false);
    var yo = this;
    root.addEventListener('click', function (e) {
      var b = e.target.closest('[data-accion]');
      if (b && root.contains(b)) yo.accion(b.getAttribute('data-accion'), b.getAttribute('data-v'));
    });
    new MutationObserver(function () { yo.pinta(false); })
      .observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  }

  Reto.prototype.reiniciar = function (activo) {
    this.i = 0; this.paso = 0; this.activo = !!activo; this.fin = false; this.aciertos = 0; this.estado = [];
    for (var n = 0; n < this.total; n++) this.estado.push({ vistos: {}, ultimo: null, elegidas: [], resuelta: false, pista: false, solucion: false });
  };
  Reto.prototype.lang = function () {
    var l = (document.documentElement.lang || 'es').slice(0, 2);
    return this.d.textos[l] ? l : 'es';
  };
  Reto.prototype.mide = function (accion) {
    try { if (typeof window.trackPhishing === 'function') window.trackPhishing(accion); } catch (e) { /* la medición nunca rompe el reto */ }
  };

  Reto.prototype.accion = function (a, v) {
    var s = this.d.situaciones[this.i], e = this.estado[this.i];
    if (a === 'empezar') { this.reiniciar(true); this.mide('reto_inicio'); }
    else if (a === 'salir') { this.reiniciar(false); }
    else if (a === 'reiniciar') { this.reiniciar(true); }
    else if (a === 'examinar') { e.vistos[v] = true; e.ultimo = v; }
    else if (a === 'paso') { this.paso = +v; e.ultimo = null; }
    else if (a === 'pista') { e.pista = !e.pista; }
    else if (a === 'solucion') {
      s.bloques.forEach(function (b) { if (b.senal) e.vistos[b.k] = true; });
      if (!e.resuelta) { e.resuelta = true; if (!e.elegidas.length) this.mide('reto_' + s.id + '_solucion'); }
      e.solucion = true; this.paso = 2;
    }
    else if (a === 'elegir' && !e.resuelta) {
      if (e.elegidas.indexOf(v) < 0) e.elegidas.push(v);
      if (e.elegidas.length === 1) this.mide('reto_' + s.id + (v === s.correcta ? '_acierto' : '_fallo'));
      if (v === s.correcta) { e.resuelta = true; if (e.elegidas.length === 1) this.aciertos++; }
    }
    else if (a === 'siguiente') {
      if (this.i + 1 < this.total) { this.i++; this.paso = 0; }
      else { this.fin = true; this.mide('reto_fin'); }
    }
    this.pinta(a !== 'examinar' && a !== 'pista' && a !== 'elegir');
  };

  Reto.prototype.bloque = function (b, tx, u, e, s) {
    var t = tx.bloques[b.k] || {}, visto = e.vistos[b.k], c = '';
    if (b.tipo === 'remitente') c = '<span class="reto-avatar" aria-hidden="true">' + esc(iniciales(t.texto)) + '</span><span><strong>' + esc(t.texto) + '</strong><span class="reto-dir">&lt;' + esc(t.sub) + '&gt;</span></span>';
    else if (b.tipo === 'para') c = '<span class="reto-eti">' + u.para + ':</span> ' + esc(t.texto);
    else if (b.tipo === 'asunto') c = '<span class="reto-eti">' + u.asunto + ':</span> <strong>' + esc(t.texto) + '</strong>';
    else if (b.tipo === 'qr') c = qrFalso(u.qrDemo) + '<span class="reto-qr-pie">' + esc(t.texto) + '</span>';
    else if (b.tipo === 'archivo') c = '<span class="reto-doc" aria-hidden="true">W</span><span><strong>' + esc(t.texto) + '</strong><span class="reto-dir">' + esc(t.sub) + '</span></span>';
    else if (b.tipo === 'aviso') c = '<span aria-hidden="true">ⓘ</span> ' + esc(t.texto);
    else if (b.tipo === 'contacto') c = '<span class="reto-avatar" aria-hidden="true">' + esc(iniciales(t.texto)) + '</span><strong>' + esc(t.texto) + '</strong><span class="reto-chapa">' + u.externo + '</span>';
    else if (b.tipo === 'msg') c = '<span class="reto-hora">' + esc(t.sub) + '</span>' + esc(t.texto);
    else if (b.tipo === 'dato') c = '<span class="reto-eti">' + esc(t.sub) + '</span><strong>' + esc(t.texto) + '</strong>';
    else if (b.tipo === 'botones') c = t.texto.split('|').map(function (x) { return '<span class="reto-falso">' + esc(x) + '</span>'; }).join('');
    else c = esc(t.texto);
    var marca = visto ? (b.senal ? (s.tipo === 'fiable' ? ' es-bien' : ' es-senal') : ' es-neutro') : '';
    return '<button type="button" class="reto-b reto-b--' + b.tipo + marca + (e.ultimo === b.k ? ' es-actual' : '') +
      '" data-accion="examinar" data-v="' + esc(b.k) + '" aria-pressed="' + (visto ? 'true' : 'false') + '">' + c + '</button>';
  };

  Reto.prototype.simulacion = function (s, tx, u, e) {
    var yo = this, por = {};
    s.bloques.forEach(function (b) { (por[b.zona || 'cuerpo'] = por[b.zona || 'cuerpo'] || []).push(yo.bloque(b, tx, u, e, s)); });
    var j = function (z) { return (por[z] || []).join(''); };
    if (s.canal === 'correo') return '<div class="reto-sim reto-sim--correo"><div class="reto-barra"><span class="reto-app">Outlook</span><span>' + u.correo + '</span></div>' +
      '<div class="reto-cab">' + j('cabecera') + '</div><div class="reto-cuerpo">' + j('cuerpo') + '</div></div>';
    if (s.canal === 'chat') return '<div class="reto-sim reto-sim--chat"><div class="reto-barra"><span class="reto-app">Teams</span><span>' + u.chat + '</span></div>' +
      '<div class="reto-cab">' + j('cabecera') + '</div><div class="reto-cuerpo">' + j('cuerpo') + '</div></div>';
    return '<div class="reto-sim reto-sim--movil"><div class="reto-estado">' + j('estado') + '<span class="reto-cobertura" aria-hidden="true"><i></i><i></i><i></i><b></b></span></div>' +
      '<div class="reto-notif"><div class="reto-cab">' + j('cabecera') + '</div><div class="reto-cuerpo">' + j('cuerpo') + '</div></div></div>';
  };

  Reto.prototype.pinta = function (enfoca) {
    var L = this.lang(), u = UI[L] || UI.es, T = this.d.textos[L], h = '', yo = this;
    this.root.setAttribute('lang', L);
    if (!this.activo) {
      h = '<div class="reto-inicio"><p class="reto-meta">' + fmt(u.meta, { t: this.total }) + '</p>' +
          '<button type="button" class="reto-btn reto-btn--pri" data-accion="empezar">' + u.empezar + ' <span aria-hidden="true">→</span></button></div>';
    } else if (this.fin) {
      h = '<div class="reto-fin" tabindex="-1" data-foco><p class="reto-paso-t">' + u.fin + '</p><p class="reto-nota">' + fmt(u.nota, { n: this.aciertos, t: this.total }) + '</p>' +
          '<p class="reto-sub">' + u.habitos + '</p><ol class="reto-habitos">' +
          this.d.situaciones.map(function (s) { return '<li>' + esc(T[s.id].habito) + '</li>'; }).join('') + '</ol>' +
          '<div class="reto-acc"><button type="button" class="reto-btn reto-btn--pri" data-accion="reiniciar">' + u.reiniciar + '</button>' +
          '<button type="button" class="reto-btn" data-accion="salir">' + u.salir + '</button></div></div>';
    } else {
      var s = this.d.situaciones[this.i], tx = T[s.id], e = this.estado[this.i];
      var senales = s.bloques.filter(function (b) { return b.senal; });
      var halladas = senales.filter(function (b) { return e.vistos[b.k]; }).length;
      h += '<div class="reto-top"><span class="reto-cuenta" tabindex="-1" data-foco>' + fmt(u.situacion, { n: this.i + 1, t: this.total }) + '</span>' +
           '<span class="reto-util"><button type="button" class="reto-mini" data-accion="reiniciar">' + u.reiniciar + '</button>' +
           '<button type="button" class="reto-mini" data-accion="salir">' + u.salir + '</button></span></div>' +
           '<div class="reto-progreso" role="progressbar" aria-valuemin="0" aria-valuemax="' + this.total + '" aria-valuenow="' + (this.i + (this.paso === 2 ? 1 : 0)) +
           '" aria-label="' + fmt(u.situacion, { n: this.i + 1, t: this.total }) + '"><span style="width:' + Math.round(((this.i + this.paso / 3) / this.total) * 100) + '%"></span></div>' +
           '<ol class="reto-pasos">' + u.pasos.map(function (p, n) {
             return '<li class="' + (n === yo.paso ? 'es-actual' : n < yo.paso ? 'es-hecho' : '') + '"' + (n === yo.paso ? ' aria-current="step"' : '') + '><span>' + (n + 1) + '</span>' + p + '</li>';
           }).join('') + '</ol>' +
           '<h3 class="reto-titulo">' + esc(tx.titulo) + '</h3><p class="reto-contexto">' + esc(tx.contexto) + '</p>';
      if (this.paso < 2) {
        var nota = '';
        if (e.ultimo) {
          var b = s.bloques.filter(function (x) { return x.k === e.ultimo; })[0], tb = tx.bloques[b.k] || {};
          nota = '<p class="reto-nota-b' + (b.senal ? (s.tipo === 'fiable' ? ' es-bien' : ' es-senal') : '') + '">' + esc(tb.nota || u.nadaRaro) + '</p>';
        }
        h += '<div class="reto-dos"><div>' + this.simulacion(s, tx, u, e) + '</div><div class="reto-lado">';
        if (this.paso === 0) {
          h += '<p class="reto-ayuda">' + u.examina + '</p><p class="reto-contador">' + fmt(s.tipo === 'fiable' ? u.encontradasFiable : u.encontradasFraude, { n: halladas, t: senales.length }) + '</p>' +
               '<div class="reto-vivo" aria-live="polite">' + nota + (e.pista ? '<p class="reto-pista">' + esc(tx.pista) + '</p>' : '') + '</div>' +
               '<div class="reto-acc"><button type="button" class="reto-btn reto-btn--pri" data-accion="paso" data-v="1">' + u.decidir + ' <span aria-hidden="true">→</span></button>' +
               '<button type="button" class="reto-btn" data-accion="pista" aria-pressed="' + e.pista + '">' + u.pista + '</button></div>';
        } else {
          h += '<p class="reto-pregunta">' + esc(tx.pregunta || u.pregunta) + '</p><div class="reto-opciones">' +
               s.opciones.map(function (o) {
                 var el = e.elegidas.indexOf(o) >= 0, ok = o === s.correcta;
                 return '<button type="button" class="reto-op' + (el ? (ok ? ' es-ok' : ' es-ko') : '') + '" data-accion="elegir" data-v="' + o + '"' +
                        (e.resuelta || el ? ' disabled' : '') + '><span class="reto-letra">' + o.toUpperCase() + '</span><span>' + esc(tx.opciones[o].texto) +
                        (el ? '<span class="reto-porque"><strong>' + (ok ? u.acierto : u.fallo) + '</strong> ' + esc(tx.opciones[o].porque) + '</span>' : '') + '</span></button>';
               }).join('') + '</div><div class="reto-vivo" aria-live="polite">' + nota + (e.pista ? '<p class="reto-pista">' + esc(tx.pista) + '</p>' : '') + '</div><div class="reto-acc">' +
               (e.resuelta ? '<button type="button" class="reto-btn reto-btn--pri" data-accion="paso" data-v="2">' + u.aprender + ' <span aria-hidden="true">→</span></button>'
                           : '<button type="button" class="reto-btn" data-accion="pista" aria-pressed="' + e.pista + '">' + u.pista + '</button>' +
                             '<button type="button" class="reto-btn" data-accion="solucion">' + u.solucion + '</button>') +
               '<button type="button" class="reto-btn reto-btn--txt" data-accion="paso" data-v="0">' + u.volverObservar + '</button></div>';
        }
        h += '</div></div>';
      } else {
        h += '<div class="reto-dos"><div>' + this.simulacion(s, tx, u, e) + '</div><div class="reto-lado">' +
             '<p class="reto-correcta"><span class="reto-letra">' + s.correcta.toUpperCase() + '</span><span>' + esc(tx.opciones[s.correcta].texto) + '</span></p>' +
             '<p class="reto-aprende">' + esc(tx.aprende) + '</p><p class="reto-sub">' + u.claves + '</p><ul class="reto-claves">' +
             senales.map(function (b) { return '<li>' + esc(tx.bloques[b.k].nota) + '</li>'; }).join('') + '</ul>' +
             '<div class="reto-habito"><span>' + u.habito + '</span>' + esc(tx.habito) + '</div>' +
             '<div class="reto-acc"><button type="button" class="reto-btn reto-btn--pri" data-accion="siguiente">' + (this.i + 1 < this.total ? u.siguiente : u.resultado) + ' <span aria-hidden="true">→</span></button></div></div></div>';
      }
    }
    this.root.innerHTML = h;
    this.root.classList.toggle('es-activo', this.activo);
    if (enfoca) { var f = this.root.querySelector('[data-foco]'); if (f) f.focus({ preventScroll: false }); }
  };

  function arranca() {
    var root = document.getElementById('reto-ojo');
    if (!root || !root.getAttribute('data-src')) return;
    fetch(root.getAttribute('data-src'), { credentials: 'omit' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (datos) { new Reto(root, datos).pinta(false); })
      .catch(function () {
        var u = UI[(document.documentElement.lang || 'es').slice(0, 2)] || UI.es;
        root.innerHTML = '<p class="reto-error">' + u.error + '</p>';
      });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', arranca); else arranca();
})();
