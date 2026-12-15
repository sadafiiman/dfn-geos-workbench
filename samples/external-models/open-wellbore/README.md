# OpenWellbore — the same deck with three constitutive backends

A copy of GEOS' **`solidMechanics/OpenWellbore.xml`** (LGPL-2.1, `GEOS-DEV/GEOS`):
a thick-cylinder wellbore benchmark, `InternalWellbore` mesh, 120 cells, 3 load
steps, **no external files**. Small enough to run anywhere, real enough to
produce a VTK result worth looking at.

| Folder / file | `<Constitutive>` | How you run it |
|---|---|---|
| `builtin/OpenWellbore.xml` | `<ElasticIsotropic name="shale" …/>` (K = 5.5556e9, G = 4.16667e9 → E = 1.0e10 Pa, ν = 0.2) | upload as-is (control) |
| `marmot/OpenWellbore.xml` | `<Marmot name="shale" model="LinearElastic" materialProperties="1e10;0.2"/>` | upload as-is, **or** upload `builtin/` and pick *Marmot* — the panel rewrites it to exactly this |
| `IsotropicLinearElasticity.mfront` | — | compile it on the **Materials** page, then upload `builtin/` and pick *MFront* |

Both XML files differ **only** in that one element (see the test in
`tests/test_samples_external_models.py`). The `builtin/` deck is the control:
run all three and you get the same solution, because E and ν are the same in
every case (1.0e10 Pa = 1.0e4 MPa, ν = 0.2).

## Run the Marmot demo (2 files, upload-and-run)

1. **Quick process** → *Files*: `marmot/OpenWellbore.xml`
   (or `builtin/OpenWellbore.xml` with *Constitutive model*: **Marmot** — the
   panel writes the `OpenWellbore__marmot.xml` variant).
2. *What to do*: **Run GEOS only** → **Process**.
3. The log shows `Constitutive: adding Marmot shale`, the run reaches 3 time
   steps, and *Artifacts* holds `plot.pvd` + the `.vtu` files (open the `.pvd`
   in ParaView, colour by `totalDisplacement` / `shale_stress`).

## Run the MFront demo (upload the built-in deck, pick MFront)

1. **Quick process** → *Files*: **`builtin/OpenWellbore.xml`** →
   *Constitutive model*: **MFront** → **Process**. That is all:
   the panel compiles `IsotropicLinearElasticity` on first use (a few seconds,
   then cached) and rewrites `<ElasticIsotropic>` into

   ```xml
   <MFront name="shale" library="./libIsotropicLinearElasticity.so"
           behaviour="IsotropicLinearElasticity"
           materialProperties="YoungModulus:1.0000022e+10;PoissonRatio:0.19999994"/>
   ```

   copies the library into the case, and runs it. The log shows
   `MFront model 'shale': behaviour 'IsotropicLinearElasticity' loaded …`.

`IsotropicLinearElasticity.mfront` is the source the panel compiles (12 lines on
the MFront `StandardElasticity` brick) — it is here for reference, and as a
template for your own behaviours: paste it on the Materials page, change it,
compile, then pick the result in the form.

### Picking a different behaviour

The MFront fields are optional overrides. The *Behaviour* dropdown offers the
panel's built-in behaviour plus anything compiled on the Materials page, and the
OGS Hoek–Brown that ships inside the solver image. Note that Hoek–Brown is a
**plastic** model: it needs a confined, self-equilibrated initial state, which
this zero-stress deck lacks — use `kirsch/mfront/` for it, not this deck.

## Verified

Run through the panel on `dfn-geos-mat:1.0` (2026-12-15), 3 time steps each,
all `done`, rc=0, `plot.pvd` registered:

| Case | Constitutive line in the log |
|---|---|
| `builtin/` | `Constitutive: adding ElasticIsotropic shale` |
| `marmot/` | `Constitutive: adding Marmot shale` |
| `builtin/` + **MFront**, no other input | `Constitutive: adding MFront shale` — the built-in behaviour was compiled on first use (17 s) and reused on the next run (4 s), `OpenWellbore__mfront.xml` written |

## Attribution

`builtin/OpenWellbore.xml` is GEOS' deck with one change for the demo: the
`<Silo>` output became `<VTK>` (and the `outputs` event was repointed), so the
result opens in ParaView and the panel registers it as an artifact.
`marmot/OpenWellbore.xml` is the same file with `<ElasticIsotropic>` replaced by
the equivalent `<Marmot>` element. Nothing else was touched — mesh, boundary
conditions, solver and time stepping are GEOS' own.
