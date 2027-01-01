// No native callbacks. All objects die with this Wasm instance.
globalThis.window = globalThis;
Object.defineProperty(Math, "random", { value: undefined });
globalThis._display = (() => {
    const [name, initial] = JSON.parse(_snapshot);
    const children = new WeakMap();
    function element(tag, id) {
        const node = {
            id, tagName: tag.toUpperCase(),
            get textContent() {
                return children.get(this).map(c => typeof c === "string" ? c : c.textContent).join("");
            },
            set textContent(text) { children.set(this, [text == null ? "" : String(text)]); },
            get innerText() { return this.textContent; },
            set innerText(text) { this.textContent = String(text); },
            append(...items) { for (const item of items) children.get(this).push(String(item)); }
        };
        children.set(node, []);
        return node;
    }
    const root = element("html", "");
    const nodes = [root];
    for (const [tag, value, parent] of initial) {
        const item = tag ? element(tag, value) : value;
        children.get(nodes[parent]).push(item);
        nodes.push(item);
    }
    function find(n, test) {
        for (const c of children.get(n)) {
            if (typeof c === "string") continue;
            if (test(c)) return c;
            const match = find(c, test);
            if (match) return match;
        }
        return null;
    }
    const body = find(root, n => n.tagName === "BODY");
    const page = {
        title: name, body,
        getElementById(id) { return id ? find(root, n => n.id === String(id)) : null; },
        querySelector(sel) {
            return sel[0] === "#" ? this.getElementById(sel.slice(1)) :
                find(root, n => n.tagName === sel.toUpperCase());
        },
        write(...words) { body.append(words.join("")); }
    };
    globalThis.document = page;
    return () => {
        const rows = [];
        function visit(n, parent) {
            for (const c of children.get(n)) {
                if (typeof c === "string") rows.push(["", c, parent]);
                else {
                    rows.push([c.tagName.toLowerCase(), String(c.id), parent]);
                    visit(c, rows.length);
                }
            }
        }
        visit(root, 0);
        return JSON.stringify([String(page.title), rows]);
    };
})();
