//! The legacy lane accepts one HTML byte stream and returns one display list.
//! No WASI, no JS host callbacks and no resource-loading hooks.
use boa_engine::{
    Context, JsString, Source, context::time::FixedClock, js_string, property::Attribute,
};
use html5ever::{parse_document, tendril::TendrilSink};
use markup5ever_rcdom::{Handle, NodeData, RcDom};
use std::rc::Rc;

const MAX_HTML: usize = 128 * 1024;
const MAX_REPLY: usize = 24 + 40 * 4096 + 65536;
static mut INPUT: [u8; MAX_HTML + 4] = [0; MAX_HTML + 4];
static mut OUTPUT: [u8; MAX_REPLY] = [0; MAX_REPLY];

#[unsafe(no_mangle)]
pub extern "C" fn address(lane: u32) -> usize {
    if lane == 0 {
        (&raw mut INPUT) as usize
    } else {
        (&raw mut OUTPUT) as usize
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn decode(kind: u32, length: usize, prefix: usize) -> usize {
    if kind != 1 || prefix != 4 || !(5..=MAX_HTML + 4).contains(&length) {
        return 0;
    }
    // Single-threaded, one dispatch per instance, no reentrant imports.
    // The input extent and output storage are disjoint statics.
    let data = unsafe { std::slice::from_raw_parts((&raw const INPUT).cast::<u8>(), length) };
    let Ok(width) = data[..4].try_into().map(u32::from_le_bytes) else {
        return 0;
    };
    let Ok(html) = std::str::from_utf8(&data[4..]) else {
        return 0;
    };
    if !(1..=4096).contains(&width) {
        return 0;
    }
    let Some(packet) = render(html, width) else {
        return 0;
    };
    if packet.len() > MAX_REPLY {
        return 0;
    }
    // OUTPUT is at least packet.len() bytes and never aliases the vector.
    unsafe {
        std::ptr::copy_nonoverlapping(packet.as_ptr(), (&raw mut OUTPUT).cast(), packet.len());
    }
    packet.len()
}

// Elements carry (tag, id, parent). A text leaf uses ("", text, parent).
// Parents are one-based, earlier than their children. Zero is the document.
type Row = (String, String, usize);

#[derive(Default)]
struct Tree {
    title: String,
    rows: Vec<Row>,
    scripts: Vec<String>,
    nodes: usize,
}

fn direct_text(node: &Handle) -> String {
    let mut value = String::new();
    for child in node.children.borrow().iter() {
        if let NodeData::Text { contents } = &child.data {
            value.push_str(contents.borrow().as_ref());
        }
    }
    value
}

impl Tree {
    fn visit(&mut self, node: &Handle, depth: usize, mut parent: usize) -> Option<()> {
        self.nodes += 1;
        if depth > 48 || self.nodes > 4096 {
            return None;
        }
        match &node.data {
            NodeData::Element { name, attrs, .. } => {
                let tag = name.local.as_ref();
                let props = attrs.borrow();
                let attr = |key: &str| {
                    props
                        .iter()
                        .find(|a| AsRef::<str>::as_ref(&a.name.local) == key)
                        .map(|a| a.value.as_ref())
                };
                if attr("hidden").is_some() {
                    return Some(());
                }
                match tag {
                    "title" => {
                        if self.title.is_empty() {
                            self.title = direct_text(node);
                        }
                        return Some(());
                    }
                    "script" => {
                        if attr("src").is_none()
                            && matches!(
                                attr("type"),
                                None | Some("")
                                    | Some("text/javascript")
                                    | Some("application/javascript")
                            )
                        {
                            let source = direct_text(node);
                            if self.scripts.len() >= 8 || source.len() > 8192 {
                                return None;
                            }
                            self.scripts.push(source);
                        }
                        return Some(());
                    }
                    "style" | "template" | "noscript" | "iframe" | "object" => return Some(()),
                    _ => {}
                }
                self.rows.push((
                    tag.to_string(),
                    attr("id").unwrap_or("").to_string(),
                    parent,
                ));
                parent = self.rows.len();
            }
            NodeData::Text { contents } => {
                self.rows
                    .push((String::new(), contents.borrow().to_string(), parent));
            }
            _ => {}
        }
        for child in node.children.borrow().iter() {
            self.visit(child, depth + 1, parent)?;
        }
        Some(())
    }

    fn run(self) -> Option<(String, Vec<Row>)> {
        if self.scripts.is_empty() {
            return Some((self.title, self.rows));
        }
        let mut ctx = Context::builder()
            .clock(Rc::new(FixedClock::from_millis(0)))
            .build()
            .ok()?;
        ctx.runtime_limits_mut().set_loop_iteration_limit(4096);
        ctx.runtime_limits_mut().set_recursion_limit(64);
        let model = serde_json::to_string(&(self.title, self.rows)).ok()?;
        ctx.register_global_property(
            js_string!("_snapshot"),
            JsString::from(model.as_str()),
            Attribute::empty(),
        )
        .ok()?;
        ctx.eval(Source::from_bytes(include_str!("dom.js"))).ok()?;
        for source in self.scripts {
            ctx.eval(Source::from_bytes(source.as_bytes())).ok()?;
        }
        let data = ctx
            .eval(Source::from_bytes("_display()"))
            .ok()?
            .as_string()?
            .to_std_string()
            .ok()?;
        if data.len() > MAX_HTML {
            return None;
        }
        serde_json::from_str(&data).ok()
    }
}

#[derive(Default)]
struct Display {
    commands: Vec<u8>,
    labels: Vec<u8>,
    top: u32,
    width: u32,
}

impl Display {
    fn emit(&mut self, row: [u32; 10]) -> Option<()> {
        if self.commands.len() >= 4096 * 40 {
            return None;
        }
        for word in row {
            self.commands.extend_from_slice(&word.to_le_bytes());
        }
        Some(())
    }

    fn line(&mut self, text: &str, size: u32, strong: bool) -> Option<()> {
        if text.is_empty() {
            return Some(());
        }
        let left = 18.min(self.width - 1);
        let chars = ((self.width - left).saturating_sub(12) * 10 / (size * 6)).max(1) as usize;
        let mut rest = text;
        while !rest.is_empty() {
            let mut stop = rest
                .char_indices()
                .nth(chars)
                .map_or(rest.len(), |(at, _)| at);
            if stop < rest.len() {
                if let Some(space) = rest[..stop].rfind(' ').filter(|p| *p > 0) {
                    stop = space;
                }
            }
            let label = &rest.as_bytes()[..stop];
            if stop > 4096 || self.labels.len() + stop > 65536 || self.top + size + 10 > 4080 {
                return None;
            }
            let ink = if strong { 0x123045ff } else { 0x203747ff };
            self.emit([
                if strong { 12 } else { 11 },
                ink,
                left * 256,
                (self.top + size) * 256,
                size * 256,
                0,
                stop as u32,
                0,
                0,
                0,
            ])?;
            self.labels.extend_from_slice(label);
            self.top += size + 8;
            rest = rest[stop..].trim_start();
        }
        self.top += 6;
        Some(())
    }

    fn finish(self) -> Option<Vec<u8>> {
        let mut packet = b"NVG1".to_vec();
        for n in [
            self.width,
            self.top + 12,
            (self.commands.len() / 40) as u32,
            self.labels.len() as u32,
            0xf6fafbff,
        ] {
            packet.extend_from_slice(&n.to_le_bytes());
        }
        packet.extend(self.commands);
        packet.extend(self.labels);
        Some(packet)
    }
}

fn clean(value: &str) -> String {
    value
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .filter(|ch| !ch.is_control())
        .collect()
}

fn render(html: &str, width: u32) -> Option<Vec<u8>> {
    let dom = parse_document(RcDom::default(), Default::default()).one(html);
    let mut tree = Tree::default();
    tree.visit(&dom.document, 0, 0)?;
    drop(dom);
    let (title, rows) = tree.run()?;
    let mut scene = Display {
        top: 14,
        width,
        ..Display::default()
    };
    scene.emit([1, 0x087e88ff, 0, 0, width * 256, 4 * 256, 0, 0, 0, 0])?;
    let title = clean(&title);
    scene.line(if title.is_empty() { "Lumen" } else { &title }, 16, true)?;
    if rows.len() > 4096 {
        return None;
    }
    // Flatten in document order. Inline descendants retain their nearest
    // block's font. Resuming a parent starts a fresh run after its child.
    let mut owners = vec![0];
    let mut runs: Vec<(usize, String)> = Vec::new();
    for (tag, value, parent) in &rows {
        let mut owner = *owners.get(*parent)?;
        if matches!(
            tag.as_str(),
            "body"
                | "p"
                | "div"
                | "main"
                | "article"
                | "section"
                | "li"
                | "pre"
                | "td"
                | "th"
                | "h1"
                | "h2"
                | "h3"
                | "h4"
                | "h5"
                | "h6"
                | "header"
                | "footer"
        ) {
            owner = owners.len();
        }
        if tag.is_empty() || tag == "br" {
            if runs.last().is_none_or(|r| r.0 != owner) {
                runs.push((owner, String::new()));
            }
            let run = &mut runs.last_mut()?.1;
            if tag == "br" {
                run.push('\n');
            } else if owner > 0 && rows[owner - 1].0 == "pre" {
                run.push_str(value);
            } else {
                // Whitespace in normal inline text collapses across nodes.
                // Only an actual br (or a line in a pre) splits the run.
                run.extend(value.chars().map(|c| match c {
                    '\r' | '\n' | '\t' => ' ',
                    _ => c,
                }));
            }
        }
        owners.push(owner);
    }
    for (owner, text) in runs {
        let tag = if owner == 0 { "" } else { &rows[owner - 1].0 };
        let size = match tag {
            "h1" => 28,
            "h2" => 22,
            "h3" | "h4" | "h5" | "h6" => 18,
            _ => 15,
        };
        for line in text.lines() {
            let label = if tag == "pre" {
                line.replace('\t', "    ")
                    .chars()
                    .filter(|c| !c.is_control())
                    .collect()
            } else {
                clean(line)
            };
            scene.line(&label, size, size != 15)?;
        }
    }
    scene.finish()
}
