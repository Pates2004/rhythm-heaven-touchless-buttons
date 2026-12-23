"""Title X opens native handedness confirmation; A accepts and B cancels.

No direct setting/save writes, input aliases, start shortcut or caption changes.
The original callback owns animation, sounds and eventual native persistence.
"""
from __future__ import annotations

OVERLAY = 45
HOOK = 0x02287EDC
CALLBACK = 0x0228859C
RETURN = HOOK + 4


def apply_title_handedness(rom: bytearray, keys_address: int = 0x02053610) -> dict:
    """Append the title-local adapter before final shared ARM9 installation."""
    from build_touchless_buttons import (
        assemble, overlay_info, relocate_overlay_with_code, write_overlay,
    )
    if (not isinstance(keys_address, int) or keys_address & 3
            or not 0x02000000 <= keys_address < 0x02400000):
        raise ValueError('Title handedness requires an aligned ARM9 key-sample address')
    _, base, size, bss, start, _ = overlay_info(rom, OVERLAY)
    signatures = (
        (HOOK, 'add r0, r4, #0x3c8; add r0, r0, #0x800; bl 0x0200dd84'),
        (CALLBACK, 'push {r4, lr}; mov r4, r0; ldr r2, [r4, #0xc04]; '
                   'cmp r1, r2; bne 0x022885bc; mov r1, #1; bl 0x02288374; pop {r4, pc}; '
                   'ldr r2, [r4, #0xc08]; cmp r1, r2; bne 0x022885d4; '
                   'mov r1, #0; bl 0x02288374; pop {r4, pc}'),
        (0x02288374, 'push {r4, lr}; mov r4, r0; ldr r0, [r4, #0xbc0]; '
                     'cmp r1, r0; popeq {r4, pc}; str r1, [r4, #0xbc4]'),
        (0x022883F8, 'push {r4, lr}; mov r4, r0; ldr r1, [r4, #0xbc4]; '
                     'ldr r0, [r4, #0xbc0]; cmp r1, r0; popeq {r4, pc}; '
                     'str r1, [r4, #0xbc0]'),
        (0x022885D4, 'ldr r0, [r4, #0xc18]; cmp r1, r0; bne 0x02288618'),
        (0x02288618, 'ldr r0, [r4, #0xc1c]; cmp r1, r0; popne {r4, pc}'),
    )
    for site, source in signatures:
        expected = assemble(site, source)
        offset = start + site-base
        if bytes(rom[offset:offset+len(expected)]) != expected:
            raise ValueError(f'Unexpected title handedness source signature at 0x{site:08x}')
    address = base+size+bss
    helper = assemble(address, f'''
        push {{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}}
        mrs r12, cpsr
        push {{r12, lr}}
        ldr r0, keys
        ldrh r1, [r0]
        ldrh r2, [r0, #2]
        tst r2, r1
        beq done
        ldr r0, [r4, #0xc10]
        cmp r0, #0
        bne done
        ldr r0, [r4, #0xc14]
        cmp r0, #0
        bne done
        ldr r0, [r4, #0xc3c]
        cmp r0, #0
        bne done
        ldr r0, mode
        ldr r0, [r0]
        tst r0, #0x8000
        bne target
        ldr r0, [r4, #0xb9c]
        cmp r0, #0
        beq done
        ldrh r0, [r0, #4]
        cmp r0, #0
        bne done
    target:
        ldr r0, [r4, #0xbb4]
        cmp r0, #2
        beq confirmation
        cmp r0, #1
        bne done
        cmp r1, #0x400
        bne done
        ldr r0, [r4, #0xbc0]
        cmp r0, #1
        bhi done
        cmp r0, #0
        ldreq r1, [r4, #0xc04]
        ldrne r1, [r4, #0xc08]
        mov r2, #1
        b availability
    confirmation:
        cmp r1, #1
        ldreq r1, [r4, #0xc18]
        beq confirm_target
        cmp r1, #2
        bne done
        ldr r1, [r4, #0xc1c]
    confirm_target:
        mov r2, #0
    availability:
        cmp r1, #0
        beq done
        ldr r0, [r1, #8]
        cmp r0, #0
        beq done
        cmp r2, #0
        beq dispatch
        ldr r0, [r1, #0x90]
        cmp r0, #0
        bne done
        ldr r0, [r1, #0x98]
        cmp r0, #0
        bne done
    dispatch:
        mov r0, r4
        bl 0x{CALLBACK:08x}
    done:
        pop {{r12, lr}}
        msr cpsr_f, r12
        pop {{r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}}
        add r0, r4, #0x3c8
        b 0x{RETURN:08x}
    keys:
        .word 0x{keys_address:08x}
    mode:
        .word 0x0203812c
    ''')
    if relocate_overlay_with_code(rom, OVERLAY, helper) != address:
        raise ValueError('Unexpected title handedness helper placement')
    write_overlay(rom, OVERLAY, HOOK, assemble(HOOK, f'b 0x{address:08x}'))
    return {'entry': address, 'size': len(helper), 'hook': HOOK, 'callback': CALLBACK}
