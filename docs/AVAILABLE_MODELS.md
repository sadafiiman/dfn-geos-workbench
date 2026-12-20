# Available constitutive models — Marmot · MFront

A one-file reference of the **Marmot** and **MFront** models this machine can
actually drive, one entry per model, with the property list each one expects and
whether it will really run.

This is *not* the compatibility matrix (that is
[`docs/models/README.md`](models/README.md) — model × 635 corpus decks).  This
file answers a narrower and blunter question: **what is available here, and
what is not.**

*Derived on this machine (2026-12-20) from three sources, each verified:*

| Source | Command |
|---|---|
| What the panel offers | `curl -s localhost:8765/api/registry` (same data every dropdown uses) |
| What the solver really registers | `docker run --rm --entrypoint sh dfn-geos-mat:1.0 -c 'grep -alr "<Name>" /opt/geos'` |
| What the toolchain installs ship | `~/.local/bin/mfront`, `~/.local/lib/*.so`, `~/.local/include/Marmot` |

## Summary

| Family | Offered by the panel | **Runnable now** | Where the model list comes from |
|---|---:|---:|---|
| Built-in GEOS | 14 | 14 | the installed GEOS `schema.xsd` |
| **Marmot** | 9 | **4** | `workbench/registries.py` curated list + the `<Marmot>` factory in `dfn-geos-mat:1.0` |
| **MFront** | 25 | **2** (+19 demo libraries) | `panel/mfront_catalog.py` + libraries found in the TFEL install |

Toolchain present: TFEL/MFront **5.1.0** (`~/.local/bin`), Marmot **27.05**
(`~/.local/lib/libMarmot.so.27.05`, headers in `~/.local/include/Marmot`),
docker images `dfn-materials:1.0` and `dfn-geos-mat:1.0`.  MGIS Python bindings
are **not** importable by the probed interpreter, so the Materials page's
"introspect" step is currently unavailable (it is what fills a model's property
list automatically).

---

## 1. Marmot

The GEOS `<Marmot>` adapter registers a fixed set
(`MarmotSolidModel.cpp:ensureMarmotMaterialsRegistered`, applied by
`geos-extension/geos-mfront.patch`).  A deck names one with `model="..."` and
passes the properties as a `;`-separated array in the material's order.

### 1.1 Registered in the solver — these run

| `model="…"` | Panel id | Properties, in order | Panel maps the deck's E;ν? | Document |
|---|---|---|---|---|
| `LinearElastic` | `LinearElastic` | `young` [Pa]; `poisson` [-] | **yes** — a deck's elastic moduli map straight onto it | [doc](models/Marmot__LinearElastic.md) |
| `VonMises` | `VONMISES` | `young` [Pa]; `poisson` [-]; `yieldStress` [Pa]; `HLin` [Pa]; `deltaYieldStress` [Pa]; `delta` [-]; `density` [kg/m³] | yes for E;ν;ρ, defaults (`yieldStress` = E·1e-3) for the rest | [doc](models/Marmot__VONMISES.md) |
| `RankineSofteningPlasticity` | `RANKINESOFTENINGPLASTICITY` | `young` [Pa]; `poisson` [-]; `tensileStrength` [Pa]; `beta` [-]; `HLin` [Pa]; `delta` [-]; `density` [kg/m³] | yes for E;ν;ρ, defaults (`tensileStrength` = E·1e-3) for the rest | [doc](models/Marmot__RANKINESOFTENINGPLASTICITY.md) |
| `LinearViscoElasticWiechert` | `LINEARVISCOELASTICWIECHERT` | 8+ values, `E;nu;…;density` (last is density) — **the panel has no property list for it**, so the array must be written out | no | [doc](models/Marmot__LINEARVISCOELASTICWIECHERT.md) |

The J2 model is the von-Mises-type model ("V2") this project targets; the
automatic-differentiation family (`ADLinearElastic`, `ADVonMises`) is
deliberately **not** registered (it needs a different Eigen —
`docs/VERIFICATION.md` §7.6).

### 1.2 Offered by the panel but **not registered** in the solver

These five appear in the panel's model list, but the name exists **nowhere** in
`dfn-geos-mat:1.0` → a deck that asks for one fails with
*"Material … not registered"*.  Listed here so nobody loses time on them;
`panel/registries.py` currently (mis)describes them as registered.

| Panel id | Hint the panel gives |
|---|---|
| `B4` | B4 creep (young; poisson; q1..q4; n; m) |
| `MICROPLANEM7` | microplane M7 (7 properties) |
| `RANKINEDAMAGEPLASTICITY` | Rankine damage-plasticity |
| `LINEARVISCOELASTICPOWERLAW` | power-law viscoelastic |
| `LINEARVISCOELASTICORTHOTROPICPOWERLAW` | orthotropic power-law viscoelastic |

> Verified with
> `docker run --rm --entrypoint sh dfn-geos-mat:1.0 -c 'for n in B4 MICROPLANEM7 RANKINEDAMAGEPLASTICITY LinearViscoElasticPowerLaw LinearViscoElasticOrthotropicPowerLaw; do grep -alr "$n" /opt/geos || echo absent $n; done'`
> — all absent (`/opt/geos/lib/libconstitutive.so` carries only the four names
> of §1.1).

---

## 2. MFront

An MFront deck needs a **behaviour name + a compiled generic-interface library**.
Two are ready to use; the rest of the 25 rows the panel lists are demo libraries
from the TFEL install, plus five rows that are not behaviours at all.

### 2.1 Ready to use

| Behaviour | Properties / entry names | Provided by | Document |
|---|---|---|---|
| `IsotropicLinearElasticity` | `YoungModulus` [Pa]; `PoissonRatio` [-] | `panel/mfront_catalog.py` "built-in catalog" — compiled on demand, cached in `materials/compiled/` | [doc](models/MFront__IsotropicLinearElasticity.md) |
| `HoekBrownC2` (Hoek–Brown) | `UniaxialCompressiveStrengthF`; `CurveFittingParameterF`; `ExponentF`; `EstimatedParameterF`; `J2TOL`; `InitialJ2`; `TransitionAngle`; `UniaxialCompressiveStrengthG`; `CurveFittingParameterG`; `ExponentG`; `EstimatedParameterG` + the `StandardElasticity` brick (E, ν from the deck). State variable: `EquivalentPlasticStrain`. | source `materials/hoek_brown/HoekBrownC2.mfront`; compiled lib `materials/hoek_brown/libHoekBrownC2.so` and `/work/hoek_brown/` inside `dfn-geos-mat:1.0`. Offered by **Quick process** (preset) and the **Materials** page. | [doc](models/MFront__HoekBrownC2.md) |

### 2.2 TFEL demonstration libraries found in the install (19 + 1)

Listed by the panel as models because they are `lib*.so` in the TFEL prefix.
They are TFEL's own test behaviours — real generic-interface libraries, but the
panel reports the **library** name (`…-generic`): the behaviour to write in a
deck is the stem without `-generic` (TFEL's naming convention; confirm with the
Materials page's *introspect* once MGIS is wired).

| Library (panel row) | Behaviour name to try |
|---|---|
| `BentoniteBehaviours-generic` | `BentoniteBehaviours` |
| `ChemicalReactionBehaviours-generic` | `ChemicalReactionBehaviours` |
| `ConcreteBehaviours-generic` | `ConcreteBehaviours` |
| `CrushedSaltBehaviours-generic` | `CrushedSaltBehaviours` |
| `DamageBehaviours-generic` | `DamageBehaviours` |
| `DamageViscoplasticityBehaviours-generic` | `DamageViscoplasticityBehaviours` |
| `ElasticityBehaviours-generic` | `ElasticityBehaviours` |
| `FiniteStrainSingleCrystalBehaviours-generic` | `FiniteStrainSingleCrystalBehaviours` |
| `HeatTransferBehaviours-generic` | `HeatTransferBehaviours` |
| `HyperelasticityBehaviours-generic` | `HyperelasticityBehaviours` |
| `HyperviscoelasticityBehaviours-generic` | `HyperviscoelasticityBehaviours` |
| `NonLinearElasticityBehaviours-generic` | `NonLinearElasticityBehaviours` |
| `PlasticityBehaviours-generic` | `PlasticityBehaviours` |
| `UO2MaterialProperties-generic` | `UO2MaterialProperties` |
| `VanadiumAlloyBehaviours-generic` | `VanadiumAlloyBehaviours` |
| `VanadiumAlloyMaterialProperties-generic` | `VanadiumAlloyMaterialProperties` |
| `ViscoelasticityBehaviours-generic` | `ViscoelasticityBehaviours` |
| `ViscoplasticityBehaviours-generic` | `ViscoplasticityBehaviours` |
| `WoodBehaviours-generic` | `WoodBehaviours` |
| `BehavioursWithoutTemperatureBehaviours-generic` | `BehavioursWithoutTemperatureBehaviours` (in `~/.local/lib`; filtered out of the panel list) |

**Platform caveat.**  These are native **aarch64** libraries (this host).  A
solver in the **amd64** `dfn-geos-mat` image cannot load them — for a docker run,
compile the behaviour inside that image (the Hoek–Brown path does exactly that);
they are usable as-is only with a native GEOS solver.

### 2.3 Rows that are **not** behaviours

The registry's filter is case-sensitive and lets these TFEL *tool* libraries
through.  They cannot be used as a constitutive model.

`MFMTestGenerator` · `MFrontGenericInterface` · `MFrontLogStream` ·
`MFrontProfiling` · `MTestFileGenerator`

---

## 3. Discrepancies found (panel vs. this machine)

1. **Marmot over-claims.**  Five names in `MARMOT_REGISTERED_NO_SPEC`
   (`panel/registries.py`) are documented as *"Registered in dfn-geos-mat:1.0"*
   but are absent from the solver (see §1.2).  This also contradicts the code's
   own promise never to offer a model that would fail with *"not registered"*.
2. **TFEL tools listed as MFront models.**  Five rows in §2.3 are tool
   libraries; the prefix filter skips `TFEL…`/`marmot…` case-sensitively but
   not `MFront…`/`MFMTest…`.
3. **Hoek–Brown is missing from the registry.**  `HoekBrownC2` is offered by
   Quick process / the Materials page (and has a generated page in
   `docs/models/`), but `/api/registry` does not list it — so it is absent from
   the per-region MFront dropdown.  Conversely, `docs/models/` does not list the
   19 TFEL libraries that the registry does: the two MFront lists disagree.

Suggested fix (all in `panel/registries.py` + `panel/webapp.py`): trim the
unregistered Marmot names to the four the adapter registers, case-insensitively
filter the TFEL/MFront tool libraries out of the discovered list, and add
`HoekBrownC2` to the MFront registry (it is already described in
`materials/hoek_brown/`), so the dropdown and the docs agree.

---

## 4. Refresh / verify

```bash
# what the panel offers right now
curl -s localhost:8765/api/registry | python3 -c \
  "import json,sys,collections; r=json.load(sys.stdin)['models']; \
   print(collections.Counter(m['family'] for m in r))"

# what the solver registers (the four Marmot names)
docker run --rm --entrypoint sh dfn-geos-mat:1.0 -c \
  'grep -aoE "LinearElastic|VonMises|RankineSofteningPlasticity|LinearViscoElasticWiechert" /opt/geos/lib/libconstitutive.so | sort -u'

# MFront libraries installed next to the panel
ls -1 ~/.local/lib/lib*.so | sed 's#.*/lib##; s#\.so$##' | sort

# regenerate the per-model / compatibility pages (model × corpus decks)
make models
```

## See also

- [`docs/models/README.md`](models/README.md) — the generated per-model × deck compatibility index
- [`geos-extension/README.md`](../geos-extension/README.md) — the `<MFront>` / `<Marmot>` adapter and its registration list
- [`docs/MATERIAL_LIBRARIES.md`](MATERIAL_LIBRARIES.md) — installing the toolchain, compiling behaviours, MTest
- [`docs/AI_ASSISTANT.md`](AI_ASSISTANT.md) — the assistant that can help write and wire these models
