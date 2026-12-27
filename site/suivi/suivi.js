(() => {
  // Classes du jeu (identifiants du client, comme public/ui/breeds/<id>.png et tools/discord/setup.py).
  const CLASSES = { 1: 'Féca', 2: 'Osamodas', 3: 'Enutrof', 4: 'Sram', 5: 'Xélor', 6: 'Ecaflip', 7: 'Eniripsa', 8: 'Iop',
    9: 'Crâ', 10: 'Sadida', 11: 'Sacrieur', 12: 'Pandawa', 13: 'Roublard', 14: 'Zobal', 15: 'Steamer', 16: 'Eliotrope',
    17: 'Huppermage', 18: 'Ouginak', 20: 'Forgelance' };
  const COLUMNS = [
    ['nouveau', 'Nouveau', 'Signalé, pas encore examiné.'],
    ['confirme', 'Confirmé', 'Reproduit : la correction est à faire.'],
    ['en-cours', 'En cours', 'Quelqu\'un est dessus.'],
    ['en-test', 'En test', 'Corrigé, à revérifier.'],
    ['corrige', 'Corrigé', 'Vérifié, en attente de publication.'],
    ['publie', 'Publié', 'Corrigé sur dopoutch.fr.'],
  ];
  const CLOSED = ['ferme', 'Fermé', 'Non reproduit, ou fonctionne comme en jeu.'];
  // Cartes publiées depuis plus de 14 jours : rangées dans « Archives », affichée au clic (choix du 2026-11-19).
  const ARCHIVE_DAYS = 14;
  const ARCHIVED = ['archive', 'Archives', `Publié sur dopoutch.fr depuis plus de ${ARCHIVE_DAYS} jours.`];
  const publishedAt = (card) => card.historique?.filter((h) => h.statut === 'publie').at(-1)?.date ?? card.maj ?? card.cree;
  const archived = (card) => card.statut === 'publie' && Date.now() - Date.parse(publishedAt(card)) > ARCHIVE_DAYS * 86400000;
  const column = (card) => archived(card) ? 'archive' : card.statut;
  const LABELS = Object.fromEntries([...COLUMNS, CLOSED].map(([id, name]) => [id, name]));
  const PAGE = 25;
  const REASONS = ['non reproduit', 'comme en jeu', 'limite connue', 'doublon', 'abus'];
  const state = { cards: [], waiting: 0, view: 'public', edition: false, suppression: false, bannissement: false, filter: 'tout', search: '', closed: false, archived: false, shown: {} };
  // Une carte ouverte par son lien s'affiche même si sa colonne est repliée.
  const reveal = (card) => {
    if (card?.statut === 'ferme') state.closed = true;
    if (card && archived(card)) state.archived = true;
  };
  const el = (tag, props = {}, ...children) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children.filter((child) => child !== null && child !== undefined));
    return node;
  };
  const date = (iso) => iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '';
  const category = (card) => CLASSES[card.categorie] ? { name: CLASSES[card.categorie], icon: `/ui/breeds/${card.categorie}.png` } : { name: 'Général' };
  const visible = (card) => {
    if (state.filter !== 'tout' && String(card.categorie) !== state.filter) return false;
    if (!state.search) return true;
    return [card.titre, card.ce, card.attendu, card.id].some((text) => String(text ?? '').toLowerCase().includes(state.search));
  };

  function filters() {
    const box = document.getElementById('filters');
    const present = [...new Set(state.cards.map((card) => String(card.categorie)))];
    const options = [['tout', 'Tout'], ...(present.includes('general') ? [['general', 'Général']] : []),
      ...Object.entries(CLASSES).filter(([id]) => present.includes(id))];
    box.replaceChildren(
      ...options.map(([id, name]) => {
        const chip = el('button', { className: 'chip', type: 'button' });
        chip.setAttribute('aria-pressed', String(state.filter === id));
        if (CLASSES[id]) chip.append(el('img', { src: `/ui/breeds/${id}.png`, alt: '' }));
        chip.append(name);
        chip.onclick = () => { state.filter = id; render(); };
        return chip;
      }),
      (() => {
        const chip = el('button', { className: 'chip', type: 'button' }, `Fermés (${state.cards.filter((c) => c.statut === 'ferme').length})`);
        chip.setAttribute('aria-pressed', String(state.closed));
        chip.onclick = () => { state.closed = !state.closed; render(); };
        return chip;
      })(),
      (() => {
        const chip = el('button', { className: 'chip', type: 'button' }, `Archives (${state.cards.filter(archived).length})`);
        chip.setAttribute('aria-pressed', String(state.archived));
        chip.onclick = () => { state.archived = !state.archived; render(); };
        return chip;
      })(),
      (() => {
        const input = el('input', { type: 'search', placeholder: 'Rechercher', value: state.search });
        input.setAttribute('aria-label', 'Rechercher un bug');
        input.oninput = () => { state.search = input.value.trim().toLowerCase(); board(); };
        return input;
      })(),
    );
  }

  function cardButton(card) {
    const cat = category(card);
    const meta = el('div', { className: 'meta' }, el('span', {}, date(card.cree)));
    if (card.nonTrie) meta.append(el('span', { className: 'todo' }, 'Non trié'));
    if (card.rejeu) meta.append(el('span', {}, '▶ combat'));
    if (card.session && card.statut === 'en-cours') meta.append(el('span', {}, card.session));
    if (card.statut === 'en-test' && card.aVerifier) meta.append(el('span', { className: 'todo' }, 'à revérifier'));
    const button = el('button', { type: 'button', className: 'card' + (location.hash === '#' + card.id ? ' open' : '') },
      el('div', { className: 'cat' }, cat.icon ? el('img', { src: cat.icon, alt: '' }) : null, cat.name),
      el('div', {}, card.titre || '(sans titre)'), meta);
    button.onclick = () => { location.hash = card.id; };
    return button;
  }

  function board() {
    const columns = [...COLUMNS, ...(state.archived ? [ARCHIVED] : []), ...(state.closed ? [CLOSED] : [])];
    const box = document.getElementById('board');
    box.style.setProperty('--cols', String(columns.length));
    box.replaceChildren(...columns.map(([id, name, what]) => {
      const cards = state.cards.filter((card) => column(card) === id && visible(card))
        .sort((a, b) => String(b.maj ?? b.cree).localeCompare(String(a.maj ?? a.cree)));
      const limit = state.shown[id] ?? PAGE;
      const col = el('section', { className: 'col' }, el('h2', {}, name, el('span', {}, String(cards.length))), el('p', { className: 'what' }, what));
      if (id === 'nouveau' && state.waiting) col.append(el('p', { className: 'waiting' }, `${state.waiting} signalement(s) en attente de tri.`));
      if (!cards.length && !(id === 'nouveau' && state.waiting)) col.append(el('p', { className: 'empty' }, 'Rien pour l\'instant.'));
      col.append(...cards.slice(0, limit).map(cardButton));
      if (cards.length > limit) {
        const more = el('button', { type: 'button', className: 'more' }, `Voir ${Math.min(PAGE, cards.length - limit)} de plus`);
        more.onclick = () => { state.shown[id] = limit + PAGE; board(); };
        col.append(more);
      }
      return col;
    }));
  }

  function detail() {
    const box = document.getElementById('detail');
    const card = state.cards.find((c) => '#' + c.id === location.hash);
    if (!card) { box.hidden = true; return; }
    const cat = category(card);
    const links = el('div', { className: 'links' });
    if (card.rejeu) links.append(el('a', { className: 'primary', href: `/?rejeu=${encodeURIComponent(card.rejeu)}`, target: '_blank', rel: 'noopener' }, 'Revoir le combat'));
    if (card.fil) links.append(el('a', { href: card.fil, target: '_blank', rel: 'noopener' }, 'Fil Discord'));
    if (card.rapport) links.append(el('a', { href: `/rejeu.php?id=${encodeURIComponent(card.rapport)}`, target: '_blank', rel: 'noopener' }, 'Rapport'));
    const left = el('div');
    if (card.ce) left.append(el('div', { className: 'label' }, 'Ce qui se passe'), el('div', { className: 'text' }, card.ce));
    if (card.attendu) left.append(el('div', { className: 'label' }, 'Ce qui était attendu'), el('div', { className: 'text' }, card.attendu));
    const right = el('div');
    if (card.aVerifier) right.append(el('div', { className: 'label' }, 'À vérifier'), el('div', { className: 'text' }, card.aVerifier));
    if (card.raison) right.append(el('div', { className: 'label' }, 'Raison'), el('div', { className: 'text' }, card.raison));
    const by = [card.testeur ? `Signalé par ${card.testeur}` : 'Signalé', `le ${date(card.cree)}`, card.version ? `version ${card.version}` : null].filter(Boolean).join(' ');
    const close = el('button', { type: 'button', className: 'close', title: 'Fermer' }, '✕');
    close.setAttribute('aria-label', 'Fermer');
    close.onclick = () => { history.replaceState(null, '', location.pathname); detail(); board(); };
    box.replaceChildren(close,
      el('div', { className: 'top' },
        el('div', {}, el('div', { className: 'sub' }, `${cat.name} · ${LABELS[card.statut] ?? card.statut}`), el('h3', {}, card.titre || '(sans titre)'), el('div', { className: 'sub' }, by)),
        links),
      ...(left.childElementCount || right.childElementCount ? [el('div', { className: 'grid' }, left, right)] : []),
      ...(card.historique?.length ? [el('div', { className: 'history' }, 'Historique : ' + card.historique.map((h) => `${LABELS[h.statut] ?? h.statut} ${date(h.date)}${h.par && !['site', 'beta', 'public', 'reprise'].includes(h.par) ? ` (${h.par})` : ''}${h.note ? ` : ${h.note}` : ''}`).join(' → '))] : []));
    if (state.edition) box.append(editor(card));
    box.hidden = false;
  }

  // Fenetre de confirmation du site, jamais confirm() du navigateur (consigne du 2026-11-20). Rend vrai sur « Confirmer ».
  function ask(title, text, okLabel) {
    return new Promise((resolve) => {
      const cancel = el('button', { type: 'button', className: 'ask-cancel' }, 'Annuler');
      const ok = el('button', { type: 'button', className: 'ask-ok' }, okLabel);
      const overlay = el('div', { className: 'ask-overlay' },
        el('div', { className: 'ask-box', role: 'dialog' },
          el('h3', {}, title), el('p', {}, text), el('div', { className: 'ask-actions' }, cancel, ok)));
      overlay.firstChild.setAttribute('aria-modal', 'true');
      const done = (answer) => {
        overlay.remove();
        removeEventListener('keydown', onKey, true);
        resolve(answer);
      };
      const onKey = (event) => {
        if (event.key !== 'Escape') return;
        event.stopPropagation();
        done(false);
      };
      cancel.onclick = () => done(false);
      ok.onclick = () => done(true);
      overlay.onclick = (event) => { if (event.target === overlay) done(false); };
      addEventListener('keydown', onKey, true);
      document.body.append(overlay);
      cancel.focus();
    });
  }

  // Traitement d'une carte (testeurs et administrateurs connectes ; suivi.php signe l'historique de leur pseudo).
  function editor(card) {
    const field = (label, input) => el('label', { className: 'field' }, el('span', { className: 'label' }, label), input);
    const select = (options, value) => {
      const node = el('select', {}, ...options.map(([id, name]) => el('option', { value: id }, name)));
      node.value = value;
      return node;
    };
    const status = select([...COLUMNS, CLOSED].map(([id, name]) => [id, name]), card.statut);
    const reason = select([['', 'Choisir...'], ...REASONS.map((r) => [r, r])], card.raison ?? '');
    const cat = select([['general', 'Général'], ...Object.entries(CLASSES)], String(card.categorie ?? 'general'));
    const check = el('textarea', { rows: 2, maxLength: 600, value: card.aVerifier ?? '', placeholder: 'Ce que le testeur doit revérifier' });
    const note = el('input', { type: 'text', maxLength: 600, placeholder: 'Note pour l’historique (facultatif)' });
    const message = el('span', { className: 'sub' });
    const save = el('button', { type: 'button', className: 'save' }, 'Enregistrer');
    const reasonField = field('Raison', reason);
    const checkField = field('À vérifier', check);
    const sync = () => {
      reasonField.hidden = status.value !== 'ferme';
      checkField.hidden = status.value !== 'en-test';
    };
    status.onchange = sync;
    sync();
    save.onclick = async () => {
      if (status.value === 'ferme' && !reason.value) { message.textContent = 'Choisis une raison de fermeture.'; return; }
      const body = { action: 'maj', id: card.id };
      if (status.value !== card.statut || reason.value !== (card.raison ?? '')) Object.assign(body, { statut: status.value, raison: reason.value || null });
      if (cat.value !== String(card.categorie ?? 'general')) body.categorie = cat.value;
      if (status.value === 'en-test' && check.value.trim() !== (card.aVerifier ?? '')) body.aVerifier = check.value.trim();
      if (note.value.trim()) body.note = note.value.trim();
      if (Object.keys(body).length === 2) { message.textContent = 'Rien à enregistrer.'; return; }
      if (body.note && !body.statut) body.statut = status.value;
      save.disabled = true;
      message.textContent = 'Enregistrement...';
      try {
        const response = await fetch('/suivi.php', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error ?? `code ${response.status}`);
        const updated = { ...data.carte, ...(card.ip ? { ip: card.ip, compte: card.compte } : {}) };
        if (updated.statut !== 'nouveau' || updated.source !== 'public') delete updated.nonTrie;
        else updated.nonTrie = true;
        state.cards = state.cards.map((c) => c.id === card.id ? updated : c);
        reveal(updated);
        render();
      } catch (error) {
        message.textContent = `Échec : ${error.message}`;
        save.disabled = false;
      }
    };
    // Administrateurs : suppression definitive de la carte et de son rapport (cartes de test).
    const remove = state.suppression ? el('button', { type: 'button', className: 'delete' }, 'Supprimer') : null;
    if (remove) remove.onclick = async () => {
      if (!await ask('Supprimer ce ticket ?', `« ${card.titre} » et son rapport de combat seront effacés définitivement. C’est sans retour.`, 'Supprimer')) return;
      remove.disabled = save.disabled = true;
      message.textContent = 'Suppression...';
      try {
        const response = await fetch('/suivi.php', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'supprimer', id: card.id }) });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error ?? `code ${response.status}`);
        state.cards = state.cards.filter((c) => c.id !== card.id);
        history.replaceState(null, '', location.pathname + location.search);
        render();
      } catch (error) {
        message.textContent = `Échec : ${error.message}`;
        remove.disabled = save.disabled = false;
      }
    };
    // Administrateurs : bannissement definitif de l'auteur d'un signalement (adresse gardee 30 jours, suivi.php), par le
    // bannissement commun (serveur et Cloudflare), et desactivation de son compte s'il etait connecte. Jamais propose
    // pour un compte administrateur (suivi.php n'envoie pas son adresse). Decisions du 2026-12-05.
    const ban = state.bannissement && card.ip ? el('button', { type: 'button', className: 'delete' }, "Bannir l'auteur") : null;
    if (ban) ban.onclick = async () => {
      const account = card.compte ? `, et le compte ${card.compte} sera désactivé` : '';
      if (!await ask("Bannir l'auteur ?", `L'adresse ${card.ip} sera bannie définitivement de tous les sites (serveur et Cloudflare)${account}.`, 'Bannir')) return;
      ban.disabled = true;
      message.textContent = 'Bannissement...';
      try {
        const response = await fetch('/suivi.php', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'bannir', id: card.id }) });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error ?? `code ${response.status}`);
        message.textContent = data.message;
      } catch (error) {
        message.textContent = `Échec : ${error.message}`;
        ban.disabled = false;
      }
    };
    return el('div', { className: 'edit' }, el('div', { className: 'label' }, 'Traiter'),
      el('div', { className: 'fields' }, field('Statut', status), reasonField, field('Classe', cat), checkField, field('Note', note)),
      el('div', { className: 'actions' }, save, message, ...(ban ? [ban] : []), ...(remove ? [remove] : [])));
  }

  function render() { filters(); board(); detail(); }

  addEventListener('hashchange', () => {
    reveal(state.cards.find((c) => '#' + c.id === location.hash));
    filters(); board(); detail();
    document.querySelector('.card.open')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  });

  fetch('/suivi.php', { cache: 'no-store' })
    .then((response) => response.ok ? response.json() : Promise.reject(new Error(`code ${response.status}`)))
    .then((data) => {
      Object.assign(state, { cards: data.cartes ?? [], waiting: data.enAttente ?? 0, view: data.vue, edition: Boolean(data.edition), suppression: Boolean(data.suppression), bannissement: Boolean(data.bannissement) });
      reveal(state.cards.find((c) => '#' + c.id === location.hash));
      render();
    })
    .catch((error) => {
      document.getElementById('board').replaceChildren(el('p', { className: 'error' }, `Le tableau n'a pas pu être chargé (${error.message}).`));
    });
})();
