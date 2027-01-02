"""Emit a closed device tree for a single CPU and a private Linux ramdisk."""
import struct


def cells(*values):
    return struct.pack(">"+str(len(values))+"I", *values)


def padded(data):
    return data + bytes(-len(data) % 4)


def tree(root):
    structure = bytearray()
    strings = bytearray()
    offsets = {}

    def node(name, items):
        structure.extend(cells(1)+padded(name.encode("ascii")+b"\0"))
        children = []
        for key, value in items.items():
            if isinstance(value, dict):
                children.append((key, value))
                continue
            if key not in offsets:
                offsets[key] = len(strings)
                strings.extend(key.encode("ascii")+b"\0")
            if isinstance(value, str):
                value = value.encode("ascii")+b"\0"
            structure.extend(cells(3, len(value), offsets[key])+padded(value))
        for key, entries in children:
            node(key, entries)
        structure.extend(cells(2))

    node("", root)
    structure.extend(cells(9))
    start = 40+16  # v17 header and terminating reservation
    end = start+len(structure)
    return (cells(0xd00dfeed, end+len(strings), start, end, 40, 17, 16, 0, len(strings), len(structure))
            + bytes(16) + structure + strings)


def system(base, size, initrd, length, output, bootargs):
    return {"#address-cells": cells(2), "#size-cells": cells(2),
            "model": "Nocturne Aegis", "compatible": "nocturne,aegis",
            "chosen": {"stdout-path": output, "bootargs": bootargs,
                       "linux,initrd-start": struct.pack(">Q", initrd),
                       "linux,initrd-end": struct.pack(">Q", initrd+length)},
            f"memory@{base:x}": {"device_type": "memory", "reg": struct.pack(">2Q", base, size)}}


def arm(base, size, initrd, length, bootargs):
    root = system(base, size, initrd, length, "/pl011@9000000", bootargs)
    root.update({
        "interrupt-parent": cells(1),
        "cpus": {"#address-cells": cells(1), "#size-cells": cells(0),
                 "cpu@0": {"device_type": "cpu", "compatible": "arm,arm-v8", "reg": cells(0),
                           "enable-method": "psci"}},
        "psci": {"compatible": "arm,psci-1.0\0arm,psci-0.2", "method": "hvc"},
        "intc@8000000": {"compatible": "arm,gic-v3", "#interrupt-cells": cells(3), "phandle": cells(1),
                         "interrupt-controller": b"", "reg": cells(0, 0x8000000, 0, 0x10000,
                                                                  0, 0x80a0000, 0, 0x20000)},
        "timer": {"compatible": "arm,armv8-timer", "always-on": b"",
                  "interrupts": cells(1, 13, 4, 1, 14, 4, 1, 11, 4, 1, 10, 4)},
        "apb-pclk": {"compatible": "fixed-clock", "#clock-cells": cells(0),
                     "clock-frequency": cells(24000000), "phandle": cells(2)},
        "pl011@9000000": {"compatible": "arm,pl011\0arm,primecell", "reg": cells(0, 0x9000000, 0, 4096),
                          "interrupts": cells(0, 1, 4), "clocks": cells(2, 2),
                          "clock-names": "uartclk\0apb_pclk"},
    })
    return tree(root)


def rv(base, size, initrd, length, bootargs):
    root = system(base, size, initrd, length, "/serial@10000000", bootargs)
    root.update({
        "cpus": {"#address-cells": cells(1), "#size-cells": cells(0),
                 "timebase-frequency": cells(10000000),
                 "cpu@0": {"device_type": "cpu", "compatible": "riscv", "reg": cells(0),
                           "status": "okay", "mmu-type": "riscv,sv48",
                           "riscv,isa": "rv64imafdc_zicsr_zifencei_zicntr_sstc",
                           "interrupt-controller": {"compatible": "riscv,cpu-intc", "phandle": cells(1),
                                                  "interrupt-controller": b"", "#interrupt-cells": cells(1)}}},
        "serial@10000000": {"compatible": "ns16550a", "reg": cells(0, 0x10000000, 0, 0x100),
                            "clock-frequency": cells(3686400), "current-speed": cells(115200)},
    })
    return tree(root)
