// Sección DRIVERS: qué drivers hay, cuáles puede actualizar Windows Update y la
// página oficial del fabricante para los demás. Escanear solo lee; instalar pide
// confirmación y lo hace el propio Windows Update.
const Drivers = (() => {
    const TABS = [
        { id: 'updates', label: 'Updates' },
        { id: 'hardware', label: 'Hardware' },
        { id: 'windows', label: 'Windows' },
    ];
    const DESC = {
        updates: 'Only from Windows Update and the makers. Nothing is installed unless you confirm it.',
        hardware: 'Drivers from the makers of your parts. Open one to see its version and date.',
        windows: 'They come with Windows and are updated with it. Nothing to do here.',
    };

    let tab = TABS[0];
    let view = null;            // null = todavía sin escanear
    let scanning = false;       // leyendo los drivers instalados
    let searching = false;      // esperando a Windows Update
    let installing = false;
    let error = '';             // no se pudieron leer los drivers
    let searchError = '';       // Windows Update no contestó
    let last = null;            // resultado de la última instalación
    let opened = new Set();
    let selected = new Set();

    const isBusy = () => scanning || searching || installing;
    const updates = () => (view && view.updates) || [];

    function subtabs() {
        return TABS.map(t => ({
            label: t.label,
            active: t === tab,
            marked: t.id === 'updates' && updates().length > 0,
            select: () => { tab = t; },
        }));
    }

    async function scan() {
        if (isBusy()) return;
        scanning = searching = true;
        error = searchError = '';
        last = null;
        selected.clear();
        renderizar();
        try {
            view = await window.pywebview.api.escanear_drivers();
        } catch (e) {
            error = String(e);
            scanning = searching = false;
            renderizar();
            return;
        }
        scanning = false;
        renderizar();
        // Windows Update puede tardar minutos: la lista de drivers ya se ve mientras tanto
        try {
            view = await window.pywebview.api.buscar_drivers();
        } catch (e) {
            searchError = String(e);
        }
        searching = false;
        renderizar();
    }

    function headline() {
        if (scanning) return 'Reading your drivers...';
        if (error) return 'Could not read the drivers';
        if (!view) return 'Your drivers, and which ones can be updated';
        if (tab.id === 'updates') {
            if (installing) return 'Windows Update is installing...';
            if (searching) return 'Asking Windows Update...';
            if (searchError) return 'Windows Update did not answer';
            const n = updates().length;
            return n ? n + (n === 1 ? ' update' : ' updates') + ' from Windows Update' : 'Windows Update has no driver updates';
        }
        const n = devicesIn(tab).length;
        return n + (n === 1 ? ' driver' : ' drivers');
    }

    function devicesIn(t) {
        return view.devices.filter(d => d.builtin === (t.id === 'windows'));
    }

    function info(label, value) {
        const line = el('div', 'health-item');
        line.appendChild(el('span', 'health-label', label));
        line.appendChild(el('span', '', value));
        return line;
    }

    function linkButton(linkId, primary) {
        const btn = el('button', 'btn-copy-path health-open' + (primary ? ' primary' : ''), 'Open ' + view.links[linkId] + ' downloads');
        btn.onclick = () => window.pywebview.api.abrir_web_driver(linkId);
        return btn;
    }

    function settingsButton(page, label) {
        const btn = el('button', 'btn-copy-path health-open', label);
        btn.onclick = () => window.pywebview.api.abrir_ajuste_drivers(page);
        return btn;
    }

    function renderDevice(d) {
        const row = el('details', 'health-check un-program status-idle-program');
        row.open = opened.has(d.id);
        row.ontoggle = () => row.open ? opened.add(d.id) : opened.delete(d.id);

        const head = el('summary');
        head.appendChild(el('span', 'health-status', ''));     // misma sangría que el cuerpo
        head.appendChild(el('span', 'health-name', d.name));
        head.appendChild(el('span', 'health-summary', d.version));
        row.appendChild(head);

        const body = el('div', 'health-body');
        if (d.note) body.appendChild(el('p', 'health-advice', d.note));
        if (d.maker) body.appendChild(info('Driver by', d.maker));
        body.appendChild(info('Version', d.version));
        body.appendChild(info('Date', d.date || 'not known'));
        if (d.count > 1) body.appendChild(info('Devices using it', String(d.count)));
        if (d.link) body.appendChild(linkButton(d.link));
        row.appendChild(body);
        return row;
    }

    function renderDevices(list) {
        const search = document.getElementById('drSearch').value.trim().toLowerCase();
        const shown = devicesIn(tab).filter(d => (d.name + ' ' + d.maker).toLowerCase().includes(search));
        let group = null;
        shown.forEach(d => {
            if (d.group !== group) list.appendChild(el('div', 'health-group', group = d.group));
            list.appendChild(renderDevice(d));
        });
        if (search && !shown.length) list.appendChild(el('p', 'un-note', 'No matches here.'));
    }

    function updateHint(u) {
        const parts = [];
        if (u.installed_version) parts.push('Installed now: ' + u.installed_version + (u.installed_date ? ' (' + u.installed_date + ')' : '') + '.');
        if (u.date) parts.push('This one is from ' + u.date + '.');
        if (u.optional) parts.push('Windows lists it as optional.');
        return parts.concat(u.notes).join(' ');
    }

    async function install(chosen) {
        const bytes = chosen.reduce((sum, u) => sum + u.size, 0);
        const yes = await confirmBox({
            title: 'Install ' + (chosen.length === 1 ? 'this driver' : 'these ' + chosen.length + ' drivers') + '?',
            text: 'Windows Update downloads and installs them, and Windows will ask for administrator permission. '
                + 'It can take several minutes. Save your work first: the screen or the connection may cut out for a moment, '
                + 'and a restart may be needed. To go back, use Roll Back Driver in Device Manager.',
            yes: 'Yes, install (' + chosen.length + ')',
            items: chosen.map(u => ({ label: u.title, value: u.size ? humanSize(u.size) : '' })),
        });
        if (!yes || isBusy()) return;
        installing = true;
        last = null;
        renderizar();
        try {
            const answer = await window.pywebview.api.instalar_drivers(chosen.map(u => u.id));
            view = answer.view;
            last = answer;
        } catch (e) {
            last = { installed: [], reboot: false, failed: chosen.map(u => ({ label: u.title, reason: String(e) })) };
        }
        installing = false;
        selected.clear();
        renderizar();
    }

    // Recuadro con lo que pasó en la última instalación
    function renderLast() {
        const box = el('div', 'un-current');
        const say = (text, className) => box.appendChild(el('p', className || 'un-note', text));
        box.appendChild(el('div', 'un-current-title', last.installed.length
            ? last.installed.length + (last.installed.length === 1 ? ' driver installed' : ' drivers installed')
            : 'Nothing was installed'));
        last.installed.forEach(title => say(title));
        if (last.reboot) say('Restart the PC to finish. Until then the old driver may still be in use.');
        last.failed.forEach(f => say('Not installed: ' + f.label + '. ' + f.reason + '.', 'health-failure un-note'));
        return box;
    }

    function renderUpdates(list) {
        if (last) list.appendChild(renderLast());
        if (installing) {
            list.appendChild(el('p', 'un-note', 'Windows Update is downloading and installing. Do not turn the PC off. This can take several minutes.'));
            return;
        }
        if (searching) list.appendChild(el('p', 'un-note', 'Waiting for Windows Update. It can take a few minutes.'));
        if (searchError) list.appendChild(el('p', 'un-note', searchError));

        const found = updates();
        if (found.length) {
            list.appendChild(el('div', 'health-group', 'Windows Update offers'));
            list.appendChild(el('p', 'un-note', 'Checked by Microsoft for this PC. Nothing is selected: tick what you want to install.'));
            const body = el('div');
            const bar = el('div', 'health-bar');
            const drawBar = () => {
                const chosen = found.filter(u => selected.has(u.id));
                bar.innerHTML = '';
                const btn = el('button', 'btn-copy-path health-open primary', 'Install' + (chosen.length ? ' (' + chosen.length + ')' : ''));
                btn.disabled = !chosen.length;
                btn.onclick = () => install(chosen);
                bar.appendChild(btn);
            };
            let group = null;
            found.forEach(u => {
                if (u.group !== group) body.appendChild(el('p', 'un-note dr-group', group = u.group));
                const line = el('label', 'health-item');
                const chk = el('input');
                chk.type = 'checkbox';
                chk.checked = selected.has(u.id);
                chk.onchange = () => {
                    if (chk.checked) selected.add(u.id); else selected.delete(u.id);
                    drawBar();
                };
                line.appendChild(chk);
                const text = el('span', 'health-label', u.title);
                text.appendChild(el('span', 'health-hint', updateHint(u)));
                line.appendChild(text);
                line.appendChild(el('span', 'health-value', u.size ? humanSize(u.size) : ''));
                body.appendChild(line);
            });
            drawBar();
            body.appendChild(bar);
            list.appendChild(body);
        }

        // Lo que Windows Update no suele llevar al día: la gráfica y lo de la placa
        const graphics = view.devices.filter(d => d.group === 'Graphics' && d.link);
        if (graphics.length || view.pc.link) {
            list.appendChild(el('div', 'health-group', 'Check at the maker'));
            list.appendChild(el('p', 'un-note', 'EZLife cannot see the newest version on their pages. Compare it with the one you have; their installer does the rest.'));
            graphics.forEach(d => {
                const line = el('div', 'health-item');
                const text = el('span', 'health-label', d.name);
                text.appendChild(el('span', 'health-hint', 'Installed: ' + d.version + (d.date ? ' (' + d.date + ')' : '') + '. Newer graphics drivers matter most for recent games.'));
                line.appendChild(text);
                line.appendChild(linkButton(d.link));
                list.appendChild(line);
            });
            if (view.pc.link) {
                const line = el('div', 'health-item');
                const text = el('span', 'health-label', view.pc.board || view.pc.name || 'This PC');
                text.appendChild(el('span', 'health-hint', 'Chipset, sound, network and BIOS for this exact model.'));
                line.appendChild(text);
                line.appendChild(linkButton(view.pc.link));
                list.appendChild(line);
            }
        }

        const more = el('div', 'health-bar dr-more');
        more.appendChild(settingsButton('optional', 'Open optional updates'));
        more.appendChild(settingsButton('devices', 'Open Device Manager'));
        list.appendChild(more);
    }

    // Solo la lista: escribir en el buscador no debe repintar el propio buscador
    function renderList() {
        const list = document.getElementById('drList');
        const scroll = list.scrollTop;
        list.innerHTML = '';
        if (error) list.appendChild(el('p', 'un-note', error));
        if (view) (tab.id === 'updates' ? renderUpdates : renderDevices)(list);
        list.scrollTop = scroll;
    }

    function render() {
        document.getElementById('drHeadline').textContent = headline();
        document.getElementById('drDesc').textContent = DESC[tab.id];
        document.getElementById('drSearch').style.display = view && tab.id !== 'updates' ? '' : 'none';
        const btn = document.getElementById('btnDrivers');
        btn.disabled = isBusy();
        btn.textContent = scanning || searching ? 'SCANNING...' : (view ? 'SCAN AGAIN' : 'START SCAN');
        renderList();
    }

    return { subtabs, render, renderList, scan };
})();
