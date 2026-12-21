# Running GEOS on your own mesh

By default a case's rock matrix is a **generated Cartesian box**: stage 1 runs
dfnGen + LaGriT over the case's domain and stage 2 wraps that box with the
fracture network. Your uploaded mesh was never part of the run.

This page describes the other mode — **the matrix is the mesh you upload** —
which is what "process the input file" means here. It is set per case, on the
case page, under **Run GEOS on an uploaded mesh**.

---

## 1. What each stage does in this mode

| Stage | Before | With an uploaded matrix mesh |
|---|---|---|
| **1 · dfn_mesh** | dfnGen + **LaGriT meshing** of the case domain | dfnGen only — the fracture network (`polys/poly_*.inp`) inside **your mesh's extent**; no meshing (a model-sized domain is not meshed with LaGriT) |
| **2 · Convert → GEOS** | `<InternalMesh>` box + EDFM rectangles | **`<VTKMesh file="your.vtu">`** as the matrix, region = every cell block, the fracture rectangles translated into your mesh's box, source/sink slabs at its ends |
| **3 · Run GEOS** | solves the box deck | solves **your mesh**: `VTKMesh 'matrix': reading mesh from …`, `Classified mesh: N 3D cells` |

The generated conformal deck (`geos_case/…`) is still produced when a DFM mesh
exists; the EDFM deck (`geos_case_edfm/…`) is the one that runs.

---

## 2. Setting it up

1. Upload your mesh to the case (e.g. `pit.vtu`) — **Upload input files** on the
   case page.
2. Open **Run GEOS on an uploaded mesh**, choose the file, and fill in its
   extent:

   ```
   xmin  xmax  ymin  ymax  zmin  zmax
   ```

   Read it from ParaView: open the mesh → *Information* → *Bounds*. The panel
   asks for it because VTK's appended/base64 blobs cannot be decoded by a
   standard-library parser — only ParaView/GEOS (its VTK reader) can read such
   files — so it does not guess.
3. Save, then run the three stages in order.

The DFN's fracture **sizes** must suit your model: the case's families are
edited on the *Edit DFN* page (a `constant=2.0` family means radii of 2 m, which
is plausible in a 6 m box and meaningless in a 1200 m pit). Stage 1 generates
the network inside the extent you gave above; stage 2 translates it to the
mesh's centre.

---

## 3. Requirements and caveats

* **The mesh must be volumetric** (tets/hexes). 677,790 tetrahedra is fine; a
  surface mesh is not a matrix (a triangulated `full_mesh.inp` is rejected
  with that reason).
* **AVS/UCD `.inp` meshes are translated automatically.** LaGriT/dfnWorks
  write `.inp`, which GEOS' `VTKMesh` cannot read; the panel reads its extent
  directly and converts it to `.vtu` beside the deck before the run (both for
  an uploaded matrix mesh and for a `<VTKMesh file="….inp">` in an uploaded
  XML deck). No manual conversion step is needed.
* **No fields are needed from the mesh.** Permeability and porosity come from
  the deck's constitutive block (`ConstantPermeability`,
  `PressurePorosity`) — that is why the swap is only the `<Mesh>` block and the
  cell block of the region.
* **Piecewise geometry.** The fractures are placed inside the mesh's *bounding
  box*, not inside its rock volume. A pit model is not a full box, so check the
  run's log for how many embedded surface elements GEOS created; if the
  network was generated in a void, move it (edit the DFN or the box) rather
  than assuming it is inside the rock.
* **GlobalIds are not required**: with `useGlobalIds="0"` GEOS generates them
  (`Generating global Ids from VTK mesh`).
* The deck references the mesh by **file name**, and the panel copies the file
  next to the deck before the run, so re-running is self-contained.
* **The numerics change with the mesh.** The generated-box deck is written for a
  small box: a direct solve, 5 %-thick pressure slabs, 50 000 s. On a
  model-scale mesh (10⁵ cells, hundreds of metres) that aborts — so in this mode
  the deck solves iteratively (`cg` + `amg`, `newtonMaxIter=20`,
  `lineSearchAction=Attempt`), presses thin slabs inset by 10 % of the span, and
  runs a few steps (`maxTime=5000`). Adjust `src`-level values in the deck
  (`ConstantPermeability`, `PressurePorosity`, the two pressure scales) to your
  rock before reading the numbers as physics.

---

## 4. Verifying that the run really used your mesh

```bash
python scripts/check_case_mesh.py --case <case>
```

It prints the mesh the deck asks for and whether your upload is it:

* `YOUR UPLOAD is the mesh the deck reads (your.vtu)` — the run is on your file;
* `PANEL-GENERATED mesh (… 20x20x20 …)` — it is not (the setting is off, or
  stage 2 ran before you saved it).

It also prints the `.pvd` to open in ParaView and the mesh files the run
produced.

## 5. Verified end to end (one real model)

### 5.1 Upload and press go (nothing else at all)

A case with a single uploaded mesh needs nothing else — **and nothing has to be
measured by hand**: the first stage that runs measures the extent itself,
caches it in `matrix_box.json` beside the case and writes it into the job log.

```
uploaded: pit_bvd_GVol.vtu          (a cave model: 677,790 tets, 123,135 nodes)
pressed : nothing - just the three stage buttons

1 · dfn_mesh   rc=0, 25 s  Classified mesh: 677790 3D cells        <- the probe measured it
                           # mesh extent measured: [5610, 6780, 4600, 5770, -265.83, 255.17]
                           === DFN generated (no mesh - the matrix is the uploaded mesh) ===
2 · Convert    rc=0,  5 s
3 · Run GEOS   rc=0, 75 s  Classified mesh: 677790 3D cells
                           Number of embedded surface elements: 18973

result: dfn_edfm.pvd, 3 steps, matrix block NumberOfPoints="123135" NumberOfCells="677790"
```

### 5.2 The extent measured on demand

The case page's button measures it explicitly (and re-measures if the mesh
changes):

```
uploaded: pit_bvd_GVol.vtu         (a cave model: 677,790 tets, 123,135 nodes)
pressed : [Read the extent]        -> POST /case/26/matrix-extent, 200 in 19 s
stored  : matrix_mesh = pit_bvd_GVol.vtu
          matrix_box  = [5610.0, 6780.0, 4600.0, 5770.0, -265.8284, 255.1716]

1 · dfn_mesh   rc=0,  5 s  === DFN generated (no mesh - the matrix is the uploaded mesh) ===
2 · Convert    rc=0,  5 s
3 · Run GEOS   rc=0, 75 s  VTKMesh 'matrix': reading mesh from …/pit_bvd_GVol.vtu
                           Classified mesh: 677790 3D cells, 0 2D cells
                           Number of embedded surface elements: 18973

result: dfn_edfm.pvd, 3 steps, matrix block NumberOfPoints="123135" NumberOfCells="677790"
```

The extent was **measured, not typed**: the panel could not parse the file (VTK's
appended/base64 layout), so it wrote a one-step probe deck, let GEOS read the mesh
and write an ASCII copy, and measured that.

### 5.3 The same model with the extent given by hand

A 677,790-cell pit model (`pit_bvd_GVol.vtu`, tets, 123,135 nodes, extent
x 5610–6780, y 4600–5770, z −265.8–255.2) with the box above set on the case:

| Stage | Result |
|---|---|
| 1 · dfn_mesh | `rc=0`, **5 s** — `=== DFN generated (no mesh - the matrix is the uploaded mesh) ===` |
| 2 · Convert → GEOS | `rc=0` — `matrix_mesh: …/geos_case_edfm/pit_bvd_GVol.vtu`, `matrix_bounds: [5610.0, 6780.0, …]` |
| 3 · Run GEOS | `rc=0`, 60 s — `VTKMesh 'matrix': reading mesh from …/pit_bvd_GVol.vtu`, `Classified mesh: 677790 3D cells`, **`Number of embedded surface elements: 18973`** |

Output: `dfn_edfm.pvd` with three steps (0, 500, 1000 s); the matrix block
reports `NumberOfPoints="123135" NumberOfCells="677790"` — the uploaded mesh —
and the fracture block 18,973 cells, with `pressure`, `deltaPressure`,
`rockPerm_permeability`, `rockPorosity_porosity`, `mass` and the `water_*`
fields.  `scripts/check_case_mesh.py` then answers:

```
VERDICT: YOUR UPLOAD is the mesh the deck reads (pit_bvd_GVol.vtu)
```

**Before reading the numbers as physics**, replace the demo values with your
rock's: the matrix is `ConstantPermeability 5e-19 m²` at `PressurePorosity 0.01`
with a 1 MPa drawdown (source 2 MPa, sink 1 MPa).  On a kilometre-scale model
that combination undershoots — the log shows ~347 k negative pressure values
(minimum −20 kPa) even though the solve completes.  Output is binary VTK
(ASCII was 234 MB per step here).
