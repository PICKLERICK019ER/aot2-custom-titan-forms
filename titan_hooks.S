.intel_syntax noprefix
.section .text
.global signal_hook, duration_hook, titan_fields, titan_group, duration_factor
.global walk_hook, run_hook, fast_run_hook, speed_factor

# Both hooks use only registers dead at the relevant insertion point.
# A null game structure or a nonlocal/online player keeps the original path.
.macro require_solo_local actor, fallback
    mov rax, qword ptr [rip + battle_state]
    test rax, rax
    jz \fallback
    movzx r8d, byte ptr [rax + 0xdd]
    cmp r8d, 8
    jae \fallback
    mov rax, qword ptr [rip + actor_manager]
    test rax, rax
    jz \fallback
    cmp \actor, qword ptr [rax + r8*8 + 0x970]
    jne \fallback
    mov rax, qword ptr [rip + network_state]
    test rax, rax
    jz \fallback
    cmp dword ptr [rax + 0xa8], 0
    jne \fallback
.endm

signal_hook:
    test dword ptr [rcx + 0x2a4], 0x04000000
    jz signal_skip
    test byte ptr [r11 + 0x380], 2
    jz signal_stock
    movzx eax, word ptr [r11 + 0x14]
    sub eax, 39
    cmp eax, 1
    ja signal_stock

    require_solo_local r11, signal_stock

    cmp dword ptr [r11 + 0x1b4], 0
    jne signal_stock
    mov rax, qword ptr [r11 + 0x1c8]
    test rax, rax
    jz signal_stock
    mov rax, qword ptr [rax + 0x10]
    test rax, rax
    jz signal_stock
    mov r8d, dword ptr [rip + titan_fields]
    cmp dword ptr [rax + 0x74], r8d
    jne signal_stock
    movzx r8d, word ptr [rip + titan_fields + 4]
    cmp word ptr [rax + 0x78], r8w
    jne signal_stock

    mov r9, qword ptr [r11 + 0x250]
    test r9, r9
    jz signal_stock
    cmp word ptr [r9], 0
    jne signal_stock
    cmp word ptr [r9 + 0x20], 0xffff
    jne signal_stock
    test byte ptr [r11 + 0xdc], 0x20
    jnz signal_skip

    # Confirm this mission loaded the selected form's scripted entry motion.
    mov rax, qword ptr [rip + action_tables]
    test rax, rax
    jz signal_stock
    mov rax, qword ptr [rax + 0x90]
    test rax, rax
    jz signal_stock
    movzx r8d, word ptr [rip + titan_fields + 2]
    imul r8d, r8d, 0x60
    lea rax, [rax + r8 + 0x10]
    mov r8d, dword ptr [r11 + 0xc]
    cmp r8d, 5
    ja signal_stock
    movzx r8d, word ptr [rax + r8*2 + 0x40]
    cmp r8w, word ptr [rip + titan_group]
    je signal_group_ok
    cmp r8d, 50
    jne signal_stock
signal_group_ok:
    imul r8d, r8d, 0x48
    mov rax, qword ptr [rip + animation_tables]
    test rax, rax
    jz signal_stock
    cmp qword ptr [rax + r8 + 8], 0
    je signal_stock
    mov rax, qword ptr [rax + r8 + 0x10]
    test rax, rax
    jz signal_stock
    mov r8, qword ptr [rax + 8]
    test r8, r8
    jz signal_stock
    mov rax, qword ptr [rax + 0x10]
    sub rax, r8
    cmp rax, 91 * 0x70
    jl signal_stock

    mov word ptr [r9 + 0x20], 90
    or byte ptr [r11 + 0xdc], 0x20
    and dword ptr [rcx + 0x2a4], 0xfbffffff
signal_skip:
    jmp signal_done
signal_stock:
    jmp signal_normal

duration_hook:
    # XMM1 already includes the game's existing duration skill multiplier.
    # Scaling here feeds both countdowns and the HUD's initial duration.
    require_solo_local rsi, duration_stock
    mulss xmm1, dword ptr [rip + duration_factor]
duration_stock:
    movss dword ptr [rdx + 4], xmm1
    mov rax, qword ptr [rsi + 0x250]
    jmp duration_continue

# These movement callbacks put the stock movement speed in XMM6. Scale it
# before their direct and collision-aware movement paths diverge.
.macro scale_shifter_movement fallback
    mov r10, qword ptr [rdi + 8]
    test r10, r10
    jz \fallback
    movzx r9d, word ptr [r10 + 0x8]
    sub r9d, 58
    cmp r9d, 5
    ja \fallback
    mov r11, qword ptr [r10 + 0x250]
    test r11, r11
    jz \fallback
    cmp word ptr [r11], 1
    jne \fallback
    mov r11, qword ptr [rip + battle_state]
    test r11, r11
    jz \fallback
    movzx r9d, byte ptr [r11 + 0xdd]
    cmp r9d, 8
    jae \fallback
    mov r11, qword ptr [rip + actor_manager]
    test r11, r11
    jz \fallback
    cmp r10, qword ptr [r11 + r9*8 + 0x970]
    jne \fallback
    mov r11, qword ptr [rip + network_state]
    test r11, r11
    jz \fallback
    cmp dword ptr [r11 + 0xa8], 0
    jne \fallback
    mulss xmm6, dword ptr [rip + speed_factor]
.endm

walk_hook:
    scale_shifter_movement walk_stock
walk_stock:
    mulss xmm6, dword ptr [rbx + 0x2c0]
    jmp walk_continue

run_hook:
    scale_shifter_movement run_stock
run_stock:
    mov rax, qword ptr [rdx + 0x338]
    jmp run_continue

fast_run_hook:
    scale_shifter_movement fast_run_stock
fast_run_stock:
    mov rax, qword ptr [rcx + 0x338]
    jmp fast_run_continue

.balign 4
titan_fields:
    .word 260, 60, 2
titan_group:
    .word 22
duration_factor:
    .float 1.0
speed_factor:
    .float 1.0
