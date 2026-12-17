# Built-in GEOS · `ModifiedCamClay`

## Configuration

- **family**: `builtin`
- **strain**: small
- **applied by**: the deck declares it — the panel edits its parameters in place (no rewrite of the model type).

| # | property | unit | default | range | required |
|---:|---|---|---|---|---|
| 0 | `defaultCslSlope` | — | 1 | — |  |
| 1 | `defaultDensity` | kg/m^3 | — | — | yes |
| 2 | `defaultDrainedLinearTEC` | — | 0 | — |  |
| 3 | `defaultPreConsolidationPressure` | Pa | -1.5 | — |  |
| 4 | `defaultRecompressionIndex` | — | 0.002 | — |  |
| 5 | `defaultRefPressure` | Pa | -1 | — |  |
| 6 | `defaultRefStrainVol` | — | 0 | — |  |
| 7 | `defaultShearModulus` | Pa | -1 | — |  |
| 8 | `defaultVirginCompressionIndex` | — | 0.005 | — |  |

## Compatible decks (12)

| deck | solver | physics | quick process | configuration | run |
|---|---|---|---|---|---|
| `constitutiveDriver/testTriaxial_modifiedCamClay.xml` | TriaxialDriver | constitutive-driver | yes — single XML | defaultDensity=2700;defaultRefPressure=-1.0;defaultRefStrainVol=0;defaultShearModulus=200.0;defaultPreConsolidationPressure=-1.1;defaultCslSlope=1.2;defaultVirginCompressionIndex=0.003;defaultRecompressionIndex=0.002 | · |
| `constitutiveDriver/testTriaxial_modifiedCamClayVolumetric.xml` | TriaxialDriver | constitutive-driver | yes — single XML | defaultDensity=2700;defaultRefPressure=-1.0;defaultRefStrainVol=0;defaultShearModulus=200.0;defaultPreConsolidationPressure=-1.1;defaultCslSlope=1.2;defaultVirginCompressionIndex=0.003;defaultRecompressionIndex=0.002 | · |
| `constitutiveDriver/triaxialDriver_DruckerPrager.xml` | TriaxialDriver | constitutive-driver | yes — upload the XML + 4 file(s) | defaultDensity=2700;defaultRefPressure=-1e5;defaultRefStrainVol=0.0;defaultShearModulus=5e7;defaultPreConsolidationPressure=-1.5e5;defaultCslSlope=1.2;defaultRecompressionIndex=0.002;defaultVirginCompressionIndex=0.003 | · |
| `constitutiveDriver/triaxialDriver_ExtendedDruckerPrager.xml` | TriaxialDriver | constitutive-driver | yes — upload the XML + 4 file(s) | defaultDensity=2700;defaultRefPressure=-1e5;defaultRefStrainVol=0.0;defaultShearModulus=5e7;defaultPreConsolidationPressure=-1.5e5;defaultCslSlope=1.2;defaultRecompressionIndex=0.002;defaultVirginCompressionIndex=0.003 | · |
| `constitutiveDriver/triaxialDriver_ModifiedCamClay.xml` | TriaxialDriver | constitutive-driver | yes — upload the XML + 4 file(s) | defaultDensity=2700;defaultRefPressure=-1e5;defaultRefStrainVol=0.0;defaultShearModulus=5e7;defaultPreConsolidationPressure=-1.5e5;defaultCslSlope=1.2;defaultRecompressionIndex=0.002;defaultVirginCompressionIndex=0.003 | · |
| `constitutiveDriver/triaxialDriver_ViscoDruckerPrager.xml` | TriaxialDriver | constitutive-driver | yes — upload the XML + 4 file(s) | defaultDensity=2700;defaultRefPressure=-1e5;defaultRefStrainVol=0.0;defaultShearModulus=5e7;defaultPreConsolidationPressure=-1.5e5;defaultCslSlope=1.2;defaultRecompressionIndex=0.002;defaultVirginCompressionIndex=0.003 | · |
| `constitutiveDriver/triaxialDriver_ViscoExtendedDruckerPrager.xml` | TriaxialDriver | constitutive-driver | yes — upload the XML + 4 file(s) | defaultDensity=2700;defaultRefPressure=-1e5;defaultRefStrainVol=0.0;defaultShearModulus=5e7;defaultPreConsolidationPressure=-1.5e5;defaultCslSlope=1.2;defaultRecompressionIndex=0.002;defaultVirginCompressionIndex=0.003 | · |
| `constitutiveDriver/triaxialDriver_ViscoModifiedCamClay.xml` | TriaxialDriver | constitutive-driver | yes — upload the XML + 4 file(s) | defaultDensity=2700;defaultRefPressure=-1e5;defaultRefStrainVol=0.0;defaultShearModulus=5e7;defaultPreConsolidationPressure=-1.5e5;defaultCslSlope=1.2;defaultRecompressionIndex=0.002;defaultVirginCompressionIndex=0.003 | · |
| `poromechanics/PoroModifiedCamClayWellbore_smoke.xml` | SinglePhaseFVM, SinglePhasePoromechanics, SolidMechanicsLagrangianFEM | single-phase-flow, poromechanics, solid-mechanics | yes — upload the XML + 1 file(s) | defaultDensity=2700;defaultRefPressure=-10.0e6;defaultRefStrainVol=0.0;defaultShearModulus=6.0e9;defaultPreConsolidationPressure=-35.0e6;defaultCslSlope=1.2;defaultVirginCompressionIndex=0.002;defaultRecompressionIndex=0.0015 | · |
| `solidMechanics/ModifiedCamClayWellbore_benchmark.xml` | SolidMechanicsLagrangianFEM | solid-mechanics | yes — upload the XML + 1 file(s) | defaultDensity=2700;defaultRefPressure=-1.2e5;defaultRefStrainVol=-0.0;defaultShearModulus=4.302e6;defaultPreConsolidationPressure=-1.69e5;defaultCslSlope=1.2;defaultVirginCompressionIndex=0.072676;defaultRecompressionIndex=0.014535 | · |
| `solidMechanics/ModifiedCamClayWellbore_smoke.xml` | SolidMechanicsLagrangianFEM | solid-mechanics | yes — upload the XML + 1 file(s) | defaultDensity=2700;defaultRefPressure=-1.2e5;defaultRefStrainVol=-0.0;defaultShearModulus=4.302e6;defaultPreConsolidationPressure=-1.69e5;defaultCslSlope=1.2;defaultVirginCompressionIndex=0.072676;defaultRecompressionIndex=0.014535 | · |
| `thermoPoromechanics/ThermoPoroMCC_consolidation_smoke.xml` | PackCollection, SinglePhaseFVM, SinglePhasePoromechanics, SolidMechanicsLagrangianFEM | single-phase-flow, poromechanics, solid-mechanics | yes — upload the XML + 1 file(s) | defaultDensity=2700;defaultRefPressure=-1.0;defaultRefStrainVol=0;defaultShearModulus=2500.0;defaultPreConsolidationPressure=-15.0e6;defaultCslSlope=1.2;defaultRecompressionIndex=0.0001;defaultVirginCompressionIndex=0.003;defaultDrainedLinearTEC=3e-9 | · |

## Limited decks (0)

_Runs with a labelled approximation._

_None._

## Incompatible decks (0)

_None._

Generated by `scripts/model_report.py`.
