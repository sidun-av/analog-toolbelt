# Stack file for your process

The 3D view needs to know which GDS layers exist, how high they sit, and what each via joins. Write it once per
process. Heights are in the process manual; for the picture, rough numbers do.

1. Start from a real layout. The stream layer map gives the names.

   ```sh
   atb layers cell.gds --layermap stream.layermap -o my-process.json
   ```

2. Edit each layer you care about and delete the rest.

   ```json
   {
    "name": "my-process",
    "layers": [
     {"name": "OD",  "gds": [[6, 0]],  "kind": "diffusion", "z": 0.0, "h": 0.1, "cut_by": ["PO"]},
     {"name": "PO",  "gds": [[17, 0]], "kind": "poly",      "z": 0.1, "h": 0.1},
     {"name": "CO",  "gds": [[30, 0]], "kind": "via",       "z": 0.1, "h": 0.4, "connects": ["OD", "PO", "M1"]},
     {"name": "M1",  "gds": [[31, 0]], "kind": "metal",     "z": 0.5, "h": 0.2, "labels": [[131, 0]]},
     {"name": "VI1", "gds": [[51, 0]], "kind": "via",       "z": 0.7, "h": 0.2, "connects": ["M1", "M2"]},
     {"name": "M2",  "gds": [[32, 0]], "kind": "metal",     "z": 0.9, "h": 0.2, "labels": [[132, 0]]}
    ]
   }
   ```

3. `atb view cell.gds --stack my-process.json --open`

| Field | Meaning |
|---|---|
| `gds` | one or more `[layer, datatype]` pairs drawn as this layer |
| `kind` | `metal`, `via`, `poly`, `diffusion` carry nets; `well` and `other` are only drawn |
| `z`, `h` | bottom and thickness, um |
| `connects` | for a via: every layer it may land on or reach |
| `cut_by` | for diffusion: the gate layer, so source and drain stay apart |
| `labels` | where the net names are; the drawing layer itself is always searched |
| `color`, `visible` | optional |

For a DSPF, name the layers as the extractor does when you can: the parasitics then land on the right metal
even where wires cross.

The numbers above are invented. A real stack file usually falls under your foundry agreement: keep it on the
server and do not send it here.
