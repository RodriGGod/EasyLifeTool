// Sección UNINSTALLER: qué hay instalado, qué conviene quitar y por qué. Al
// confirmar se abre el desinstalador del propio programa; después se enseñan sus restos.
const Uninstaller = (() => {
    const TABS = [
        { id: 'recommended', label: 'Recommended' },
        { id: 'app', label: 'Programs' },
        { id: 'game', label: 'Games' },
        { id: 'system', label: 'System' },
    ];
    // Grupos de "Recommended", en este orden
    const REASONS = [
        { id: 'retired', title: 'No longer supported', note: 'Their makers stopped fixing their security holes.' },
        { id: 'extra', title: 'Usually come with something else', note: 'Often installed without choosing them.' },
        { id: 'unused', title: 'Not opened for a long time', note: 'A clue, not a certainty: only you know if you still want them.' },
        { id: 'broken', title: 'Already gone', note: 'Only their name is left in the Windows list.' },
    ];
    const ADVICE_LABEL = { retired: 'REVIEW', extra: 'REVIEW', unused: 'TIP', broken: 'GONE', keep: 'KEEP' };
    const DESC = {
        recommended: 'Suggestions with their reason. Nothing is removed unless you confirm it.',
        app: 'Biggest first. Open one to see what it is.',
        game: 'Biggest first. Open one to see when you last played.',
        system: 'Drivers and parts that other programs need. Best left alone.',
    };
    const POLL_MS = 1500;
    const CLEANUP_POLLS = 15;   // margen para que termine de borrar tras salir de la lista

    let tab = TABS[0];
    let programs = null;        // null = todavía sin escanear
    let scanning = false;
    let error = '';
    let opened = new Set();
    let current = null;         // {program, phase: 'open'|'waiting'|'checking'|'done', leftovers, failed, error}
    let selected = new Set();   // restos marcados

    function inTab(t) {
        return (programs || []).filter(p => t.id === 'recommended' ? REASONS.some(r => r.id === p.advice) : p.kind === t.id);
    }

    function subtabs() {
        return TABS.map(t => ({
            label: t.label,
            active: t === tab,
            marked: t.id === 'recommended' && inTab(t).length > 0,
            select: () => { tab = t; },
        }));
    }

    const isBusy = () => scanning || !!(current && current.phase !== 'done') || !!(current && current.removing);

    async function scan() {
        if (isBusy()) return;
        current = null;
        await load();
    }

    async function load() {
        scanning = true;
        error = '';
        renderizar();
        try {
            programs = await window.pywebview.api.listar_programas();
        } catch (e) {
            error = String(e);
        }
        scanning = false;
        renderizar();
    }

    function headline() {
        if (scanning) return 'Reading what is installed...';
        if (error) return 'Could not read the programs';
        if (!programs) return 'What is installed, and what you can do without';
        const shown = inTab(tab);
        const size = shown.reduce((sum, p) => sum + (p.size || 0), 0);
        const total = size ? ', ' + humanSize(size) : '';
        if (tab.id === 'recommended') return shown.length ? shown.length + ' to consider' + total : 'Nothing to recommend';
        return shown.length + (shown.length === 1 ? ' item' : ' items') + total;
    }

    function lastUsed(p) {
        const days = p.last_used_days;
        if (p.running) return 'running now';
        if (days === null) return 'not known';
        if (days === 0) return 'today';
        if (days < 60) return days + (days === 1 ? ' day ago' : ' days ago');
        return Math.floor(days / 30) + ' months ago';
    }

    function info(label, value) {
        const line = el('div', 'health-item');
        line.appendChild(el('span', 'health-label', label));
        line.appendChild(el('span', '', value));
        return line;
    }

    function renderProgram(p) {
        const row = el('details', 'health-check un-program status-' + (['retired', 'extra'].includes(p.advice) ? 'warn' : p.advice === 'unused' ? 'tip' : 'idle-program'));
        row.open = opened.has(p.id);
        row.ontoggle = () => row.open ? opened.add(p.id) : opened.delete(p.id);

        const head = el('summary');
        head.appendChild(el('span', 'health-status', ADVICE_LABEL[p.advice] || ''));
        head.appendChild(el('span', 'health-name', p.name));
        head.appendChild(el('span', 'health-summary', p.size ? humanSize(p.size) : ''));
        row.appendChild(head);

        const body = el('div', 'health-body');
        body.appendChild(el('p', 'health-advice', p.what || 'EZLife does not know this one. Its maker is ' + (p.publisher || 'not stated') + '.'));
        if (p.reason) body.appendChild(el('p', '', p.reason));
        body.appendChild(el('p', '', 'If you remove it: ' + p.effect));
        if (p.publisher) body.appendChild(info('Maker', p.publisher));
        if (p.version) body.appendChild(info('Version', p.version));
        body.appendChild(info('Installed or updated', p.installed));
        body.appendChild(info('Last opened', lastUsed(p)));
        if (p.folder) body.appendChild(info('Folder', p.folder));

        if (p.removable) {
            const btn = el('button', 'btn-copy-path health-open primary', p.advice === 'keep' ? 'Uninstall anyway' : 'Uninstall');
            btn.disabled = isBusy();
            btn.onclick = () => uninstall(p);
            body.appendChild(btn);
        } else {
            const btn = el('button', 'btn-copy-path health-open', 'Open Installed apps');
            btn.onclick = () => window.pywebview.api.abrir_apps_instaladas();
            body.appendChild(btn);
        }
        row.appendChild(body);
        return row;
    }

    async function uninstall(p) {
        const yes = await confirmBox({
            title: 'Uninstall ' + p.name + '?',
            text: 'Its own uninstaller will open, and it may ask you more questions. Afterwards EZLife shows you what it left behind.',
            yes: 'Yes, uninstall',
            items: [
                ...(p.advice === 'keep' ? [{ label: 'Not recommended. ' + p.reason, value: '' }] : []),
                ...(p.running ? [{ label: 'It is open now. Save your work and close it first.', value: '' }] : []),
                { label: p.effect, value: p.size ? humanSize(p.size) : '' },
            ],
        });
        if (!yes || isBusy()) return;
        const mine = current = { program: p, phase: 'open', leftovers: [], failed: [], error: '' };
        selected.clear();
        document.getElementById('unList').scrollTop = 0;
        renderizar();
        try {
            const answer = await window.pywebview.api.desinstalar_programa(p.id);
            if (answer.ok) await follow(mine);
            else mine.error = answer.error;
        } catch (e) {
            mine.error = String(e);
        }
        if (mine.stopped) return;
        mine.phase = 'done';
        renderizar();
    }

    // Espera a que el programa salga de la lista de Windows. No hay límite de
    // tiempo: el desinstalador puede estar preguntando algo. "Stop waiting" sale.
    async function follow(mine) {
        let cleaning = 0;
        while (!mine.stopped) {
            const s = await window.pywebview.api.estado_desinstalacion();
            if (!s.installed && (!s.running || ++cleaning > CLEANUP_POLLS)) break;
            const phase = s.running ? 'open' : 'waiting';
            if (phase !== mine.phase && !mine.stopped) {
                mine.phase = phase;
                renderList();
            }
            await new Promise(r => setTimeout(r, POLL_MS));
        }
        if (mine.stopped) return;
        mine.phase = 'checking';
        mine.removed = true;
        programs = programs.filter(x => x.id !== mine.program.id);
        renderizar();
        mine.leftovers = await window.pywebview.api.listar_restos();
    }

    function stopWaiting() {
        current.stopped = true;
        current = null;
        load();     // puede que sí se haya desinstalado
    }

    async function removeLeftovers(chosen) {
        const bytes = chosen.reduce((sum, i) => sum + i.size, 0);
        const yes = await confirmBox({
            title: 'Move to Recycle Bin?',
            text: 'You can restore them from the Recycle Bin if something is missing. The space is freed when you empty it.'
                + (chosen.some(i => i.admin) ? ' Windows will ask for administrator permission.' : ''),
            yes: 'Yes, move (' + chosen.length + ', ' + humanSize(bytes) + ')',
            items: chosen.map(i => ({ label: i.path, value: humanSize(i.size) })),
        });
        if (!yes || isBusy()) return;
        const mine = current;
        mine.removing = true;
        renderizar();
        try {
            const answer = await window.pywebview.api.borrar_restos(chosen.map(i => i.id));
            mine.leftovers = answer.items;
            mine.failed = answer.failed;
        } catch (e) {
            mine.failed = [{ label: mine.program.name, reason: String(e) }];
        }
        mine.removing = false;
        mine.cleaned = true;
        selected.clear();
        renderizar();
    }

    // Recuadro de arriba: por dónde va la desinstalación y qué restos quedan
    function renderCurrent() {
        const { program, phase, leftovers, failed, removed } = current;
        const box = el('div', 'un-current');
        const title = text => box.appendChild(el('div', 'un-current-title', text));
        const say = (text, className) => box.appendChild(el('p', className || 'un-note', text));

        if (phase === 'checking') {
            title(program.name + ' is uninstalled');
            say('Looking for what it left behind...');
            return box;
        }
        if (phase !== 'done') {
            title('Uninstalling ' + program.name + '...');
            say(phase === 'open'
                ? 'Follow the steps in its own window. It may be behind this one.'
                : 'It is still in the Windows list. Finish it in its window, or stop waiting if you cancelled it.');
            const stop = el('button', 'btn-copy-path health-open', 'Stop waiting');
            stop.onclick = stopWaiting;
            box.appendChild(stop);
            return box;
        }
        if (!removed) {
            title(program.name + ' was not uninstalled');
            say(current.error + '.');
            return box;
        }

        title(program.name + ' is uninstalled');
        if (current.error) say('Its leftovers could not be checked: ' + current.error + '.');
        else if (!leftovers.length) say(current.cleaned ? 'Its leftovers are in the Recycle Bin.' : 'It left nothing with its name in the usual folders.');
        else say('It left this behind. Nothing is selected: tick only what you do not want to keep.');
        failed.forEach(f => say('Not moved: ' + f.label + '. ' + f.reason + '.', 'health-failure un-note'));

        const bar = el('div', 'health-bar');
        function drawBar() {
            const chosen = leftovers.filter(i => selected.has(i.id));
            const bytes = chosen.reduce((sum, i) => sum + i.size, 0);
            bar.innerHTML = '';
            if (current.removing) {
                bar.appendChild(el('span', '', 'Working...'));
                return;
            }
            const btn = el('button', 'btn-copy-path health-open primary', 'Move to Recycle Bin' + (chosen.length ? ' (' + chosen.length + ', ' + humanSize(bytes) + ')' : ''));
            btn.disabled = !chosen.length;
            btn.onclick = () => removeLeftovers(chosen);
            bar.appendChild(btn);
        }
        leftovers.forEach(item => {
            const line = el(item.removable ? 'label' : 'div', 'health-item');
            if (item.removable) {
                const chk = el('input');
                chk.type = 'checkbox';
                chk.checked = selected.has(item.id);
                chk.disabled = !!current.removing;
                chk.onchange = () => {
                    if (chk.checked) selected.add(item.id); else selected.delete(item.id);
                    drawBar();
                };
                line.appendChild(chk);
            }
            const text = el('span', 'health-label', item.path);
            text.appendChild(el('span', 'health-hint', item.what));
            line.appendChild(text);
            line.appendChild(el('span', 'health-value', humanSize(item.size)));
            box.appendChild(line);
        });
        if (leftovers.some(i => i.removable)) {
            drawBar();
            box.appendChild(bar);
        }
        return box;
    }

    // Solo la lista: escribir en el buscador no debe repintar el propio buscador
    function renderList() {
        const list = document.getElementById('unList');
        const scroll = list.scrollTop;
        list.innerHTML = '';
        if (current) list.appendChild(renderCurrent());
        if (error) list.appendChild(el('p', 'un-note', error));

        const search = document.getElementById('unSearch').value.trim().toLowerCase();
        const shown = inTab(tab).filter(p => (p.name + ' ' + p.publisher).toLowerCase().includes(search));
        if (tab.id === 'recommended') {
            REASONS.forEach(reason => {
                const group = shown.filter(p => p.advice === reason.id);
                if (!group.length) return;
                list.appendChild(el('div', 'health-group', reason.title));
                list.appendChild(el('p', 'un-note', reason.note));
                group.forEach(p => list.appendChild(renderProgram(p)));
            });
        } else {
            shown.forEach(p => list.appendChild(renderProgram(p)));
        }
        if (programs && search && !shown.length) list.appendChild(el('p', 'un-note', 'No matches here.'));
        list.scrollTop = scroll;
    }

    function render() {
        document.getElementById('unHeadline').textContent = headline();
        document.getElementById('unDesc').textContent = DESC[tab.id];
        document.getElementById('unSearch').style.display = programs ? '' : 'none';
        const btn = document.getElementById('btnPrograms');
        btn.disabled = isBusy();
        btn.textContent = scanning ? 'SCANNING...' : (programs ? 'SCAN AGAIN' : 'START SCAN');
        renderList();
    }

    return { subtabs, render, renderList, scan };
})();
