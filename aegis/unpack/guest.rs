//! No host imports. Each Store receives exactly one compressed or raw OCI layer.
//! Materialize one bounded fragment or unpack one tar header per fuel quantum.
use flate2::bufread::GzDecoder;
use std::cell::RefCell;
use std::io::{Cursor, Read};
use zstd::stream::read::Decoder;

const CHUNK: usize = 32 << 10;
const MAX: usize = 16 << 20;
type Input = Cursor<Vec<u8>>;

enum Source {
    Pending(Vec<u8>),
    Plain(Input),
    Gzip(GzDecoder<Input>),
    Zstd(Decoder<'static, Input>),
}

impl Source {
    fn advance(&mut self, out: &mut [u8]) -> Option<usize> {
        let n = match self {
            Self::Pending(_) => return None,
            Self::Plain(stream) => stream.read(&mut out[1..]).ok()?,
            Self::Gzip(stream) => {
                let n = stream.read(&mut out[1..]).ok()?;
                if n == 0 && stream.get_ref().position() != stream.get_ref().get_ref().len() as u64
                {
                    return None;
                }
                n
            }
            Self::Zstd(decoder) => {
                let n = decoder.read(&mut out[1..]).ok()?;
                let stream = decoder.get_ref();
                if n == 0 && stream.position() != stream.get_ref().len() as u64 {
                    return None;
                }
                n
            }
        };
        out[0] = if n == 0 { 2 } else { 1 };
        Some(n + 1)
    }
}

struct Session {
    input: Vec<u8>,
    output: Vec<u8>,
    source: Source,
}

thread_local! {
    static SESSION: RefCell<Session> = RefCell::new(Session {
        input: vec![0; 4 << 20],
        output: vec![0; CHUNK+1],
        source: Source::Pending(Vec::new()),
    });
}

#[unsafe(no_mangle)]
pub extern "C" fn address(which: u32) -> *mut u8 {
    SESSION.with_borrow_mut(|s| {
        if which == 0 {
            s.input.as_mut_ptr()
        } else {
            s.output.as_mut_ptr()
        }
    })
}

fn octal(bytes: &[u8]) -> Option<u32> {
    let mut result = 0u32;
    let mut digits = false;
    let mut end = false;
    for &ch in bytes {
        match ch {
            b'0'..=b'7' if !end => {
                digits = true;
                result = result.checked_mul(8)?.checked_add((ch - b'0') as u32)?;
            }
            b' ' if !digits => (),
            0 | b' ' => end = true,
            _ => return None,
        }
    }
    Some(result)
}

fn field(input: &[u8]) -> Option<&[u8]> {
    let n = input.iter().position(|&c| c == 0).unwrap_or(input.len());
    if input[n..].iter().any(|&c| c != 0) {
        return None;
    }
    Some(&input[..n])
}

fn header(h: &[u8], out: &mut [u8]) -> Option<usize> {
    if h.len() != 512 {
        return None;
    }
    if h.iter().all(|&b| b == 0) {
        out[0] = 0;
        return Some(1);
    }
    let check: u32 = h[..148]
        .iter()
        .chain(h[156..].iter())
        .map(|&b| u32::from(b))
        .sum();
    if check + 8 * 32 != octal(&h[148..156])? {
        return None;
    }
    let kind = match h[156] {
        0 => b'0',
        c @ (b'0' | b'1' | b'2' | b'5' | b'x' | b'L' | b'K') => c,
        _ => return None,
    };
    let length = octal(&h[124..136])?;
    if length > (128 << 20) || (matches!(kind, b'1' | b'2' | b'5') && length != 0) {
        return None;
    }
    let prefix = match &h[257..263] {
        b"ustar\0" => field(&h[345..500])?,
        b"ustar " => &[][..],
        _ => return None,
    };
    let name = field(&h[..100])?;
    let link = field(&h[157..257])?;
    if name.is_empty() || (matches!(kind, b'1' | b'2') == link.is_empty()) {
        return None;
    }
    out[0] = kind;
    let numbers = [
        length,
        octal(&h[100..108])? & 0o777,
        octal(&h[108..116])?,
        octal(&h[116..124])?,
    ];
    for (i, n) in numbers.into_iter().enumerate() {
        out[1 + i * 4..5 + i * 4].copy_from_slice(&n.to_le_bytes());
    }
    let mut pos = 17;
    for part in [prefix, name, link] {
        out[pos] = part.len() as u8;
        pos += 1;
        out[pos..pos + part.len()].copy_from_slice(part);
        pos += part.len();
    }
    Some(pos)
}

fn step(s: &mut Session, kind: u32, n: usize) -> Option<usize> {
    let input = s.input.get(..n)?;
    let out = &mut s.output;
    if kind == 6 {
        return header(input, out);
    }
    if kind == 5 {
        return s.source.advance(out);
    }
    let Source::Pending(blob) = &mut s.source else {
        return None;
    };
    out[0] = 1;
    if kind == 1 {
        if n == 0 || n > MAX - blob.len() {
            return None;
        }
        blob.extend_from_slice(input);
    } else {
        let cursor = Input::new(std::mem::take(blob));
        s.source = match kind {
            2 => Source::Plain(cursor),
            3 => Source::Gzip(GzDecoder::new(cursor)),
            4 => {
                let mut decoder = Decoder::with_buffer(cursor).ok()?.single_frame();
                decoder.window_log_max(23).ok()?;
                Source::Zstd(decoder)
            }
            _ => return None,
        };
    }
    Some(1)
}

#[unsafe(no_mangle)]
pub extern "C" fn decode(kind: u32, n: usize, _prefix: usize) -> usize {
    SESSION.with_borrow_mut(|s| step(s, kind, n).unwrap_or(0))
}
