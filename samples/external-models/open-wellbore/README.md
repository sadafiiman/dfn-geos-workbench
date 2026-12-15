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

## Run the MFront demo (2 steps: compile once, then run)

A hand-written `<MFront>` deck has to name its library by an *absolute* path
inside the image, and the only behaviour the image ships that way is the OGS
**Hoek-Brown** — a plastic model that this deck cannot feed: the deck starts
from a stress-free state and the return mapping fails as soon as the load
ramps. (Use `samples/external-models/kirsch/mfront/` for Hoek-Brown: that deck
starts from a confined in-situ stress, which is what the model needs.)

So the MFront demo goes through the panel, which is the intended workflow and
also shows the Materials page:

1. **Materials** page → paste the contents of
   `IsotropicLinearElasticity.mfront` into the source box → **Compile**
   (optional: **Verify** runs MTest on it).
2. **Quick process** → upload **`builtin/OpenWellbore.xml`** →
   *Constitutive model*: **MFront** → pick the freshly compiled
   `IsotropicLinearElasticity` library, behaviour name
   `IsotropicLinearElasticity`, properties
   `YoungModulus:1.0e10;PoissonRatio:0.2` → **Process**.
3. The panel rewrites `<ElasticIsotropic>` into

   ```xml
   <MFront name="shale" library="./libIsotropicLinearElasticity.so"
           behaviour="IsotropicLinearElasticity"
           materialProperties="YoungModulus:1.0e10;PoissonRatio:0.2"/>
   ```

   copies the compiled library into the case, and runs it. The log shows
   `MFront model 'shale': behaviour 'IsotropicLinearElasticity' loaded …`.

`IsotropicLinearElasticity.mfront` is 12 lines and uses the MFront
`StandardElasticity` brick, so it is also a template for your own behaviours.

## Verified

Run through the panel on `dfn-geos-mat:1.0` (2026-12-15), 3 time steps each,
all `done`, rc=0, `plot.pvd` registered:

| Case | Constitutive line in the log |
|---|---|
| `builtin/` | `Constitutive: adding ElasticIsotropic shale` |
| `marmot/` | `Constitutive: adding Marmot shale` |
| `builtin/` + MFront + the compiled behaviour | `Constitutive: adding MFront shale` — behaviour loaded, `OpenWellbore__mfront.xml` written |

## Attribution

`builtin/OpenWellbore.xml` is GEOS' deck with one change for the demo: the
`<Silo>` output became `<VTK>` (and the `outputs` event was repointed), so the
result opens in ParaView and the panel registers it as an artifact.
`marmot/OpenWellbore.xml` is the same file with `<ElasticIsotropic>` replaced by
the equivalent `<Marmot>` element. Nothing else was touched — mesh, boundary
conditions, solver and time stepping are GEOS' own.
