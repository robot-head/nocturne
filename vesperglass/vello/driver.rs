//! Offscreen Vello port. A frame is one bounded packet on stdin. No shader,
//! file name, host pointer or executable code is part of the wire format.
use skrifa::{
    FontRef, MetadataProvider,
    instance::{LocationRef, Size},
};
use std::io::{self, Read, Write};
use std::num::NonZeroUsize;
use vello::kurbo::{Affine, BezPath, RoundedRect, Stroke};
use vello::peniko::{Blob, Color, Fill, FontData, ImageAlphaType, ImageData, ImageFormat};
use vello::{AaConfig, AaSupport, Glyph, RenderParams, Renderer, RendererOptions, Scene};
use wgpu::{BufferUsages, TextureFormat, TextureUsages};

mod tile;

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

fn word(data: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes(data[offset..offset + 4].try_into().unwrap())
}

fn rgba(bits: u32) -> Color {
    let [r, g, b, a] = bits.to_be_bytes();
    Color::from_rgba8(r, g, b, a)
}

fn text(scene: &mut Scene, font: &FontData, label: &str, rgb: Color, p: &[f64; 8]) -> Result<()> {
    let face = FontRef::from_index(font.data.as_ref(), font.index)?;
    let em = p[2] as f32;
    if !(1.0..=256.0).contains(&em) || label.chars().any(char::is_control) {
        return Err("invalid label".into());
    }
    let map = face.charmap();
    let metrics = face.glyph_metrics(Size::new(em), LocationRef::default());
    let mut x = 0.0;
    scene
        .draw_glyphs(font)
        .font_size(em)
        .transform(Affine::translate((p[0], p[1])))
        .brush(rgb)
        .draw(
            Fill::NonZero,
            label.chars().map(|ch| {
                let id = map.map(ch).unwrap_or_default();
                let glyph = Glyph {
                    id: id.to_u32(),
                    x,
                    y: 0.0,
                };
                x += metrics.advance_width(id).unwrap_or_default() + p[3] as f32;
                glyph
            }),
        );
    Ok(())
}

const POSITION: usize = 12;
const GLYPHS: usize = 65536;
const PAYLOAD: usize = LABELS + IMAGES + GLYPHS * POSITION;
const LABELS: usize = 256 * 1024;
const IMAGES: usize = 4 * 1024 * 1024 + 16;

// Cross-check the NDF1 record after transport. Only pixel data is copied to
// the GPU. No resource identifiers or pitches come from the media guest.
fn image(packet: &[u8]) -> Result<ImageData> {
    if packet.len() < 20
        || packet.len() > IMAGES
        || &packet[..4] != b"NDF1"
        || word(packet, 12) != 1
    {
        return Err("invalid NDF1 header".into());
    }
    let width = word(packet, 4);
    let height = word(packet, 8);
    if !(1..=2048).contains(&width)
        || !(1..=2048).contains(&height)
        || 16 + 4 * (width * height) as usize != packet.len()
    {
        return Err("invalid NDF1 raster".into());
    }
    Ok(ImageData {
        width,
        height,
        format: ImageFormat::Rgba8,
        alpha_type: ImageAlphaType::Alpha,
        data: Blob::from(packet[16..].to_vec()),
    })
}

fn positioned(data: &[u8], glyph_count: u32) -> Result<Vec<Glyph>> {
    if data.is_empty() || data.len() % POSITION != 0 || data.len() > 16384 * POSITION {
        return Err("invalid glyph run length".into());
    }
    data.chunks_exact(POSITION)
        .map(|row| {
            let id = word(row, 0);
            let x = word(row, 4) as i32;
            let y = word(row, 8) as i32;
            if id >= glyph_count || x.unsigned_abs() > 32768 * 256 || y.unsigned_abs() > 32768 * 256
            {
                return Err("out of bounds glyph".into());
            }
            Ok(Glyph {
                id,
                x: x as f32 / 256.0,
                y: y as f32 / 256.0,
            })
        })
        .collect()
}

fn decode(commands: &[u8], strings: &[u8], fonts: &[FontData]) -> Result<Scene> {
    if commands.len() % 40 != 0 || commands.len() / 40 > 16384 || strings.len() > PAYLOAD {
        return Err("invalid payload sizes".into());
    }
    let mut scene = Scene::new();
    let mut path = BezPath::new();
    let mut depth = 0;
    let mut start = 0usize;
    let mut images = 0usize;
    let mut glyphs = 0usize;
    for row in commands.chunks_exact(40) {
        let op = word(row, 0);
        let paint = rgba(word(row, 4));
        let mut p = [0.0; 8];
        for (i, dst) in p.iter_mut().enumerate() {
            *dst = (word(row, 8 + i * 4) as i32) as f64 / 256.0;
            if dst.abs() > 32768.0 {
                return Err("draw coordinate out of range".into());
            }
        }
        let rect = || RoundedRect::new(p[0], p[1], p[0] + p[2], p[1] + p[3], p[4]);
        let point = |i: usize| (p[i], p[i + 1]);
        let idle = path.elements().is_empty();
        let identity = Affine::IDENTITY;
        match op {
            1 if idle && p[2] > 0.0 && p[3] > 0.0 && p[4] >= 0.0 => {
                scene.fill(Fill::NonZero, identity, paint, None, &rect());
            }
            2 => path.move_to(point(0)),
            3 if !idle => path.line_to(point(0)),
            4 if !idle => path.quad_to(point(0), point(2)),
            5 if !idle => path.curve_to(point(0), point(2), point(4)),
            6 if !idle => path.close_path(),
            7 if !idle => {
                scene.fill(Fill::NonZero, identity, paint, None, &path);
                path = BezPath::new();
            }
            8 if !idle && p[0] > 0.0 && p[0] <= 512.0 => {
                scene.stroke(&Stroke::new(p[0]), identity, paint, None, &path);
                path = BezPath::new();
            }
            9 if idle && depth < 16 && p[2] > 0.0 && p[3] > 0.0 && p[4] >= 0.0 => {
                scene.push_clip_layer(Fill::NonZero, identity, &rect());
                depth += 1;
            }
            10 if idle && depth > 0 => {
                scene.pop_layer();
                depth -= 1;
            }
            11..=13 if idle && p[3].abs() <= 64.0 => {
                let font = fonts.get((op - 11) as usize).ok_or("unbound font")?;
                let end = start + word(row, 24) as usize;
                if end - images - glyphs * POSITION > LABELS {
                    return Err("label budget exceeded".into());
                }
                let s = strings.get(start..end).ok_or("truncated label")?;
                text(&mut scene, font, std::str::from_utf8(s)?, paint, &p)?;
                start = end;
            }
            14 if idle
                && p[2] > 0.0
                && p[3] > 0.0
                && word(row, 4) == 0
                && row[28..].iter().all(|&v| v == 0) =>
            {
                let size = word(row, 24) as usize;
                if size > IMAGES - images {
                    return Err("image budget exceeded".into());
                }
                let end = start + size;
                let frame = image(strings.get(start..end).ok_or("truncated NDF1 frame")?)?;
                let sx = p[2] / f64::from(frame.width);
                let sy = p[3] / f64::from(frame.height);
                let transform = Affine::translate(point(0)) * Affine::scale_non_uniform(sx, sy);
                scene.draw_image(&frame, transform);
                start = end;
                images += size;
            }
            15..=17
                if idle
                    && (1.0..=256.0).contains(&p[2])
                    && word(row, 20) == 0
                    && row[28..].iter().all(|&v| v == 0) =>
            {
                let count = word(row, 24) as usize;
                if !(1..=16384).contains(&count) || count > GLYPHS - glyphs {
                    return Err("glyph budget exceeded".into());
                }
                let end = start + count * POSITION;
                let bytes = strings.get(start..end).ok_or("truncated glyphs")?;
                let font = fonts.get((op - 15) as usize).ok_or("unbound font")?;
                let face = FontRef::from_index(font.data.as_ref(), font.index)?;
                let em = p[2] as f32;
                let metrics = face.glyph_metrics(Size::new(em), LocationRef::default());
                let run = positioned(bytes, metrics.glyph_count())?;
                scene
                    .draw_glyphs(font)
                    .font_size(em)
                    .transform(Affine::translate(point(0)))
                    .brush(paint)
                    .draw(Fill::NonZero, run.into_iter());
                start = end;
                glyphs += count;
            }
            _ => return Err("invalid drawing record".into()),
        }
    }
    if start != strings.len() || !path.elements().is_empty() || depth != 0 {
        return Err("unbalanced frame".into());
    }
    Ok(scene)
}

// The software display sink requires tight rows. The Vello passes use
// one storage texture throughout. Only the finished image is read back.
struct Target {
    texture: wgpu::Texture,
    view: wgpu::TextureView,
    readback: wgpu::Buffer,
    extent: wgpu::Extent3d,
    pitch: u32,
}

impl Target {
    fn new(device: &wgpu::Device, width: u32, height: u32) -> Self {
        let pitch = (width * 4).next_multiple_of(wgpu::COPY_BYTES_PER_ROW_ALIGNMENT);
        let extent = wgpu::Extent3d {
            width,
            height,
            depth_or_array_layers: 1,
        };
        let texture = device.create_texture(&wgpu::TextureDescriptor {
            label: Some("VesperGlass surface"),
            size: extent,
            mip_level_count: 1,
            sample_count: 1,
            dimension: wgpu::TextureDimension::D2,
            format: TextureFormat::Rgba8Unorm,
            usage: TextureUsages::STORAGE_BINDING | TextureUsages::COPY_SRC,
            view_formats: &[],
        });
        let view = texture.create_view(&Default::default());
        let readback = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Virtual scanout"),
            size: u64::from(pitch) * u64::from(height),
            usage: BufferUsages::COPY_DST | BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        Self {
            texture,
            view,
            readback,
            extent,
            pitch,
        }
    }

    fn present(
        &self,
        device: &wgpu::Device,
        queue: &wgpu::Queue,
        out: &mut impl Write,
    ) -> Result<()> {
        let mut encoder = device.create_command_encoder(&Default::default());
        encoder.copy_texture_to_buffer(
            self.texture.as_image_copy(),
            wgpu::TexelCopyBufferInfo {
                buffer: &self.readback,
                layout: wgpu::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(self.pitch),
                    rows_per_image: None,
                },
            },
            self.extent,
        );
        queue.submit([encoder.finish()]);
        let (send, recv) = std::sync::mpsc::sync_channel(1);
        let slice = self.readback.slice(..);
        slice.map_async(wgpu::MapMode::Read, move |result| {
            let _ = send.send(result);
        });
        device.poll(wgpu::PollType::wait_indefinitely())?;
        recv.recv()??;
        {
            let mapped = slice.get_mapped_range()?;
            for line in mapped.chunks_exact(self.pitch as usize) {
                out.write_all(&line[..self.extent.width as usize * 4])?;
            }
        }
        self.readback.unmap();
        out.flush()?;
        Ok(())
    }
}

fn main() -> Result<()> {
    let mut fonts = Vec::new();
    let mut args = std::env::args_os().skip(1).peekable();
    let compute = args.len() == 1 && args.peek().is_some_and(|v| v == "--tile");
    if compute {
        args.next();
    }
    for name in args {
        if fonts.len() == 3 || std::fs::metadata(&name)?.len() > 16 << 20 {
            return Err("invalid font grant".into());
        }
        fonts.push(FontData::new(Blob::from(std::fs::read(name)?), 0));
    }
    let mut context = vello::util::RenderContext::new();
    let index = pollster::block_on(context.device(None)).ok_or("no compute device")?;
    let handle = &context.devices[index];
    let info = handle.adapter().get_info();
    eprintln!(
        "Vello {:?} {:?} {}",
        info.backend, info.device_type, info.name
    );
    if compute {
        return tile::serve(&handle.device, &handle.queue);
    }
    let mut renderer = Renderer::new(
        &handle.device,
        RendererOptions {
            use_cpu: false,
            antialiasing_support: AaSupport::area_only(),
            num_init_threads: NonZeroUsize::new(1),
            pipeline_cache: None,
        },
    )?;
    let mut target: Option<Target> = None;
    let mut input = io::stdin().lock();
    let mut out = io::BufWriter::new(io::stdout().lock());
    loop {
        let mut header = [0u8; 24];
        if input.read(&mut header[..1])? == 0 {
            return Ok(());
        }
        input.read_exact(&mut header[1..])?;
        let width = word(&header, 4);
        let height = word(&header, 8);
        let count = word(&header, 12);
        let bytes = word(&header, 16);
        if &header[..4] != b"NVG1"
            || !(1..=4096).contains(&width)
            || !(1..=4096).contains(&height)
            || count > 16384
            || bytes as usize > PAYLOAD
        {
            return Err("invalid frame header".into());
        }
        let mut commands = vec![0; count as usize * 40];
        let mut strings = vec![0; bytes as usize];
        input.read_exact(&mut commands)?;
        input.read_exact(&mut strings)?;
        let scene = decode(&commands, &strings, &fonts)?;
        if target
            .as_ref()
            .is_none_or(|t| t.extent.width != width || t.extent.height != height)
        {
            target = Some(Target::new(&handle.device, width, height));
        }
        let surface = target.as_ref().unwrap();
        renderer.render_to_texture(
            &handle.device,
            &handle.queue,
            &scene,
            &surface.view,
            &RenderParams {
                base_color: rgba(word(&header, 20)),
                width,
                height,
                antialiasing_method: AaConfig::Area,
            },
        )?;
        surface.present(&handle.device, &handle.queue, &mut out)?;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn encode(rows: &[[u32; 10]]) -> Vec<u8> {
        rows.iter()
            .flat_map(|r| r.iter().flat_map(|n| n.to_le_bytes()))
            .collect()
    }

    #[test]
    fn balanced_clips_and_complete_paths() {
        let mut clip = [0; 10];
        clip[0] = 9;
        clip[4] = 1024;
        clip[5] = 1024;
        let mut end = [0; 10];
        end[0] = 10;
        assert!(decode(&encode(&[clip, end]), &[], &[]).is_ok());
        assert!(decode(&encode(&[end, clip]), &[], &[]).is_err());
        assert!(decode(&encode(&[clip]), &[], &[]).is_err());
        let mut rows = vec![clip; 17];
        rows.extend([end; 17]);
        assert!(decode(&encode(&rows), &[], &[]).is_err());
        let mut begin = [0; 10];
        begin[0] = 2;
        let mut line = [0; 10];
        line[0] = 3;
        line[2] = 1234;
        let mut stroke = [0; 10];
        stroke[0] = 8;
        stroke[2] = 256;
        assert!(decode(&encode(&[begin, line, stroke]), &[], &[]).is_ok());
        assert!(decode(&encode(&[line, stroke]), &[], &[]).is_err());
        assert!(decode(&encode(&[begin, line]), &[], &[]).is_err());
        assert!(decode(&encode(&[begin, clip, end, stroke]), &[], &[]).is_err());
        stroke[2] = 513 * 256;
        assert!(decode(&encode(&[begin, line, stroke]), &[], &[]).is_err());
    }

    #[test]
    fn image_bounds() {
        let mut packet = encode(&[[
            u32::from_le_bytes(*b"NDF1"),
            1,
            1,
            1,
            0xffcc3300,
            0,
            0,
            0,
            0,
            0,
        ]]);
        packet.truncate(20);
        let mut row = [14, 0, 0, 0, 1024, 1024, 20, 0, 0, 0];
        assert!(decode(&encode(&[row]), &packet, &[]).is_ok());
        for n in 0..16 {
            packet[n] ^= 1;
            assert!(decode(&encode(&[row]), &packet, &[]).is_err());
            packet[n] ^= 1;
        }
        for n in [0, 19, 21, u32::MAX] {
            row[6] = n;
            assert!(decode(&encode(&[row]), &packet, &[]).is_err());
        }
    }

    #[test]
    fn positioned_bounds() {
        let mut sample = [0u8; POSITION];
        sample[0] = 3;
        sample[4..8].copy_from_slice(&(-256_i32).to_le_bytes());
        sample[8..].copy_from_slice(&320_i32.to_le_bytes());
        let g = positioned(&sample, 4).unwrap()[0];
        assert_eq!((g.id, g.x, g.y), (3, -1.0, 1.25));
        assert!(positioned(&sample, 3).is_err());
        assert!(positioned(&sample[..11], 4).is_err());
        assert!(positioned(&[], 4).is_err());
        assert!(positioned(&sample.repeat(16385), 4).is_err());
        for delta in [i32::MIN, 32768 * 256 + 1, -32768 * 256 - 1] {
            sample[4..8].copy_from_slice(&delta.to_le_bytes());
            assert!(positioned(&sample, 4).is_err());
        }
    }

    #[test]
    fn no_ambient_state() {
        assert!(decode(&[], &[], &[]).is_ok());
        assert!(decode(&[], b"unexpected", &[]).is_err());
        assert!(decode(&[0; 39], &[], &[]).is_err());
        let mut row = [0; 10];
        for op in [0, 11, 12, 13, 14, 15, 16, 17, u32::MAX] {
            row[0] = op;
            assert!(decode(&encode(&[row]), &[], &[]).is_err());
        }
        row[0] = 1;
        row[4] = 256;
        row[5] = 128;
        row[6] = u32::MAX;
        assert!(decode(&encode(&[row]), &[], &[]).is_err());
        row[6] = 0;
        row[2] = 32768 * 256 + 1;
        assert!(decode(&encode(&[row]), &[], &[]).is_err());
    }
}
