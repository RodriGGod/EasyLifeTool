// Piezas que comparten los apartados (Health, Uninstaller, Drivers, Boosters).

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function humanSize(bytes) {
    const gb = bytes / 1024 ** 3;
    if (gb >= 1) return gb.toFixed(1) + ' GB';
    return bytes > 0 && bytes < 1024 ** 2 ? 'under 1 MB' : Math.round(bytes / 1024 ** 2) + ' MB';
}

// Ventana centrada con lo que se va a hacer. Esc o Cancel = no.
// items: [{label, value}]. Devuelve una promesa: true si el usuario acepta.
function confirmBox({ title, text, yes, items }) {
    const box = document.getElementById('confirmBox');
    document.getElementById('confirmTitle').textContent = title;
    document.getElementById('confirmText').textContent = text;
    document.getElementById('confirmYes').textContent = yes;
    const list = document.getElementById('confirmList');
    list.innerHTML = '';
    items.forEach(i => {
        const line = el('div', 'health-item');
        line.appendChild(el('span', 'health-label', i.label));
        line.appendChild(el('span', 'health-value', i.value));
        list.appendChild(line);
    });
    return new Promise(resolve => {
        box.returnValue = '';
        box.onclose = () => resolve(box.returnValue === 'yes');
        document.getElementById('confirmYes').onclick = () => box.close('yes');
        document.getElementById('confirmNo').onclick = () => box.close('');
        box.showModal();
    });
}
