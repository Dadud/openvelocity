# Every function of the stock programs

One list per program, PC/Xbox 1.92 (pedals 1.04). In our own words: no vendor code is in here. Evidence: EV-266.

| Program | List | Functions | Read | Library | Guess | Not read | Leftover or copy | Code read, by size |
|---|---|---|---|---|---|---|---|---|
| Main | [main.tsv](main.tsv) | 918 | 365 | 311 | 30 | 9 | 203 | 65% |
| Motor | [motor.tsv](motor.tsv) | 376 | 180 | 157 | 19 | 5 | 15 | 57% |
| Panel | [panel.tsv](panel.tsv) | 301 | 84 | 214 | 1 | 2 | 0 | 31% |
| Radio | [radio.tsv](radio.tsv) | 1133 | 74 | 98 | 49 | 871 | 41 | 5% |
| Rim | [rim.tsv](rim.tsv) | 358 | 132 | 137 | 85 | 4 | 0 | 17% |
| F1 style rim | [rim-f1.tsv](rim-f1.tsv) | 346 | 122 | 130 | 88 | 6 | 0 | 23% |
| Pedals 1.04 | [pedals.tsv](pedals.tsv) | 435 | 95 | 338 | 0 | 2 | 0 | 25% |
| Pedals loader | [pedals-loader.tsv](pedals-loader.tsv) | 241 | 69 | 172 | 0 | 0 | 0 | 32% |
| Pedals image inside the base file | [pedals-embedded.tsv](pedals-embedded.tsv) | 216 | 44 | 170 | 0 | 2 | 0 | 20% |
| Shifter | [shifter.tsv](shifter.tsv) | 353 | 107 | 240 | 4 | 2 | 0 | 34% |

## What the words mean

| Confidence | Means |
|---|---|
| read | Someone read the decompiled code and wrote down what it does. **Not** tested, and not seen on a wheel |
| library | Standard code from the chip maker or compiler, recognised by what it does. Names are the maker's public names where we know them |
| guess | The role follows from what it touches or who calls it |
| not read | Found, not looked at. Mostly the radio maker's closed library |
| leftover | Behind the end of the running program, from another build. Never reached |
| copy | The stored copy of code that runs from RAM; listed again at its running address |

**"Read" is not "understood in full".** For long functions it means the outline: what goes in, what comes out, who gets it. The sizes and
call lists come from Ghidra. Its decompiler can leave out writes to the processor's own registers, so a restart looks like an endless
loop there; the instructions show it. It can miss a function that is only reached through a table, or split one in two.

## Columns

Address, size in bytes, our name, role, confidence; then from the tool: number of arguments, whether it returns something (both
the decompiler's guess), callers, callees, and the chip registers it names, in blocks of 1 KB.

In simulation, only the main and panel functions that our tests call and the motor functions in `motor_bench` have been run.

`pc-1.92-vs-ps5-0.14.tsv` pairs the functions of two versions; see [versions compared](../variants.md).

## Making a list again

See [native analysis](../../../tools/native-analysis/README.md#function-lists). With `--names`, an earlier list keeps its words.
