// Sección BOOSTERS. Game: qué hay abierto que no hace falta para jugar, y lo
// cierra al confirmar. Streaming: el set-up elegido una vez, abierto con un botón.
const Boosters = (() => {
    const TABS = [
        { id: 'game', label: 'Game' },
        { id: 'streaming', label: 'Streaming' },
    ];
    // Grupos de Game, en este orden
    const KINDS = [
        { id: 'close', title: 'Suggested to close', note: 'Already ticked. Untick what you want to keep.' },
        { id: 'other', title: 'Other open apps', note: 'EZLife does not know if you need them. Tick only what you are sure about.' },
        { id: 'keep', title: 'Better left open', note: 'Games or your devices often need them.' },
    ];
    const STREAM_STATUS = { opened: 'Opened', already: 'Already open', failed: 'Not opened' };

    let tab = TABS[0];
    let busy = false;
    let error = '';

    let game = null;            // null = todavía sin escanear; {memory, items}
    let selected = new Set();
    let closed = null;          // resultado del último cierre: {closed, freed, failed}

    let stream = null;          // {apps, suggested}
    let streamNote = '';        // por qué no se añadió lo último
    let results = null;         // resultado del último arranque

    const api = () => window.pywebview.api;

    function subtabs() {
        return TABS.map(t => ({
            label: t.label,
            active: t === tab,
            marked: t.id === 'streaming' && !!stream && stream.apps.some(a => a.activo),
            select: () => { tab = t; },
        }));
    }

    // Una llamada a Python cada vez, con la pantalla bloqueada mientras dura
    async function run(job) {
        if (busy) return;
        busy = true;
        error = '';
        renderizar();
        try {
            await job();
        } catch (e) {
            error = String(e);
        }
        busy = false;
        renderizar();
    }

    // --- Game ---

    function setGame(answer) {
        game = { memory: answer.memory, items: answer.items };
        const ids = new Set(game.items.map(i => i.id));
        selected.forEach(id => { if (!ids.has(id)) selected.delete(id); });
    }

    const scanGame = () => run(async () => {
        closed = null;
        setGame(await api().escanear_juego());
        selected = new Set(game.items.filter(i => i.kind === 'close').map(i => i.id));
    });

    function usage(item) {
        return humanSize(item.memory) + (item.cpu >= 1 ? ' · ' + item.cpu + '% CPU' : '');
    }

    async function closeSelected() {
        const chosen = game.items.filter(i => selected.has(i.id));
        const yes = await confirmBox({
            title: 'Close ' + chosen.length + (chosen.length === 1 ? ' app?' : ' apps?'),
            text: 'Anything not saved in them can be lost: save your work first. An app that asks you something stays open.',
            yes: 'Yes, close (' + chosen.length + ')',
            items: chosen.map(i => ({ label: i.name + (i.kind === 'keep' ? ' (better left open)' : ''), value: humanSize(i.memory) })),
        });
        if (!yes) return;
        run(async () => {
            const answer = await api().cerrar_para_jugar(chosen.map(i => i.id));
            closed = answer;
            setGame(answer);
        });
    }

    function renderGame(list) {
        if (closed) {
            const box = el('div', 'un-current');
            const n = closed.closed.length;
            box.appendChild(el('div', 'un-current-title', n
                ? 'Closed ' + n + (n === 1 ? ' app' : ' apps') + ', about ' + humanSize(closed.freed) + ' of memory freed'
                : 'Nothing was closed'));
            if (n) box.appendChild(el('p', 'un-note', closed.closed.join(', ') + '.'));
            closed.failed.forEach(f => box.appendChild(el('p', 'health-failure un-note', 'Not closed: ' + f.label + '. ' + f.reason + '.')));
            list.appendChild(box);
        }
        if (!game) {
            list.appendChild(el('p', 'un-note bo-intro', 'Scan to see what is open, how much memory and processor each app uses, and choose what to close before you play.'));
            return;
        }
        if (!game.items.length) {
            list.appendChild(el('p', 'un-note bo-intro', 'Nothing open that EZLife could close.'));
            return;
        }

        const bar = el('div', 'health-bar');
        function drawBar() {
            const chosen = game.items.filter(i => selected.has(i.id));
            const bytes = chosen.reduce((sum, i) => sum + i.memory, 0);
            bar.innerHTML = '';
            if (busy) {
                bar.appendChild(el('span', '', 'Working...'));
                return;
            }
            const btn = el('button', 'btn-copy-path health-open primary', 'Close selected' + (chosen.length ? ' (' + chosen.length + ', ' + humanSize(bytes) + ')' : ''));
            btn.disabled = !chosen.length;
            btn.onclick = closeSelected;
            bar.appendChild(btn);
        }

        KINDS.forEach(kind => {
            const items = game.items.filter(i => i.kind === kind.id);
            if (!items.length) return;
            list.appendChild(el('div', 'health-group', kind.title));
            list.appendChild(el('p', 'un-note', kind.note));
            items.forEach(item => {
                const line = el('label', 'health-item');
                const chk = el('input');
                chk.type = 'checkbox';
                chk.checked = selected.has(item.id);
                chk.disabled = busy;
                chk.onchange = () => {
                    if (chk.checked) selected.add(item.id); else selected.delete(item.id);
                    drawBar();
                };
                line.appendChild(chk);
                const text = el('span', 'health-label', item.name);
                text.title = item.exe;
                text.appendChild(el('span', 'health-hint', item.why
                    + (item.window ? ' It has a window open.' : ' It runs in the background.')));
                line.appendChild(text);
                line.appendChild(el('span', 'health-value', usage(item)));
                list.appendChild(line);
            });
        });
        drawBar();
        list.appendChild(bar);
    }

    // --- Streaming ---

    async function load() {
        try {
            stream = await api().get_streaming();
        } catch (e) {
            error = String(e);
        }
    }

    // Guarda un cambio del set-up y pinta lo que quedó guardado
    const change = job => run(async () => {
        results = null;
        const answer = await job();
        stream = answer;
        streamNote = answer.error;
    });

    function addTyped() {
        const input = document.getElementById('boNew');
        const ruta = input.value.trim();
        if (!ruta) return;
        change(async () => {
            const answer = await api().anadir_streaming(ruta);
            if (answer.ok) input.value = '';
            return answer;
        });
    }

    async function browse() {
        if (busy) return;
        const picked = await api().examinar_exe();
        if (picked) change(() => api().anadir_streaming(picked.ruta, picked.nombre));
    }

    const startStream = () => run(async () => {
        results = (await api().iniciar_streaming()).results;
    });

    function linkButton(text, onclick) {
        const btn = el('button', 'health-link', text);
        btn.disabled = busy;
        btn.onclick = onclick;
        return btn;
    }

    function renderStreaming(list) {
        if (results) {
            const box = el('div', 'un-current');
            const failed = results.filter(r => r.status === 'failed').length;
            box.appendChild(el('div', 'un-current-title', failed ? failed + ' could not be opened' : 'Your set-up is open'));
            results.forEach(r => {
                const line = el('div', 'health-item');
                line.appendChild(el('span', 'health-label', r.nombre + (r.reason ? '. ' + r.reason + '.' : '')));
                line.appendChild(el('span', 'health-value', STREAM_STATUS[r.status]));
                box.appendChild(line);
            });
            list.appendChild(box);
        }
        if (streamNote) list.appendChild(el('p', 'health-failure un-note bo-intro', 'Not added: ' + streamNote + '.'));
        if (!stream) return;

        list.appendChild(el('div', 'health-group', 'Your set-up'));
        if (!stream.apps.length) {
            list.appendChild(el('p', 'un-note', 'Empty. Add what you open to stream: OBS, your chat, your music, the page of your channel.'));
        }
        stream.apps.forEach(app => {
            const line = el('div', 'health-item' + (app.activo ? '' : ' off'));
            const text = el('span', 'health-label', app.nombre);
            text.appendChild(el('span', 'health-hint', (app.missing ? 'File not found: ' : '') + app.ruta + (app.args ? ' ' + app.args : '')));
            line.appendChild(text);
            line.appendChild(linkButton('Remove', () => change(() => api().quitar_streaming(app.id))));
            const sw = el('button', 'health-switch' + (app.activo ? ' on' : ''));
            sw.setAttribute('role', 'switch');
            sw.setAttribute('aria-checked', app.activo);
            sw.setAttribute('aria-label', app.nombre);
            sw.title = app.activo ? 'Opens with your set-up' : 'Skipped';
            sw.disabled = busy;
            sw.onclick = () => change(() => api().activar_streaming(app.id, !app.activo));
            line.appendChild(sw);
            list.appendChild(line);
        });

        if (stream.suggested.length) {
            list.appendChild(el('div', 'health-group', 'Found on this PC'));
            stream.suggested.forEach(app => {
                const line = el('div', 'health-item');
                const text = el('span', 'health-label', app.nombre);
                text.appendChild(el('span', 'health-hint', app.ruta));
                line.appendChild(text);
                line.appendChild(linkButton('Add', () => change(() => api().anadir_streaming(app.ruta, app.nombre, app.args))));
                list.appendChild(line);
            });
        }
    }

    // --- Común ---

    function headline() {
        if (error) return 'Something went wrong';
        if (tab.id === 'game') {
            if (busy && !game) return 'Looking at what is open...';
            if (!game) return 'Close what you do not need before playing';
            return game.items.length + (game.items.length === 1 ? ' app' : ' apps') + ' open. Memory in use: '
                + humanSize(game.memory.used) + ' of ' + humanSize(game.memory.total);
        }
        const active = stream ? stream.apps.filter(a => a.activo).length : 0;
        return active ? 'Your streaming set-up: ' + active + (active === 1 ? ' thing' : ' things') + ' to open' : 'Your streaming set-up';
    }

    function main() {
        if (tab.id === 'game') scanGame(); else startStream();
    }

    function render() {
        const isGame = tab.id === 'game';
        document.getElementById('boHeadline').textContent = headline();
        document.getElementById('boDesc').textContent = isGame
            ? 'Windows, antivirus and drivers are never listed. Nothing closes unless you confirm it.'
            : 'Choose once what you open to stream. One button opens it all; what is already open is left alone.';
        document.getElementById('boAdd').style.display = isGame ? 'none' : '';
        document.querySelectorAll('#boAdd button').forEach(b => { b.disabled = busy; });

        const btn = document.getElementById('btnBooster');
        if (isGame) {
            btn.textContent = busy ? 'WORKING...' : (game ? 'SCAN AGAIN' : 'START SCAN');
            btn.disabled = busy;
        } else {
            btn.textContent = busy ? 'WORKING...' : 'START SET-UP';
            btn.disabled = busy || !stream || !stream.apps.some(a => a.activo);
        }

        const list = document.getElementById('boList');
        const scroll = list.scrollTop;
        list.innerHTML = '';
        if (error) list.appendChild(el('p', 'health-failure un-note bo-intro', error));
        if (isGame) renderGame(list); else renderStreaming(list);
        list.scrollTop = scroll;
    }

    return { subtabs, render, load, main, addTyped, browse };
})();
