# NCE Codec Compatibility

| Codec ID | Label | Decode path |
|---:|---|---|
| 0 | RAW | Copy bytes |
| 1 | LZSS | Python reference / native C accelerator |
| 2 | NHL1 (LZHF) | Python reference / native C |
| 3 | NWD1 | Dictionary expansion + NHL1 |
| 4 | NBM1 | BWT/MTF + NHL1 |
| 5 | NCB1 | NWD1 transform + NBM1 + NHL1 |

The codec IDs are part of archive compatibility and must not be reassigned. Native implementations are accelerators, not new format IDs. A change to the bitstream or transform syntax requires a new explicit format/codec version and compatibility fixtures.
