# Sample input decks: external material models (MFront / Marmot)

Two self-contained GEOS decks you can upload to the panel as they are — one
solves with **Marmot**, one with an **MFront** behaviour. No mesh, no extra
files: each drives a single material point (`TriaxialDriver`), so it finishes in
seconds and writes a plain-text stress/strain table.

For a **full simulation** (mesh, boundary conditions, VTK for ParaView), use the
`kirsch/` folder: the GEOS Kirsch benchmark in three versions that differ only
in the constitutive model — built-in elasticity, Marmot, MFront — see
`kirsch/README.md`.

For **poromechanics** (the porous-solid path — `PorousMarmot` /
`PorousMFront`), use `poro-wellbore/`: GEOS' `PoroElasticWellbore_smoke` deck,
16 cells, no extra files, done in seconds — see `poro-wellbore/README.md`.
That is the quickest way to show the whole feature (upload → select the
constitutive model → rewritten deck → converged run) without the heavy
`poromechanicsFractures` decks.

For the **same solid-mechanics deck with all three backends** — and an MFront
behaviour you compile yourself on the Materials page — use `open-wellbore/`:
GEOS' `OpenWellbore.xml` as built-in / Marmot decks plus a 12-line
`IsotropicLinearElasticity.mfront`. See `open-wellbore/README.md`.

| File | Constitutive model | Writes |
|---|---|---|
| `marmot_linear_elastic.xml` | `<Marmot model="LinearElastic">` (E = 1e10 Pa, ν = 0.2) | `t6_marmot.txt` |
| `hoek_brown_triaxial.xml` | `<MFront behaviour="HoekBrownC2">` (OGS benchmark set, MPa) | `t2_hoekbrown.txt` |

Both are copies of the Stage-2 acceptance decks (`geos-tests/stage2/decks/`),
checked by `tests/test_samples_external_models.py` so they cannot drift. The
MFront copy differs in one line only: `library` is the absolute path
`/opt/materials/hoek_brown/libHoekBrownC2.so`, which exists inside
`dfn-geos-mat:1.0`. That is what makes it upload-and-run: the panel would
otherwise have to carry a relative `./libHoekBrownC2.so` next to the deck.

Check that your image really has it (the build scripts compile it and assert it
in their smoke test; an older image may not):

```powershell
docker run --rm dfn-geos-mat:1.0 ls -l /opt/materials/hoek_brown/libHoekBrownC2.so
```

## Run one from the panel

1. **Quick process** → *Name*: `marmot-demo` (or `mfront-demo`).
2. *Files*: pick the `.xml` above.
3. *What to do*: **Run GEOS only (one XML deck, + mesh if it needs one)**.
4. **Process**, then on the case page watch the `run_geos` job and open its
   **log**.

The panel picks the solver image itself: `dfn-geos-mat:1.0` is preferred when it
exists (it is the only image with `<MFront>`/`<Marmot>`). A build without the
external-material interface fails at the `<Constitutive>` block.

## What the log must show

```
Constitutive: adding Marmot rock        ← marmot_linear_elastic.xml
Launching Triaxial Driver
```

```
Constitutive: adding MFront rock        ← hoek_brown_triaxial.xml
Launching Triaxial Driver
```

`Constitutive: adding ElasticIsotropic rock` would mean the deck fell back to a
built-in model; no `Constitutive:` line at all means the deck has no solid
model (the dfnWorks flow pipeline is that case — it solves pressure, not
stress).

The table lands next to the deck inside the case directory, and is included in
the case's **⬇ Results (.zip)**.

## Sanity numbers

- Marmot `LinearElastic` at axial strain 1e-3, E = 1e10 Pa, ν = 0.2 →
  σ_axial = 1.11111111e7 Pa. Byte-identical to the built-in model's deck
  (`t1_elastic_iso.xml`), which is what T6 asserts.
- Hoek–Brown hydrostatic path to 5e-3 (MPa set) → σ = 0.139535 MPa, the MTest
  reference T2 checks.

## Boundaries

Marmot support covers the small-strain (hypoelastic) family; the
automatic-differentiation models are excluded (Eigen constraint) — see
`docs/STAGE1_VERIFICATION.md` §7.6. MFront is used through the generic
interface only. The Hoek–Brown set is in **MPa** on purpose: its absolute
solver tolerances are not scale invariant, so the same numbers in Pa fail to
converge.
