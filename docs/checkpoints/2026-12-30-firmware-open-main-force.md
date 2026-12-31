# 2026-12-30: firmware, force feedback in our main program

- **Branch:** `main`
- **Author:** claude-agent

Offline work only. Nothing was sent to a wheel, and no motor was involved.

## Findings

- EV-166: how the stock motor program handles each force report, and four of its bugs.
- EV-167: the end-stop calculation and what each settings byte means.
- EV-168: through our program, the stock motor program ends up with the same effects.

## Changed

- `openfw/main/force.c`: takes a game's force reports over USB, checks them and passes them on.
- End stops as in stock, and settings with real strengths, at stock's lowest choice.
- Our own USB description for force feedback, written from the public specification.
- CI jobs stop after 10 minutes. One had hung while installing the compiler.

## Verified

- 23 new tests with a simulated game and motor chip. Twenty-two bugs planted on purpose were all caught.
- The motor chip's message handler and stock's end-stop code ran as shipped, in simulation.

## Open

- **No real computer has read the USB description.** Windows is strict about these.
- The forces themselves aren't simulated, only which effects are loaded and playing.
- Force messages have no checksum, in stock or here. A damaged one could load a wrong value.
- Strengths are fixed until there are menus. Next: display menus and the SELECT latch.
