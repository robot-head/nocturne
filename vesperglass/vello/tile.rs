//! Fixed compute kernels for the hosted Aegis adapter.
use super::{Result, word};
use std::io::{self, Read, Write};
use wgpu::{Buffer, BufferUsages as Usage, Device};

struct Kernel {
    pipeline: wgpu::ComputePipeline,
    bind: wgpu::BindGroup,
}

impl Kernel {
    fn new(
        device: &Device,
        module: &wgpu::ShaderModule,
        entry: &str,
        input: &Buffer,
        output: &Buffer,
    ) -> Self {
        let pipeline = device.create_compute_pipeline(&wgpu::ComputePipelineDescriptor {
            label: Some(entry),
            layout: None,
            module,
            entry_point: Some(entry),
            compilation_options: Default::default(),
            cache: None,
        });
        let bind = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some(entry),
            layout: &pipeline.get_bind_group_layout(0),
            entries: &[
                wgpu::BindGroupEntry {
                    binding: 0,
                    resource: input.as_entire_binding(),
                },
                wgpu::BindGroupEntry {
                    binding: 1,
                    resource: output.as_entire_binding(),
                },
            ],
        });
        Self { pipeline, bind }
    }
}

fn buffer(device: &Device, size: u64, usage: Usage) -> Buffer {
    device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("Aegis tile"),
        size,
        usage,
        mapped_at_creation: false,
    })
}

pub fn serve(device: &Device, queue: &wgpu::Queue) -> Result<()> {
    let module = device.create_shader_module(wgpu::include_wgsl!("tile.wgsl"));
    let input = buffer(device, 16400, Usage::STORAGE | Usage::COPY_DST);
    let output = buffer(device, 16384, Usage::STORAGE | Usage::COPY_SRC);
    let readback = buffer(device, 16384, Usage::MAP_READ | Usage::COPY_DST);
    let scan = Kernel::new(device, &module, "scan", &input, &output);
    let product = Kernel::new(device, &module, "product", &input, &output);
    let mut reader = io::stdin().lock();
    let mut writer = io::stdout().lock();
    let mut packet = [0u8; 16400];
    let mut serial = 0;
    loop {
        if reader.read(&mut packet[..1])? == 0 {
            return Ok(());
        }
        reader.read_exact(&mut packet[1..16])?;
        serial += 1;
        if &packet[..4] != b"NGP1" || word(&packet, 4) != serial || serial > 1024 {
            return Err("invalid Aegis sequence".into());
        }
        let n = word(&packet, 12);
        let (kernel, x, y, bytes, length) = match (word(&packet, 8), n) {
            (1, 1..=4096) => (&scan, 1, 1, n * 4, n * 4),
            (2, 1..=32) => (&product, n.div_ceil(8), n.div_ceil(8), n * n * 8, n * n * 4),
            _ => return Err("invalid Aegis kernel shape".into()),
        };
        let end = 16 + bytes as usize;
        reader.read_exact(&mut packet[16..end])?;
        queue.write_buffer(&input, 0, &packet[..end]);
        let mut encoder = device.create_command_encoder(&Default::default());
        {
            let mut pass = encoder.begin_compute_pass(&Default::default());
            pass.set_pipeline(&kernel.pipeline);
            pass.set_bind_group(0, &kernel.bind, &[]);
            pass.dispatch_workgroups(x, y, 1);
        }
        let size = u64::from(length);
        encoder.copy_buffer_to_buffer(&output, 0, &readback, 0, size);
        queue.submit([encoder.finish()]);
        // WebGPU requires an 8-byte aligned *start*. Each mapped size
        // is a multiple of four, including single element results.
        let slice = readback.slice(0..size);
        let (tx, rx) = std::sync::mpsc::sync_channel(1);
        slice.map_async(wgpu::MapMode::Read, move |result| {
            let _ = tx.send(result);
        });
        device.poll(wgpu::PollType::wait_indefinitely())?;
        rx.recv()??;
        writer.write_all(&slice.get_mapped_range()?)?;
        readback.unmap();
        writer.flush()?;
    }
}
