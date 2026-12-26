// Sección HEALTH: escaneo de salud del PC. Escanear solo lee; los cambios se
// eligen con casillas y siempre se confirman.
// index.html pide las subpestañas con Health.subtabs() y repinta con Health.render().
const Health = (() => {
    const STATUS_LABEL = { ok: 'OK', tip: 'TIP', warn: 'REVIEW', unknown: 'N/A', running: 'SCANNING', idle: '--' };

    let checks = [];      // [{id, group, name, settings_label, actions}]
    let results = {};     // id -> resultado de Python
    let running = new Set();
    let opened = new Set();
    let selected = new Set();   // ids de los elementos marcados
    let confirming = null;      // 'check/acción' que espera el sí del usuario
    let applying = null;        // 'check/acción' en marcha
    let failures = {};          // id de check -> [{label, reason}] del último cambio
    let group = null;     // subpestaña elegida; null = todas

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    async function load() {
        checks = await window.pywebview.api.get_salud_checks();
    }

    // Subpestañas: todo junto, y una por grupo. Se marca la que tiene algo que revisar.
    function subtabs() {
        const groups = [...new Set(checks.map(c => c.group))];
        return [null, ...groups].map(g => ({
            label: g || 'Overview',
            active: g === group,
            marked: checksIn(g).some(c => results[c.id] && results[c.id].status === 'warn'),
            select: () => { group = g; },
        }));
    }

    function checksIn(g) {
        return checks.filter(c => !g || c.group === g);
    }

    async function scan() {
        if (running.size || applying) return;
        results = {};
        failures = {};
        selected.clear();
        confirming = null;
        checks.forEach(c => running.add(c.id));
        renderizar();
        // Cada comprobación aparece en cuanto termina: Windows Update puede tardar minutos
        await Promise.all(checks.map(async c => {
            try {
                results[c.id] = await window.pywebview.api.ejecutar_salud_check(c.id);
            } catch (e) {
                results[c.id] = { status: 'unknown', summary: 'Could not be checked', why: String(e), advice: '', items: [] };
            }
            running.delete(c.id);
            renderizar();
        }));
    }

    function headline() {
        const shown = checksIn(group);
        const done = shown.map(c => results[c.id]).filter(Boolean);
        if (shown.some(c => running.has(c.id))) return 'Scanning... ' + done.length + ' of ' + shown.length + ' done';
        if (!done.length) return group ? group + ' scan' : 'Security and optimization scan';
        const count = status => done.filter(r => r.status === status).length;
        const parts = [];
        if (count('warn')) parts.push(count('warn') + ' to review');
        if (count('tip')) parts.push(count('tip') + (count('tip') === 1 ? ' tip' : ' tips'));
        if (count('unknown')) parts.push(count('unknown') + ' could not be checked');
        return parts.length ? parts.join(', ') : 'Nothing to review';
    }

    function renderItem(item, onToggle) {
        const line = el(onToggle ? 'label' : 'div', 'health-item' + (item.flag ? ' flag' : ''));
        if (onToggle) {
            const chk = el('input');
            chk.type = 'checkbox';
            chk.checked = selected.has(item.id);
            chk.disabled = !!applying;
            chk.onchange = () => {
                if (chk.checked) selected.add(item.id); else selected.delete(item.id);
                onToggle();
            };
            line.appendChild(chk);
        }
        const text = el('span', 'health-label', item.label);
        if (item.hint) text.appendChild(el('span', 'health-hint', item.hint));
        line.appendChild(text);
        line.appendChild(el('span', 'health-value', item.value));
        return line;
    }

    // Lista con casillas y su botón. Al pulsarlo no hace nada todavía: pide confirmación.
    function renderAction(parent, check, action, items) {
        if (!items.length) return;
        // Contenedor propio: limita hasta dónde se queda fija su barra
        const body = el('div');
        parent.appendChild(body);
        const key = check.id + '/' + action.id;
        const bar = el('div', 'health-bar');

        const head = el('div', 'health-group', action.title);
        if (action.select_all) {
            const all = el('button', 'health-link', 'Select all');
            all.disabled = !!applying;
            all.onclick = () => {
                const every = items.every(i => selected.has(i.id));
                items.forEach(i => every ? selected.delete(i.id) : selected.add(i.id));
                confirming = null;
                render();
            };
            head.appendChild(all);
        }
        body.appendChild(head);

        function drawBar() {
            const chosen = items.filter(i => selected.has(i.id));
            const bytes = chosen.reduce((sum, i) => sum + (i.size || 0), 0);
            const amount = chosen.length + (bytes ? ', ' + humanSize(bytes) : '');
            bar.innerHTML = '';
            const button = (text, primary, onclick) => {
                const btn = el('button', 'btn-copy-path health-open' + (primary ? ' primary' : ''), text);
                btn.disabled = !!applying || !chosen.length;
                btn.onclick = onclick;
                bar.appendChild(btn);
            };
            if (applying === key) {
                bar.appendChild(el('span', '', 'Working...'));
            } else if (confirming === key && chosen.length) {
                bar.appendChild(el('span', 'health-confirm', action.confirm));
                button('Yes, ' + action.label.toLowerCase() + ' (' + amount + ')', true, () => apply(check, action, chosen));
                button('Cancel', false, () => { confirming = null; drawBar(); });
            } else {
                button(action.label + (chosen.length ? ' (' + amount + ')' : ''), true, () => { confirming = key; drawBar(); });
            }
        }

        // Cambiar la selección anula una confirmación a medias
        items.forEach(item => body.appendChild(renderItem(item, () => { confirming = null; drawBar(); })));
        drawBar();
        body.appendChild(bar);
    }

    async function apply(check, action, items) {
        applying = check.id + '/' + action.id;
        confirming = null;
        render();
        try {
            const answer = await window.pywebview.api.aplicar_salud(check.id, action.id, items.map(i => i.id));
            results[check.id] = answer.result;
            failures[check.id] = answer.failed;
        } catch (e) {
            failures[check.id] = [{ label: action.label, reason: String(e) }];
        }
        items.forEach(i => selected.delete(i.id));
        applying = null;
        renderizar();
    }

    function humanSize(bytes) {
        const gb = bytes / 1024 ** 3;
        return gb >= 1 ? gb.toFixed(1) + ' GB' : Math.round(bytes / 1024 ** 2) + ' MB';
    }

    function renderCheck(check) {
        const result = results[check.id];
        const status = running.has(check.id) ? 'running' : (result ? result.status : 'idle');

        const row = el('details', 'health-check status-' + status);
        row.open = opened.has(check.id) && !!result;
        row.ontoggle = () => row.open ? opened.add(check.id) : opened.delete(check.id);

        const head = el('summary');
        head.appendChild(el('span', 'health-status', STATUS_LABEL[status]));
        head.appendChild(el('span', 'health-name', check.name));
        head.appendChild(el('span', 'health-summary', result ? result.summary : ''));
        row.appendChild(head);
        if (!result) {
            head.onclick = e => e.preventDefault();   // todavía no hay nada que desplegar
            return row;
        }

        const body = el('div', 'health-body');
        if (result.why) body.appendChild(el('p', '', result.why));
        if (result.advice) body.appendChild(el('p', 'health-advice', result.advice));
        (failures[check.id] || []).forEach(f =>
            body.appendChild(el('p', 'health-failure', 'Not changed: ' + f.label + '. ' + f.reason + '.')));
        check.actions.forEach(action => renderAction(body, check, action, result.items.filter(i => i.action === action.id)));
        result.items.filter(i => !i.action).forEach(item => body.appendChild(renderItem(item)));
        const open = el('button', 'btn-copy-path health-open', 'Open ' + check.settings_label);
        open.onclick = () => window.pywebview.api.abrir_ajuste_salud(check.id);
        body.appendChild(open);
        row.appendChild(body);
        return row;
    }

    function render() {
        document.getElementById('healthHeadline').textContent = headline();
        const btn = document.getElementById('btnScan');
        btn.disabled = running.size > 0 || !!applying;
        btn.textContent = running.size ? 'SCANNING...' : (Object.keys(results).length ? 'SCAN AGAIN' : 'START SCAN');

        const list = document.getElementById('healthList');
        const scroll = list.scrollTop;
        list.innerHTML = '';
        let title = null;
        checksIn(group).forEach(check => {
            if (check.group !== title) {
                title = check.group;
                list.appendChild(el('div', 'health-group', title));
            }
            list.appendChild(renderCheck(check));
        });
        list.scrollTop = scroll;
    }

    return { load, subtabs, render, scan };
})();
