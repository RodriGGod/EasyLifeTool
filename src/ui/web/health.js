// Sección HEALTH: escaneo de salud del PC. Solo lee y recomienda.
// index.html llama a Health.addTab() cada vez que redibuja las pestañas.
const Health = (() => {
    const STATUS_LABEL = { ok: 'OK', tip: 'TIP', warn: 'REVIEW', unknown: 'N/A', running: 'SCANNING', idle: '--' };

    let checks = [];      // [{id, group, name, settings_label}]
    let results = {};     // id -> resultado de Python
    let running = new Set();
    let opened = new Set();
    let visible = false;

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function addTab(tabs) {
        const btn = el('button', 'cat-tab health-tab' + (visible ? ' active' : ''), 'Health');
        btn.onclick = show;
        tabs.appendChild(btn);
    }

    async function show() {
        visible = true;
        document.body.classList.add('view-health');
        renderizar();   // de index.html: repinta las pestañas
        if (!checks.length) {
            checks = await window.pywebview.api.get_salud_checks();
        }
        render();
    }

    function hide() {
        visible = false;
        document.body.classList.remove('view-health');
    }

    async function scan() {
        if (running.size) return;
        results = {};
        checks.forEach(c => running.add(c.id));
        render();
        // Cada comprobación aparece en cuanto termina: Windows Update puede tardar minutos
        await Promise.all(checks.map(async c => {
            try {
                results[c.id] = await window.pywebview.api.ejecutar_salud_check(c.id);
            } catch (e) {
                results[c.id] = { status: 'unknown', summary: 'Could not be checked', why: String(e), advice: '', items: [] };
            }
            running.delete(c.id);
            render();
        }));
    }

    function headline() {
        const done = Object.values(results);
        if (running.size) return 'Scanning... ' + done.length + ' of ' + checks.length + ' done';
        if (!done.length) return 'Security and optimization scan';
        const count = status => done.filter(r => r.status === status).length;
        const parts = [];
        if (count('warn')) parts.push(count('warn') + ' to review');
        if (count('tip')) parts.push(count('tip') + (count('tip') === 1 ? ' tip' : ' tips'));
        if (count('unknown')) parts.push(count('unknown') + ' could not be checked');
        return parts.length ? parts.join(', ') : 'Nothing to review';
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
        result.items.forEach(item => {
            const line = el('div', 'health-item' + (item.flag ? ' flag' : ''));
            line.appendChild(el('span', '', item.label));
            line.appendChild(el('span', 'health-value', item.value));
            body.appendChild(line);
        });
        const open = el('button', 'btn-copy-path health-open', 'Open ' + check.settings_label);
        open.onclick = () => window.pywebview.api.abrir_ajuste_salud(check.id);
        body.appendChild(open);
        row.appendChild(body);
        return row;
    }

    function render() {
        document.getElementById('healthHeadline').textContent = headline();
        const btn = document.getElementById('btnScan');
        btn.disabled = running.size > 0;
        btn.textContent = running.size ? 'SCANNING...' : (Object.keys(results).length ? 'SCAN AGAIN' : 'START SCAN');

        const list = document.getElementById('healthList');
        const scroll = list.scrollTop;
        list.innerHTML = '';
        let group = null;
        checks.forEach(check => {
            if (check.group !== group) {
                group = check.group;
                list.appendChild(el('div', 'health-group', group));
            }
            list.appendChild(renderCheck(check));
        });
        list.scrollTop = scroll;
    }

    return { addTab, hide, scan, isVisible: () => visible };
})();
