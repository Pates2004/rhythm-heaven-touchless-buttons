"""Description-owned VBlank observation; native UI work stays on the main thread."""
from __future__ import annotations

import struct

MAGIC = b'SBK1'
NATIVE_VBLANK = 0x020014A8
CALLBACK_TABLE = 0x027E0000
MAINTAIN_PLACEHOLDER = 0x023FFF04
CONSUME_PLACEHOLDER = 0x023FFF08
OBSERVER_PLACEHOLDER = 0x023FFF18


def apply_short_back(rom, address, assemble, write_overlay):
    if rom:
        from disasm_nds import overlay_data
        base, overlay = overlay_data(rom, 18)
        expected = ((0x0228895C, 'bl 0x02289460'),
                    (0x0228AEA0, 'push {r3, r4, r5, lr}'),
                    (0x02287CF4, 'push {r3, r4, lr}'),
                    (0x02289F28, 'push {r3-r11, lr}'),
                    (0x02289F04, 'push {r4, lr}'),
                    (0x02289EC0, 'push {r4, lr}'),
                    (0x02289E84, 'push {r4, lr}'),
                    (0x02287FEC, 'push {r4, r5, r6, lr}'),
                    (0x02287670, 'mov r1, #1'),
                    (0x02287A3C, 'mov r12, #1'))
        for location, instruction in expected:
            if overlay[location - base:location - base + 4] != assemble(location, instruction):
                raise ValueError(f'Unexpected short-back hook at {location:#x}')
    state = address
    # Six event words plus an owner published only by a post-init scene update.
    code = bytearray(28)
    entries = {'state': state}

    def append(name, source):
        location = address + len(code)
        entries[name] = location
        code.extend(assemble(location, source))
        return location

    reset = append('reset', f'''
        push {{r0, r1, r2, r3, r12, lr}}
        mrs r12, cpsr
        orr r3, r12, #0x80
        msr cpsr_c, r3
        ldr r0, state_pointer
        mov r1, #0
        str r1, [r0]
        str r1, [r0, #4]
        str r1, [r0, #20]
        ldr r2, table_pointer
        ldr r1, [r2]
        ldr r3, observer_pointer
        cmp r1, r3
        ldreq r1, native_pointer
        streq r1, [r2]
        msr cpsr_cxsf, r12
        pop {{r0, r1, r2, r3, r12, pc}}
    state_pointer: .word 0x{state:08x}
    table_pointer: .word 0x{CALLBACK_TABLE:08x}
    observer_pointer: .word 0x{OBSERVER_PLACEHOLDER:08x}
    native_pointer: .word 0x{NATIVE_VBLANK:08x}
    ''')
    observer = append('observer', f'''
        push {{r0-r12, lr}}
        mrs r4, cpsr
        ldr r0, state_pointer
        ldr r1, [r0]
        cmp r1, #1
        bne forward
        ldr r1, hardware_pointer
        ldrh r1, [r1]
        mvn r1, r1
        and r1, r1, #3
        ldr r2, [r0, #16]
        str r1, [r0, #16]
        cmp r1, #2
        bne forward
        tst r2, #2
        bne forward
        mov r1, #1
        str r1, [r0, #20]
    forward:
        msr cpsr_f, r4
        pop {{r0-r12, lr}}
        b 0x{NATIVE_VBLANK:08x}
    state_pointer: .word 0x{state:08x}
    hardware_pointer: .word 0x04000130
    ''')
    arm = append('arm', f'''
        push {{r0-r7, r12, lr}}
        mrs r7, cpsr
        mov r4, r0
        mov r5, r1
        mov r6, r2
        bl 0x{reset:08x}
        ldr r0, state_pointer
        ldr r0, [r0, #24]
        cmp r0, r4
        bne finish
        mov r0, r4
        bl 0x0228bbd0
        cmp r0, #0
        bne finish
        orr r3, r7, #0x80
        msr cpsr_c, r3
        ldr r2, table_pointer
        ldr r1, [r2]
        ldr r0, native_pointer
        cmp r1, r0
        bne finish
        ldr r0, state_pointer
        str r4, [r0, #4]
        str r5, [r0, #8]
        str r6, [r0, #12]
        ldr r1, hardware_pointer
        ldrh r1, [r1]
        mvn r1, r1
        and r1, r1, #3
        str r1, [r0, #16]
        mov r1, #0
        str r1, [r0, #20]
        mov r1, #1
        str r1, [r0]
        ldr r1, observer_pointer
        str r1, [r2]
    finish:
        msr cpsr_cxsf, r7
        pop {{r0-r7, r12, pc}}
    state_pointer: .word 0x{state:08x}
    table_pointer: .word 0x{CALLBACK_TABLE:08x}
    native_pointer: .word 0x{NATIVE_VBLANK:08x}
    observer_pointer: .word 0x{observer:08x}
    hardware_pointer: .word 0x04000130
    ''')
    maintain = append('maintain', f'''
        push {{r0-r5, r12, lr}}
        mrs r5, cpsr
        mov r4, r0
        ldr r1, state_pointer
        str r4, [r1, #24]
        ldr r1, [r4, #0xf88]
        cmp r1, #0
        bne discard
        ldr r0, cursor_pointer
        ldr r1, [r0, #8]
        ldr r2, [r0, #12]
        orrs r1, r1, r2
        bne discard
        ldr r2, state_pointer
        ldr r1, [r2]
        cmp r1, #1
        bne maybe_rearm
        ldr r0, table_pointer
        ldr r1, [r0]
        ldr r0, observer_pointer
        cmp r1, r0
        bne discard
        ldr r1, [r2, #4]
        cmp r1, r4
        bne discard
        add r0, r4, #0x1000
        ldr r1, [r0, #0x18c]
        cmp r1, #1
        bne discard
        ldr r1, [r0, #0x190]
        ldr r3, [r2, #8]
        cmp r1, r3
        bne discard
        ldr r1, [r0, #0x194]
        ldr r3, [r2, #12]
        cmp r1, r3
        bne discard
        mov r0, r4
        bl 0x0228bbd0
        cmp r0, #0
        beq finish
        b discard
    maybe_rearm:
        add r0, r4, #0x1000
        ldr r1, [r0, #0x18c]
        cmp r1, #1
        bne finish
        ldr r1, [r0, #0x190]
        ldr r2, [r0, #0x194]
        mov r0, r4
        bl 0x{arm:08x}
        b finish
    discard:
        bl 0x{reset:08x}
    finish:
        msr cpsr_f, r5
        pop {{r0-r5, r12, pc}}
    state_pointer: .word 0x{state:08x}
    cursor_pointer: .word 0x0228f208
    table_pointer: .word 0x{CALLBACK_TABLE:08x}
    observer_pointer: .word 0x{observer:08x}
    ''')
    consume = append('consume', f'''
        push {{r3, r4, r5, lr}}
        bl 0x{maintain:08x}
        ldr r4, state_pointer
        ldr r0, [r4]
        cmp r0, #1
        bne empty
        ldr r0, [r4, #20]
        cmp r0, #1
        bne empty
        bl 0x{reset:08x}
        mov r0, #1
        pop {{r3, r4, r5, pc}}
    empty:
        mov r0, #0
        pop {{r3, r4, r5, pc}}
    state_pointer: .word 0x{state:08x}
    ''')
    content = append('content', f'''
        push {{r4, lr}}
        bl 0x{arm:08x}
        bl 0x02289460
        pop {{r4, pc}}
    ''')
    write_overlay(rom, 18, 0x0228895C, assemble(0x0228895C, f'bl 0x{content:08x}'))
    hooks = ((0x0228AEA0, 'push {r3, r4, r5, lr}'),
             (0x02287CF4, 'push {r3, r4, lr}'),
             (0x02289F28, 'push {r3-r11, lr}'),
             (0x02289F04, 'push {r4, lr}'),
             (0x02289EC0, 'push {r4, lr}'),
             (0x02289E84, 'push {r4, lr}'),
             (0x02287FEC, 'push {r4, r5, r6, lr}'),
             (0x02287670, 'mov r1, #1'),
             (0x02287A3C, 'mov r12, #1'))
    for location, displaced in hooks:
        clear_ready = ''
        if location in (0x02287CF4, 0x02289F28, 0x02289F04,
                        0x02289EC0, 0x02289E84, 0x02287FEC):
            clear_ready = f'''
                ldr r0, ready_pointer
                mov r1, #0
                str r1, [r0, #24]
            '''
        prefix = append(f'hook_{location:08x}', f'''
            push {{r0, r1, r2, r3, r12, lr}}
            bl 0x{reset:08x}
            {clear_ready}
            pop {{r0, r1, r2, r3, r12, lr}}
            {displaced}
            b 0x{location + 4:08x}
        ready_pointer: .word 0x{state:08x}
        ''')
        write_overlay(rom, 18, location, assemble(location, f'b 0x{prefix:08x}'))
    placeholder = struct.pack('<I', OBSERVER_PLACEHOLDER)
    if code.count(placeholder) != 1:
        raise ValueError('Ambiguous observer pointer')
    code = code.replace(placeholder, struct.pack('<I', observer), 1)
    code.extend(MAGIC + struct.pack('<7I', *(entries[name] for name in (
        'state', 'reset', 'observer', 'arm', 'maintain', 'consume', 'content'))))
    return bytes(code), entries


def short_back_info(extension):
    if extension.count(MAGIC) != 1:
        raise ValueError('Missing or ambiguous short-back metadata')
    start = extension.index(MAGIC) + 4
    values = struct.unpack_from('<7I', extension, start)
    return dict(zip(('state', 'reset', 'observer', 'arm', 'maintain', 'consume', 'content'), values))
