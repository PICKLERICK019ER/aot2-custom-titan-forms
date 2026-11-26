SECTIONS {
    . = 0x24b6000;
    .text : { *(.text) }
}
battle_state = 0x1ef5870;
actor_manager = 0x1ef5790;
network_state = 0x1e74a78;
action_tables = 0x1ef57d8;
animation_tables = 0x2124f90;
signal_done = 0x9c80b8;
signal_normal = 0x9c7f92;
duration_continue = 0x993311;
walk_continue = 0xa13a90;
run_continue = 0xa137ea;
fast_run_continue = 0xa1363a;
