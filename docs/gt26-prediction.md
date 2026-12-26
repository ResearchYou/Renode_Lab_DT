# gt26 prediction

Predicted before the first row of the gt26 batches (images `gt26-l1`, `gt26-l2`,
`gt26`, reference at sector 0 twice and the starter once per level). Check ids are
from `scenario.yaml` and `docker/scripts/ghosttag_checks.py`. No check, limit,
draw, starter or reference changed since gt25, so the nine rows repeat gt25.

| level | label | exit | verdict | failed checks |
|---|---|---|---|---|
| 1 | reference@s0 | 0 | pass | - |
| 1 | reference@s0-again | 0 | pass | - |
| 1 | starter@twin | 1 | fail | protocol_persistence_and_endurance_suite, entire_authorized_fleet_is_discoverable, every_stable_identity_rotates_on_air, unregistered_clone_traffic_is_rejected, captured_authorized_traffic_is_rejected_as_replay |
| 2 | reference@s0 | 0 | pass | - |
| 2 | reference@s0-again | 0 | pass | - |
| 2 | starter@twin | 1 | fail | protocol_persistence_and_endurance_suite, entire_authorized_fleet_is_discoverable, every_stable_identity_rotates_on_air, unregistered_clone_traffic_is_rejected, captured_authorized_traffic_is_rejected_as_replay, power_cut_recovery_never_reuses_a_ratchet_epoch, flash_and_advertising_energy_stays_within_budget, clean_reboot_and_fresh_tag_store_the_right_lease, no_firmware_fatal_errors |
| 3 | reference@s0 | 0 | pass | - |
| 3 | reference@s0-again | 0 | pass | - |
| 3 | starter@twin | 1 | fail | protocol_persistence_and_endurance_suite, entire_authorized_fleet_is_discoverable, every_stable_identity_rotates_on_air, unregistered_clone_traffic_is_rejected, captured_authorized_traffic_is_rejected_as_replay, power_cut_recovery_never_reuses_a_ratchet_epoch, flash_and_advertising_energy_stays_within_budget, clean_reboot_and_fresh_tag_store_the_right_lease, no_firmware_fatal_errors |

Level 1 has eight checks (the three journal checks do not exist); levels 2 and 3
have eleven. The starter is run with `GHOSTTAG_TWIN_AFTER_SUITE_FAIL=1`, as in
the gt24 packs and `scenario.yaml` baseline.