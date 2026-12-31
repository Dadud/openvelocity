# What our firmware must always do

Each rule has a number and names the tests that hold it. `tests/test_firmware_checks.py` fails when a
named test doesn't exist, or when a rule has neither a test nor a check on the wheel. **Wheel** marks what a
simulation can't show. New behaviour starts as a rule here, and a bug isn't fixed until a test fails without the fix.

## Safety

| Rule | What | Held by |
|---|---|---|
| SAFE-1 | The way back to the loader always works: command, buttons, failed starts | `test_ways_back_to_the_loader`, `test_update_command_restarts_into_the_loader`, `test_random_use`. **Wheel** |
| SAFE-2 | A damaged program asks for the loader by itself | `test_a_damaged_program_asks_for_the_loader`, `test_a_damaged_program_asks_for_the_loader_with_the_loaders_tick_still_on`, `test_the_self_check_comes_first` |
| SAFE-3 | Never write the loader, the option bytes, or a flash page that isn't ours | `test_built_programs_do_only_what_they_may`, `test_a_page_that_is_not_ours_is_never_touched`, `test_random_use` |
| SAFE-4 | Only registers on the list in `check.py` are written | `test_built_programs_do_only_what_they_may` |
| SAFE-5 | The stack always fits | `test_built_programs_do_only_what_they_may`, `test_random_use` |
| SAFE-6 | A stuck program restarts: the watchdog is fed only by a running main loop | `test_random_use`, `test_reports_every_5_ms_and_feeds_the_watchdog`, `test_a_hang_holds_a_force_for_under_300_ms_even_with_the_slowest_watchdog`, `test_the_fastest_watchdog_never_bites_a_healthy_program`. **Wheel** |
| SAFE-7 | The motor chip, radio, rim and display are never flashed by our update plans | `test_our_update_never_names_the_motor_or_radio`, `test_unsafe_plans_are_refused` |

## Force

| Rule | What | Held by |
|---|---|---|
| FORCE-1 | No computer, no force: effects end and strengths go to 0. Only the end stops stay | `test_force_ends_with_the_computer`, `test_random_use`. **Wheel** |
| FORCE-2 | Strengths rise 1% at a time, drop at once, and never pass the player's setting | `test_force_comes_back_gradually`, `test_settings_over_usb`, `test_random_use` |
| FORCE-3 | Nothing malformed from a game reaches the motor chip | `test_bad_reports_never_reach_the_motor`, `test_random_reports_are_always_safe`, `test_random_use` |
| FORCE-5 | A constant force that arrived damaged is put right within 100 ms, also when the game stays quiet | `test_a_force_damaged_on_the_way_does_not_stay` |
| FORCE-4 | The same effects and end stops as stock | `test_stock_motor_ends_up_with_the_same_effects`, `test_same_end_stop_as_stock`. **Wheel** |

## Controls

| Rule | What | Held by |
|---|---|---|
| KEYS-1 | The same buttons and steering as stock for the same input | `test_same_buttons_as_stock_for_random_input`, `test_same_steering_as_stock`, `test_same_report_as_stock_for_random_buttons` |
| KEYS-2 | Nothing stays pressed: not after release, new settings, or a device going quiet | `test_nothing_sticks_when_a_device_goes_quiet`, `test_new_settings_let_go_of_everything`, `test_random_use` |
| KEYS-3 | The power button works like stock unless the player asks for more. Holding it always switches off | `test_the_power_button_works_as_in_stock`, `test_the_power_button_taps_only_when_asked_to`. **Wheel** |
| KEYS-4 | A bind without a long press acts at once and lasts until release | `test_push_to_talk_acts_at_once_and_until_release` |
| KEYS-5 | While the wheel's screen has a control, the game doesn't | `test_the_game_sees_nothing_while_the_menu_is_open`, `test_binds_pause_while_the_screen_has_their_control` |
| KEYS-6 | A display that is missing or silent takes no control away from the game | `test_without_a_display_every_control_is_the_games` |
| KEYS-7 | Works with the stock control panel, wired or by radio. A switch is a tap for the game, and a bind follows its position | `test_every_button_of_the_stock_panel_reaches_the_game`, `test_a_flipped_switch_taps_once`, `test_a_bind_follows_the_stock_panels_switch`, `test_dials_of_the_stock_panel_read_as_in_stock`. **Wheel** |

## Settings

| Rule | What | Held by |
|---|---|---|
| SET-1 | The wheel and the app allow exactly the same settings | `test_wheel_and_package_agree_on_what_is_allowed`, `test_random_use` |
| SET-2 | A power cut loses one save at most | `test_a_power_cut_loses_one_save_at_most`. **Wheel** |
| SET-3 | Damaged saved settings are skipped, never used | `test_damaged_and_impossible_records_are_skipped` |
| SET-4 | The wheel says truthfully what it runs, and nothing can change that answer. The app asks before every save | `test_the_compiled_firmware_is_recognised`, `test_a_wheel_swapped_while_the_page_is_open_is_left_alone` |
